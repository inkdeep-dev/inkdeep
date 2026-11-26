import json

import pytest
from fastapi.testclient import TestClient

from agent.fake import FakeModel
from agent.parsing import parse_resolution_detail
from api.dependencies import get_game_service
from api.main import app
from db.snapshot import game_from_dict, game_to_dict
from game.core import (
    CRITICAL_FAILURE_DAMAGE_FLOOR,
    FAILURE_DAMAGE_FLOOR,
    MAX_DAMAGE_PER_EVENT,
    MAX_MAX_HEALTH,
    MIN_MAX_HEALTH,
    Event,
    Game,
    clamp_damage,
    damage_floor,
    derive_max_health,
    run_length_health,
)
from game.randomness import RollResult
from game.service import GameService, GameStateError


@pytest.fixture
def client(game_service: GameService):
    app.dependency_overrides[get_game_service] = lambda: game_service
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _ready_game(service: GameService, seed: int | None = None) -> Game:
    game = service.create_game("fantasy", "Mira")
    service.select_character(game.game_id, 0, service.snapshot(game)["characterOptionSetId"])
    game = service._find(game.game_id)
    if seed is not None:
        game.rng_seed = seed
    return game


def _roll_modifier(service: GameService, game: Game, choice: str) -> int:
    """Mirror the modifier ``make_choice`` will use for this exact choice.

    Free text adds the assessment's improvisation bonus, so seed searches that
    ignored it could pick a seed whose verdict the real action no longer gets.
    """
    event = game.current_event
    assert event is not None
    character = game.player.player_character
    assert character is not None
    scenario = game.scenario
    assert scenario is not None
    stat = event.stat_for_option(choice)
    if stat is not None:
        return character.modifier(stat)
    assessment = service.dungeon_master.assess_improvisation(
        scenario=scenario,
        character=character,
        event=event,
        player_prompt=choice,
        items=list(game.player.inventory),
        history=game.event_history,
    )
    stat = assessment.stat or event.primary_stat
    base = character.modifier(stat) if stat is not None else 0
    return base + assessment.improvisation


def _failing_seed(
    service: GameService, game: Game, choice: str = "Cross the bridge"
) -> int:
    """Find a seed whose first roll fails, so the fake model proposes damage."""
    event = game.current_event
    assert event is not None
    modifier = _roll_modifier(service, game, choice)
    for seed in range(2000):
        game.rng_seed = seed
        if not game.action_roll(event, modifier=modifier).success:
            return seed
    raise AssertionError("no seed produced a failed roll")


def _seed_for_verdict(
    service: GameService,
    game: Game,
    verdict: str,
    choice: str = "Cross the bridge",
) -> int:
    """Find a seed whose first roll produces the wanted verdict."""
    event = game.current_event
    assert event is not None
    modifier = _roll_modifier(service, game, choice)
    for seed in range(4000):
        game.rng_seed = seed
        if game.action_roll(event, modifier=modifier).verdict == verdict:
            return seed
    raise AssertionError(f"no seed produced a {verdict} roll")


def _defeated_game(service: GameService, fake_model: FakeModel) -> Game:
    fake_model.damage = MAX_DAMAGE_PER_EVENT
    game = _ready_game(service)
    game.rng_seed = _failing_seed(service, game)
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


def test_max_health_grows_with_the_run_length() -> None:
    short = derive_max_health({"constitution": 12}, 3)
    standard = derive_max_health({"constitution": 12}, 15)

    assert standard - short == 12
    assert derive_max_health({"constitution": 12}, None) == short
    assert derive_max_health({"constitution": 12}, 1) == short
    # One point per floor past the baseline, never a shrink.
    assert derive_max_health({"constitution": 12}, 10) - short == 7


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

    assert game.player.health == game.max_health
    assert game.max_health == derive_max_health(
        game.player.player_character.stats, game.max_floors
    )
    # The pool carries the run length on top of the stats-derived value.
    assert game.max_health == (
        derive_max_health(game.player.player_character.stats)
        + run_length_health(game.max_floors)
    )


