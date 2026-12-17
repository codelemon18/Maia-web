import math

import chess
import pytest

from maia_web.policy import EmptyPolicyError, NoLegalMovesError, build_policy, normalize_uci, softmax


def test_illegal_moves_are_dropped_and_probs_sum_to_one():
    board = chess.Board()
    raw = {"e2e4": 2.0, "d2d4": 1.0, "e2e5": 9.0, "a1a8": 9.0, "garbage": 5.0, "": 1.0}
    moves = build_policy(board, raw)
    assert {m.uci for m in moves} == {"e2e4", "d2d4"}
    assert math.isclose(sum(m.prob for m in moves), 1.0, rel_tol=1e-12)
    assert moves[0].uci == "e2e4" and moves[0].prob > moves[1].prob


def test_sorted_descending_with_deterministic_ties():
    board = chess.Board()
    moves = build_policy(board, {"g1f3": 0.0, "b1c3": 0.0, "e2e4": 0.0})
    assert [m.uci for m in moves] == ["b1c3", "e2e4", "g1f3"]
    assert all(math.isclose(m.prob, 1 / 3) for m in moves)


def test_top_k_truncates_without_renormalizing():
    board = chess.Board()
    raw = {m.uci(): float(i) for i, m in enumerate(board.legal_moves)}
    full = build_policy(board, raw)
    top3 = build_policy(board, raw, top_k=3)
    assert [m.uci for m in top3] == [m.uci for m in full[:3]]
    assert [m.prob for m in top3] == [m.prob for m in full[:3]]
    assert sum(m.prob for m in top3) < 1.0
    assert math.isclose(sum(m.prob for m in full), 1.0, rel_tol=1e-12)


def test_missing_legal_moves_get_zero_and_rest_renormalized():
    board = chess.Board()
    moves = build_policy(board, {"e2e4": 1.0, "d2d4": 1.0})
    assert len(moves) == 2
    assert math.isclose(sum(m.prob for m in moves), 1.0)


def test_temperature_zero_is_argmax():
    board = chess.Board()
    moves = build_policy(board, {"e2e4": 1.0, "d2d4": 3.0, "c2c4": 2.0}, temperature=0)
    assert moves[0].uci == "d2d4" and moves[0].prob == 1.0
    assert all(m.prob == 0.0 for m in moves[1:])


def test_temperature_zero_splits_ties():
    board = chess.Board()
    moves = build_policy(board, {"e2e4": 1.0, "d2d4": 1.0, "c2c4": 0.0}, temperature=0)
    assert [m.prob for m in moves] == [0.5, 0.5, 0.0]


def test_temperature_sharpens_and_flattens():
    board = chess.Board()
    raw = {"e2e4": 2.0, "d2d4": 1.0, "c2c4": 0.0}
    cold = build_policy(board, raw, temperature=0.5)[0].prob
    base = build_policy(board, raw, temperature=1.0)[0].prob
    hot = build_policy(board, raw, temperature=2.0)[0].prob
    assert cold > base > hot


def test_softmax_is_numerically_stable_for_large_logits():
    probs = softmax([1000.0, 999.0, -1000.0], 1.0)
    assert math.isclose(sum(probs), 1.0)
    assert probs[0] > probs[1] > probs[2] >= 0.0


def test_nonfinite_logits_are_ignored():
    board = chess.Board()
    moves = build_policy(board, {"e2e4": float("nan"), "d2d4": float("-inf"), "c2c4": float("inf"), "g1f3": 0.5})
    assert [m.uci for m in moves] == ["g1f3"]
    assert moves[0].prob == 1.0


def test_uppercase_and_whitespace_normalized():
    assert normalize_uci(" E2E4 ") == "e2e4"
    assert normalize_uci("e7e8Q") == "e7e8q"
    assert normalize_uci("nope") is None


def test_promotions_and_castling_are_legal_keys():
    board = chess.Board("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    moves = build_policy(board, {"e1g1": 1.0, "e1c1": 1.0, "e1h1": 5.0})
    assert {m.uci for m in moves} == {"e1g1", "e1c1"}

    board = chess.Board("8/P6k/8/8/8/8/6K1/8 w - - 0 1")
    moves = build_policy(board, {"a7a8q": 1.0, "a7a8n": 0.0, "a7a8": 9.0})
    assert {m.uci for m in moves} == {"a7a8q", "a7a8n"}


def test_no_legal_moves():
    board = chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert board.is_stalemate()
    with pytest.raises(NoLegalMovesError):
        build_policy(board, {"h8g8": 1.0})


def test_all_filtered_raises():
    with pytest.raises(EmptyPolicyError):
        build_policy(chess.Board(), {"a1a8": 1.0})
