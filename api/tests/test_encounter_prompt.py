"""Encounter text must stand on its own and give the player something to act on.

No unit test can judge the prose, so these guard the instructions that live runs
are calibrated against.
"""

from agent.dungeon_master import DungeonMaster
from agent.fake import FakeModel
from agent.prompts import (
    ENCOUNTER_NOVELTY_RULE,
    ENCOUNTER_SCENE_RULES,
    EVENT_GENERATION,
    EVENT_GENERATION_JSON,
)
from game.core import Character, Event, Scenario


def _event(description: str, outcome: str = "The hero moved on.") -> Event:
    event = Event()
    event.event_description = description
    event.event_outcome = outcome
    return event


def _scenario_and_hero() -> tuple[Scenario, Character]:
    scenario = Scenario(scenario_description="A monastery under the sea.")
    character = Character(character_name="Mira")
    character.character_description = "A patient archivist."
    return scenario, character


def test_event_prompts_carry_the_scene_rules() -> None:
    for prompt in (EVENT_GENERATION, EVENT_GENERATION_JSON):
        assert ENCOUNTER_SCENE_RULES in prompt


def test_scene_rules_demand_a_self_contained_concrete_scene() -> None:
    for phrase in (
        "stand alone",
        "at least two concrete sensory details",
        "instead of seen",
        "specific object",
        "quote it in full",
        "visible target or mechanism",
        "Vary the opening sentence",
        "absurd but concrete",
    ):
        assert phrase in ENCOUNTER_SCENE_RULES


def test_scene_rules_demand_a_new_scene_every_floor() -> None:
    for phrase in (
        "Every floor must show something new",
        "Rotate the kind of trouble",
        "stock fantasy imagery",
        "glowing eyes",
    ):
        assert phrase in ENCOUNTER_SCENE_RULES


def test_event_prompt_ties_takeable_objects_to_the_reward() -> None:
    assert "specific object the hero could take or steal" in EVENT_GENERATION_JSON
    assert "a successful encounter grants the item" in EVENT_GENERATION_JSON


def test_event_prompt_sent_to_the_model_carries_the_scene_rules() -> None:
    model = FakeModel(delay_ms=0)
    dungeon_master = DungeonMaster(model)
    scenario = Scenario(scenario_description="A monastery under the sea.")
    character = Character(character_name="Mira")
    character.character_description = "A patient archivist."

    dungeon_master.create_event(scenario, character, floor=3, max_floors=15)

    assert ENCOUNTER_SCENE_RULES in model.calls[0]


def test_event_prompt_forbids_repeating_recent_and_earlier_floors() -> None:
    scenario, character = _scenario_and_hero()
    model = FakeModel(delay_ms=0)
    dungeon_master = DungeonMaster(model)
    history = [
        _event(f"Floor {floor} scene", outcome=f"Floor {floor} outcome")
        for floor in range(1, 7)
    ]

    dungeon_master.create_event(
        scenario, character, floor=7, max_floors=15, history=history
    )

    prompt = model.calls[0]
    assert ENCOUNTER_NOVELTY_RULE in prompt
    assert "Encounters already used:" in prompt
    # The last three floors keep their outcomes; earlier ones are listed by
    # description only, to stay compact.
    assert "Floor 6 outcome" in prompt
    assert "Floor 1 outcome" not in prompt
    assert "Floor 1 scene" in prompt
    assert "Floor 4 scene" in prompt


def test_event_prompt_without_history_has_no_novelty_block() -> None:
    scenario, character = _scenario_and_hero()
    model = FakeModel(delay_ms=0)

    DungeonMaster(model).create_event(scenario, character, floor=1, max_floors=15)

    assert ENCOUNTER_NOVELTY_RULE not in model.calls[0]


def test_event_prompt_caps_the_used_encounter_list() -> None:
    scenario, character = _scenario_and_hero()
    model = FakeModel(delay_ms=0)
    history = [_event(f"Floor {floor} scene") for floor in range(1, 21)]

    DungeonMaster(model).create_event(
        scenario, character, floor=21, max_floors=21, history=history
    )

    prompt = model.calls[0]
    # Seventeen older floors are trimmed to the twelve most recent, so the
    # prompt does not grow without bound.
    assert "Floor 6 scene" in prompt
    assert "Floor 5 scene" not in prompt
