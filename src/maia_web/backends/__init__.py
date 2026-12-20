from __future__ import annotations

from ..config import Settings
from .base import BackendInfo, PolicyBackend, RawPolicy


def create_backend(settings: Settings) -> PolicyBackend:
    if settings.backend == "mock":
        from .mock import MockBackend

        return MockBackend()
    from .maia2 import Maia2Backend

    return Maia2Backend(settings)


__all__ = ["BackendInfo", "PolicyBackend", "RawPolicy", "create_backend"]
