from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from maia_web.app import create_app
from maia_web.config import Settings

TOKEN = "test-token"
START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def make_settings(**overrides) -> Settings:
    values = {"backend": "mock", "auth_token": TOKEN, "load_on_startup": False}
    values.update(overrides)
    settings = Settings(**values)
    settings.validate()
    return settings


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def client(settings: Settings) -> TestClient:
    with TestClient(create_app(settings)) as test_client:
        test_client.headers.update({"Authorization": f"Bearer {TOKEN}"})
        yield test_client


@pytest.fixture
def anonymous_client(settings: Settings) -> TestClient:
    with TestClient(create_app(settings)) as test_client:
        yield test_client