def test_make_choice_applies_clamped_damage(
    game_service: GameService, fake_model: FakeModel
) -> None:
    fake_model.damage = 99
    game = _ready_game(game_service)
    game.rng_seed = _failing_seed(game_service, game)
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
    game.rng_seed = _failing_seed(game_service, game)
    game.player.health = 1
    game_service.repository.save_game(game)

    game_service.make_choice(game.game_id, "Cross the bridge")

    assert game.player.health == 0
    assert game.is_game_over is True


def test_defeat_blocks_further_actions(game_service: GameService, fake_model: FakeModel) -> None:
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
    assert snapshot["maxHealth"] == game.max_health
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
    assert restored.max_health == game.max_health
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
        json.dumps({"success": False, "outcome": "The bridge gives way.", "damage": 2})
    )

    assert parsed.success is False
    assert parsed.damage == 2


@pytest.mark.parametrize("value", [None, -3, "hard", True])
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
    assert fresh.player.health == fresh.max_health
    assert fresh.game_id != defeated.game_id


def test_endpoint_exposes_health_fields(client: TestClient) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    assert created["isGameOver"] is False

    chosen = client.post(
        f"/api/games/{created['uuid']}/select-character",
        json={"index": 0, "optionSetId": created["characterOptionSetId"]},
    ).json()

    assert chosen["health"] == chosen["maxHealth"]
    assert chosen["maxHealth"] > 0


def test_damage_floor_follows_the_verdict() -> None:
    event = Event()
    assert damage_floor(event) == 0

    event.event_success = True
    assert damage_floor(event) == 0

    event.event_success = False
    assert damage_floor(event) == FAILURE_DAMAGE_FLOOR

    event.roll = RollResult(die=1, modifier=0, total=1, dc=10, success=False, critical=True)
    assert damage_floor(event) == CRITICAL_FAILURE_DAMAGE_FLOOR
    assert FAILURE_DAMAGE_FLOOR < CRITICAL_FAILURE_DAMAGE_FLOOR <= MAX_DAMAGE_PER_EVENT


def test_success_never_costs_health(game_service: GameService, fake_model: FakeModel) -> None:
    fake_model.damage = MAX_DAMAGE_PER_EVENT
    game = _ready_game(game_service)
    game.rng_seed = _seed_for_verdict(game_service, game, "success")
    before = game.player.health
    assert before is not None

    snapshot = game_service.snapshot(game_service.make_choice(game.game_id, "Cross the bridge"))

    assert snapshot["lastOutcomeSuccess"] is True
    assert game.player.health == before
    assert game.current_event is not None
    assert game.current_event.damage == 0
    assert snapshot["lastDamage"] == 0


def test_apply_event_damage_enforces_the_floor(game_service: GameService) -> None:
    game = _ready_game(game_service)

    failure = Event()
    failure.event_success = False
    failure.damage = 0
    assert game.apply_event_damage(failure) == FAILURE_DAMAGE_FLOOR
    assert failure.damage == FAILURE_DAMAGE_FLOOR

    critical = Event()
    critical.event_success = False
    critical.damage = 0
    critical.roll = RollResult(die=1, modifier=0, total=1, dc=10, success=False, critical=True)
    assert game.apply_event_damage(critical) == CRITICAL_FAILURE_DAMAGE_FLOOR

    success = Event()
    success.event_success = True
    success.damage = MAX_DAMAGE_PER_EVENT
    assert game.apply_event_damage(success) == 0
    assert success.damage == 0


def test_plain_failure_costs_the_floor_whatever_the_model_proposes(
    game_service: GameService, fake_model: FakeModel
) -> None:
    fake_model.damage = 0
    game = _ready_game(game_service)
    game.rng_seed = _seed_for_verdict(game_service, game, "failure")
    before = game.player.health
    assert before is not None

    snapshot = game_service.snapshot(game_service.make_choice(game.game_id, "Cross the bridge"))

    assert game.current_event is not None
    assert game.current_event.roll is not None
    assert game.current_event.roll.verdict == "failure"
    assert before - game.player.health == FAILURE_DAMAGE_FLOOR
    assert snapshot["lastDamage"] == FAILURE_DAMAGE_FLOOR


