"""백엔드가 낸 원시 로짓을 합법수 확률 분포로 바꾸는 후처리.

- 비합법수 제거(백엔드가 무엇을 돌려주든 여기서 재검증)
- 온도 적용 소프트맥스(수치 안정, T=0 은 argmax)
- 합이 1 이 되도록 정규화한 뒤 확률 내림차순 정렬, topK 절단
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

import chess


class NoLegalMovesError(ValueError):
    """국면에 합법수가 없음(체크메이트·스테일메이트 등)."""


class EmptyPolicyError(RuntimeError):
    """백엔드 출력에서 살아남은 합법수가 없음."""


@dataclass(frozen=True)
class MoveProb:
    uci: str
    prob: float


def legal_uci_set(board: chess.Board) -> set[str]:
    return {move.uci() for move in board.legal_moves}


def normalize_uci(raw: str) -> str | None:
    """`e2e4`, `E7E8Q` 같은 입력을 표준 UCI 로. 형식이 아니면 None."""
    try:
        return chess.Move.from_uci(raw.strip().lower()).uci()
    except (ValueError, AttributeError):
        return None


def softmax(logits: list[float], temperature: float) -> list[float]:
    if not logits:
        return []
    if temperature <= 0:
        best = max(logits)
        winners = [i for i, value in enumerate(logits) if value == best]
        share = 1.0 / len(winners)
        return [share if i in winners else 0.0 for i in range(len(logits))]
    scaled = [value / temperature for value in logits]
    peak = max(scaled)
    exps = [math.exp(value - peak) for value in scaled]
    total = math.fsum(exps)
    return [value / total for value in exps]


def build_policy(
    board: chess.Board,
    raw_logits: Mapping[str, float],
    *,
    temperature: float = 1.0,
    top_k: int | None = None,
) -> list[MoveProb]:
    """합법수만 남기고 온도 소프트맥스로 정규화한 분포를 돌려준다.

    top_k 가 주어지면 확률 상위 k 개만 반환한다(재정규화하지 않으므로 합은 ≤ 1).
    """
    legal = legal_uci_set(board)
    if not legal:
        raise NoLegalMovesError("국면에 합법수가 없습니다")

    filtered: dict[str, float] = {}
    for raw_uci, logit in raw_logits.items():
        uci = normalize_uci(raw_uci)
        if uci is None or uci not in legal:
            continue
        value = float(logit)
        if math.isnan(value) or value == math.inf:
            continue
        if value == -math.inf:
            continue
        filtered[uci] = max(value, filtered.get(uci, -math.inf))

    if not filtered:
        raise EmptyPolicyError("백엔드 출력에 합법수가 없습니다")

    ucis = sorted(filtered)
    probs = softmax([filtered[uci] for uci in ucis], temperature)
    ranked = sorted(zip(ucis, probs, strict=True), key=lambda item: (-item[1], item[0]))
    if top_k is not None:
        ranked = ranked[: max(0, top_k)]
    return [MoveProb(uci=uci, prob=prob) for uci, prob in ranked]
