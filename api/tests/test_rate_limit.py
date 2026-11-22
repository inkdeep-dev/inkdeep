import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from agent.dungeon_master import DungeonMaster
from api.dependencies import get_game_service
from api.main import app
from db.repository import InMemoryRepository
from game.rate_limit import (
    GAME_RETRY_MESSAGE,
    MINUTE_RETRY_MESSAGE,
    RateLimitConfig,
    RateLimiter,
    RateLimitExceeded,
    current_game_id,
    rate_limit_session,
    rate_limiter,
    reserve_model_call,
)
from game.service import GameService, GameStateError


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_disabled_limiter_allows_every_call() -> None:
    limiter = RateLimiter(RateLimitConfig(enabled=False, calls_per_minute=0))

    for _ in range(100):
        limiter.reserve("session:a", "game-1")


def test_minute_window_resets_after_sixty_seconds() -> None:
    clock = Clock()
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=2, calls_per_game=0), clock=clock
    )

    limiter.reserve("session:a")
    clock.now = 10
    limiter.reserve("session:a")
    clock.now = 20

    with pytest.raises(RateLimitExceeded, match="Too many model requests") as exc:
        limiter.reserve("session:a")
    assert exc.value.retry_after == 40

    clock.now = 60
    limiter.reserve("session:a")


def test_sessions_have_independent_minute_windows() -> None:
    clock = Clock()
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=1, calls_per_game=0), clock=clock
    )

    limiter.reserve("session:a")
    with pytest.raises(RateLimitExceeded):
        limiter.reserve("session:a")
    limiter.reserve("session:b")


def test_game_limit_is_per_game() -> None:
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=0, calls_per_game=1)
    )

    limiter.reserve("session:a", "game-1")
    with pytest.raises(RateLimitExceeded, match="model-call limit") as exc:
        limiter.reserve("session:a", "game-1")
    assert exc.value.retry_after == 60
    limiter.reserve("session:a", "game-2")


def test_daily_limit_resets_at_utc_midnight() -> None:
    clock = Clock()
    limiter = RateLimiter(
        RateLimitConfig(
            calls_per_minute=0, calls_per_game=0, daily_calls=1
        ),
        clock=clock,
    )

    limiter.reserve("session:a")
    with pytest.raises(RateLimitExceeded, match="daily model-call budget") as exc:
        limiter.reserve("session:b")
    assert exc.value.retry_after == 24 * 60 * 60

    clock.now = 24 * 60 * 60
    limiter.reserve("session:b")


def test_denied_minute_limit_does_not_charge_daily_budget() -> None:
    clock = Clock()
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=1, calls_per_game=0, daily_calls=2),
        clock=clock,
    )

    limiter.reserve("session:a")
    with pytest.raises(RateLimitExceeded, match="Too many model requests"):
        limiter.reserve("session:a")

    clock.now = 60
    limiter.reserve("session:a")
    clock.now = 120
    with pytest.raises(RateLimitExceeded, match="daily model-call budget"):
        limiter.reserve("session:a")


def test_reserve_model_call_uses_context() -> None:
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=1, calls_per_game=0)
    )
    limiter_token = rate_limiter.set(limiter)
    session_token = rate_limit_session.set("session:a")
    game_token = current_game_id.set("game-1")
    try:
        reserve_model_call()
        with pytest.raises(RateLimitExceeded, match=MINUTE_RETRY_MESSAGE):
            reserve_model_call()
    finally:
        current_game_id.reset(game_token)
        rate_limit_session.reset(session_token)
        rate_limiter.reset(limiter_token)


def test_limiter_reads_settings_without_importing_settings_module() -> None:
    settings = SimpleNamespace(
        rate_limit_enabled=True,
        rate_limit_calls_per_minute=4,
        rate_limit_calls_per_game=8,
        rate_limit_daily_calls=16,
    )

    limiter = RateLimiter.from_settings(settings)

    assert limiter.config == RateLimitConfig(
        enabled=True,
        calls_per_minute=4,
        calls_per_game=8,
        daily_calls=16,
    )


@pytest.fixture
def client(game_service: GameService):
    app.dependency_overrides[get_game_service] = lambda: game_service
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _set_limiter(config: RateLimitConfig) -> None:
    app.state.rate_limiter = RateLimiter(config)


def _choose_hero(client: TestClient, headers: dict | None = None):
    """Create a game (model-free now) and spend one model call on the hero."""
    created = client.post(
        "/api/games", json={"heroName": "Mira"}, headers=headers or {}
    ).json()
    return client.post(
        f"/api/games/{created['uuid']}/select-character",
        json={"index": 0, "optionSetId": created["characterOptionSetId"]},
        headers=headers or {},
    )


