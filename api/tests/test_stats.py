import json

import pytest
from fastapi.testclient import TestClient

from agent.clients import ModelClient
from agent.dungeon_master import DungeonMaster
from agent.fake import FakeModel
from agent.parsing import parse_event
from api.dependencies import get_game_service
from api.main import app
from db.repository import InMemoryRepository
from db.snapshot import game_from_dict, game_to_dict
from game.core import (
    STAT_BUDGET,
    STAT_MAX,
    STAT_MIN,
    STATS,
    Character,
    Event,
    Game,
    normalize_stats,
    stat_modifier,
)
from game.service import GameService


def _service(model: ModelClient | None = None) -> GameService:
    return GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(model or FakeModel()),
        max_floors=2,
        max_rerolls=1,
        rng_seed=160,
    )


def _offer(game: Game, service: GameService) -> dict:
    return service.snapshot(game)


def _ready_game(service: GameService, character_index: int = 0) -> Game:
    game = service.create_game("fantasy", "Mira")
    service.select_character(
        game.game_id,
        character_index,
        service.snapshot(game)["characterOptionSetId"],
    )
    return service._find(game.game_id)


def _current_event(game: Game) -> Event:
    assert game.current_event is not None
    return game.current_event


# --- normalization ----------------------------------------------------------


def test_default_stats_fill_the_budget() -> None:
    stats = normalize_stats()

    assert set(stats) == set(STATS)
    assert sum(stats.values()) == STAT_BUDGET
    assert all(STAT_MIN <= value <= STAT_MAX for value in stats.values())


def test_normalize_stats_clamps_out_of_range_values() -> None:
    stats = normalize_stats({"strength": 99, "dexterity": -5})

    assert stats["strength"] <= STAT_MAX
    assert stats["dexterity"] >= STAT_MIN
    assert sum(stats.values()) == STAT_BUDGET


def test_normalize_stats_trims_an_over_budget_block() -> None:
    stats = normalize_stats({stat: STAT_MAX for stat in STATS})

    assert sum(stats.values()) == STAT_BUDGET
    assert all(STAT_MIN <= value <= STAT_MAX for value in stats.values())


def test_normalize_stats_raises_an_under_budget_block() -> None:
    stats = normalize_stats({stat: STAT_MIN for stat in STATS})

    assert sum(stats.values()) == STAT_BUDGET
    assert all(STAT_MIN <= value <= STAT_MAX for value in stats.values())


def test_normalize_stats_keeps_the_model_shaped_block() -> None:
    raw = dict(zip(STATS, [16, 14, 13, 11, 10, 8]))

    stats = normalize_stats(raw)

    assert stats == dict(zip(STATS, [16, 14, 13, 11, 10, 8]))
    assert sum(stats.values()) == STAT_BUDGET


def test_normalize_stats_is_deterministic() -> None:
    raw = {"strength": 20, "intelligence": 3}

    assert normalize_stats(raw) == normalize_stats(raw)


def test_normalize_stats_reads_strings_and_ignores_junk() -> None:
    stats = normalize_stats(
        {"Strength": "16", "DEXTERITY": True, "luck": 20, "wisdom": "strong"}
    )

    assert stats["strength"] == STAT_MAX
    # A boolean is not a score, so dexterity keeps the neutral value.
    assert stats["dexterity"] == 12
    assert sum(stats.values()) == STAT_BUDGET


def test_character_normalizes_its_own_stats() -> None:
    character = Character(stats={stat: 20 for stat in STATS})

    assert sum(character.stats.values()) == STAT_BUDGET


@pytest.mark.parametrize(
    ("value", "modifier"),
    [(8, -1), (10, 0), (11, 0), (12, 1), (14, 2), (16, 3)],
)
def test_stat_modifier_matches_the_dnd_table(value: int, modifier: int) -> None:
    assert stat_modifier(value) == modifier


def test_character_modifier_reads_its_own_block() -> None:
    character = Character(stats={"strength": 16, "dexterity": 8})

    assert character.modifier("strength") == 3
    assert character.modifier("dexterity") == -1


# --- event option stats -----------------------------------------------------


def _event_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "description": "A rusted bridge groans above a chasm.",
        "type": "combat",
        "options": ["Cross carefully", "Cut the ropes", "Call out"],
        "difficulty": 12,
    }
    payload.update(overrides)
    return payload


def test_parse_event_aligns_option_stats() -> None:
    parsed = parse_event(
        json.dumps(
            _event_payload(optionStats=["dexterity", "strength", None])
        )
    )

    assert parsed.option_stats == ("dexterity", "strength", None)


def test_parse_event_drops_misaligned_option_stats() -> None:
    parsed = parse_event(
        json.dumps(_event_payload(optionStats=["dexterity", "strength"]))
    )

    assert parsed.option_stats == ()
    assert len(parsed.options) == 3


def test_parse_event_drops_unknown_option_stats() -> None:
    parsed = parse_event(
        json.dumps(_event_payload(optionStats=["luck", "strength", "vigor"]))
    )

    assert parsed.option_stats == (None, "strength", None)


