import pytest

from app.config import Settings
from app.llm import build_chat_model


def settings(**values):
    # _env_file=None: never read the developer's real .env in tests
    return Settings(_env_file=None, database_url="postgresql://unused", **values)


@pytest.mark.parametrize(
    "values",
    [
        {"openrouter_api_key": None, "openrouter_model": "some/model"},
        {"openrouter_api_key": "test-key", "openrouter_model": None},
    ],
)
def test_no_model_unless_key_and_name_are_set(values):
    assert build_chat_model(settings(**values)) is None


def test_builds_the_configured_model_without_exposing_the_key():
    config = settings(openrouter_api_key="test-key", openrouter_model="some/model")
    assert build_chat_model(config).model_name == "some/model"
    assert "test-key" not in repr(config)