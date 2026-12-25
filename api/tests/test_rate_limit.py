import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from agent.clients import ModelRateLimitError
from agent.dungeon_master import DungeonMaster
from agent.fake import FakeModel
from agent.provider_quota import record_provider_headers
from api.dependencies import get_game_service
from api.main import app
from db.repository import InMemoryRepository
from game.rate_limit import (
    DAILY_RETRY_MESSAGE,
    DAILY_TOKEN_RETRY_MESSAGE,
    GAME_CREATION_RETRY_MESSAGE,
    GAME_RETRY_MESSAGE,
    IP_DAILY_RETRY_MESSAGE,
    MINUTE_RETRY_MESSAGE,
    RateLimitConfig,
    RateLimiter,
    RateLimitExceeded,
    current_game_id,
    estimated_calls_per_run,
    rate_limit_byok,
    rate_limit_identity,
    rate_limiter,
    record_model_tokens,
    reserve_game_creation,
    reserve_model_call,
)
from game.service import GameService, GameStateError


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_estimated_calls_per_run_covers_a_free_text_floor() -> None:
    # Encounter, assessment, resolution per floor, plus the first encounter.
    assert estimated_calls_per_run(10) == 31
    assert estimated_calls_per_run(15) == 46
    assert estimated_calls_per_run(0) == 1


def test_one_demo_run_fits_the_per_ip_budget() -> None:
    """A full 10-floor free-text run must fit the demo's per-IP daily cap (#168)."""

    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=0, calls_per_game=60, daily_calls_per_ip=40)
    )
    model = FakeModel()
    service = GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(model),
        max_floors=10,
        max_rerolls=0,
        rng_seed=7,
    )
    limiter_ctx = rate_limiter.set(limiter)
    identity_ctx = rate_limit_identity.set("ip:demo")
    try:
        game = service.create_game("fantasy", "Mira")
        game = service.select_character(
            game.game_id, 0, service.snapshot(game)["characterOptionSetId"]
        )
        while not game.is_game_complete and not game.is_game_over:
            game = service.make_choice(
                game.game_id, "I check the scene for a hidden mechanism"
            )
            if game.is_game_complete or game.is_game_over:
                break
            game = service.next_floor(game.game_id)
    finally:
        rate_limit_identity.reset(identity_ctx)
        rate_limiter.reset(limiter_ctx)

    assert game.is_game_complete
    assert game.current_floor == service.max_floors
    assert len(model.calls) == estimated_calls_per_run(service.max_floors)


def test_disabled_limiter_allows_every_call() -> None:
    limiter = RateLimiter(RateLimitConfig(enabled=False, calls_per_minute=0))

    for _ in range(100):
        limiter.reserve("ip:a", "game-1")
        limiter.reserve_game_creation("ip:a")


def test_minute_window_resets_after_sixty_seconds() -> None:
    clock = Clock()
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=2, calls_per_game=0), clock=clock
    )

    limiter.reserve("ip:a")
    clock.now = 10
    limiter.reserve("ip:a")
    clock.now = 20

    with pytest.raises(RateLimitExceeded, match="Too many model requests") as exc:
        limiter.reserve("ip:a")
    assert exc.value.retry_after == 40

    clock.now = 60
    limiter.reserve("ip:a")


def test_identities_have_independent_minute_windows() -> None:
    clock = Clock()
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=1, calls_per_game=0), clock=clock
    )

    limiter.reserve("ip:a")
    with pytest.raises(RateLimitExceeded):
        limiter.reserve("ip:a")
    limiter.reserve("ip:b")


def test_game_limit_is_per_game() -> None:
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=0, calls_per_game=1)
    )

    limiter.reserve("ip:a", "game-1")
    with pytest.raises(RateLimitExceeded, match="model-call limit") as exc:
        limiter.reserve("ip:a", "game-1")
    assert exc.value.retry_after == 60
    limiter.reserve("ip:a", "game-2")


