import chess

from maia_web.backends.mock import MockBackend
from maia_web.policy import build_policy

START = chess.Board()


def test_deterministic_across_instances():
    a = MockBackend().predict(START, 1500, 1500)
    b = MockBackend().predict(START, 1500, 1500)
    assert dict(a.logits) == dict(b.logits)
    assert a.value == b.value


def test_golden_top_move_start_position():
    # SHA-256 기반이므로 플랫폼/프로세스와 무관하게 고정이다. 목 알고리즘을 바꾸면 의도적으로 갱신한다.
    moves = build_policy(START, MockBackend().predict(START, 1500, 1500).logits)
    assert len(moves) == 20
    assert moves[0].uci == "d2d4"


def test_covers_exactly_legal_moves():
    raw = MockBackend().predict(START, 1500, 1500)
    assert set(raw.logits) == {m.uci() for m in START.legal_moves}


def test_higher_elo_is_sharper():
    low = build_policy(START, MockBackend().predict(START, 600, 1500).logits)
    high = build_policy(START, MockBackend().predict(START, 2600, 1500).logits)
    assert high[0].prob > low[0].prob


def test_value_in_range_and_black_to_move_works():
    board = chess.Board("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1")
    raw = MockBackend().predict(board, 1500, 1500)
    assert -1.0 <= raw.value <= 1.0
    assert set(raw.logits) == {m.uci() for m in board.legal_moves}
