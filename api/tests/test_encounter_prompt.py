"""Encounter text must stand on its own and give the player something to act on.

No unit test can judge the prose, so these guard the instructions that live runs
are calibrated against.
"""

from agent.dungeon_master import DungeonMaster
from agent.fake import FakeModel
from agent.prompts import (
    ENCOUNTER_SCENE_RULES,
    EVENT_GENERATION,
    EVENT_GENERATION_JSON,
)
from game.core import Character, Scenario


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


def test_event_prompt_sent_to_the_model_carries_the_scene_rules() -> None:
    model = FakeModel(delay_ms=0)
    dungeon_master = DungeonMaster(model)
    scenario = Scenario(scenario_description="A monastery under the sea.")
    character = Character(character_name="Mira")
    character.character_description = "A patient archivist."

    dungeon_master.create_event(scenario, character, floor=3, max_floors=15)

    assert ENCOUNTER_SCENE_RULES in model.calls[0]
