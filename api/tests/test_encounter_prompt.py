"""Encounter text must stand on its own and give the player something to act on.

No unit test can judge the prose, so these guard the instructions that live runs
are calibrated against.
"""

from agent.dungeon_master import DungeonMaster
from agent.fake import FakeModel
from agent.prompts import (
    ENCOUNTER_NOVELTY_RULE,
    ENCOUNTER_SCENE_CUE_RULES,
    ENCOUNTER_SCENE_EXAMPLES,
    ENCOUNTER_SCENE_RULES,
    EVENT_GENERATION,
    EVENT_GENERATION_JSON,
    PLAIN_LANGUAGE_RULES,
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
        assert ENCOUNTER_SCENE_EXAMPLES in prompt


def test_scene_rules_demand_a_self_contained_concrete_scene() -> None:
    for phrase in (
        "stand alone",
        "one concrete, observable detail",
        "specific object",
        "visible target or mechanism",
        "Vary the opening sentence",
        "absurd but concrete",
    ):
        assert phrase in ENCOUNTER_SCENE_RULES


def test_scene_rules_demand_context_and_an_objective() -> None:
    for phrase in (
        "enough context",
        "three or four short sentences",
        "what is wrong or threatening",
        "A mood or gesture without an objective is not an encounter",
    ):
        assert phrase in ENCOUNTER_SCENE_RULES
    assert "one or two short sentences" not in ENCOUNTER_SCENE_RULES
    assert "one or two clear, dramatic sentences" not in EVENT_GENERATION_JSON


def test_scene_rules_encourage_creative_problems() -> None:
    for phrase in (
        "surprising and specific",
        "twist, dilemma, or unusual feature",
        "think or improvise",
    ):
        assert phrase in ENCOUNTER_SCENE_RULES
    assert "vivid image or simple metaphor" in PLAIN_LANGUAGE_RULES


def test_scene_rules_leave_detail_and_variety_open_to_the_model() -> None:
    assert "repeating stock scenery or fantasy clichés" in ENCOUNTER_SCENE_RULES
    assert "You enter/step/arrive frame" in ENCOUNTER_SCENE_RULES
    assert "favourite adjective" in ENCOUNTER_NOVELTY_RULE
    assert "Never describe what the air smells or tastes like" not in ENCOUNTER_SCENE_RULES
    assert "decorative materials" not in ENCOUNTER_SCENE_RULES
    assert "Rotate the kind of trouble" not in ENCOUNTER_SCENE_RULES


def test_event_prompt_includes_the_service_scene_cue() -> None:
    model = FakeModel(delay_ms=0)
    dungeon_master = DungeonMaster(model)
    scenario, character = _scenario_and_hero()

    dungeon_master.create_event(
        scenario,
        character,
        floor=2,
        max_floors=15,
        scene_cue=("a trap or mechanical hazard", "warning: a sign signals what comes next"),
    )

    prompt = model.calls[0]
    assert ENCOUNTER_SCENE_CUE_RULES in prompt
    assert "Kind of trouble: a trap or mechanical hazard." in prompt
    assert "Opening shape: warning: a sign signals what comes next." in prompt


def test_event_prompt_without_a_cue_omits_the_cue_rules() -> None:
    model = FakeModel(delay_ms=0)
    scenario, character = _scenario_and_hero()

    DungeonMaster(model).create_event(scenario, character, floor=1, max_floors=15)

    assert ENCOUNTER_SCENE_CUE_RULES not in model.calls[0]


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
