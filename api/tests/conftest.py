import pytest

from agent.dungeon_master import DungeonMaster, reset_recent_content
from agent.fake import FakeModel
from agent.provider_quota import reset_provider_quota
from api.main import app
from db.repository import InMemoryRepository
from game.rate_limit import RateLimitConfig, RateLimiter
from game.service import GameService


@pytest.fixture(autouse=True)
def clear_provider_quota():
    reset_provider_quota()
    yield
    reset_provider_quota()


@pytest.fixture(autouse=True)
def clear_recent_content():
    reset_recent_content()
    yield
    reset_recent_content()


@pytest.fixture(autouse=True)
def disable_rate_limiting():
    previous = app.state.rate_limiter
    app.state.rate_limiter = RateLimiter(RateLimitConfig(enabled=False))
    try:
        yield
    finally:
        app.state.rate_limiter = previous


@pytest.fixture
def fake_model() -> FakeModel:
    return FakeModel()


@pytest.fixture
def game_service(fake_model: FakeModel) -> GameService:
    return GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(fake_model),
        max_floors=2,
        max_rerolls=1,
        # Match the e2e seed, whose first two floors are non-riddle cues so the
        # fake's floor-one bridge stays stable for older assertions.
        rng_seed=160,
    )
