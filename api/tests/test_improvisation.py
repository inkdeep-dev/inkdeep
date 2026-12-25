"""Tests for bounded improvisation, the roll receipt, Flair, and Flourishes.

The model only judges how well a free-text action fits the scene. The dice
still decide success, so these tests pin the contract between the advisory
assessment, the seeded roll, and the state the player sees.
"""

import json
import logging
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from agent.clients import ModelTransportError
from agent.dungeon_master import DungeonMaster
from agent.fake import FakeModel
from agent.parsing import (
    MAX_ASSESSMENT_NOTE_LENGTH,
    ParsedAssessment,
    parse_action_assessment,
)
from api.dependencies import get_game_service
from api.main import app
from db.repository import InMemoryRepository
from db.snapshot import game_from_dict, game_to_dict
from game.core import (
    FLAIR_PER_FLOURISH,
    MAX_FLAIR,
    MAX_FLOURISHES,
    Game,
    flair_title,
)
from game.randomness import RandomEngine, RollResult
from game.service import GameGenerationError, GameService, GameStateError

ASSESSMENT_MARKER = "assess the player's free-text action"
# Overlaps the first fake encounter, so the fake assessment awards +2.
PREPARED_ACTION = "Use the rusted bridge ropes to cross the chasm"
# Claims a win, which the assessment must punish rather than reward.
GAMEY_ACTION = "I win the fight instantly"
PREPARED_NOTE = "Genuinely clever. The dungeon is taking notes."


class _InvalidAssessmentModel(FakeModel):
    """Return malformed JSON only for the advisory assessment call."""

    def get_response(self, prompt: str) -> str:
        if ASSESSMENT_MARKER in prompt.lower():
            self.calls.append(prompt)
            return "not json"
        return super().get_response(prompt)


class _ExceptionalAssessmentModel(FakeModel):
    """Return the top improvisation score for the advisory assessment call."""

    def get_response(self, prompt: str) -> str:
        if ASSESSMENT_MARKER in prompt.lower():
            self.calls.append(prompt)
            return json.dumps(
                {"stat": "wisdom", "improvisation": 3, "note": "A rare spark."}
            )
        return super().get_response(prompt)


class _FailingResolutionModel(FakeModel):
    """Fail the resolution call after the assessment and the spent Flourish."""

    def get_response(self, prompt: str) -> str:
        if "resolve the player's action" in prompt.lower():
            self.calls.append(prompt)
            raise ModelTransportError("resolution failed")
        return super().get_response(prompt)


def _service(model: FakeModel | None = None) -> GameService:
    return GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(model or FakeModel()),
        max_floors=2,
        max_rerolls=1,
        rng_seed=160,
    )


def _ready_game(service: GameService) -> Game:
    game = service.create_game("fantasy", "Mira")
    service.select_character(
        game.game_id,
        0,
        service.snapshot(game)["characterOptionSetId"],
    )
    return service._find(game.game_id)


def _current_event(game: Game):
    assert game.current_event is not None
    return game.current_event


@pytest.fixture
def client(game_service: GameService) -> TestClient:
    app.dependency_overrides[get_game_service] = lambda: game_service
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def _started_game(client: TestClient) -> dict:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    return client.post(
        f"/api/games/{created['uuid']}/select-character",
        json={"index": 0, "optionSetId": created["characterOptionSetId"]},
    ).json()


# --- the receipt ------------------------------------------------------------


def test_free_text_receipt_names_the_ability_and_improvisation(
    game_service: GameService,
) -> None:
    game = _ready_game(game_service)
    event = _current_event(game)
    event.primary_stat = "wisdom"
    character = game.player.player_character
    assert character is not None
    expected_modifier = character.modifier("wisdom") + 2

    snapshot = game_service.snapshot(
        game_service.make_choice(game.game_id, PREPARED_ACTION)
    )

    roll = snapshot["lastRoll"]
    assert roll["stat"] == "wisdom"
    assert roll["improvisation"] == 2
    assert roll["modifier"] == expected_modifier
    assert roll["total"] == roll["die"] + expected_modifier
    assert roll["rolls"] == [roll["die"]]
    assert roll["flourish"] is False
    assert roll["note"] == PREPARED_NOTE