def test_daily_limit_resets_at_utc_midnight() -> None:
    clock = Clock()
    limiter = RateLimiter(
        RateLimitConfig(
            calls_per_minute=0, calls_per_game=0, daily_calls=1
        ),
        clock=clock,
    )

    limiter.reserve("ip:a")
    with pytest.raises(RateLimitExceeded, match="daily model-call budget") as exc:
        limiter.reserve("ip:b")
    assert exc.value.retry_after == 24 * 60 * 60

    clock.now = 24 * 60 * 60
    limiter.reserve("ip:b")


def test_per_ip_daily_limit_is_isolated_and_resets() -> None:
    clock = Clock()
    limiter = RateLimiter(
        RateLimitConfig(
            calls_per_minute=0,
            calls_per_game=0,
            daily_calls_per_ip=1,
        ),
        clock=clock,
    )

    limiter.reserve("ip:a")
    with pytest.raises(RateLimitExceeded, match=IP_DAILY_RETRY_MESSAGE) as exc:
        limiter.reserve("ip:a")
    assert exc.value.scope == "daily-ip"
    limiter.reserve("ip:b")

    clock.now = 24 * 60 * 60
    limiter.reserve("ip:a")


def test_denied_minute_limit_does_not_charge_daily_budget() -> None:
    clock = Clock()
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=1, calls_per_game=0, daily_calls=2),
        clock=clock,
    )

    limiter.reserve("ip:a")
    with pytest.raises(RateLimitExceeded, match="Too many model requests") as exc:
        limiter.reserve("ip:a")
    assert exc.value.scope == "minute"

    clock.now = 60
    limiter.reserve("ip:a")
    clock.now = 120
    with pytest.raises(RateLimitExceeded, match="daily model-call budget"):
        limiter.reserve("ip:a")


def test_byok_still_respects_the_per_game_cap() -> None:
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=0, calls_per_game=1)
    )

    limiter.reserve("ip:a", "game-1", byok=True)
    with pytest.raises(RateLimitExceeded, match=GAME_RETRY_MESSAGE) as exc:
        limiter.reserve("ip:a", "game-1", byok=True)
    assert exc.value.scope == "game"


def test_byok_skips_shared_daily_budgets() -> None:
    clock = Clock()
    limiter = RateLimiter(
        RateLimitConfig(
            calls_per_minute=1,
            calls_per_game=1,
            daily_calls=1,
            daily_calls_per_ip=1,
        ),
        clock=clock,
    )

    limiter.reserve("ip:a", "game-1", byok=True)
    # The BYOK day bucket is separate from the shared per-IP day bucket and
    # enforces the same configured cap; it stops BYOK from being unthrottled.
    with pytest.raises(RateLimitExceeded, match="own key") as exc:
        limiter.reserve("ip:a", "game-2", byok=True)
    assert exc.value.scope == "daily-ip-byok"
    assert limiter.budget().used == 0

    clock.now = 60
    limiter.reserve("ip:a", "game-3")
    assert limiter.budget().used == 1
    with pytest.raises(RateLimitExceeded, match="daily model-call budget"):
        limiter.reserve("ip:a", "game-4")


def test_game_creation_limit_is_per_ip_and_resets() -> None:
    clock = Clock()
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=0, games_per_hour=1), clock=clock
    )

    limiter.reserve_game_creation("ip:a")
    with pytest.raises(RateLimitExceeded, match=GAME_CREATION_RETRY_MESSAGE) as exc:
        limiter.reserve_game_creation("ip:a")
    assert exc.value.retry_after == 60 * 60
    limiter.reserve_game_creation("ip:b")

    clock.now = 60 * 60
    limiter.reserve_game_creation("ip:a")


