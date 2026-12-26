"""Correct riddle answers must succeed even when the reply is short.

The event model writes a hidden answer alongside a riddle encounter. A normalized
match (or an assessment-recognized synonym) succeeds without a roll, while a
wrong reply still rolls and the resolution prompt teaches the answer.
"""

import json
from unittest.mock import patch

import pytest

from agent.clients import ModelClient, ModelResponseError
from agent.dungeon_master import DungeonMaster
from agent.fake import FakeModel
from agent.parsing import parse_action_assessment, parse_event
from agent.prompts import (
    ACTION_ASSESSMENT,
    ACTION_RESOLUTION,
    ASSESSMENT_SCHEMA,
    EVENT_GENERATION_JSON,
    EVENT_SCHEMA,
    RIDDLE_ANSWER_RULES,
    RIDDLE_ASSESSMENT_RULES,
    RIDDLE_REVEAL_RULES,
)
from db.repository import InMemoryRepository
from db.snapshot import game_from_dict, game_to_dict
from game.core import (
    MAX_RIDDLE_ANSWER_LENGTH,
    Character,
    Game,
    Scenario,
    riddle_answer_matches,
)
from game.randomness import RIDDLE_TROUBLE_CUE, RollResult
from game.service import GameService

ASSESSMENT_MARKER = "assess the player's free-text action"
RESOLUTION_MARKER = "resolve the player's action"
EXPECTED_ANSWER_BLOCK = '<riddle_answer>"map"</riddle_answer>'


class _PayloadModel(ModelClient):
    def __init__(self, payload: dict[str, object]) -> None:
        self.response = json.dumps(payload)
        self.calls: list[str] = []

    def get_response(self, prompt: str) -> str:
        self.calls.append(prompt)
        return self.response


class _ScriptedModel(ModelClient):
    def __init__(self, *responses: str) -> None:
        self.responses = list(responses)
        self.calls: list[str] = []

    def get_response(self, prompt: str) -> str:
        self.calls.append(prompt)
        return self.responses.pop(0)


class _SolvingAssessmentModel(FakeModel):
    """Recognize a synonym as a correct answer to the riddle."""

    def get_response(self, prompt: str) -> str:
        if ASSESSMENT_MARKER in prompt.lower():
            self.calls.append(prompt)
            return json.dumps(
                {
                    "stat": "intelligence",
                    "improvisation": 0,
                    "note": "A synonym counts.",
                    "solvesRiddle": True,
                }
            )
        return super().get_response(prompt)


class _RevealingResolutionModel(FakeModel):
    """Narrate the correct answer after a wrong riddle guess."""

    def get_response(self, prompt: str) -> str:
        if RESOLUTION_MARKER in prompt.lower():
            self.calls.append(prompt)
            return json.dumps(
                {
                    "success": False,
                    "outcome": "The plaque shows a map.",
                    "damage": 1,
                }
            )
        return super().get_response(prompt)


def _service(model: FakeModel | None = None) -> GameService:
    return GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(model or FakeModel()),
        max_floors=2,
        max_rerolls=1,
        rng_seed=160,
    )


def _ready_game(service: GameService, answer: str | None = "map") -> Game:
    game = service.create_game("fantasy", "Mira")
    service.select_character(
        game.game_id,
        0,
        service.snapshot(game)["characterOptionSetId"],
    )
    event = game.current_event
    assert event is not None
    event.event_description = (
        "A stone plaque asks: cities without buildings, forests without trees, "
        "and rivers without water. What is it?"
    )
    event.event_type = "text"
    event.options = []
    event.option_stats = []
    event.primary_stat = "intelligence"
    event.riddle_answer = answer
    return game


def _failing_roll() -> RollResult:
    return RollResult(
        die=2,
        modifier=1,
        total=3,
        dc=20,
        success=False,
        critical=False,
    )


# --- prompts and parsing ----------------------------------------------------


def test_prompts_carry_the_riddle_rules() -> None:
    for prompt in (EVENT_GENERATION_JSON, EVENT_SCHEMA):
        assert RIDDLE_ANSWER_RULES in prompt
    assert RIDDLE_ASSESSMENT_RULES in ACTION_ASSESSMENT
    assert RIDDLE_REVEAL_RULES in ACTION_RESOLUTION
    assert '"solvesRiddle"' in ASSESSMENT_SCHEMA