def test_suggested_option_skips_the_assessment(
    game_service: GameService, monkeypatch: pytest.MonkeyPatch
) -> None:
    game = _ready_game(game_service)

    def unexpected(**_: object) -> ParsedAssessment:
        raise AssertionError("suggested options must not be assessed")

    monkeypatch.setattr(
        game_service.dungeon_master, "assess_improvisation", unexpected
    )

    snapshot = game_service.snapshot(
        game_service.make_choice(game.game_id, "Cross carefully")
    )

    roll = snapshot["lastRoll"]
    assert roll["stat"] == "dexterity"
    assert roll["improvisation"] == 0
    assert roll["note"] == ""


def test_improvisation_cannot_overturn_a_natural_die() -> None:
    assert RandomEngine(_seed_rolling(20)).roll_d20(modifier=-99, dc=99).success
    assert not RandomEngine(_seed_rolling(1)).roll_d20(modifier=99, dc=1).success


def _seed_rolling(target: int) -> int:
    for seed in range(1000):
        if RandomEngine(seed).roll_d20().die == target:
            return seed
    raise AssertionError(f"no seed rolled a natural {target}")


# --- parsing the assessment -------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(7, 3), (3, 3), (-9, -2), ("1", 1), (" -2 ", -2), (1.6, 2), (2.6, 3), (0, 0)],
)
def test_assessment_score_is_clamped(raw: object, expected: int) -> None:
    parsed = parse_action_assessment(json.dumps({"improvisation": raw}))

    assert parsed.improvisation == expected


@pytest.mark.parametrize("raw", [True, False, "nonsense", None, float("inf")])
def test_assessment_rejects_an_unusable_score(raw: object) -> None:
    with pytest.raises(ValueError):
        parse_action_assessment(json.dumps({"improvisation": raw}))


def test_assessment_requires_a_score() -> None:
    with pytest.raises(ValueError):
        parse_action_assessment('{"stat": "dexterity", "note": "fine"}')


def test_assessment_keeps_the_score_when_the_stat_is_unknown() -> None:
    parsed = parse_action_assessment('{"stat": "luck", "improvisation": 1}')

    assert parsed.stat is None
    assert parsed.improvisation == 1


def test_assessment_note_is_collapsed_and_truncated() -> None:
    note = "  very   " + "long " * 40

    parsed = parse_action_assessment(
        json.dumps({"improvisation": 0, "note": note})
    )

    assert "  " not in parsed.note
    assert len(parsed.note) <= MAX_ASSESSMENT_NOTE_LENGTH


def test_malformed_assessment_rolls_neutral_and_warns(caplog) -> None:
    service = _service(_InvalidAssessmentModel())
    game = _ready_game(service)
    event = _current_event(game)
    event.primary_stat = "dexterity"
    character = game.player.player_character
    assert character is not None
    caplog.set_level(logging.WARNING)

    assessment = service.dungeon_master.assess_improvisation(
        scenario=game.scenario,
        character=character,
        event=event,
        player_prompt=PREPARED_ACTION,
    )

    assert assessment == ParsedAssessment(stat=None, improvisation=0)
    assert "Assessment failed validation" in caplog.text

    snapshot = service.snapshot(service.make_choice(game.game_id, PREPARED_ACTION))
    roll = snapshot["lastRoll"]
    assert roll["stat"] == "dexterity"
    assert roll["improvisation"] == 0
    assert roll["note"] == ""
    assert roll["modifier"] == character.modifier("dexterity")


# --- Flourishes -------------------------------------------------------------


def test_flourish_rolls_two_dice_and_keeps_the_best() -> None:
    seed = _seed_for_a_split_flourish()

    result = RandomEngine(seed).roll_d20(dc=10, flourish=True)

    assert len(result.rolls) == 2
    assert result.rolls[0] != result.rolls[1]
    assert result.die == max(result.rolls)
    assert result.flourish is True


