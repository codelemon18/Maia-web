from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

MAX_TEMPERATURE = 10.0

FiniteFloat = Annotated[float, Field(allow_inf_nan=False)]


class PolicyRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    fen: str = Field(min_length=1, max_length=200)
    eloSelf: FiniteFloat
    eloOppo: FiniteFloat
    topK: int | None = Field(default=None, ge=1)
    temperature: Annotated[float, Field(ge=0, le=MAX_TEMPERATURE, allow_inf_nan=False)] | None = None
    includeSan: bool = False


class MoveOut(BaseModel):
    uci: str
    prob: float
    san: str | None = None


class PolicyResponse(BaseModel):
    moves: list[MoveOut]
    value: float | None = None
    model: str
    latencyMs: int
    eloSelfUsed: float
    eloOppoUsed: float
    clamped: bool


class LicenseInfo(BaseModel):
    code: str
    weights: str
    note: str
    source: str


class MetaResponse(BaseModel):
    model: str
    version: str
    eloMin: float
    eloMax: float
    license: LicenseInfo
    backend: str
    eloPolicy: str
