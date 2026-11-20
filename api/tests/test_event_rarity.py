import json
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from agent.clients import ModelClient
from agent.dungeon_master import DungeonMaster
from agent.parsing import parse_event
from api.dependencies import get_game_service
from api.main import app
from db.snapshot import game_from_dict, game_to_dict
from game.core import Character, Event, Game, Scenario
from game.randomness import (
    RARITIES,
    RARITY_DC_BONUS,
    RandomEngine,
    clamp_dc,
    parse_rarity,
)
from game.service import GameService

EVENT_JSON = json.dumps(
    {
        "description": "A bell tolls under the black water.",
        "type": "combat",
        "options": ["Wait", "Swim down", "Cut the line"],
        "difficulty": 11,
        "stat": "wisdom",
    }
)


class RecordingModel(ModelClient):
    def __init__(self, response: str) -> None:
        self.response = response
        self.calls: list[str] = []

    def get_response(self, prompt: str) -> str:
        self.calls.append(prompt)
        return self.response


@pytest.fixture
def client(game_service: GameService):
    app.dependency_overrides[get_game_service] = lambda: game_service
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _ready_game(service: GameService) -> Game:
    game = service.create_game("fantasy", "Mira")
    service.select_scenario(
        game.game_id, 0, service.snapshot(game)["scenarioOptionSetId"]
    )
    service.select_character(
        game.game_id, 0, service.snapshot(game)["characterOptionSetId"]
    )
    return service._find(game.game_id)


def _current_event(game: Game) -> Event:
    assert game.current_event is not None
    return game.current_event


def _dm(model: ModelClient) -> DungeonMaster:
    return DungeonMaster(model)


def _scenario() -> Scenario:
    return Scenario(scenario_description="A monastery under the sea.")


def _character() -> Character:
    character = Character(character_name="Mira")
    character.character_description = "A patient archivist."
    return character


def test_rarity_bonus_covers_every_rarity() -> None:
    assert set(RARITY_DC_BONUS) == set(RARITIES)
    bonuses = [RARITY_DC_BONUS[rarity] for rarity in RARITIES]
    assert bonuses == sorted(bonuses)


def test_rarity_weights_shift_toward_rare_with_depth() -> None:
    shallow = RandomEngine.rarity_weights(1)
    deep = RandomEngine.rarity_weights(12)

    assert set(shallow) == set(RARITIES)
    assert all(weight > 0 for weight in shallow.values())
    assert all(weight > 0 for weight in deep.values())
    assert deep["common"] < shallow["common"]
    assert deep["rare"] > shallow["rare"]
    assert deep["epic"] > shallow["epic"]
    assert deep["legendary"] > shallow["legendary"]


def test_rarity_weights_stop_shifting_at_the_cap() -> None:
    assert RandomEngine.rarity_weights(10) == RandomEngine.rarity_weights(40)


@pytest.mark.parametrize("depth", [0, -3])
def test_rarity_weights_reject_invalid_depth(depth: int) -> None:
    with pytest.raises(ValueError):
        RandomEngine.rarity_weights(depth)


def test_drawn_rarity_is_always_a_known_rarity() -> None:
    game = Game()
    for seed in range(120):
        game.rng_seed = seed
        assert game.event_rarity(1) in RARITIES


def test_draw_reaches_more_than_one_rarity_across_seeds() -> None:
    game = Game()
    rarities = set()
    for seed in range(200):
        game.rng_seed = seed
        rarities.add(game.event_rarity(1))
    assert "common" in rarities
    assert len(rarities) > 1


def test_rarity_is_stable_for_a_floor_and_seed() -> None:
    game = Game(rng_seed=4242)

    assert game.event_rarity(1) == game.event_rarity(1)
    assert game.event_rarity(1) == game.event_rarity()


def test_rarity_does_not_depend_on_turn_count() -> None:
    """Retrying generation must not reroll the floor's rarity."""
    game = Game(rng_seed=99)
    before = game.event_rarity(3)
    game.turn_count += 5
    assert game.event_rarity(3) == before


def test_rarity_differs_between_floors_and_seeds() -> None:
    game = Game()
    by_floor = set()
    for seed in range(40):
        game.rng_seed = seed
        by_floor.add(game.event_rarity(1))
        by_floor.add(game.event_rarity(5))
    assert len(by_floor) > 1


def test_generated_event_carries_the_drawn_rarity(game_service: GameService) -> None:
    game = _ready_game(game_service)
    event = _current_event(game)

    assert event.rarity == game.event_rarity(1)
    assert event.rarity in RARITIES


