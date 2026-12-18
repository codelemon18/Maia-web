"""Elo 범위 처리."""

from __future__ import annotations

import math
from dataclasses import dataclass

DEFAULT_ELO_MIN = 600.0
DEFAULT_ELO_MAX = 2600.0


@dataclass(frozen=True)
class EloRange:
    minimum: float = DEFAULT_ELO_MIN
    maximum: float = DEFAULT_ELO_MAX

    def __post_init__(self) -> None:
        if not (math.isfinite(self.minimum) and math.isfinite(self.maximum)):
            raise ValueError("Elo 범위는 유한한 수여야 합니다")
        if self.minimum >= self.maximum:
            raise ValueError("eloMin 은 eloMax 보다 작아야 합니다")

    def contains(self, elo: float) -> bool:
        return self.minimum <= elo <= self.maximum

    def clamp(self, elo: float) -> float:
        return min(max(float(elo), self.minimum), self.maximum)
