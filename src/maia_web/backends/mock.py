"""가중치 없이 동작하는 결정적 목 백엔드.

같은 (FEN, Elo) 입력에는 프로세스·플랫폼과 무관하게 항상 같은 분포를 낸다(SHA-256 기반).
실제 Maia-3 의 품질을 흉내내지는 않는다. 통신 계약·UI·CI 검증용이며, Elo 가 높을수록 분포가 날카로워지는
정도의 단조 성질만 가진다.
"""

from __future__ import annotations

import hashlib
import math

import chess

from .base import BackendInfo, RawPolicy

_PIECE_VALUES = {
    chess.PAWN: 1.0,
    chess.KNIGHT: 3.0,
    chess.BISHOP: 3.0,
    chess.ROOK: 5.0,
    chess.QUEEN: 9.0,
}


def _unit_noise(*parts: str) -> float:
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / float(1 << 64)


def _material_balance(board: chess.Board) -> float:
    total = 0.0
    for piece in board.piece_map().values():
        value = _PIECE_VALUES.get(piece.piece_type, 0.0)
        total += value if piece.color == board.turn else -value
    return total


class MockBackend:
    def __init__(self, model_name: str = "maia3-mock") -> None:
        self.info = BackendInfo(
            model=model_name,
            version="mock-1",
            backend="mock",
            weights_license="n/a (mock: 가중치 없음)",
            note="결정적 목 백엔드입니다. 실제 Maia-3 추론이 아닙니다.",
        )

    def load(self) -> None:
        return None

    def predict(self, board: chess.Board, elo_self: float, elo_oppo: float) -> RawPolicy:
        fen = board.fen()
        sharpness = 0.6 + 1.8 * (elo_self - 600.0) / 2000.0
        sharpness = max(0.3, sharpness)

        logits: dict[str, float] = {}
        for move in board.legal_moves:
            uci = move.uci()
            score = (_unit_noise(fen, uci) - 0.5) * 2.0
            if board.is_capture(move):
                victim = board.piece_at(move.to_square)
                victim_value = _PIECE_VALUES.get(victim.piece_type, 1.0) if victim else 1.0
                score += 0.35 * victim_value
            if board.gives_check(move):
                score += 0.8
            if move.promotion == chess.QUEEN:
                score += 2.0
            elif move.promotion:
                score -= 1.0
            if board.is_castling(move):
                score += 0.8
            file_distance = abs(chess.square_file(move.to_square) - 3.5)
            rank_distance = abs(chess.square_rank(move.to_square) - 3.5)
            score += 0.15 * (4.0 - file_distance - rank_distance)
            logits[uci] = sharpness * score

        value = math.tanh(0.15 * _material_balance(board) + (elo_self - elo_oppo) / 4000.0)
        return RawPolicy(logits=logits, value=value)