def test_budget_status_reports_used_and_remaining() -> None:
    clock = Clock()
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=0, calls_per_game=0, daily_calls=5),
        clock=clock,
    )

    limiter.reserve("ip:a")
    limiter.reserve("ip:a")
    status = limiter.budget()

    assert status.enabled is True
    assert status.limit == 5
    assert status.used == 2
    assert status.remaining == 3
    assert status.resets_at == 24 * 60 * 60

    clock.now = 24 * 60 * 60
    assert limiter.budget().used == 0
    assert limiter.budget().remaining == 5


def test_budget_status_is_disabled_without_a_daily_cap() -> None:
    limiter = RateLimiter(RateLimitConfig(calls_per_minute=0, calls_per_game=0))

    status = limiter.budget()

    assert status.enabled is False
    assert status.limit == 0
    assert status.used == 0
    assert status.remaining is None


def test_token_budget_tracks_usage_and_resets() -> None:
    clock = Clock()
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=0, calls_per_game=0, daily_tokens=1000),
        clock=clock,
    )

    limiter.record_tokens(250)
    status = limiter.token_budget()

    assert status.enabled is True
    assert status.limit == 1000
    assert status.used == 250
    assert status.remaining == 750

    clock.now = 24 * 60 * 60
    assert limiter.token_budget().used == 0
    assert limiter.token_budget().remaining == 1000


def test_token_budget_blocks_calls_after_exhaustion() -> None:
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=0, calls_per_game=0, daily_tokens=100)
    )

    limiter.reserve("ip:a")
    limiter.record_tokens(100)

    with pytest.raises(RateLimitExceeded, match="token budget") as exc:
        limiter.reserve("ip:a")
    assert exc.value.scope == "daily-token"


def test_token_budget_skips_byok() -> None:
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=0, calls_per_game=0, daily_tokens=100)
    )

    limiter.reserve("ip:a", byok=True)
    limiter.record_tokens(100, byok=True)

    assert limiter.token_budget().used == 0
    limiter.reserve("ip:a")


def test_record_model_tokens_uses_context() -> None:
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=0, calls_per_game=0, daily_tokens=100)
    )
    limiter_ctx = rate_limiter.set(limiter)
    try:
        record_model_tokens(40)
        assert limiter.token_budget().used == 40
    finally:
        rate_limiter.reset(limiter_ctx)


def test_reserve_model_call_uses_context() -> None:
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=1, calls_per_game=0)
    )
    limiter_ctx = rate_limiter.set(limiter)
    identity_ctx = rate_limit_identity.set("ip:a")
    game_ctx = current_game_id.set("game-1")
    try:
        reserve_model_call()
        with pytest.raises(RateLimitExceeded, match=MINUTE_RETRY_MESSAGE):
            reserve_model_call()
    finally:
        current_game_id.reset(game_ctx)
        rate_limit_identity.reset(identity_ctx)
        rate_limiter.reset(limiter_ctx)


def test_reserve_model_call_respects_byok_context() -> None:
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=0, calls_per_game=0, daily_calls=1)
    )
    limiter_ctx = rate_limiter.set(limiter)
    identity_ctx = rate_limit_identity.set("ip:a")
    byok_ctx = rate_limit_byok.set(True)
    try:
        reserve_model_call()
        reserve_model_call()
        assert limiter.budget().used == 0

        rate_limit_byok.reset(byok_ctx)
        reserve_model_call()
        assert limiter.budget().used == 1
    finally:
        rate_limit_identity.reset(identity_ctx)
        rate_limiter.reset(limiter_ctx)


def test_reserve_game_creation_uses_context() -> None:
    limiter = RateLimiter(
        RateLimitConfig(calls_per_minute=0, games_per_hour=1)
    )
    limiter_ctx = rate_limiter.set(limiter)
    identity_ctx = rate_limit_identity.set("ip:a")
    try:
        reserve_game_creation()
        with pytest.raises(RateLimitExceeded, match=GAME_CREATION_RETRY_MESSAGE):
            reserve_game_creation()
    finally:
        rate_limit_identity.reset(identity_ctx)
        rate_limiter.reset(limiter_ctx)