def test_snapshot_exposes_event_rarity(game_service: GameService) -> None:
    game = _ready_game(game_service)
    event = _current_event(game)

    snapshot = game_service.snapshot(game)

    assert "eventRarity" in snapshot
    assert snapshot["eventRarity"] == event.rarity


def test_snapshot_hides_event_rarity_after_completion(
    game_service: GameService,
) -> None:
    game = _ready_game(game_service)
    game.is_game_complete = True

    assert game_service.snapshot(game)["eventRarity"] is None


def test_event_rarity_round_trips_through_snapshot() -> None:
    game = Game()
    event = Event()
    event.event_description = "A silent bell."
    event.rarity = "epic"
    game.current_event = event

    payload = json.loads(json.dumps(game_to_dict(game)))
    restored = game_from_dict(payload)

    assert payload["game"]["current_event"]["rarity"] == "epic"
    assert restored.current_event is not None
    assert restored.current_event.rarity == "epic"


def test_old_snapshot_without_rarity_defaults_to_common() -> None:
    game = Game()
    event = Event()
    event.event_description = "A silent bell."
    game.current_event = event

    payload = game_to_dict(game)
    del payload["game"]["current_event"]["rarity"]

    restored = game_from_dict(payload)

    assert restored.current_event is not None
    assert restored.current_event.rarity == "common"


@pytest.mark.parametrize("rarity", RARITIES)
def test_create_event_uses_the_requested_rarity(rarity: str) -> None:
    model = RecordingModel(EVENT_JSON)
    event = _dm(model).create_event(_scenario(), _character(), rarity=rarity)

    assert event.rarity == rarity


def test_rarer_encounters_raise_the_difficulty() -> None:
    model = RecordingModel(EVENT_JSON)
    dm = _dm(model)

    common = dm.create_event(_scenario(), _character(), rarity="common")
    legendary = dm.create_event(_scenario(), _character(), rarity="legendary")

    assert legendary.difficulty == clamp_dc(common.difficulty + 4)


def test_rarity_bonus_stays_inside_the_difficulty_range() -> None:
    payload = json.loads(EVENT_JSON)
    payload["difficulty"] = 20
    model = RecordingModel(json.dumps(payload))

    event = _dm(model).create_event(_scenario(), _character(), rarity="legendary")

    assert event.difficulty == 20


def test_model_hint_does_not_override_the_drawn_rarity() -> None:
    payload = json.loads(EVENT_JSON)
    payload["rarity"] = "legendary"
    model = RecordingModel(json.dumps(payload))

    event = _dm(model).create_event(_scenario(), _character(), rarity="common")

    assert event.rarity == "common"


def test_rarity_guidance_reaches_the_prompt() -> None:
    model = RecordingModel(EVENT_JSON)

    _dm(model).create_event(_scenario(), _character(), rarity="legendary")

    assert "Encounter rarity: legendary" in model.calls[0]


def test_unknown_rarity_argument_falls_back_to_common() -> None:
    model = RecordingModel(EVENT_JSON)

    event = _dm(model).create_event(_scenario(), _character(), rarity="mythic")  # type: ignore[arg-type]

    assert event.rarity == "common"


@pytest.mark.parametrize(
    "hint",
    ["legendary", " Legendary ", "epic", "rare", "uncommon", "common"],
)
def test_parse_event_reads_rarity_hints(hint: str) -> None:
    payload = json.loads(EVENT_JSON)
    payload["rarity"] = hint

    parsed = parse_event(json.dumps(payload))

    assert parsed.rarity == parse_rarity(hint)


def test_parse_event_ignores_unknown_rarity() -> None:
    payload = json.loads(EVENT_JSON)
    payload["rarity"] = "mythic"

    assert parse_event(json.dumps(payload)).rarity is None


def test_api_returns_event_rarity(client: TestClient, game_service: GameService) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    game_id = created["uuid"]

    selected = client.post(
        f"/api/games/{game_id}/select-scenario",
        json={"index": 0, "optionSetId": created["scenarioOptionSetId"]},
    ).json()
    body = client.post(
        f"/api/games/{game_id}/select-character",
        json={"index": 0, "optionSetId": selected["characterOptionSetId"]},
    ).json()

    event = game_service.get_game(UUID(game_id)).current_event
    assert event is not None
    assert body["eventRarity"] in RARITIES
    assert body["eventRarity"] == event.rarity
