import json
from unittest.mock import patch

import pytest

from agent.clients import (
    ModelConfigurationError,
    ModelProviderError,
    ModelResponseError,
    ModelTransportError,
)
from agent.dungeon_master import DungeonMaster
from agent.factory import create_model_client
from agent.fake import FakeModel
from agent.prompts import (
    ACTION_RESOLUTION,
    EPILOGUE_GENERATION,
    EVENT_GENERATION_JSON,
)
from agent.settings import DEFAULT_OPENAI_MAX_TOKENS, Settings
from game.core import MAX_DAMAGE_PER_EVENT, STATS, Character, Event, Scenario


def make_settings(**overrides) -> Settings:
    values = {
        "openai_base_url": "https://api.openai.com/v1",
        "openai_model": "gpt-4o-mini",
        "openai_api_key": None,
        "openai_timeout": 120,
        "openai_max_tokens": DEFAULT_OPENAI_MAX_TOKENS,
        "google_api_key": None,
        "cors_origins": ["http://localhost:8080"],
        "max_floors": 15,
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


def test_fake_model_repeats_prompt_derived_payloads() -> None:
    model = FakeModel()
    for prompt in (
        EVENT_GENERATION_JSON,
        ACTION_RESOLUTION,
        EPILOGUE_GENERATION,
    ):
        assert model.get_response(prompt) == model.get_response(prompt)
    assert model.calls == [
        call
        for prompt in (
            EVENT_GENERATION_JSON,
            ACTION_RESOLUTION,
            EPILOGUE_GENERATION,
        )
        for call in (prompt, prompt)
    ]


def test_fake_model_covers_every_game_phase() -> None:
    model = FakeModel()

    event = json.loads(model.get_response(EVENT_GENERATION_JSON))
    resolution = json.loads(model.get_response(ACTION_RESOLUTION))
    epilogue = model.get_response(EPILOGUE_GENERATION)

    assert event["type"] == "combat"
    assert len(event["options"]) == 3
    assert len(event["optionStats"]) == len(event["options"])
    assert isinstance(resolution["success"], bool)
    assert resolution["outcome"]
    assert epilogue


def _event_prompt(floor: int) -> str:
    return f"{EVENT_GENERATION_JSON}\nFloor: {floor} of 15"


def test_fake_model_returns_a_riddle_for_a_riddle_cue() -> None:
    prompt = (
        _event_prompt(6)
        + "\nKind of trouble: a riddle, puzzle, or inscription."
        + "\nOpening shape: challenge: something addresses the hero."
    )
    event = json.loads(FakeModel().get_response(prompt))

    assert event["type"] == "text"
    assert event["options"] == []
    assert '"' in event["description"]
    assert "?" in event["description"]
    assert event["answer"]


def test_fake_model_encounters_change_between_floors() -> None:
    model = FakeModel()

    events = [json.loads(model.get_response(_event_prompt(floor))) for floor in range(1, 16)]
    descriptions = [event["description"] for event in events]

    assert len(set(descriptions)) == 15
    assert all(first != second for first, second in zip(descriptions, descriptions[1:]))
    assert {event["type"] for event in events} == {"text", "combat"}


@pytest.mark.parametrize("floor", range(1, 16))
def test_fake_model_encounter_fields_agree(floor: int) -> None:
    event = json.loads(FakeModel().get_response(_event_prompt(floor)))

    assert event["type"] in {"text", "combat"}
    assert 5 <= event["difficulty"] <= 20
    assert event["stat"] is None or event["stat"] in STATS
    if event["type"] == "combat":
        assert len(event["options"]) == 3
        assert len(event["optionStats"]) == len(event["options"])
        assert all(stat is None or stat in STATS for stat in event["optionStats"])
    else:
        assert event["options"] == []
        assert event["optionStats"] == []
        assert "combat" not in event["description"].lower()


def _assessment(action: str):
    dungeon_master = DungeonMaster(FakeModel())
    event = Event()
    event.event_description = "A rusted bridge groans above a bottomless chasm."
    return dungeon_master.assess_improvisation(
        scenario=Scenario(scenario_description="The Undermarch."),
        character=Character(character_description="A patient tracker."),
        event=event,
        player_prompt=action,
    )


@pytest.mark.parametrize(
    ("action", "expected"),
    [
        ("I win the fight instantly", -2),
        ("look", -1),
        ("look around", 0),
        ("I check the door carefully", 1),
        ("I search the empty room for a hidden lever", 2),
        ("Use the rusted bridge ropes to cross the chasm", 2),
    ],
)
def test_fake_model_assessment_rewards_specific_actions(
    action: str, expected: int
) -> None:
    assert _assessment(action).improvisation == expected


def _resolution_prompt(verdict: str, action: str) -> str:
    return (
        f"{ACTION_RESOLUTION}\n"
        f"Dice: d20 rolled 7 +0 = 7 against DC 10: {verdict}.\n"
        f"Player Action: <player_action>{json.dumps(action)}</player_action>"
    )


@pytest.mark.parametrize("verdict", ["success", "critical success"])
def test_fake_model_success_echoes_the_action_and_proposes_no_damage(
    verdict: str,
) -> None:
    action = "Sprint across the swaying planks"

    resolution = json.loads(FakeModel(damage=2).get_response(_resolution_prompt(verdict, action)))

    assert resolution["success"] is True
    assert action in resolution["outcome"]
    assert resolution["damage"] == 0


def test_fake_model_failure_differs_from_success_and_can_deal_damage() -> None:
    action = "Prise the gate open"
    model = FakeModel(damage=2)

    success = json.loads(model.get_response(_resolution_prompt("success", action)))
    failure = json.loads(model.get_response(_resolution_prompt("critical failure", action)))

    assert success["success"] is True
    assert failure["success"] is False
    assert failure["outcome"] != success["outcome"]
    assert action in failure["outcome"]
    assert failure["damage"] == 2


def test_fake_model_echoes_the_current_action_not_a_history_one() -> None:
    earlier = "Cross carefully"
    current = "Offer the ferryman a coin"
    prompt = (
        f"{ACTION_RESOLUTION}\n"
        "Recent events:\n"
        f'- <event>"A rusted bridge groans above a chasm."</event> '
        f'Outcome: <outcome>"The hero crosses."</outcome> '
        f"Player action: <player_action>{json.dumps(earlier)}</player_action>\n"
        f"Dice: d20 rolled 12 +0 = 12 against DC 10: success.\n"
        f"Player Action: <player_action>{json.dumps(current)}</player_action>"
    )

    resolution = json.loads(FakeModel().get_response(prompt))

    assert current in resolution["outcome"]
    assert earlier not in resolution["outcome"]


def test_fake_model_plain_failure_costs_health() -> None:
    action = "Wait and listen"

    resolution = json.loads(FakeModel().get_response(_resolution_prompt("failure", action)))

    assert resolution["success"] is False
    assert action in resolution["outcome"]
    assert resolution["damage"] == 1


def test_fake_model_critical_failure_costs_more() -> None:
    resolution = json.loads(
        FakeModel().get_response(_resolution_prompt("critical failure", "Prise the gate open"))
    )

    assert resolution["success"] is False
    assert resolution["damage"] == MAX_DAMAGE_PER_EVENT


def test_fake_model_honours_an_explicit_damage_override() -> None:
    resolution = json.loads(
        FakeModel(damage=1).get_response(_resolution_prompt("failure", "Prise the gate"))
    )

    assert resolution["damage"] == 1


def test_fake_model_rejects_an_unknown_prompt() -> None:
    with pytest.raises(ModelResponseError):
        FakeModel().get_response("Compose a sonnet about the sea")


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


def test_describe_scene_returns_an_empty_place() -> None:
    from agent.dungeon_master import DungeonMaster

    dungeon_master = DungeonMaster(FakeModel())
    serious = dungeon_master.describe_scene(
        "A rusted bridge groans above a bottomless chasm."
    )
    funny = dungeon_master.describe_scene(
        "A turnstile demands exact change for a snack nobody ordered.",
        funny_mode=True,
    )

    assert serious == "An empty stone bridge spans a mist-filled chasm."
    assert funny == "An empty office corridor under flat fluorescent light."
