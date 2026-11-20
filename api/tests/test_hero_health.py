import json

import pytest
from fastapi.testclient import TestClient

from agent.fake import FakeModel
from agent.parsing import parse_resolution_detail
from api.dependencies import get_game_service
from api.main import app
from db.snapshot import game_from_dict, game_to_dict
from game.core import (
    MAX_DAMAGE_PER_EVENT,
    MAX_MAX_HEALTH,
    MIN_MAX_HEALTH,
    Game,
    clamp_damage,
    derive_max_health,
)
from game.service import GameService, GameStateError


@pytest.fixture
def client(game_service: GameService):
    app.dependency_overrides[get_game_service] = lambda: game_service
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _ready_game(service: GameService, seed: int | None = None) -> Game:
    game = service.create_game("fantasy", "Mira")
    service.select_scenario(
        game.game_id, 0, service.snapshot(game)["scenarioOptionSetId"]
    )
    service.select_character(
        game.game_id, 0, service.snapshot(game)["characterOptionSetId"]
    )
    game = service._find(game.game_id)
    if seed is not None:
        game.rng_seed = seed
    return game


def _failing_seed(game: Game) -> int:
    """Find a seed whose first roll fails, so the fake model proposes damage."""
    event = game.current_event
    assert event is not None
    for seed in range(2000):
        game.rng_seed = seed
        if not game.action_roll(event).success:
            return seed
    raise AssertionError("no seed produced a failed roll")


def _defeated_game(service: GameService, fake_model: FakeModel) -> Game:
    fake_model.damage = MAX_DAMAGE_PER_EVENT
    game = _ready_game(service)
    game.rng_seed = _failing_seed(game)
    game.player.health = 1
    service.repository.save_game(game)
    service.make_choice(game.game_id, "Cross the bridge")
    assert game.is_game_over is True
    return game


def test_max_health_derives_from_constitution() -> None:
    low = derive_max_health({"constitution": 8})
    neutral = derive_max_health({"constitution": 12})
    high = derive_max_health({"constitution": 16})

    assert MIN_MAX_HEALTH <= low <= neutral <= high <= MAX_MAX_HEALTH
    assert neutral - low == 2
    assert derive_max_health(None) == neutral


def test_damage_clamps_to_the_per_event_cap() -> None:
    assert clamp_damage(999, current_health=6, max_health=6) == MAX_DAMAGE_PER_EVENT
    assert clamp_damage(-4, current_health=6, max_health=6) == 0


@pytest.mark.parametrize("value", ["lots", None, True, [], {}])
def test_unreadable_damage_is_ignored(value: object) -> None:
    assert clamp_damage(value, current_health=5, max_health=6) == 0


def test_full_health_cannot_die_from_one_event() -> None:
    for maximum in range(MIN_MAX_HEALTH, MAX_MAX_HEALTH + 1):
        taken = clamp_damage(999, current_health=maximum, max_health=maximum)
        assert maximum - taken >= 1


def test_damage_never_exceeds_remaining_health() -> None:
    assert clamp_damage(3, current_health=1, max_health=6) == 1
    assert clamp_damage(3, current_health=0, max_health=6) == 0


def test_choosing_a_character_starts_at_full_health(
    game_service: GameService,
) -> None:
    game = _ready_game(game_service)

    assert game.player.health == game.player.max_health
    assert MIN_MAX_HEALTH <= game.player.max_health <= MAX_MAX_HEALTH


def test_make_choice_applies_clamped_damage(
    game_service: GameService, fake_model: FakeModel
) -> None:
    fake_model.damage = 99
    game = _ready_game(game_service)
    game.rng_seed = _failing_seed(game)
    before = game.player.health
    assert before is not None

    game_service.make_choice(game.game_id, "Cross the bridge")

    taken = before - game.player.health
    assert 0 < taken <= MAX_DAMAGE_PER_EVENT
    assert game.current_event is not None
    assert game.current_event.damage == taken
    assert game_service.snapshot(game)["health"] == game.player.health