def test_riddle_rules_restrict_riddles_to_riddle_cues() -> None:
    assert "floor's scene cue asks for a riddle" in RIDDLE_ANSWER_RULES
    assert "do not ask a riddle" in RIDDLE_ANSWER_RULES
    assert "include the actual riddle text" in RIDDLE_ANSWER_RULES
    assert "quoted question ending with a question mark" in RIDDLE_ANSWER_RULES
    assert "clever and original" in RIDDLE_ANSWER_RULES
    assert "never ask the player to guess" in RIDDLE_ANSWER_RULES
    assert "speak-without-a-mouth echo riddle" in RIDDLE_ANSWER_RULES
    assert "accept it even if the expected answer differs" in RIDDLE_ASSESSMENT_RULES


def test_parse_event_keeps_and_bounds_the_hidden_answer() -> None:
    parsed = parse_event(
        json.dumps(
            {
                "description": "A plaque asks a riddle.",
                "type": "text",
                "options": [],
                "answer": "  a   map  ",
            }
        )
    )
    long_answer = parse_event(
        json.dumps(
            {
                "description": "A plaque asks a riddle.",
                "type": "text",
                "options": [],
                "answer": "x" * (MAX_RIDDLE_ANSWER_LENGTH + 40),
            }
        )
    )
    unusable = parse_event(
        json.dumps(
            {
                "description": "A plaque asks a riddle.",
                "type": "text",
                "options": [],
                "answer": 7,
            }
        )
    )

    assert parsed.riddle_answer == "a map"
    assert long_answer.riddle_answer is not None
    assert len(long_answer.riddle_answer) == MAX_RIDDLE_ANSWER_LENGTH
    assert unusable.riddle_answer is None


def test_create_event_stores_the_answer_only_for_text_encounters() -> None:
    scenario = Scenario(scenario_description="A hall.")
    character = Character(character_description="A seeker.")
    text_payload = {
        "description": 'A plaque asks: "I show roads and rivers on folded paper. What am I?"',
        "type": "text",
        "options": [],
        "answer": "map",
    }
    combat_payload = {
        "description": "A sentinel wakes.",
        "type": "combat",
        "options": ["Attack"],
        "optionStats": ["strength"],
        "answer": "map",
    }

    text_event = DungeonMaster(_PayloadModel(text_payload)).create_event(
        scenario, character
    )
    combat_event = DungeonMaster(_PayloadModel(combat_payload)).create_event(
        scenario, character
    )

    assert text_event.riddle_answer == "map"
    assert combat_event.riddle_answer is None


def test_create_event_repairs_a_riddle_without_a_quoted_question() -> None:
    scenario = Scenario(scenario_description="A hall.")
    character = Character(character_description="A seeker.")
    invalid = {
        "description": "A stone tablet bears a riddle.",
        "type": "text",
        "options": [],
        "answer": "map",
    }
    valid = {
        "description": 'A stone tablet asks: "I show roads and rivers on folded paper. What am I?"',
        "type": "text",
        "options": [],
        "answer": "map",
    }
    model = _ScriptedModel(json.dumps(invalid), json.dumps(valid))

    event = DungeonMaster(model).create_event(scenario, character)

    assert event.riddle_answer == "map"
    assert len(model.calls) == 2
    assert json.dumps(invalid) in model.calls[1]


def test_create_event_repairs_a_tablet_that_only_mentions_a_riddle() -> None:
    scenario = Scenario(scenario_description="A hall.")
    character = Character(character_description="A seeker.")
    invalid = {
        "description": (
            "A carved stone tablet rests on a mossy slab, its surface etched with "
            "a looping phrase that beckons you to solve it."
        ),
        "type": "text",
        "options": [],
        "answer": None,
    }
    valid = {
        "description": (
            'A carved stone tablet rests on a mossy slab and asks: "I show roads '
            'and rivers on folded paper. What am I?"'
        ),
        "type": "text",
        "options": [],
        "answer": "map",
    }
    model = _ScriptedModel(json.dumps(invalid), json.dumps(valid))

    event = DungeonMaster(model).create_event(scenario, character)

    assert event.riddle_answer == "map"
    assert len(model.calls) == 2
    assert invalid["description"] in model.calls[1]
    assert "quoting the question" in model.calls[1]


