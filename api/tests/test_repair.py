import json
import logging
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from agent.clients import (
    ModelAuthenticationError,
    ModelConfigurationError,
    ModelProviderError,
    ModelTransportError,
    OpenAIClient,
)
from agent.dungeon_master import DungeonMaster
from agent.prompts import EVENT_SCHEMA, REPAIR_INSTRUCTION
from agent.request_context import request_id
from api.dependencies import get_game_service
from api.main import app
from game.core import Character, Event, Scenario
from game.randomness import RollResult
from game.service import GameGenerationError, GameService

INVALID_RESOLUTION = "Maybe the door opens."
VALID_RESOLUTION = json.dumps({"success": True, "outcome": "The door opens."})


class ScriptedModel:
    def __init__(self, *responses: str) -> None:
        self.responses = list(responses)
        self.calls: list[str] = []

    def get_response(self, prompt: str) -> str:
        self.calls.append(prompt)
        if not self.responses:
            raise AssertionError("Unexpected model call")
        return self.responses.pop(0)


def _ready_game(service: GameService):
    game = service.create_game("fantasy", "Mira")
    service.select_scenario(
        game.game_id,
        0,
        service.snapshot(game)["scenarioOptionSetId"],
    )
    service.select_character(
        game.game_id,
        0,
        service.snapshot(game)["characterOptionSetId"],
    )
    return game


def test_repairable_response_succeeds_on_second_call(game_service):
    game = _ready_game(game_service)
    with patch.object(
        game_service.dungeon_master.model,
        "get_response",
        side_effect=[INVALID_RESOLUTION, VALID_RESOLUTION],
    ) as call:
        game_service.make_choice(game.game_id, "Open the door")

    assert call.call_count == 2
    assert game.current_event.player_input == "Open the door"
    assert game.current_event.roll is not None
    assert game.current_event.event_success is game.current_event.roll.success
    assert game.current_event.event_outcome == "The door opens."
    assert game.event_history == [game.current_event]
    assert INVALID_RESOLUTION in call.call_args_list[1].args[0]
    assert "success" in call.call_args_list[1].args[0]


def test_valid_response_is_not_repaired(game_service):
    game = _ready_game(game_service)
    with patch.object(
        game_service.dungeon_master.model,
        "get_response",
        return_value=VALID_RESOLUTION,
    ) as call:
        game_service.make_choice(game.game_id, "Open the door")

    assert call.call_count == 1
    assert game.current_event.event_outcome == "The door opens."


@pytest.mark.parametrize(
    "error",
    [
        ModelTransportError("timed out"),
        ModelProviderError("status 503"),
        ModelConfigurationError("bad key"),
        ModelAuthenticationError("rejected"),
    ],
)
def test_non_repairable_errors_are_called_once_and_leave_game_unchanged(
    game_service,
    error,
):
    game = _ready_game(game_service)
    before = game_service.snapshot(game)
    with patch.object(
        game_service.dungeon_master.model,
        "get_response",
        side_effect=error,
    ) as call:
        with pytest.raises(GameGenerationError):
            game_service.make_choice(game.game_id, "Open the door")

    assert call.call_count == 1
    assert game_service.snapshot(game) == before
    assert game.current_event.event_outcome is None
    assert game.event_history == []


def test_persistent_malformed_response_returns_typed_error_without_mutating(
    game_service,
    caplog,
):
    game = _ready_game(game_service)
    before = game_service.snapshot(game)
    with caplog.at_level(logging.WARNING, logger="agent.dungeon_master"):
        with patch.object(
            game_service.dungeon_master.model,
            "get_response",
            side_effect=[INVALID_RESOLUTION, INVALID_RESOLUTION],
        ) as call:
            with pytest.raises(GameGenerationError) as raised:
                game_service.make_choice(game.game_id, "Open the door")

    assert call.call_count == 2
    assert "after repair" in str(raised.value)
    assert INVALID_RESOLUTION not in str(raised.value)
    assert game_service.snapshot(game) == before
    assert game.current_event.player_input is None
    assert game.current_event.event_outcome is None
    assert game.event_history == []

    records = [
        record for record in caplog.records if record.name == "agent.dungeon_master"
    ]
    assert [
        (record.phase, record.attempt, record.error_class) for record in records
    ] == [
        ("action resolution", 1, "JSONDecodeError"),
        ("action resolution", 2, "JSONDecodeError"),
    ]
    assert INVALID_RESOLUTION not in caplog.text
    assert "Open the door" not in caplog.text