def test_damage_can_reach_zero_and_end_the_game(
    game_service: GameService, fake_model: FakeModel
) -> None:
    fake_model.damage = MAX_DAMAGE_PER_EVENT
    game = _ready_game(game_service)
    game.rng_seed = _failing_seed(game)
    game.player.health = 1
    game_service.repository.save_game(game)

    game_service.make_choice(game.game_id, "Cross the bridge")

    assert game.player.health == 0
    assert game.is_game_over is True


def test_defeat_blocks_further_actions(
    game_service: GameService, fake_model: FakeModel
) -> None:
    game = _defeated_game(game_service, fake_model)

    with pytest.raises(GameStateError, match="The adventure is over"):
        game_service.make_choice(game.game_id, "Cross the bridge")
    with pytest.raises(GameStateError, match="The adventure is over"):
        game_service.next_floor(game.game_id)
    with pytest.raises(GameStateError, match="The adventure is over"):
        game_service.purchase_item(game.game_id, "healing-draught")


def test_defeat_snapshot_ends_the_encounter(
    game_service: GameService, fake_model: FakeModel
) -> None:
    game = _defeated_game(game_service, fake_model)

    snapshot = game_service.snapshot(game)

    assert snapshot["isGameOver"] is True
    assert snapshot["isGameComplete"] is False
    assert snapshot["health"] == 0
    assert snapshot["maxHealth"] == game.player.max_health
    assert snapshot["options"] == []
    assert snapshot["encounterResolved"] is True
    assert snapshot["lastOutcome"]


def test_health_and_defeat_survive_a_snapshot_round_trip(
    game_service: GameService, fake_model: FakeModel
) -> None:
    game = _defeated_game(game_service, fake_model)

    restored = game_from_dict(game_to_dict(game))

    assert restored.player.health == 0
    assert restored.is_game_over is True
    assert restored.player.max_health == game.player.max_health
    assert restored.event_history[-1].damage == game.event_history[-1].damage


def test_older_snapshots_without_health_still_load(
    game_service: GameService,
) -> None:
    game = _ready_game(game_service)
    payload = game_to_dict(game)
    payload["game"]["player"].pop("health")
    payload["game"].pop("is_game_over")

    restored = game_from_dict(payload)

    assert restored.player.health is None
    assert restored.is_game_over is False


def test_parse_resolution_detail_reads_proposed_damage() -> None:
    parsed = parse_resolution_detail(
        json.dumps(
            {"success": False, "outcome": "The bridge gives way.", "damage": 2}
        )
    )

    assert parsed.success is False
    assert parsed.damage == 2


@pytest.mark.parametrize(
    "value", [None, -3, "hard", True]
)
def test_parse_resolution_detail_ignores_unreadable_damage(value: object) -> None:
    parsed = parse_resolution_detail(
        json.dumps({"success": True, "outcome": "It holds.", "damage": value})
    )

    assert parsed.damage == 0


def test_plain_verdict_proposes_no_damage() -> None:
    parsed = parse_resolution_detail("Failure: The door holds.")

    assert parsed.success is False
    assert parsed.damage == 0


def test_resolution_prompt_requests_bounded_damage(
    game_service: GameService, fake_model: FakeModel
) -> None:
    game = _ready_game(game_service, seed=11)

    game_service.make_choice(game.game_id, "Cross the bridge")

    prompt = fake_model.calls[-1]
    assert '"damage"' in prompt
    assert "0 to 3" in prompt


def test_a_new_game_after_defeat_starts_fresh(
    game_service: GameService, fake_model: FakeModel
) -> None:
    defeated = _defeated_game(game_service, fake_model)

    fresh = _ready_game(game_service)

    assert defeated.is_game_over is True
    assert fresh.is_game_over is False
    assert fresh.player.health == fresh.player.max_health
    assert fresh.game_id != defeated.game_id


def test_endpoint_exposes_health_fields(client: TestClient) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    assert created["isGameOver"] is False

    scenario = client.post(
        f"/api/games/{created['uuid']}/select-scenario",
        json={"index": 0, "optionSetId": created["scenarioOptionSetId"]},
    ).json()
    chosen = client.post(
        f"/api/games/{created['uuid']}/select-character",
        json={"index": 0, "optionSetId": scenario["characterOptionSetId"]},
    ).json()

    assert chosen["health"] == chosen["maxHealth"]
    assert chosen["maxHealth"] > 0