def test_create_event_rejects_a_hidden_answer_without_a_question() -> None:
    scenario = Scenario(scenario_description="A hall.")
    character = Character(character_description="A seeker.")
    payload = {
        "description": "A stone tablet bears a riddle.",
        "type": "text",
        "options": [],
        "answer": "map",
    }
    with pytest.raises(ModelResponseError):
        DungeonMaster(_PayloadModel(payload)).create_event(scenario, character)


def test_create_event_repairs_a_riddle_on_a_non_riddle_cue() -> None:
    scenario = Scenario(scenario_description="A hall.")
    character = Character(character_description="A seeker.")
    invalid = {
        "description": 'A plaque asks: "I show roads and rivers on folded paper. What am I?"',
        "type": "text",
        "options": [],
        "answer": "map",
    }
    valid = {
        "description": "A pressure plate clicks under the hero's boot.",
        "type": "text",
        "options": [],
        "answer": None,
    }
    model = _ScriptedModel(json.dumps(invalid), json.dumps(valid))

    event = DungeonMaster(model).create_event(
        scenario,
        character,
        scene_cue=("a trap or mechanical hazard", "arrival: the hero comes upon the scene"),
    )

    assert event.riddle_answer is None
    assert len(model.calls) == 2
    assert "not a riddle" in model.calls[1]


def test_persistent_non_riddle_cue_riddle_is_accepted_after_repair() -> None:
    scenario = Scenario(scenario_description="A hall.")
    character = Character(character_description="A seeker.")
    payload = {
        "description": 'A plaque asks: "I show roads and rivers on folded paper. What am I?"',
        "type": "text",
        "options": [],
        "answer": "map",
    }
    model = _ScriptedModel(json.dumps(payload), json.dumps(payload))

    event = DungeonMaster(model).create_event(
        scenario,
        character,
        scene_cue=("a trap or mechanical hazard", "arrival: the hero comes upon the scene"),
    )

    assert event.riddle_answer == "map"
    assert len(model.calls) == 2


def test_create_event_allows_a_riddle_on_a_riddle_cue() -> None:
    scenario = Scenario(scenario_description="A hall.")
    character = Character(character_description="A seeker.")
    payload = {
        "description": 'A plaque asks: "I show roads and rivers on folded paper. What am I?"',
        "type": "text",
        "options": [],
        "answer": "map",
    }
    model = _PayloadModel(payload)

    event = DungeonMaster(model).create_event(
        scenario,
        character,
        scene_cue=(RIDDLE_TROUBLE_CUE, "challenge: something addresses the hero"),
    )

    assert event.riddle_answer == "map"
    assert len(model.calls) == 1


def test_create_event_repairs_a_riddle_cue_that_omits_the_question() -> None:
    scenario = Scenario(scenario_description="A hall.")
    character = Character(character_description="A seeker.")
    invalid = {
        "description": (
            "A carved stone tablet rests on a mossy slab, its surface etched with "
            "a looping phrase that beckons you to solve it."
        ),
        "type": "text",
        "options": [],
        "answer": None,
    }
    valid = {
        "description": (
            'A carved stone tablet rests on a mossy slab and asks: "I show roads '
            'and rivers on folded paper. What am I?"'
        ),
        "type": "text",
        "options": [],
        "answer": "map",
    }
    model = _ScriptedModel(json.dumps(invalid), json.dumps(valid))

    event = DungeonMaster(model).create_event(
        scenario,
        character,
        scene_cue=(RIDDLE_TROUBLE_CUE, "challenge: something addresses the hero"),
    )

    assert event.riddle_answer == "map"
    assert len(model.calls) == 2
    assert "double quotes" in model.calls[1]
    assert "question mark" in model.calls[1]


