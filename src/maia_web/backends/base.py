from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

import chess


@dataclass(frozen=True)
class RawPolicy:
    """백엔드 원시 출력. logits 는 합법수 외 항목을 포함해도 되고(후처리에서 제거), 정규화되어 있지 않다."""

    logits: Mapping[str, float]
    value: float | None = None


@dataclass(frozen=True)
class BackendInfo:
    model: str
    version: str
    backend: str
    weights_license: str
    note: str


class PolicyBackend(Protocol):
    info: BackendInfo

    def load(self) -> None:
        """무거운 초기화(가중치 로드). 한 번만 호출된다."""

    def predict(self, board: chess.Board, elo_self: float, elo_oppo: float) -> RawPolicy:
        """착수 측 관점의 원시 로짓과 가치(-1..1, 착수 측 기준 승-패)를 돌려준다.

        elo_* 는 이미 서비스 구간으로 클램프된 값이다.
        """
