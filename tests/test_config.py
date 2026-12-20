import pytest

from maia_web.config import ConfigError, Settings


def test_defaults_require_token():
    with pytest.raises(ConfigError, match="MAIA_AUTH_TOKEN"):
        Settings.from_env({})


def test_allow_no_auth_flag():
    settings = Settings.from_env({"MAIA_ALLOW_NO_AUTH": "1"})
    assert settings.auth_token is None and settings.allow_no_auth


def test_env_parsing():
    settings = Settings.from_env(
        {
            "MAIA_AUTH_TOKEN": "secret",
            "MAIA_BACKEND": "MOCK",
            "MAIA_MODEL": "BLITZ",
            "MAIA_ELO_POLICY": "reject",
            "MAIA_PORT": "9000",
            "MAIA_OFFLINE": "true",
            "MAIA_CACHE_DIR": "/models",
        }
    )
    assert settings.backend == "mock" and settings.model_size == "blitz"
    assert settings.elo_policy == "reject" and settings.port == 9000
    assert settings.offline and settings.cache_dir == "/models"
    assert settings.host == "127.0.0.1"
    assert (settings.elo_min, settings.elo_max) == (600, 2600)


@pytest.mark.parametrize(
    "env",
    [
        {"MAIA_BACKEND": "gpt"},
        {"MAIA_MODEL": "5m"},
        {"MAIA_BACKEND": "maia3"},
        {"MAIA_ELO_POLICY": "ignore"},
        {"MAIA_DEVICE": "tpu"},
        {"MAIA_ELO_MIN": "2600", "MAIA_ELO_MAX": "600"},
        {"MAIA_PORT": "abc"},
    ],
)
def test_invalid_values_rejected(env):
    with pytest.raises(ConfigError):
        Settings.from_env({"MAIA_AUTH_TOKEN": "t", **env})