def test_riddle_cue_repair_keeps_the_riddle_requirement() -> None:
    scenario = Scenario(scenario_description="A hall.")
    character = Character(character_description="A seeker.")
    invalid = {
        "description": (
            'A plaque asks: "I speak without a mouth and hear without ears. '
            'What am I?"'
        ),
        "type": "text",
        "options": [],
        "answer": "echo",
    }
    valid = {
        "description": 'A plaque asks: "I show roads and rivers on folded paper. What am I?"',
        "type": "text",
        "options": [],
        "answer": "map",
    }
    model = _ScriptedModel(json.dumps(invalid), json.dumps(valid))

    event = DungeonMaster(model).create_event(
        scenario,
        character,
        scene_cue=(RIDDLE_TROUBLE_CUE, "challenge: something addresses the hero"),
    )

    assert event.riddle_answer == "map"
    assert len(model.calls) == 2
    assert "classic" in model.calls[1]
    assert "fresh riddle" in model.calls[1]
    assert "question mark" in model.calls[1]


def test_a_negated_riddle_answer_does_not_auto_solve() -> None:
    model = FakeModel()
    service = _service(model)
    game = _ready_game(service, answer="map")

    with patch.object(game, "action_roll", return_value=_failing_roll()):
        snapshot = service.snapshot(
            service.make_choice(game.game_id, "It is not map")
        )

    assert snapshot["lastRoll"] is not None
    assert snapshot["lastOutcomeSuccess"] is False
    assert any(
        ASSESSMENT_MARKER in prompt.lower() for prompt in model.calls
    )


def test_parse_assessment_reads_the_solved_flag() -> None:
    solved = parse_action_assessment('{"improvisation": 0, "solvesRiddle": true}')
    absent = parse_action_assessment('{"improvisation": 0}')
    wrong_type = parse_action_assessment(
        '{"improvisation": 0, "solvesRiddle": "true"}'
    )

    assert solved.solves_riddle is True
    assert absent.solves_riddle is False
    assert wrong_type.solves_riddle is False


@pytest.mark.parametrize(
    ("choice", "answer"),
    [
        ("map", "map"),
        ("Map!", "map"),
        (" a map ", "map"),
        ("The Map", "MAP"),
        ("map", "a map"),
        ("I shout map at the door", "map"),
        ("I shout the word 'MAP' at the plaque", "map"),
        ("The answer is a silver key!", "silver key"),
    ],
)
def test_answer_matching_ignores_case_punctuation_and_articles(
    choice: str, answer: str
) -> None:
    assert riddle_answer_matches(choice, answer) is True


@pytest.mark.parametrize(
    ("choice", "answer"),
    [
        ("atlas", "map"),
        ("maps", "map"),
        ("I try mapping the room", "map"),
        ("It is not map", "map"),
        ("I do not think the answer is map", "map"),
        ("The answer is not a map", "map"),
        ("map is wrong", "map"),
        ("map", None),
        ("", "map"),
    ],
)
def test_answer_matching_rejects_non_matches(choice: str, answer: str | None) -> None:
    assert riddle_answer_matches(choice, answer) is False


# --- resolution -------------------------------------------------------------


def test_a_correct_riddle_answer_succeeds_without_a_roll() -> None:
    model = FakeModel()
    service = _service(model)
    game = _ready_game(service, answer="map")
    game.player.flourishes = 1
    health = game.player.health

    snapshot = service.snapshot(
        service.make_choice(game.game_id, "Map!", use_flourish=True)
    )

    assert snapshot["lastOutcomeSuccess"] is True
    assert snapshot["lastOutcome"]
    assert snapshot["lastRoll"] is None
    assert snapshot["rerolledFrom"] is None
    assert snapshot["canReroll"] is False
    assert snapshot["lastDamage"] == 0
    assert snapshot["health"] == health
    assert snapshot["flourishes"] == 1
    assert snapshot["flair"] == 0
    assert all(
        ASSESSMENT_MARKER not in prompt.lower() for prompt in model.calls
    )
    resolution_calls = [
        prompt for prompt in model.calls if RESOLUTION_MARKER in prompt.lower()
    ]
    assert len(resolution_calls) == 1
    assert EXPECTED_ANSWER_BLOCK in resolution_calls[0]
    assert "no roll was needed" in resolution_calls[0]


