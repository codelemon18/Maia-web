"""실제 가중치가 필요한 스모크 테스트. 기본 CI 에서는 건너뛴다.

    MAIA_RUN_REAL_MODEL=1 MAIA_MODEL=rapid pytest -m real_model
"""

import math
import os

import chess
import pytest
from conftest import START_FEN, TOKEN, make_settings
from fastapi.testclient import TestClient

from maia_web.app import create_app

pytestmark = [
    pytest.mark.real_model,
    pytest.mark.skipif(os.environ.get("MAIA_RUN_REAL_MODEL") != "1", reason="MAIA_RUN_REAL_MODEL=1 일 때만 실행"),
]


def test_real_model_policy():
    settings = make_settings(
        backend="maia2",
        model_size=os.environ.get("MAIA_MODEL", "rapid"),
        checkpoint_path=os.environ.get("MAIA_CHECKPOINT_PATH"),
        cache_dir=os.environ.get("MAIA_CACHE_DIR"),
        device=os.environ.get("MAIA_DEVICE", "cpu"),
    )
    with TestClient(create_app(settings), headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        meta = client.get("/v1/meta").json()
        assert meta["backend"] == "maia2"
        assert meta["model"] == f"maia2-{settings.model_size}"
        assert meta["license"]["weights"] == "MIT"
        for fen in (START_FEN, "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"):
            data = client.post("/v1/policy", json={"fen": fen, "eloSelf": 1500, "eloOppo": 1500}).json()
            assert {m["uci"] for m in data["moves"]} == {m.uci() for m in chess.Board(fen).legal_moves}
            assert math.isclose(sum(m["prob"] for m in data["moves"]), 1.0, rel_tol=1e-6)
            assert -1 <= data["value"] <= 1