def test_critical_failure_costs_more_than_a_plain_failure(
    game_service: GameService, fake_model: FakeModel
) -> None:
    fake_model.damage = 0
    game = _ready_game(game_service)
    game.rng_seed = _seed_for_verdict(game_service, game, "critical failure")
    before = game.player.health
    assert before is not None

    snapshot = game_service.snapshot(game_service.make_choice(game.game_id, "Cross the bridge"))

    assert game.current_event is not None
    assert game.current_event.roll is not None
    assert game.current_event.roll.verdict == "critical failure"
    taken = before - game.player.health
    assert taken > FAILURE_DAMAGE_FLOOR
    assert taken <= MAX_DAMAGE_PER_EVENT
    assert snapshot["lastDamage"] == taken


def test_a_higher_proposal_still_fits_the_per_event_cap(
    game_service: GameService, fake_model: FakeModel
) -> None:
    fake_model.damage = 99
    game = _ready_game(game_service)
    game.rng_seed = _seed_for_verdict(game_service, game, "failure")
    before = game.player.health
    assert before is not None

    game_service.make_choice(game.game_id, "Cross the bridge")

    assert game.current_event is not None
    assert before - game.player.health == MAX_DAMAGE_PER_EVENT
    assert game.current_event.damage == MAX_DAMAGE_PER_EVENT


def test_critical_failure_cannot_kill_a_full_health_hero(
    game_service: GameService, fake_model: FakeModel
) -> None:
    fake_model.damage = MAX_DAMAGE_PER_EVENT
    game = _ready_game(game_service)
    game.rng_seed = _seed_for_verdict(game_service, game, "critical failure")
    assert game.player.health == game.max_health

    game_service.make_choice(game.game_id, "Cross the bridge")

    assert game.player.health is not None
    assert game.player.health >= 1
    assert game.is_game_over is False


def test_damage_is_applied_before_defeat_is_decided(
    game_service: GameService, fake_model: FakeModel
) -> None:
    fake_model.damage = 0
    game = _ready_game(game_service)
    game.rng_seed = _seed_for_verdict(game_service, game, "failure")
    game.player.health = 1
    game_service.repository.save_game(game)

    snapshot = game_service.snapshot(game_service.make_choice(game.game_id, "Cross the bridge"))

    assert game.player.health == 0
    assert game.current_event is not None
    assert game.current_event.damage == FAILURE_DAMAGE_FLOOR
    assert game.is_game_over is True
    assert snapshot["isGameOver"] is True
    assert snapshot["lastDamage"] == FAILURE_DAMAGE_FLOOR


def test_snapshot_reports_no_damage_before_a_choice(
    game_service: GameService,
) -> None:
    game = _ready_game(game_service)

    assert game_service.snapshot(game)["lastDamage"] is None


def test_next_encounter_prompt_carries_the_previous_action(
    game_service: GameService, fake_model: FakeModel
) -> None:
    game = _ready_game(game_service)
    game.rng_seed = _seed_for_verdict(game_service, game, "success")
    game_service.make_choice(game.game_id, "Cross the bridge")

    game_service.next_floor(game.game_id)

    prompt = fake_model.calls[-1]
    assert "Recent events:" in prompt
    assert "Player action:" in prompt
    assert "Cross the bridge" in prompt


def test_resolution_prompt_carries_the_previous_action(
    game_service: GameService, fake_model: FakeModel
) -> None:
    game = _ready_game(game_service)
    game.rng_seed = _seed_for_verdict(game_service, game, "success")
    game_service.make_choice(game.game_id, "Cross the bridge")
    game_service.next_floor(game.game_id)
    fake_model.calls.clear()

    game_service.make_choice(game.game_id, "Call across the water")

    prompt = fake_model.calls[-1]
    assert "Recent events:" in prompt
    assert "Cross the bridge" in prompt
    # The current encounter is not repeated in its own history block.
    assert "Call across the water" in prompt
    assert prompt.count("<player_action>") == 2
