import logging
from time import monotonic

import pytest

from agent.clients import (
    ModelEmptyResponseError,
    ModelProviderError,
    ModelRateLimitError,
)
from agent.dungeon_master import DungeonMaster


def empty_response_error() -> ModelEmptyResponseError:
    return ModelEmptyResponseError(
        "OpenAI returned an empty response (finish_reason='length')"
    )


def transient_rate_limit_error(retry_after: int = 7) -> ModelRateLimitError:
    return ModelRateLimitError(
        "The shared demo key is temporarily rate limited. Try again shortly.",
        retry_after,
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


def test_transient_provider_rate_limit_is_retried(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    waits: list[float] = []
    monkeypatch.setattr(
        "agent.dungeon_master.wait_for_retry",
        lambda seconds: waits.append(seconds) or True,
    )
    model = ScriptedModel(transient_rate_limit_error(7), "{}")
    master = DungeonMaster(model)

    with caplog.at_level(logging.WARNING, logger="agent.dungeon_master"):
        assert master._call_model("prompt", phase="event") == "{}"

    assert len(model.calls) == 2
    assert waits == [7]
    assert "retrying after a short wait" in caplog.text
    assert "prompt" not in caplog.text


def test_persistent_transient_rate_limit_fails_after_two_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    waits: list[float] = []
    monkeypatch.setattr(
        "agent.dungeon_master.wait_for_retry",
        lambda seconds: waits.append(seconds) or True,
    )
    model = ScriptedModel(
        transient_rate_limit_error(3),
        transient_rate_limit_error(4),
        transient_rate_limit_error(5),
    )
    master = DungeonMaster(model)

    with pytest.raises(ModelRateLimitError) as exc:
        master._call_model("prompt", phase="event")

    assert exc.value.retry_after == 5
    assert len(model.calls) == 3
    assert waits == [3, 4]


def test_provider_quota_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []
    monkeypatch.setattr(
        "agent.dungeon_master.wait_for_retry",
        lambda seconds: waits.append(seconds) or True,
    )
    model = ScriptedModel(
        ModelRateLimitError(
            "The shared demo key has reached its provider quota. "
            "Try again later, or use your own key.",
            3,
            scope="provider-quota",
        )
    )
    master = DungeonMaster(model)

    with pytest.raises(ModelRateLimitError):
        master._call_model("prompt", phase="event")

    assert len(model.calls) == 1
    assert waits == []


def test_long_provider_rate_limit_wait_is_not_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    waits: list[float] = []
    monkeypatch.setattr(
        "agent.dungeon_master.wait_for_retry",
        lambda seconds: waits.append(seconds) or True,
    )
    model = ScriptedModel(transient_rate_limit_error(45))
    master = DungeonMaster(model)

    with pytest.raises(ModelRateLimitError):
        master._call_model("prompt", phase="event")

    assert len(model.calls) == 1
    assert waits == []


def test_rate_limit_retry_skipped_when_budget_cannot_cover_wait(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("agent.dungeon_master.wait_for_retry", lambda _: False)
    model = ScriptedModel(transient_rate_limit_error(2))
    master = DungeonMaster(model)

    with pytest.raises(ModelRateLimitError):
        master._call_model("prompt", phase="event")

    assert len(model.calls) == 1


def test_wait_for_retry_sleeps_without_generation_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from agent.request_context import wait_for_retry

    slept: list[float] = []
    monkeypatch.setattr(
        "agent.request_context.sleep", lambda seconds: slept.append(seconds)
    )

    assert wait_for_retry(3) is True
    assert slept == [3.0]


def test_wait_for_retry_respects_cancellation_and_deadline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from agent.request_context import (
        GenerationBudget,
        generation_budget,
        wait_for_retry,
    )

    slept: list[float] = []
    monkeypatch.setattr(
        "agent.request_context.sleep", lambda seconds: slept.append(seconds)
    )

    cancelled = GenerationBudget()
    cancelled.cancelled.set()
    token = generation_budget.set(cancelled)
    try:
        assert wait_for_retry(1) is False
    finally:
        generation_budget.reset(token)

    expiring = GenerationBudget(deadline=monotonic() + 5)
    token = generation_budget.set(expiring)
    try:
        assert wait_for_retry(5) is False
    finally:
        generation_budget.reset(token)

    assert slept == []
