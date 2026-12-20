"""Elo 범위 처리.

Maia-2 공식 코드(`maia2.utils.map_to_category`)는 입력 Elo 를 다음 11개 범주로 나눈다.
`<1100`, `1100-1199`, …, `1900-1999`, `>=2000`.
서비스 기본 구간 600~2600 은 이 양끝 범주를 포함하도록 유지한다.
600 은 `<1100` 으로, 2600 은 `>=2000` 으로 들어간다. 1100 미만끼리는 서로 구분되지 않고,
2000 이상끼리도 서로 구분되지 않는다.
"""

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
