import logging

import pytest

from agent.clients import ModelEmptyResponseError, ModelProviderError
from agent.dungeon_master import DungeonMaster


def empty_response_error() -> ModelEmptyResponseError:
    return ModelEmptyResponseError(
        "OpenAI returned an empty response (finish_reason='length')"
    )


class ScriptedModel:
    def __init__(self, *outcomes: str | Exception) -> None:
        self.outcomes = list(outcomes)
        self.calls: list[str] = []

    def get_response(self, prompt: str) -> str:
        self.calls.append(prompt)
        if not self.outcomes:
            raise AssertionError("Unexpected model call")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def test_empty_response_is_retried_once(caplog: pytest.LogCaptureFixture) -> None:
    model = ScriptedModel(empty_response_error(), "{}")
    master = DungeonMaster(model)

    with caplog.at_level(logging.WARNING, logger="agent.dungeon_master"):
        assert master._call_model("prompt", phase="event") == "{}"

    assert len(model.calls) == 2
    assert "retrying once" in caplog.text


def test_repeated_empty_response_fails_after_one_retry() -> None:
    model = ScriptedModel(empty_response_error(), empty_response_error())
    master = DungeonMaster(model)

    with pytest.raises(ModelEmptyResponseError):
        master._call_model("prompt", phase="event")

    assert len(model.calls) == 2


def test_other_provider_errors_are_not_retried() -> None:
    model = ScriptedModel(
        ModelProviderError("OpenAI request failed with status 500")
    )
    master = DungeonMaster(model)

    with pytest.raises(ModelProviderError, match="status 500"):
        master._call_model("prompt", phase="event")

    assert len(model.calls) == 1
