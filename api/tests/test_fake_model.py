import json
from unittest.mock import patch

import pytest

from agent.clients import ModelConfigurationError, ModelProviderError, ModelTransportError
from agent.factory import create_model_client
from agent.fake import FakeModel
from agent.prompts import (
    ACTION_RESOLUTION,
    CHARACTER_OPTIONS_GENERATION,
    EPILOGUE_GENERATION,
    EVENT_GENERATION_JSON,
    SCENARIO_OPTIONS_GENERATION,
)
from agent.settings import Settings
from game.core import STAT_BUDGET, STATS


def make_settings(**overrides) -> Settings:
    values = {
        "openai_base_url": "https://api.openai.com/v1",
        "openai_model": "gpt-4o-mini",
        "openai_api_key": None,
        "openai_timeout": 120,
        "openai_max_tokens": 1200,
        "google_api_key": None,
        "cors_origins": ["http://localhost:8080"],
        "max_floors": 10,
        "max_rerolls": 3,
    }
    values.update(overrides)
    return Settings(**values)


def test_create_model_client_fake_does_not_require_a_key() -> None:
    model = create_model_client(make_settings(model="fake"))

    assert isinstance(model, FakeModel)


def test_create_model_client_fake_takes_precedence_over_provider_keys() -> None:
    settings = make_settings(
        model="fake",
        openai_api_key="test-openai-key",
        google_api_key="test-google-key",
    )

    assert isinstance(create_model_client(settings), FakeModel)


def test_create_model_client_explicit_provider_requires_its_key() -> None:
    with pytest.raises(ModelConfigurationError, match="OPENAI_API_KEY"):
        create_model_client(make_settings(model="openai"))
    with pytest.raises(ModelConfigurationError, match="GOOGLE_API_KEY"):
        create_model_client(make_settings(model="gemini"))


def test_create_model_client_rejects_unknown_model() -> None:
    with pytest.raises(ModelConfigurationError, match="Unsupported model"):
        create_model_client(make_settings(model="mystery"))


def test_fake_model_returns_deterministic_payloads() -> None:
    model = FakeModel()
    prompt = "Create exactly three distinct scenario options"

    first = model.get_response(prompt)
    second = model.get_response(prompt)

    assert first == second
    assert model.calls == [prompt, prompt]


def test_fake_model_covers_every_game_phase() -> None:
    model = FakeModel()

    scenarios = json.loads(model.get_response(SCENARIO_OPTIONS_GENERATION))
    characters = json.loads(model.get_response(CHARACTER_OPTIONS_GENERATION))
    event = json.loads(model.get_response(EVENT_GENERATION_JSON))
    resolution = json.loads(model.get_response(ACTION_RESOLUTION))
    epilogue = model.get_response(EPILOGUE_GENERATION)

    assert len(scenarios) == 3
    assert len(characters) == 3
    assert all(character["description"] for character in characters)
    assert all(set(character["stats"]) == set(STATS) for character in characters)
    assert all(sum(character["stats"].values()) == STAT_BUDGET for character in characters)
    assert event["type"] == "combat"
    assert len(event["options"]) == 3
    assert len(event["optionStats"]) == len(event["options"])
    assert isinstance(resolution["success"], bool)
    assert resolution["outcome"]
    assert epilogue


@pytest.mark.parametrize(
    ("fail_mode", "error"),
    [
        ("timeout", ModelTransportError),
        ("http-500", ModelProviderError),
        ("http-502", ModelProviderError),
    ],
)
def test_fake_model_failure_modes_raise(fail_mode, error) -> None:
    with pytest.raises(error):
        FakeModel(fail_mode=fail_mode).get_response("any prompt")


def test_fake_model_invalid_json_mode_returns_unparseable_text() -> None:
    response = FakeModel(fail_mode="invalid-json").get_response("any prompt")

    assert not response.strip().startswith(("{", "["))


def test_fake_model_rejects_unknown_failure_mode() -> None:
    with pytest.raises(ModelConfigurationError):
        FakeModel(fail_mode="explode")


def test_fake_model_applies_configured_delay() -> None:
    with patch("agent.fake.time.sleep") as sleep:
        FakeModel(delay_ms=250).get_response("Write the epilogue")

    sleep.assert_called_once_with(0.25)
