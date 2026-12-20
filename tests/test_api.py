import math

import chess
import pytest
from conftest import START_FEN, TOKEN, make_settings
from fastapi.testclient import TestClient

from maia_web.app import create_app


def policy(client, **overrides):
    body = {"fen": START_FEN, "eloSelf": 1500, "eloOppo": 1500}
    body.update(overrides)
    return client.post("/v1/policy", json=body)


def test_healthz_is_open_and_ok(anonymous_client):
    response = anonymous_client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_meta_matches_contract(client):
    data = client.get("/v1/meta").json()
    assert data["eloMin"] == 600 and data["eloMax"] == 2600
    assert data["model"] and data["version"]
    assert data["license"]["code"] == "AGPL-3.0"
    assert data["license"]["weights"]
    assert data["license"]["source"].startswith("https://")


@pytest.mark.parametrize("header", [None, "", "Bearer", "Bearer wrong", f"Basic {TOKEN}", TOKEN])
def test_auth_required_for_v1(anonymous_client, header):
    headers = {} if header is None else {"Authorization": header}
    assert anonymous_client.get("/v1/meta", headers=headers).status_code == 401
    response = anonymous_client.post("/v1/policy", headers=headers, json={"fen": START_FEN, "eloSelf": 1500, "eloOppo": 1500})
    assert response.status_code == 401
    assert "error" in response.json()
    assert response.headers["www-authenticate"] == "Bearer"


def test_auth_checked_before_body_validation(anonymous_client):
    response = anonymous_client.post("/v1/policy", content=b"not json", headers={"Content-Type": "application/json"})
    assert response.status_code == 401


def test_policy_shape_and_normalization(client):
    response = policy(client)
    assert response.status_code == 200
    data = response.json()
    assert set(data) >= {"moves", "model", "latencyMs", "value"}
    assert len(data["moves"]) == 20
    probs = [m["prob"] for m in data["moves"]]
    assert math.isclose(sum(probs), 1.0, rel_tol=1e-9)
    assert probs == sorted(probs, reverse=True)
    assert {m["uci"] for m in data["moves"]} == {m.uci() for m in chess.Board().legal_moves}
    assert isinstance(data["latencyMs"], int) and data["latencyMs"] >= 0
    assert -1 <= data["value"] <= 1
    assert all("san" not in m for m in data["moves"])


def test_policy_is_deterministic(client):
    assert policy(client).json()["moves"] == policy(client).json()["moves"]


def test_top_k(client):
    data = policy(client, topK=3).json()
    assert len(data["moves"]) == 3
    assert sum(m["prob"] for m in data["moves"]) <= 1.0
    full = policy(client).json()["moves"]
    assert data["moves"] == full[:3]


def test_top_k_larger_than_legal_count(client):
    assert len(policy(client, topK=500).json()["moves"]) == 20


def test_temperature_zero_is_one_hot(client):
    moves = policy(client, temperature=0).json()["moves"]
    assert moves[0]["prob"] == 1.0
    assert all(m["prob"] == 0.0 for m in moves[1:])


def test_include_san(client):
    moves = policy(client, includeSan=True, topK=2).json()["moves"]
    assert all(m["san"] for m in moves)


def test_black_to_move_and_promotion_fens(client):
    black = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"
    ucis = {m["uci"] for m in policy(client, fen=black).json()["moves"]}
    assert ucis == {m.uci() for m in chess.Board(black).legal_moves}
    promo = "8/P6k/8/8/8/8/6K1/8 w - - 0 1"
    ucis = {m["uci"] for m in policy(client, fen=promo).json()["moves"]}
    assert {"a7a8q", "a7a8r", "a7a8b", "a7a8n"} <= ucis