def test_persistent_malformed_response_returns_502_without_state_change(game_service):
    game = _ready_game(game_service)
    before = game_service.snapshot(game)
    app.dependency_overrides[get_game_service] = lambda: game_service
    try:
        with TestClient(app) as client:
            with patch.object(
                game_service.dungeon_master.model,
                "get_response",
                side_effect=[INVALID_RESOLUTION, INVALID_RESOLUTION],
            ):
                response = client.post(
                    f"/api/games/{game.game_id}/choice",
                    json={"choice": "Open the door"},
                )
            assert response.status_code == 502
            assert client.get(f"/api/games/{game.game_id}").json() == before
    finally:
        app.dependency_overrides.clear()


def test_scenario_option_repair_uses_expected_count_schema():
    model = ScriptedModel(
        '["Only one"]',
        json.dumps(["First", "Second", "Third"]),
    )
    dm = DungeonMaster(model)
    scenarios = dm.create_scenario_options()

    assert [scenario.scenario_description for scenario in scenarios] == [
        "First",
        "Second",
        "Third",
    ]
    repair_prompt = model.calls[1]
    assert REPAIR_INSTRUCTION in repair_prompt
    assert "exactly 3 strings" in repair_prompt


def test_event_repair_uses_event_schema():
    valid_event = json.dumps(
        {
            "description": "A bridge collapses.",
            "type": "combat",
            "options": ["Jump", "Run", "Climb"],
        }
    )
    model = ScriptedModel('{"type": "combat"}', valid_event)
    dm = DungeonMaster(model)
    event = dm.create_event(
        Scenario(scenario_description="A canyon."),
        Character(character_description="A scout."),
    )

    assert event.event_description == "A bridge collapses."
    assert event.event_type == "combat"
    assert event.options == ["Jump", "Run", "Climb"]
    assert EVENT_SCHEMA in model.calls[1]


def test_repair_prompt_does_not_repeat_the_original_prompt():
    model = ScriptedModel(INVALID_RESOLUTION, VALID_RESOLUTION)
    dm = DungeonMaster(model)
    scenario = Scenario(scenario_description="A hall of locked doors.")
    character = Character(character_description="A patient thief.")
    event = Event()
    event.event_description = "A door with no handle."
    event.event_type = "text"

    dm.resolve_action(
        scenario,
        character,
        event,
        "Pick the lock",
        RollResult(die=12, modifier=0, total=12, dc=10, success=True, critical=False),
    )

    original_prompt, repair_prompt = model.calls
    assert "Pick the lock" in original_prompt
    assert "Pick the lock" not in repair_prompt
    assert OpenAIClient.DEFAULT_SYSTEM_PROMPT not in repair_prompt
    assert REPAIR_INSTRUCTION in repair_prompt
    assert INVALID_RESOLUTION in repair_prompt
    assert '"success"' in repair_prompt
    assert '"outcome"' in repair_prompt


@pytest.mark.parametrize("kind", ["scenario", "character"])
def test_valid_option_strings_do_not_trigger_repair(kind):
    model = ScriptedModel('["First", "Second", "Third"]')
    dm = DungeonMaster(model)
    if kind == "scenario":
        options = dm.create_scenario_options()
        descriptions = [option.scenario_description for option in options]
    else:
        options = dm.create_character_options(Scenario(), "Mira")
        descriptions = [option.character_description for option in options]
    assert descriptions == ["First", "Second", "Third"]
    assert len(model.calls) == 1


@pytest.mark.parametrize("kind", ["scenarios", "characters"])
def test_non_string_repaired_options_return_502_without_state_change(game_service, kind):
    game = game_service.create_game("fantasy", "Mira")
    if kind == "characters":
        game_service.select_scenario(
            game.game_id, 0, game_service.snapshot(game)["scenarioOptionSetId"]
        )
    before = game_service.snapshot(game)
    app.dependency_overrides[get_game_service] = lambda: game_service
    try:
        with TestClient(app) as client:
            with patch.object(
                game_service.dungeon_master.model,
                "get_response",
                side_effect=['["Only one"]', '[null, null, null]'],
            ) as call:
                response = client.post(f"/api/games/{game.game_id}/reroll-{kind}")
            assert response.status_code == 502
            assert call.call_count == 2
            assert client.get(f"/api/games/{game.game_id}").json() == before
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize("provider_failure", [False, True])
def test_concurrent_model_failures_have_isolated_request_ids(
    game_service, caplog, provider_failure
):
    barrier = Barrier(2, timeout=10)

    def fail_model(prompt):
        barrier.wait()
        if provider_failure:
            raise ModelProviderError("private provider detail")
        return '[null, null, null]'

    app.dependency_overrides[get_game_service] = lambda: game_service
    try:
        with TestClient(app) as client, caplog.at_level(
            logging.WARNING, logger="agent.dungeon_master"
        ), patch.object(game_service.dungeon_master.model, "get_response", fail_model):
            def make_request(_):
                return client.post(
                    "/api/games", json={"mode": "fantasy", "heroName": "Private hero"}
                )

            with ThreadPoolExecutor(max_workers=2) as pool:
                responses = list(pool.map(make_request, range(2)))
        assert [response.status_code for response in responses] == [502, 502]
    finally:
        app.dependency_overrides.clear()

    records = [r for r in caplog.records if r.name == "agent.dungeon_master"]
    ids = {record.request_id for record in records}
    assert len(ids) == 2
    for identifier in ids:
        assert str(UUID(identifier)) == identifier
        attempts = [record.attempt for record in records if record.request_id == identifier]
        assert attempts == ([1] if provider_failure else [1, 2])
    assert request_id.get() is None
    model_logs = "\n".join(record.getMessage() for record in records)
    assert "Private hero" not in model_logs
    assert "private provider detail" not in model_logs
    assert "null" not in model_logs


