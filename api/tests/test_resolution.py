import json

import pytest

from agent.clients import ModelClient
from agent.dungeon_master import DungeonMaster
from db.snapshot import game_from_dict, game_to_dict
from game.core import Character, Event, Game, Scenario, coerce_stat
from game.randomness import MAX_DC, MIN_DC, RandomEngine, RollResult
from game.service import GameService


class RecordingModel(ModelClient):
    def __init__(self, response: str) -> None:
        self.response = response
        self.calls: list[str] = []

    def get_response(self, prompt: str) -> str:
        self.calls.append(prompt)
        return self.response


class FixedRandint:
    """Minimal stand-in for ``random.Random`` that always returns one die."""

    def __init__(self, die: int) -> None:
        self.die = die

    def randint(self, _low: int, _high: int) -> int:
        return self.die


def _ready_game(service: GameService, seed: int | None = None) -> Game:
    game = service.create_game("fantasy", "Mira")
    service.select_character(
        game.game_id, 0, service.snapshot(game)["characterOptionSetId"]
    )
    game = service._find(game.game_id)
    if seed is not None:
        game.rng_seed = seed
    return game


def _current_event(game: Game) -> Event:
    assert game.current_event is not None
    return game.current_event


def _failing_seed(game: Game) -> int:
    event = _current_event(game)
    for seed in range(500):
        game.rng_seed = seed
        if not game.action_roll(event).success:
            return seed
    raise AssertionError("no seed produced a failing roll")


def test_action_roll_is_deterministic_per_turn(game_service: GameService) -> None:
    game = _ready_game(game_service, seed=1234)
    event = _current_event(game)

    first = game.action_roll(event)
    second = game.action_roll(event)

    assert first == second
    assert first.dc == event.difficulty


def test_action_roll_changes_between_turns(game_service: GameService) -> None:
    game = _ready_game(game_service, seed=7)
    event = _current_event(game)

    dice = set()
    for _ in range(4):
        dice.add(game.action_roll(event).die)
        game.turn_count += 1

    assert len(dice) > 1


def test_action_roll_clamps_difficulty(game_service: GameService) -> None:
    game = _ready_game(game_service, seed=3)
    event = _current_event(game)

    event.difficulty = 99
    assert game.action_roll(event).dc == MAX_DC
    event.difficulty = -4
    assert game.action_roll(event).dc == MIN_DC


def test_roll_modifier_adds_to_the_total(game_service: GameService) -> None:
    game = _ready_game(game_service, seed=11)
    event = _current_event(game)

    plain = game.action_roll(event)
    boosted = game.action_roll(event, modifier=3)

    assert boosted.die == plain.die
    assert boosted.total == plain.die + 3


@pytest.mark.parametrize(
    ("die", "success", "critical", "verdict"),
    [
        (20, True, True, "critical success"),
        (1, False, True, "critical failure"),
        (15, True, False, "success"),
        (5, False, False, "failure"),
    ],
)
def test_roll_outcomes(
    die: int, success: bool, critical: bool, verdict: str
) -> None:
    engine = RandomEngine(seed=0, rng=FixedRandint(die))  # type: ignore[arg-type]
    roll = engine.roll_d20(dc=10)

    assert roll.success is success
    assert roll.critical is critical
    assert roll.verdict == verdict
    assert roll.describe().startswith(f"d20 rolled {die} +0 = ")


def test_dice_override_the_model_success_claim(game_service: GameService) -> None:
    game = _ready_game(game_service)
    _failing_seed(game)
    expected = game.action_roll(_current_event(game))
    assert expected.success is False

    resolved = game_service.make_choice(game.game_id, "Cut the ropes with care")

    # Free text also carries the assessment's note, so compare the dice facts
    # the model claimed against; those must not move.
    resolved_roll = _current_event(resolved).roll
    assert resolved_roll is not None
    assert resolved_roll.die == expected.die
    assert resolved_roll.total == expected.total
    assert resolved_roll.success is expected.success is False
    assert _current_event(resolved).event_success is False
    assert game_service.snapshot(resolved)["lastOutcomeSuccess"] is False


def test_roll_is_persisted_in_the_snapshot(game_service: GameService) -> None:
    game = _ready_game(game_service, seed=42)
    resolved = game_service.make_choice(game.game_id, "Cross carefully")
    original = _current_event(resolved).roll
    assert original is not None

    restored = game_from_dict(json.loads(json.dumps(game_to_dict(resolved))))

    restored_event = _current_event(restored)
    assert restored_event.roll == original
    assert restored_event.difficulty == _current_event(resolved).difficulty
    assert restored_event.primary_stat == _current_event(resolved).primary_stat


def test_snapshot_last_roll_is_null_before_a_choice(game_service: GameService) -> None:
    game = _ready_game(game_service, seed=5)

    assert game_service.snapshot(game)["lastRoll"] is None


def test_create_event_clamps_model_difficulty() -> None:
    payload = json.dumps(
        {
            "description": "The floor tilts.",
            "type": "text",
            "options": [],
            "difficulty": 99,
            "stat": "Dexterity",
        }
    )
    model = RecordingModel(payload)
    dungeon_master = DungeonMaster(model)

    event = dungeon_master.create_event(
        scenario=Scenario(scenario_description="A tower."),
        character=Character(character_description="A climber."),
    )

    assert event.difficulty == MAX_DC
    assert event.primary_stat == "dexterity"
    assert '"difficulty"' in model.calls[0]
    assert '"stat"' in model.calls[0]


def test_create_event_defaults_missing_difficulty() -> None:
    payload = json.dumps(
        {"description": "A quiet shrine.", "type": "text", "options": []}
    )
    dungeon_master = DungeonMaster(RecordingModel(payload))

    event = dungeon_master.create_event(
        scenario=Scenario(scenario_description="A valley."),
        character=Character(character_description="A pilgrim."),
    )

    assert event.difficulty == 10
    assert event.primary_stat is None


def test_resolution_prompt_carries_the_roll() -> None:
    payload = json.dumps({"success": True, "outcome": "The door opens."})
    model = RecordingModel(payload)
    dungeon_master = DungeonMaster(model)
    event = Event()
    event.event_description = "A locked door."
    event.event_type = "text"
    event.primary_stat = "dexterity"

    roll = RollResult(die=18, modifier=2, total=20, dc=12, success=True, critical=False)
    dungeon_master.resolve_action(
        scenario=Scenario(scenario_description="A keep."),
        character=Character(character_description="A thief."),
        event=event,
        player_prompt="Pick the lock",
        roll=roll,
    )

    assert "d20 rolled 18 +2 = 20 against DC 12: success." in model.calls[0]
    assert "Primary ability: dexterity" in model.calls[0]
    assert event.event_success is True


@pytest.mark.parametrize("value", ["strength", " Strength ", "WISDOM", 7, None, "luck"])
def test_coerce_stat_normalizes_known_abilities(value: object) -> None:
    stat = coerce_stat(value)
    if value in {"strength", " Strength "}:
        assert stat == "strength"
    elif value == "WISDOM":
        assert stat == "wisdom"
    else:
        assert stat is None