def test_elo_is_clamped_to_supported_range(client):
    low = policy(client, eloSelf=0, eloOppo=100).json()
    assert low["clamped"] is True
    assert low["eloSelfUsed"] == 600 and low["eloOppoUsed"] == 600
    high = policy(client, eloSelf=3000, eloOppo=9999).json()
    assert high["eloSelfUsed"] == 2600 and high["eloOppoUsed"] == 2600
    assert high["clamped"] is True
    # 범위 밖 입력은 경계값과 같은 분포를 낸다
    assert low["moves"] == policy(client, eloSelf=600, eloOppo=600).json()["moves"]
    assert high["moves"] == policy(client, eloSelf=2600, eloOppo=2600).json()["moves"]
    inside = policy(client, eloSelf=1500, eloOppo=1500).json()
    assert inside["clamped"] is False


def test_elo_reject_policy_returns_422():
    settings = make_settings(elo_policy="reject")
    with TestClient(create_app(settings), headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        assert policy(client, eloSelf=599).status_code == 422
        assert policy(client, eloOppo=2601).status_code == 422
        assert policy(client, eloSelf=600, eloOppo=2600).status_code == 200
        assert client.get("/v1/meta").json()["eloPolicy"] == "reject"


@pytest.mark.parametrize(
    "fen",
    [
        "not a fen",
        "",
        "8/8/8/8/8/8/8/8 w - - 0 1",
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR x KQkq - 0 1",
        "4k3/8/8/8/8/8/8/3QK2Q w - - 0 1 extra",
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBN w KQkq - 0 1",
    ],
)
def test_invalid_fen_is_400(client, fen):
    response = policy(client, fen=fen)
    assert response.status_code == 400
    assert "error" in response.json()


def test_no_legal_moves_is_400(client):
    mate = "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3"
    assert chess.Board(mate).is_checkmate()
    response = policy(client, fen=mate)
    assert response.status_code == 400


@pytest.mark.parametrize(
    "overrides",
    [
        {"eloSelf": "abc"},
        {"eloSelf": None},
        {"topK": 0},
        {"topK": 1.5},
        {"temperature": -1},
        {"temperature": 11},
        {"fen": 5},
    ],
)
def test_malformed_requests_are_400(client, overrides):
    assert policy(client, **overrides).status_code == 400


def test_missing_fields_is_400(client):
    assert client.post("/v1/policy", json={"fen": START_FEN}).status_code == 400
    assert client.post("/v1/policy", content=b"{", headers={"Content-Type": "application/json"}).status_code == 400


def test_error_bodies_use_error_key(client):
    response = client.get("/v1/nope")
    assert response.status_code == 404 and "error" in response.json()


def test_ui_and_source_redirect(anonymous_client):
    page = anonymous_client.get("/")
    assert page.status_code == 200 and "Maia-2" in page.text
    assert anonymous_client.get("/static/app.js").status_code == 200
    redirect = anonymous_client.get("/source", follow_redirects=False)
    assert redirect.status_code == 302
    assert redirect.headers["location"] == "https://github.com/codelemon18/maia-web"


def test_unready_service_returns_503():
    class NeverReady:
        info = None

        def load(self):
            raise RuntimeError("boom")

        def predict(self, *args):
            raise AssertionError

    settings = make_settings()
    with TestClient(create_app(settings, backend=NeverReady()), headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        health = client.get("/healthz")
        assert health.status_code == 503
        assert "boom" in health.json()["error"]
        assert client.get("/v1/meta").status_code == 503
        assert policy(client).status_code == 503


def test_backend_returning_illegal_moves_is_filtered():
    from maia_web.backends.base import BackendInfo, RawPolicy

    class Sloppy:
        info = BackendInfo("sloppy", "1", "test", "n/a", "")

        def load(self):
            pass

        def predict(self, board, elo_self, elo_oppo):
            return RawPolicy(logits={"e2e4": 1.0, "e2e5": 5.0, "zzzz": 5.0}, value=0.0)

    with TestClient(create_app(make_settings(), backend=Sloppy()), headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        data = policy(client).json()
        assert [m["uci"] for m in data["moves"]] == ["e2e4"]
        assert data["moves"][0]["prob"] == 1.0