@pytest.mark.parametrize("bad", [None, 1, True, {}, [], 1.5])
@pytest.mark.parametrize("repair_valid", [False, True])
def test_event_non_string_options_are_repaired_or_rejected(bad, repair_valid):
    from agent.clients import ModelResponseError

    invalid = json.dumps({"description": "Dragon", "type": "combat", "options": [bad] * 3})
    options = [" Attack ", "Defend", "Flee"]
    valid = json.dumps({"description": "Dragon", "type": "combat", "options": options})
    model = ScriptedModel(invalid, valid if repair_valid else invalid)
    dm = DungeonMaster(model)
    if repair_valid:
        assert dm.create_event(Scenario(), Character()).options == options
    else:
        with pytest.raises(ModelResponseError):
            dm.create_event(Scenario(), Character())
    assert len(model.calls) == 2
    assert "exactly three string options" in model.calls[1]
    assert "text requires an empty options array" in model.calls[1]


@pytest.mark.parametrize("attempt", [1, 2])
@pytest.mark.parametrize("disconnect", [False, True])
def test_expired_or_disconnected_generation_rolls_back(game_service, attempt, disconnect):
    from agent.request_context import GenerationBudget, generation_budget

    game = _ready_game(game_service)
    before = game_service.snapshot(game)
    budget = GenerationBudget()
    calls = []

    def respond(prompt):
        calls.append(prompt)
        if len(calls) == attempt:
            if disconnect:
                budget.cancelled.set()
            else:
                budget.deadline = 0
            return VALID_RESOLUTION
        return INVALID_RESOLUTION

    token = generation_budget.set(budget)
    try:
        with patch.object(game_service.dungeon_master.model, "get_response", respond):
            with pytest.raises(GameGenerationError):
                game_service.make_choice(game.game_id, "Open")
    finally:
        generation_budget.reset(token)
    assert len(calls) == attempt
    assert game_service.snapshot(game) == before


def test_deadline_expiring_during_parse_does_not_start_repair():
    from agent.request_context import GenerationBudget, generation_budget

    budget = GenerationBudget()
    model = ScriptedModel("invalid")

    def parser(text):
        budget.deadline = 0
        raise ValueError("invalid")

    token = generation_budget.set(budget)
    try:
        with pytest.raises(ModelTransportError):
            DungeonMaster(model)._generate_parsed(
                "prompt", phase="test", parser=parser, schema="[]"
            )
    finally:
        generation_budget.reset(token)
    assert len(model.calls) == 1


def test_save_checks_cancellation_and_rolls_back(game_service):
    from agent.request_context import GenerationBudget, generation_budget

    game = _ready_game(game_service)
    before = game_service.snapshot(game)
    budget = GenerationBudget()
    original = game_service.dungeon_master.resolve_action

    def resolve(*args, **kwargs):
        result = original(*args, **kwargs)
        budget.cancelled.set()
        return result

    token = generation_budget.set(budget)
    try:
        with patch.object(game_service.dungeon_master, "resolve_action", resolve):
            with pytest.raises(GameGenerationError):
                game_service.make_choice(game.game_id, "Open")
    finally:
        generation_budget.reset(token)
    assert game_service.snapshot(game) == before


def test_request_budget_observes_disconnect():
    import asyncio

    from agent.request_context import generation_budget
    from api.request_budget import RequestBudgetMiddleware

    async def exercise():
        incoming = asyncio.Queue()
        await incoming.put({"type": "http.request", "body": b"", "more_body": False})

        async def endpoint(scope, receive, send):
            budget = generation_budget.get()
            assert (await receive())["type"] == "http.request"
            await incoming.put({"type": "http.disconnect"})
            await asyncio.wait_for(asyncio.to_thread(budget.cancelled.wait), timeout=2)
            with pytest.raises(ModelTransportError):
                budget.remaining()

        await RequestBudgetMiddleware(endpoint)({"type": "http"}, incoming.get, None)
        assert generation_budget.get() is None

    asyncio.run(exercise())