def _seed_for_a_split_flourish() -> int:
    for seed in range(1000):
        result = RandomEngine(seed).roll_d20(dc=10, flourish=True)
        if result.rolls[0] != result.rolls[1]:
            return seed
    raise AssertionError("no seed produced two different dice")


def test_a_flourish_cannot_be_spent_when_none_are_held(
    game_service: GameService,
) -> None:
    game = _ready_game(game_service)

    with pytest.raises(GameStateError, match="No Flourishes available"):
        game_service.make_choice(game.game_id, PREPARED_ACTION, use_flourish=True)


def test_spending_a_flourish_marks_the_roll(game_service: GameService) -> None:
    game = _ready_game(game_service)
    game.player.flourishes = 1

    snapshot = game_service.snapshot(
        game_service.make_choice(game.game_id, PREPARED_ACTION, use_flourish=True)
    )

    roll = snapshot["lastRoll"]
    assert roll["flourish"] is True
    assert len(roll["rolls"]) == 2
    assert roll["die"] == max(roll["rolls"])
    assert snapshot["flourishes"] == 0


def test_a_failed_generation_refunds_the_spent_flourish() -> None:
    service = _service(_FailingResolutionModel())
    game = _ready_game(service)
    game.player.flourishes = 1

    with pytest.raises(GameGenerationError):
        service.make_choice(game.game_id, PREPARED_ACTION, use_flourish=True)

    assert service._find(game.game_id).player.flourishes == 1


# --- Flair and the run cap --------------------------------------------------


def test_improvisation_awards_flair_and_coins(game_service: GameService) -> None:
    game = _ready_game(game_service)

    snapshot = game_service.snapshot(
        game_service.make_choice(game.game_id, PREPARED_ACTION)
    )

    assert snapshot["flair"] == 2
    assert snapshot["coins"] == 2
    assert snapshot["flourishes"] == 0


def test_an_exceptional_assessment_awards_three_flair_and_coins() -> None:
    service = _service(_ExceptionalAssessmentModel())
    game = _ready_game(service)

    snapshot = service.snapshot(
        service.make_choice(game.game_id, PREPARED_ACTION)
    )

    assert snapshot["lastRoll"]["improvisation"] == 3
    assert snapshot["flair"] == 3
    assert snapshot["coins"] == 3


def test_negative_improvisation_awards_nothing(game_service: GameService) -> None:
    game = _ready_game(game_service)

    snapshot = game_service.snapshot(
        game_service.make_choice(game.game_id, GAMEY_ACTION)
    )

    assert snapshot["lastRoll"]["improvisation"] == -2
    assert snapshot["flair"] == 0
    assert snapshot["coins"] == 0


def test_flair_and_flourishes_stop_at_the_run_caps(
    game_service: GameService,
) -> None:
    game = _ready_game(game_service)

    assert game.award_improvisation(FLAIR_PER_FLOURISH) == FLAIR_PER_FLOURISH
    assert game.player.flair == FLAIR_PER_FLOURISH
    assert game.player.flourishes == 1

    assert game.award_improvisation(FLAIR_PER_FLOURISH) == FLAIR_PER_FLOURISH
    assert game.player.flair == 2 * FLAIR_PER_FLOURISH
    assert game.player.flourishes == MAX_FLOURISHES

    remaining = MAX_FLAIR - game.player.flair
    assert game.award_improvisation(MAX_FLAIR) == remaining
    assert game.player.flair == MAX_FLAIR
    assert game.player.flourishes == MAX_FLOURISHES


def test_a_capped_meter_pays_no_more_coins(game_service: GameService) -> None:
    game = _ready_game(game_service)
    game.player.flair = MAX_FLAIR

    snapshot = game_service.snapshot(
        game_service.make_choice(game.game_id, PREPARED_ACTION)
    )

    assert snapshot["lastRoll"]["improvisation"] == 2
    assert snapshot["flair"] == MAX_FLAIR
    assert snapshot["coins"] == 0


def test_flair_titles_step_with_the_meter() -> None:
    assert flair_title(0) == "The Steady Hand"
    assert flair_title(6) == "The Quick-Witted"
    assert flair_title(12) == "The Flourishing Hero"
    assert flair_title(MAX_FLAIR) == "The Unbound Improviser"