def test_an_answer_mentioned_in_an_action_succeeds_without_a_roll() -> None:
    model = FakeModel()
    service = _service(model)
    game = _ready_game(service, answer="map")

    snapshot = service.snapshot(
        service.make_choice(game.game_id, "I shout the word map at the plaque")
    )

    assert snapshot["lastOutcomeSuccess"] is True
    assert snapshot["lastRoll"] is None
    assert snapshot["canReroll"] is False
    assert all(ASSESSMENT_MARKER not in prompt.lower() for prompt in model.calls)


def test_an_assessed_synonym_also_succeeds_without_a_roll() -> None:
    model = _SolvingAssessmentModel()
    service = _service(model)
    game = _ready_game(service, answer="map")

    snapshot = service.snapshot(service.make_choice(game.game_id, "an atlas"))

    assert snapshot["lastOutcomeSuccess"] is True
    assert snapshot["lastRoll"] is None
    assert snapshot["canReroll"] is False
    assessment_calls = [
        prompt for prompt in model.calls if ASSESSMENT_MARKER in prompt.lower()
    ]
    assert len(assessment_calls) == 1
    assert EXPECTED_ANSWER_BLOCK in assessment_calls[0]
    resolution_calls = [
        prompt for prompt in model.calls if RESOLUTION_MARKER in prompt.lower()
    ]
    assert len(resolution_calls) == 1
    assert "no roll was needed" in resolution_calls[0]


def test_a_wrong_riddle_answer_rolls_and_reveals_the_expected_answer() -> None:
    model = FakeModel()
    service = _service(model)
    game = _ready_game(service, answer="map")
    health = game.player.health

    with patch.object(game, "action_roll", return_value=_failing_roll()):
        snapshot = service.snapshot(service.make_choice(game.game_id, "A river"))

    assert snapshot["lastOutcomeSuccess"] is False
    assert snapshot["lastRoll"]["success"] is False
    assert snapshot["canReroll"] is True
    assert snapshot["lastDamage"] == 1
    assert snapshot["health"] == health - 1
    assert "The correct answer was map." in snapshot["lastOutcome"]
    resolution_calls = [
        prompt for prompt in model.calls if RESOLUTION_MARKER in prompt.lower()
    ]
    assert len(resolution_calls) == 1
    assert EXPECTED_ANSWER_BLOCK in resolution_calls[0]
    assert RIDDLE_REVEAL_RULES in resolution_calls[0]
    assert game.current_event is not None
    assert game.current_event.pending_check is not None
    restored = game_from_dict(json.loads(json.dumps(game_to_dict(game))))
    assert restored.current_event is not None
    assert restored.current_event.riddle_answer == "map"
    pending = restored.current_event.pending_check
    assert pending is not None
    assert pending.encounter.riddle_answer == "map"


def test_an_unrelated_action_does_not_reveal_the_riddle_answer() -> None:
    model = FakeModel()
    service = _service(model)
    game = _ready_game(service, answer="map")

    with patch.object(game, "action_roll", return_value=_failing_roll()):
        snapshot = service.snapshot(
            service.make_choice(game.game_id, "Steal the lantern")
        )

    assert "correct answer" not in snapshot["lastOutcome"].lower()


def test_a_revealed_riddle_answer_is_not_appended_twice() -> None:
    model = _RevealingResolutionModel()
    service = _service(model)
    game = _ready_game(service, answer="map")

    with patch.object(game, "action_roll", return_value=_failing_roll()):
        snapshot = service.snapshot(service.make_choice(game.game_id, "A river"))

    assert snapshot["lastOutcome"] == "The plaque shows a map."


def test_the_hidden_answer_is_not_part_of_the_api_snapshot() -> None:
    service = _service()
    game = _ready_game(service, answer="map")

    snapshot = service.snapshot(game)

    assert snapshot["characterDescription"]
    assert "riddleAnswer" not in snapshot
    assert "riddle_answer" not in snapshot
    restored = game_from_dict(json.loads(json.dumps(game_to_dict(game))))
    assert restored.current_event is not None
    assert restored.current_event.riddle_answer == "map"