def test_limiter_reads_settings_without_importing_settings_module() -> None:
    settings = SimpleNamespace(
        rate_limit_enabled=True,
        rate_limit_calls_per_minute=4,
        rate_limit_calls_per_game=8,
        rate_limit_daily_calls=16,
        rate_limit_daily_calls_per_ip=2,
        rate_limit_daily_tokens=32,
        rate_limit_games_per_hour=3,
    )

    limiter = RateLimiter.from_settings(settings)

    assert limiter.config == RateLimitConfig(
        enabled=True,
        calls_per_minute=4,
        calls_per_game=8,
        daily_calls=16,
        daily_calls_per_ip=2,
        daily_tokens=32,
        games_per_hour=3,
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
    assert second.headers["X-Rate-Limit-Scope"] == "minute"
    assert second.json()["detail"] == MINUTE_RETRY_MESSAGE


def test_api_session_header_rotation_does_not_bypass_ip_limit(
    client: TestClient,
) -> None:
    _set_limiter(RateLimitConfig(calls_per_minute=1, calls_per_game=0))

    first = _choose_hero(client, headers={"X-Session-ID": "session-a"})
    same = _choose_hero(client, headers={"X-Session-ID": "session-a"})
    rotated = _choose_hero(client, headers={"X-Session-ID": "session-b"})

    assert first.status_code == 200
    assert same.status_code == 429
    assert rotated.status_code == 429
    assert rotated.headers["Retry-After"] == "60"


def test_api_without_session_header_uses_ip(client: TestClient) -> None:
    _set_limiter(
        RateLimitConfig(calls_per_minute=1, calls_per_game=0, games_per_hour=0)
    )

    first = _choose_hero(client)
    second = _choose_hero(client, headers={"X-Session-ID": "rotated"})

    assert first.status_code == 200
    assert second.status_code == 429


def test_api_daily_budget_stops_model_calls(client: TestClient) -> None:
    _set_limiter(
        RateLimitConfig(
            calls_per_minute=0, calls_per_game=0, daily_calls=1, games_per_hour=0
        )
    )

    first = _choose_hero(client)
    second = _choose_hero(client)

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.headers["X-Rate-Limit-Scope"] == "daily"
    assert second.json()["detail"] == DAILY_RETRY_MESSAGE
    assert int(second.headers["Retry-After"]) >= 1


def test_api_game_creation_limit(client: TestClient) -> None:
    _set_limiter(
        RateLimitConfig(calls_per_minute=0, calls_per_game=0, games_per_hour=1)
    )

    first = client.post("/api/games", json={"heroName": "Mira"})
    second = client.post("/api/games", json={"heroName": "Mira"})

    assert first.status_code == 201
    assert second.status_code == 429
    assert second.headers["X-Rate-Limit-Scope"] == "game-creation"
    assert second.json()["detail"] == GAME_CREATION_RETRY_MESSAGE
    assert int(second.headers["Retry-After"]) >= 1


def test_api_budget_endpoint_reports_usage(client: TestClient) -> None:
    _set_limiter(
        RateLimitConfig(
            calls_per_minute=0, calls_per_game=0, daily_calls=5, games_per_hour=0
        )
    )

    response = client.get("/api/budget")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    body = response.json()
    assert body["enabled"] is True
    assert body["limit"] == 5
    assert body["used"] == 0
    assert body["remaining"] == 5
    assert body["resetsAt"] > 0

    assert _choose_hero(client).status_code == 200
    used = client.get("/api/budget").json()
    assert used["used"] == 1
    assert used["remaining"] == 4


def test_api_budget_endpoint_is_disabled_without_a_cap(client: TestClient) -> None:
    _set_limiter(RateLimitConfig(calls_per_minute=0, calls_per_game=0))

    body = client.get("/api/budget").json()

    assert body["enabled"] is False
    assert body["source"] == "server"
    assert body["limit"] == 0
    assert body["used"] == 0
    assert body["remaining"] is None
    assert body["provider"] is None


def test_api_budget_endpoint_reports_provider_only(client: TestClient) -> None:
    _set_limiter(RateLimitConfig(calls_per_minute=0, calls_per_game=0))
    record_provider_headers(
        {
            "x-ratelimit-remaining-requests": "12",
            "x-ratelimit-limit-requests": "1000",
            "x-ratelimit-reset-requests": "2m59s",
            "x-ratelimit-remaining-tokens": "150000",
        }
    )

    body = client.get("/api/budget").json()

    assert body["enabled"] is True
    assert body["source"] == "provider"
    assert body["limit"] == 0
    assert body["used"] == 0
    assert body["remaining"] == 12
    assert body["provider"] == {
        "remainingRequests": 12,
        "limitRequests": 1000,
        "resetRequests": "2m59s",
        "remainingTokens": 150000,
        # 12 requests cannot pay for one 15-floor run.
        "estimatedRuns": 0,
    }


def test_api_budget_endpoint_estimates_provider_runs(
    client: TestClient, monkeypatch
) -> None:
    _set_limiter(RateLimitConfig(calls_per_minute=0, calls_per_game=0))
    record_provider_headers({"x-ratelimit-remaining-requests": "70"})
    monkeypatch.setattr(
        "api.routes.get_settings",
        lambda: SimpleNamespace(model="openai", max_floors=10),
    )

    body = client.get("/api/budget").json()

    # 70 requests / 31 calls per 10-floor free-text run.
    assert body["provider"]["estimatedRuns"] == 2


def test_api_budget_endpoint_never_exceeds_provider_remaining(
    client: TestClient,
) -> None:
    _set_limiter(
        RateLimitConfig(
            calls_per_minute=0, calls_per_game=0, daily_calls=5, games_per_hour=0
        )
    )
    record_provider_headers({"x-ratelimit-remaining-requests": "2"})

    body = client.get("/api/budget").json()

    assert body["source"] == "both"
    assert body["limit"] == 5
    assert body["remaining"] == 2


def test_api_budget_endpoint_keeps_the_lower_server_remaining(
    client: TestClient,
) -> None:
    _set_limiter(
        RateLimitConfig(
            calls_per_minute=0, calls_per_game=0, daily_calls=5, games_per_hour=0
        )
    )
    assert _choose_hero(client).status_code == 200
    record_provider_headers({"x-ratelimit-remaining-requests": "40"})

    body = client.get("/api/budget").json()

    assert body["source"] == "both"
    assert body["remaining"] == 4


def test_api_budget_endpoint_reports_the_installation_counter(
    client: TestClient,
) -> None:
    _set_limiter(
        RateLimitConfig(
            calls_per_minute=0,
            calls_per_game=0,
            daily_calls=5,
            daily_calls_per_ip=1,
            games_per_hour=0,
        )
    )

    assert _choose_hero(client).status_code == 200
    # The same caller is over the per-IP cap, but the installation budget is
    # what the landing page reports and it still has room.
    limited = _choose_hero(client)
    assert limited.status_code == 429
    assert limited.headers["X-Rate-Limit-Scope"] == "daily-ip"

    body = client.get("/api/budget").json()

    assert body["enabled"] is True
    assert body["source"] == "server"
    assert body["limit"] == 5
    assert body["used"] == 1
    assert body["remaining"] == 4


def test_api_budget_endpoint_reports_token_budget(
    client: TestClient, monkeypatch
) -> None:
    _set_limiter(
        RateLimitConfig(
            calls_per_minute=0,
            calls_per_game=0,
            daily_tokens=120_000,
            games_per_hour=0,
        )
    )
    app.state.rate_limiter.record_tokens(25_000)

    body = client.get("/api/budget").json()

    assert body["enabled"] is True
    assert body["source"] == "server"
    # The token counter is a backstop; it carries no run estimate.
    assert body["tokens"] == {
        "enabled": True,
        "limit": 120_000,
        "used": 25_000,
        "remaining": 95_000,
    }


def test_api_budget_endpoint_is_enabled_by_tokens_alone(client: TestClient) -> None:
    _set_limiter(
        RateLimitConfig(
            calls_per_minute=0,
            calls_per_game=0,
            daily_tokens=50_000,
            games_per_hour=0,
        )
    )

    body = client.get("/api/budget").json()

    assert body["enabled"] is True
    assert body["limit"] == 0
    assert body["remaining"] is None
    assert body["tokens"]["remaining"] == 50_000


def test_api_token_budget_returns_daily_token_scope(client: TestClient) -> None:
    _set_limiter(
        RateLimitConfig(
            calls_per_minute=0,
            calls_per_game=0,
            daily_tokens=100,
            games_per_hour=0,
        )
    )
    app.state.rate_limiter.record_tokens(100)

    response = _choose_hero(client)

    assert response.status_code == 429
    assert response.headers["X-Rate-Limit-Scope"] == "daily-token"
    assert response.json()["detail"] == DAILY_TOKEN_RETRY_MESSAGE


def test_api_budget_endpoint_is_disabled_for_the_fake_model(
    client: TestClient, monkeypatch
) -> None:
    _set_limiter(
        RateLimitConfig(
            calls_per_minute=0,
            calls_per_game=0,
            daily_calls=5,
            daily_tokens=50_000,
            games_per_hour=0,
        )
    )
    monkeypatch.setattr(
        "api.routes.get_settings",
        lambda: SimpleNamespace(model="fake"),
    )

    body = client.get("/api/budget").json()

    assert body["enabled"] is False
    assert body["tokens"]["enabled"] is False
    assert body["configured"] is True
    assert body["capped"] is False
    assert body["byok"] == {"required": False, "accepted": False}


def _budget_settings(**overrides):
    values = {
        "model": "openai",
        "max_floors": 15,
        "openai_api_key": "synthetic-key",
        "google_api_key": None,
        "openai_base_url": "https://api.openai.com/v1",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_api_budget_reports_a_capped_shared_demo(
    client: TestClient, monkeypatch
) -> None:
    _set_limiter(
        RateLimitConfig(
            calls_per_minute=0, calls_per_game=0, daily_calls=5, games_per_hour=0
        )
    )
    monkeypatch.setattr(
        "api.routes.get_settings", lambda: _budget_settings()
    )

    body = client.get("/api/budget").json()

    assert body["configured"] is True
    assert body["capped"] is True
    assert body["byok"] == {"required": False, "accepted": True}
    assert body["enabled"] is True


def test_api_budget_reports_an_uncapped_shared_key(
    client: TestClient, monkeypatch
) -> None:
    _set_limiter(RateLimitConfig(calls_per_minute=0, calls_per_game=0))
    monkeypatch.setattr(
        "api.routes.get_settings", lambda: _budget_settings()
    )

    body = client.get("/api/budget").json()

    assert body["configured"] is True
    assert body["capped"] is False
    assert body["byok"] == {"required": False, "accepted": True}
    assert body["enabled"] is False


def test_api_budget_reports_a_server_without_a_key(
    client: TestClient, monkeypatch
) -> None:
    _set_limiter(RateLimitConfig(calls_per_minute=0, calls_per_game=0))
    monkeypatch.setattr(
        "api.routes.get_settings",
        lambda: _budget_settings(
            model="auto", openai_api_key=None, google_api_key=None
        ),
    )

    body = client.get("/api/budget").json()

    assert body["configured"] is False
    assert body["capped"] is False
    assert body["byok"] == {"required": True, "accepted": True}
    assert body["enabled"] is False


def test_api_budget_reports_a_local_model(
    client: TestClient, monkeypatch
) -> None:
    _set_limiter(RateLimitConfig(calls_per_minute=0, calls_per_game=0))
    monkeypatch.setattr(
        "api.routes.get_settings",
        lambda: _budget_settings(openai_base_url="http://localhost:11434/v1"),
    )

    body = client.get("/api/budget").json()

    assert body["configured"] is True
    assert body["capped"] is False
    assert body["byok"] == {"required": False, "accepted": False}
    assert body["enabled"] is False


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
    assert limited.headers["X-Rate-Limit-Scope"] == "game"
    assert limited.json()["detail"] == GAME_RETRY_MESSAGE
    assert int(limited.headers["Retry-After"]) >= 1


def test_api_provider_rate_limit_maps_to_429(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.setattr("agent.dungeon_master.wait_for_retry", lambda _: True)

    class LimitedModel(FakeModel):
        def get_response(self, prompt: str) -> str:
            raise ModelRateLimitError(
                "The model provider is rate limited. Try again later.", 17
            )

    service = GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(LimitedModel()),
        max_floors=2,
        max_rerolls=1,
    )
    previous_override = app.dependency_overrides[get_game_service]
    app.dependency_overrides[get_game_service] = lambda: service
    try:
        created = client.post("/api/games", json={"heroName": "Mira"}).json()
        response = client.post(
            f"/api/games/{created['uuid']}/select-character",
            json={"index": 0, "optionSetId": created["characterOptionSetId"]},
        )
    finally:
        app.dependency_overrides[get_game_service] = previous_override

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "17"
    assert response.headers["X-Rate-Limit-Scope"] == "provider"
    assert "rate limited" in response.json()["detail"]


def test_api_absorbs_short_transient_provider_rate_limit(
    client: TestClient, monkeypatch
) -> None:
    waits: list[float] = []
    monkeypatch.setattr(
        "agent.dungeon_master.wait_for_retry",
        lambda seconds: waits.append(seconds) or True,
    )

    class FlakyModel(FakeModel):
        failed = False

        def get_response(self, prompt: str) -> str:
            if not self.failed:
                self.failed = True
                raise ModelRateLimitError(
                    "The shared demo key is temporarily rate limited. "
                    "Try again shortly.",
                    7,
                )
            return super().get_response(prompt)

    service = GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(FlakyModel()),
        max_floors=2,
        max_rerolls=1,
    )
    previous_override = app.dependency_overrides[get_game_service]
    app.dependency_overrides[get_game_service] = lambda: service
    try:
        created = client.post("/api/games", json={"heroName": "Mira"}).json()
        response = client.post(
            f"/api/games/{created['uuid']}/select-character",
            json={"index": 0, "optionSetId": created["characterOptionSetId"]},
        )
    finally:
        app.dependency_overrides[get_game_service] = previous_override

    assert response.status_code == 200
    assert response.json()["currentFloor"] == 1
    assert waits == [7]


def test_api_provider_quota_reports_its_own_scope(client: TestClient) -> None:
    class QuotaLimitedModel(FakeModel):
        def get_response(self, prompt: str) -> str:
            raise ModelRateLimitError(
                "The shared demo key has reached its provider quota. "
                "Try again later, or use your own key.",
                9,
                scope="provider-quota",
            )

    service = GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(QuotaLimitedModel()),
        max_floors=2,
        max_rerolls=1,
    )
    previous_override = app.dependency_overrides[get_game_service]
    app.dependency_overrides[get_game_service] = lambda: service
    try:
        created = client.post("/api/games", json={"heroName": "Mira"}).json()
        response = client.post(
            f"/api/games/{created['uuid']}/select-character",
            json={"index": 0, "optionSetId": created["characterOptionSetId"]},
        )
    finally:
        app.dependency_overrides[get_game_service] = previous_override

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "9"
    assert response.headers["X-Rate-Limit-Scope"] == "provider-quota"
    assert "own key" in response.json()["detail"]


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
        rng_seed=160,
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
        rng_seed=160,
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