def test_api_returns_429_with_retry_after(client: TestClient) -> None:
    _set_limiter(RateLimitConfig(calls_per_minute=1, calls_per_game=0))

    first = _choose_hero(client)
    second = _choose_hero(client)

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.headers["Retry-After"] == "60"
    assert second.json()["detail"] == MINUTE_RETRY_MESSAGE


def test_api_sessions_are_isolated(client: TestClient) -> None:
    _set_limiter(RateLimitConfig(calls_per_minute=1, calls_per_game=0))

    first = _choose_hero(client, headers={"X-Session-ID": "session-a"})
    same = _choose_hero(client, headers={"X-Session-ID": "session-a"})
    other = _choose_hero(client, headers={"X-Session-ID": "session-b"})

    assert first.status_code == 200
    assert same.status_code == 429
    assert other.status_code == 200


def test_api_per_game_limit(client: TestClient) -> None:
    _set_limiter(RateLimitConfig(calls_per_minute=0, calls_per_game=1))

    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    game_id = created["uuid"]
    # Creating a game is free now, so the hero choice spends the game's budget.
    selected = client.post(
        f"/api/games/{game_id}/select-character",
        json={"index": 0, "optionSetId": created["characterOptionSetId"]},
    )
    assert selected.status_code == 200

    limited = client.post(
        f"/api/games/{game_id}/choice",
        json={"choice": "Cross carefully"},
    )

    assert limited.status_code == 429
    assert limited.json()["detail"] == GAME_RETRY_MESSAGE
    assert int(limited.headers["Retry-After"]) >= 1


def test_repair_attempts_count_against_the_limit(fake_model) -> None:
    class RepairingModel(type(fake_model)):
        repaired = False

        def get_response(self, prompt: str) -> str:
            if "create the next encounter" in prompt.lower() and not self.repaired:
                self.repaired = True
                self.calls.append(prompt)
                # Valid JSON, invalid event: the parser rejects a bare list
                # and the dungeon master asks the model to repair it.
                return "[null, null, null]"
            return super().get_response(prompt)

    model = RepairingModel()
    service = GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(model),
        max_floors=2,
        max_rerolls=1,
    )
    app.dependency_overrides[get_game_service] = lambda: service
    _set_limiter(RateLimitConfig(calls_per_minute=1, calls_per_game=0))
    try:
        with TestClient(app) as client:
            created = client.post("/api/games", json={"heroName": "Mira"}).json()
            response = client.post(
                f"/api/games/{created['uuid']}/select-character",
                json={"index": 0, "optionSetId": created["characterOptionSetId"]},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 429
    assert len(model.calls) == 1


def test_oversized_action_is_rejected_before_generation(
    client: TestClient, fake_model
) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    calls_before = len(fake_model.calls)

    response = client.post(
        f"/api/games/{created['uuid']}/choice",
        json={"choice": "x" * 501},
    )

    assert response.status_code == 422
    assert len(fake_model.calls) == calls_before


def test_service_action_length_limit_avoids_generation(fake_model) -> None:
    service = GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(fake_model),
        max_floors=2,
        max_rerolls=1,
        max_action_length=5,
    )
    game = service.create_game("fantasy", "Mira")
    service.select_character(
        game.game_id, 0, service.snapshot(game)["characterOptionSetId"]
    )
    calls_before = len(fake_model.calls)

    with pytest.raises(GameStateError, match="too long"):
        service.make_choice(game.game_id, "Cross carefully")

    assert len(fake_model.calls) == calls_before


def test_turn_limit_stops_further_choices(fake_model) -> None:
    service = GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(fake_model),
        max_floors=2,
        max_rerolls=1,
        max_turns=1,
    )
    game = service.create_game("fantasy", "Mira")
    game = service.select_character(
        game.game_id, 0, service.snapshot(game)["characterOptionSetId"]
    )
    service.make_choice(game.game_id, "Cross carefully")

    with pytest.raises(GameStateError, match="turn limit"):
        service.make_choice(game.game_id, "Cross carefully")

    assert service.get_game(game.game_id).turn_count == 1


def test_turn_count_survives_snapshot_round_trip() -> None:
    from db.snapshot import game_from_dict, game_to_dict
    from game.core import Game

    game = Game(turn_count=7)
    restored = game_from_dict(json.loads(json.dumps(game_to_dict(game))))

    assert restored.turn_count == 7
