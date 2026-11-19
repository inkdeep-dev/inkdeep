import json

import pytest

from agent.clients import ModelClient
from agent.dungeon_master import DungeonMaster
from api.main import app
from db.repository import InMemoryRepository
from game.rate_limit import RateLimitConfig, RateLimiter
from game.service import GameService


class FakeModel(ModelClient):
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.success = True

    def get_response(self, prompt: str) -> str:
        self.calls.append(prompt)
        lowered = prompt.lower()

        if "three distinct scenario options" in lowered:
            return json.dumps(
                [
                    "A silent monastery above the clouds.",
                    "A drowned city beneath a red moon.",
                    "A moving fortress in the desert.",
                ]
            )
        if "three distinct hero character options" in lowered:
            return json.dumps(
                [
                    "A patient archivist who reads locked books.",
                    "A retired duelist with a borrowed sword.",
                    "A cheerful smuggler with a haunted map.",
                ]
            )
        if "create the next encounter" in lowered:
            return json.dumps(
                {
                    "description": "A rusted bridge groans above a bottomless chasm.",
                    "type": "combat",
                    "options": ["Cross carefully", "Cut the ropes", "Call out"],
                }
            )
        if "resolve the player's action" in lowered:
            return json.dumps(
                {
                    "success": self.success,
                    "outcome": "The bridge holds, but something answers from below.",
                }
            )
        if "epilogue" in lowered:
            return "The hero returns changed, and the road behind is quiet."
        raise AssertionError(f"Unexpected prompt: {prompt}")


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
    )
