import json
import logging

import pytest

from agent.clients import (
    ModelClient,
    ModelConfigurationError,
    ModelTransportError,
)
from agent.dungeon_master import DungeonMaster
from agent.fake import FakeModel
from game.core import Character, Event, Scenario
from game.randomness import RollResult


class ScriptedModel(ModelClient):
    def __init__(self, *outcomes: str | Exception) -> None:
        self.outcomes = list(outcomes)
        self.prompts: list[str] = []

    def get_response(self, prompt: str) -> str:
        self.prompts.append(prompt)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _actors():
    return (
        Scenario(scenario_description="A keep."),
        Character(character_description="A thief."),
    )


def _event() -> Event:
    event = Event()
    event.event_description = "A locked door."
    event.event_type = "text"
    return event


def _roll() -> RollResult:
    return RollResult(die=18, modifier=2, total=20, dc=12, success=True, critical=False)


def _timing_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [
        record
        for record in caplog.records
        if record.name == "agent.dungeon_master" and hasattr(record, "duration_ms")
    ]


def test_successful_phase_logs_one_timing_record(caplog) -> None:
    model = FakeModel(delay_ms=0)
    scenario, character = _actors()

    with caplog.at_level(logging.INFO, logger="agent.dungeon_master"):
        DungeonMaster(model).create_event(scenario, character, floor=1)

    records = _timing_records(caplog)
    assert len(records) == 1
    record = records[0]
    assert record.phase == "event"
    assert record.outcome == "ok"
    assert record.model == "FakeModel"
    assert record.repair_attempted is False
    assert record.duration_ms >= 0
    assert model.calls[0] not in caplog.text


def test_repair_logs_parse_error_and_repair_phase(caplog) -> None:
    invalid = json.dumps({"success": False, "outcome": "The door stays shut."})
    valid = json.dumps({"success": True, "outcome": "The door opens."})
    model = ScriptedModel(invalid, valid)
    scenario, character = _actors()
    event = _event()

    with caplog.at_level(logging.INFO, logger="agent.dungeon_master"):
        DungeonMaster(model).resolve_action(
            scenario, character, event, "Pick the lock", _roll()
        )

    records = _timing_records(caplog)
    assert [(r.phase, r.outcome, r.repair_attempted) for r in records] == [
        ("action resolution", "parse_error", True),
        ("repair", "repaired", True),
    ]
    assert invalid not in caplog.text
    assert "Pick the lock" not in caplog.text


def test_persistent_malformed_repair_logs_repair_parse_error(caplog) -> None:
    invalid = "Maybe the door opens."
    model = ScriptedModel(invalid, invalid)
    scenario, character = _actors()
    event = _event()

    with caplog.at_level(logging.INFO, logger="agent.dungeon_master"):
        with pytest.raises(Exception):
            DungeonMaster(model).resolve_action(
                scenario, character, event, "Pick the lock", _roll()
            )

    records = _timing_records(caplog)
    assert [(r.phase, r.outcome) for r in records] == [
        ("action resolution", "parse_error"),
        ("repair", "parse_error"),
    ]
    assert invalid not in caplog.text


@pytest.mark.parametrize(
    "error, outcome",
    [
        (ModelTransportError("provider body secret"), "transport_error"),
        (ModelConfigurationError("key missing secret"), "config_error"),
    ],
)
def test_failed_phase_logs_error_class_without_body(
    caplog, error: Exception, outcome: str
) -> None:
    model = ScriptedModel(error)
    scenario, character = _actors()
    event = _event()

    with caplog.at_level(logging.INFO, logger="agent.dungeon_master"):
        with pytest.raises(Exception):
            DungeonMaster(model).resolve_action(
                scenario, character, event, "Pick the lock", _roll()
            )

    records = _timing_records(caplog)
    assert len(records) == 1
    record = records[0]
    assert record.phase == "action resolution"
    assert record.outcome == outcome
    assert record.error_class == type(error).__name__
    assert "provider body secret" not in caplog.text
    assert "key missing secret" not in caplog.text
    assert "Pick the lock" not in caplog.text