def test_parse_event_without_option_stats_is_valid() -> None:
    assert parse_event(json.dumps(_event_payload())).option_stats == ()


def test_event_stat_for_option_requires_an_exact_suggestion() -> None:
    event = Event()
    event.options = ["Cross carefully", "Cut the ropes"]
    event.option_stats = ["dexterity", "strength"]

    assert event.stat_for_option("cross carefully") == "dexterity"
    assert event.stat_for_option("Cut the ropes") == "strength"
    assert event.stat_for_option("Cut the ropes, but slowly") is None


def test_event_stat_for_option_ignores_a_misaligned_list() -> None:
    event = Event()
    event.options = ["Cross carefully", "Cut the ropes"]
    event.option_stats = ["dexterity"]

    assert event.stat_for_option("Cross carefully") is None


# --- service ----------------------------------------------------------------


def test_suggested_option_applies_the_stat_modifier() -> None:
    service = _service()
    game = service.create_game("fantasy", "Mira")
    offered = _offer(game, service)["characterStats"]
    # Pick the nimblest hero on offer so the dexterity option rolls at a bonus.
    index = max(range(len(offered)), key=lambda i: offered[i]["dexterity"])
    service.select_character(
        game.game_id, index, service.snapshot(game)["characterOptionSetId"]
    )
    game = service._find(game.game_id)
    event = _current_event(game)
    assert event.option_stats == ["dexterity", "strength", None]

    resolved = service.make_choice(game.game_id, "Cross carefully")

    roll = _current_event(resolved).roll
    assert roll is not None
    assert roll.modifier == stat_modifier(offered[index]["dexterity"])


def test_free_text_action_rolls_with_an_assessed_modifier() -> None:
    service = _service()
    game = _ready_game(service)

    resolved = service.make_choice(game.game_id, "Cross the bridge on all fours")

    roll = _current_event(resolved).roll
    assert roll is not None
    # Free text is assessed instead of rolling flat; the bonus stays bounded
    # and comes entirely from the improvisation score when no ability applies.
    assert -2 <= roll.improvisation <= 3
    assert roll.modifier == roll.improvisation
    assert roll.note


def test_snapshot_exposes_selected_stats_and_option_stats() -> None:
    service = _service()
    game = _ready_game(service)

    snapshot = service.snapshot(game)

    character = game.player.player_character
    assert character is not None
    assert snapshot["stats"] == character.stats
    assert snapshot["optionStats"] == ["dexterity", "strength", None]


def test_snapshot_has_no_stats_before_character_selection() -> None:
    service = _service()
    game = service.create_game("fantasy", "Mira")

    snapshot = service.snapshot(game)

    assert snapshot["stats"] is None
    assert snapshot["optionStats"] == []


# --- persistence ------------------------------------------------------------


def test_stats_survive_a_snapshot_round_trip() -> None:
    service = _service()
    game = _ready_game(service)
    event = _current_event(game)

    restored = game_from_dict(json.loads(json.dumps(game_to_dict(game))))

    character = restored.player.player_character
    assert character is not None
    assert character.stats == game.player.player_character.stats
    assert _current_event(restored).option_stats == event.option_stats


def test_snapshot_without_stats_loads_a_neutral_block() -> None:
    service = _service()
    game = _ready_game(service)
    payload = json.loads(json.dumps(game_to_dict(game)))
    payload["game"]["player"]["player_character"].pop("stats")

    restored = game_from_dict(payload)

    character = restored.player.player_character
    assert character is not None
    assert sum(character.stats.values()) == STAT_BUDGET


# --- API contract -----------------------------------------------------------


@pytest.fixture
def client(game_service: GameService) -> TestClient:
    app.dependency_overrides[get_game_service] = lambda: game_service
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_api_exposes_per_option_character_stats(client: TestClient) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()

    # The fixed dungeon is already set, so hero options exist immediately.
    assert len(created["characters"]) == 3
    assert len(created["characterStats"]) == len(created["characters"])
    # Canonical ability order, so the UI can render options side by side.
    assert list(created["characterStats"][0]) == list(STATS)
    assert all(
        sum(stats.values()) == STAT_BUDGET for stats in created["characterStats"]
    )
    body = created

    body = client.post(
        f"/api/games/{created['uuid']}/select-character",
        json={"index": 0, "optionSetId": body["characterOptionSetId"]},
    ).json()

    assert body["characters"] == []
    assert body["characterStats"] == []


def test_api_exposes_stats_in_camel_case(client: TestClient) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    game_id = created["uuid"]
    assert created["stats"] is None

    body = client.post(
        f"/api/games/{game_id}/select-character",
        json={"index": 0, "optionSetId": created["characterOptionSetId"]},
    ).json()

    assert body["stats"] == created["characterStats"][0]
    assert sum(body["stats"].values()) == STAT_BUDGET
    assert body["optionStats"][0] == "dexterity"

    body = client.post(
        f"/api/games/{game_id}/choice", json={"choice": "Cross carefully"}
    ).json()

    modifier = (body["stats"]["dexterity"] - 10) // 2
    assert body["lastRoll"]["modifier"] == modifier
