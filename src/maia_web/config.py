"""환경 변수 기반 설정. 모든 변수는 `MAIA_` 접두사를 쓴다."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

from .elo import DEFAULT_ELO_MAX, DEFAULT_ELO_MIN, EloRange

DEFAULT_SOURCE_URL = "https://github.com/codelemon18/maia-web"
MODEL_CHOICES = ("rapid", "blitz")
BACKEND_CHOICES = ("maia2", "mock")
ELO_POLICY_CHOICES = ("clamp", "reject")


class ConfigError(ValueError):
    pass


def _truthy(value: str | None, default: bool = False) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    backend: str = "maia2"
    model_size: str = "rapid"
    checkpoint_path: str | None = None
    cache_dir: str | None = None
    hf_revision: str | None = None
    offline: bool = False
    device: str = "auto"
    auth_token: str | None = None
    allow_no_auth: bool = False
    elo_min: float = DEFAULT_ELO_MIN
    elo_max: float = DEFAULT_ELO_MAX
    elo_policy: str = "clamp"
    load_on_startup: bool = True
    source_url: str = DEFAULT_SOURCE_URL
    host: str = "127.0.0.1"
    port: int = 8080

    @property
    def elo_range(self) -> EloRange:
        return EloRange(self.elo_min, self.elo_max)

    def validate(self) -> None:
        if self.backend not in BACKEND_CHOICES:
            raise ConfigError(f"MAIA_BACKEND 는 {BACKEND_CHOICES} 중 하나여야 합니다: {self.backend!r}")
        if self.model_size not in MODEL_CHOICES:
            raise ConfigError(f"MAIA_MODEL 은 {MODEL_CHOICES} 중 하나여야 합니다: {self.model_size!r}")
        if self.elo_policy not in ELO_POLICY_CHOICES:
            raise ConfigError(f"MAIA_ELO_POLICY 는 {ELO_POLICY_CHOICES} 중 하나여야 합니다: {self.elo_policy!r}")
        try:
            EloRange(self.elo_min, self.elo_max)
        except ValueError as exc:
            raise ConfigError(str(exc)) from exc
        if self.device not in {"auto", "cpu", "cuda"}:
            raise ConfigError("MAIA_DEVICE 는 auto|cpu|cuda 중 하나여야 합니다")
        if not self.auth_token and not self.allow_no_auth:
            raise ConfigError(
                "MAIA_AUTH_TOKEN 이 설정되지 않았습니다. 내부망 전용 서비스라도 공유 토큰은 필수입니다. "
                "로컬 개발에서만 MAIA_ALLOW_NO_AUTH=1 로 인증을 끌 수 있습니다."
            )

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        source = os.environ if env is None else env

        def get(name: str) -> str | None:
            value = source.get(f"MAIA_{name}")
            if value is None or value.strip() == "":
                return None
            return value.strip()

        try:
            settings = cls(
                backend=(get("BACKEND") or "maia2").lower(),
                model_size=(get("MODEL") or "rapid").lower(),
                checkpoint_path=get("CHECKPOINT_PATH"),
                cache_dir=get("CACHE_DIR"),
                hf_revision=get("HF_REVISION"),
                offline=_truthy(get("OFFLINE")),
                device=(get("DEVICE") or "auto").lower(),
                auth_token=get("AUTH_TOKEN"),
                allow_no_auth=_truthy(get("ALLOW_NO_AUTH")),
                elo_min=float(get("ELO_MIN") or DEFAULT_ELO_MIN),
                elo_max=float(get("ELO_MAX") or DEFAULT_ELO_MAX),
                elo_policy=(get("ELO_POLICY") or "clamp").lower(),
                load_on_startup=_truthy(get("LOAD_ON_STARTUP"), True),
                source_url=get("SOURCE_URL") or DEFAULT_SOURCE_URL,
                host=get("HOST") or "127.0.0.1",
                port=int(get("PORT") or 8080),
            )
        except ValueError as exc:
            raise ConfigError(f"환경 변수 값을 해석할 수 없습니다: {exc}") from exc
        settings.validate()
        return settings