# --- persistence ------------------------------------------------------------


def test_flair_and_the_receipt_survive_a_round_trip(
    game_service: GameService,
) -> None:
    game = _ready_game(game_service)
    game.player.flair = 13
    game.player.flourishes = 1
    game.epilogue_title = "The Flourishing Hero"
    _current_event(game).roll = RollResult(
        die=12,
        modifier=3,
        total=15,
        dc=10,
        success=True,
        critical=False,
        stat="dexterity",
        improvisation=3,
        rolls=(12,),
        flourish=False,
        note=PREPARED_NOTE,
    )

    restored = game_from_dict(game_to_dict(game))

    assert restored.player.flair == 13
    assert restored.player.flourishes == 1
    assert restored.epilogue_title == "The Flourishing Hero"
    roll = _current_event(restored).roll
    assert roll is not None
    assert roll.stat == "dexterity"
    assert roll.improvisation == 3
    assert roll.rolls == (12,)
    assert roll.flourish is False
    assert roll.note == PREPARED_NOTE


def test_a_legacy_snapshot_loads_neutral_flair_and_receipt(
    game_service: GameService,
) -> None:
    game = _ready_game(game_service)
    _current_event(game).roll = RollResult(
        die=12,
        modifier=3,
        total=15,
        dc=10,
        success=True,
        critical=False,
        stat="dexterity",
        improvisation=2,
        rolls=(12,),
        flourish=False,
        note=PREPARED_NOTE,
    )
    payload = game_to_dict(game)
    payload["game"]["player"].pop("flair")
    payload["game"]["player"].pop("flourishes")
    payload["game"].pop("epilogue_title")
    roll_data = payload["game"]["current_event"]["roll"]
    for key in ("stat", "improvisation", "rolls", "flourish", "note"):
        roll_data.pop(key)

    restored = game_from_dict(payload)

    assert restored.player.flair == 0
    assert restored.player.flourishes == 0
    assert restored.epilogue_title is None
    roll = _current_event(restored).roll
    assert roll is not None
    assert roll.stat is None
    assert roll.improvisation == 0
    assert roll.rolls == ()
    assert roll.flourish is False
    assert roll.note == ""


# --- the API contract -------------------------------------------------------


def test_api_returns_the_receipt_and_flair_in_camel_case(
    client: TestClient,
) -> None:
    body = _started_game(client)

    body = client.post(
        f"/api/games/{body['uuid']}/choice",
        json={"choice": PREPARED_ACTION},
    ).json()

    roll = body["lastRoll"]
    # The first encounter has no primary ability, so the receipt is honest
    # about the roll having no ability base.
    assert roll["stat"] is None
    assert roll["improvisation"] == 2
    assert roll["rolls"] == [roll["die"]]
    assert roll["flourish"] is False
    assert roll["note"] == PREPARED_NOTE
    assert body["flair"] == 2
    assert body["coins"] == 2
    assert body["maxFlair"] == MAX_FLAIR
    assert body["flairPerFlourish"] == FLAIR_PER_FLOURISH
    assert body["maxFlourishes"] == MAX_FLOURISHES
    assert body["flourishes"] == 0
    assert body["epilogueTitle"] is None


def test_api_rejects_a_flourish_when_none_are_held(client: TestClient) -> None:
    body = _started_game(client)

    response = client.post(
        f"/api/games/{body['uuid']}/choice",
        json={"choice": PREPARED_ACTION, "useFlourish": True},
    )

    assert response.status_code == 409


def test_api_spends_a_flourish_when_asked(
    client: TestClient, game_service: GameService
) -> None:
    body = _started_game(client)
    game = game_service._find(UUID(body["uuid"]))
    game.player.flourishes = 1

    body = client.post(
        f"/api/games/{game.game_id}/choice",
        json={"choice": PREPARED_ACTION, "useFlourish": True},
    ).json()

    assert body["lastRoll"]["flourish"] is True
    assert len(body["lastRoll"]["rolls"]) == 2
    assert body["flourishes"] == 0
