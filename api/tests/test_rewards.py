import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from api.dependencies import get_game_service
from api.main import app
from db.snapshot import game_from_dict, game_to_dict
from game.core import (
    MAX_REWARD_COINS,
    MAX_REWARD_TOKENS,
    Game,
    Player,
    clamp_reward,
)
from game.service import GameService


@pytest.fixture
def client(game_service: GameService):
    app.dependency_overrides[get_game_service] = lambda: game_service
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_new_game_starts_with_no_coins(game_service: GameService) -> None:
    game = game_service.create_game("fantasy", "Mira")

    assert game.player.coins == 0
    assert game_service.snapshot(game)["coins"] == 0


def test_claim_reward_credits_the_player(game_service: GameService) -> None:
    game = game_service.create_game("fantasy", "Mira")

    credited = game.claim_reward("token-one", 7)

    assert credited == 7
    assert game.player.coins == 7
    assert game_service.snapshot(game)["coins"] == 7


def test_claim_reward_is_idempotent_per_token(game_service: GameService) -> None:
    game = game_service.create_game("fantasy", "Mira")

    assert game.claim_reward("token-one", 5) == 5
    assert game.claim_reward("token-one", 5) == 0
    assert game.player.coins == 5


def test_claim_reward_treats_tokens_exactly(game_service: GameService) -> None:
    game = game_service.create_game("fantasy", "Mira")

    assert game.claim_reward("token-one", 3) == 3
    assert game.claim_reward("token-two", 3) == 3
    # Whitespace is trimmed before the lookup.
    assert game.claim_reward("  token-one  ", 3) == 0
    assert game.player.coins == 6


def test_claim_reward_clamps_the_award(game_service: GameService) -> None:
    game = game_service.create_game("fantasy", "Mira")

    assert game.claim_reward("huge", 10_000) == MAX_REWARD_COINS
    assert game.player.coins == MAX_REWARD_COINS
    assert game.claim_reward("negative", -12) == 0
    assert game.player.coins == MAX_REWARD_COINS


def test_claim_reward_ignores_blank_tokens(game_service: GameService) -> None:
    game = game_service.create_game("fantasy", "Mira")

    assert game.claim_reward("   ", 4) == 0
    assert game.player.coins == 0


def test_claim_reward_keeps_only_recent_tokens(game_service: GameService) -> None:
    game = game_service.create_game("fantasy", "Mira")

    for index in range(MAX_REWARD_TOKENS + 5):
        assert game.claim_reward(f"token-{index}", 1) == 1

    assert len(game.reward_tokens) == MAX_REWARD_TOKENS
    assert game.reward_tokens[-1] == f"token-{MAX_REWARD_TOKENS + 4}"
    # An evicted token can be claimed again; in-flight retries stay covered.
    assert game.claim_reward("token-0", 1) == 1


def test_clamp_reward_handles_odd_values() -> None:
    assert clamp_reward(0) == 0
    assert clamp_reward(3) == 3
    assert clamp_reward("4") == 4
    assert clamp_reward(-1) == 0
    assert clamp_reward(None) == 0
    assert clamp_reward(True) == 0
    assert clamp_reward(MAX_REWARD_COINS + 1) == MAX_REWARD_COINS


def test_coins_survive_a_snapshot_round_trip(game_service: GameService) -> None:
    game = game_service.create_game("fantasy", "Mira")
    game.claim_reward("token-one", 9)

    restored = game_from_dict(json.loads(json.dumps(game_to_dict(game))))

    assert restored.player.coins == 9
    assert restored.reward_tokens == ["token-one"]
    # The token survives, so a retry after a reload still earns nothing.
    assert restored.claim_reward("token-one", 9) == 0
    assert restored.player.coins == 9


def test_legacy_snapshot_without_coins_loads() -> None:
    payload = game_to_dict(Game(player=Player(player_name="Mira")))
    del payload["game"]["player"]["coins"]
    del payload["game"]["reward_tokens"]

    restored = game_from_dict(payload)

    assert restored.player.coins == 0
    assert restored.reward_tokens == []


def test_reward_endpoint_credits_coins(client: TestClient) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    assert created["coins"] == 0

    response = client.post(
        f"/api/games/{created['uuid']}/reward",
        json={"token": "wait-1", "coins": 4},
    )

    assert response.status_code == 200
    assert response.json()["coins"] == 4


def test_reward_endpoint_credits_once(client: TestClient) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    body = {"token": "wait-1", "coins": 6}

    first = client.post(f"/api/games/{created['uuid']}/reward", json=body)
    second = client.post(f"/api/games/{created['uuid']}/reward", json=body)

    assert first.json()["coins"] == 6
    assert second.status_code == 200
    assert second.json()["coins"] == 6


def test_reward_endpoint_clamps_large_claims(client: TestClient) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()

    response = client.post(
        f"/api/games/{created['uuid']}/reward",
        json={"token": "wait-1", "coins": 9999},
    )

    assert response.status_code == 200
    assert response.json()["coins"] == MAX_REWARD_COINS


def test_reward_endpoint_rejects_negative_coins(client: TestClient) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()

    response = client.post(
        f"/api/games/{created['uuid']}/reward",
        json={"token": "wait-1", "coins": -5},
    )

    assert response.status_code == 422


def test_reward_endpoint_rejects_missing_token(client: TestClient) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()

    response = client.post(
        f"/api/games/{created['uuid']}/reward",
        json={"coins": 3},
    )

    assert response.status_code == 422


def test_reward_endpoint_returns_404_for_unknown_game(client: TestClient) -> None:
    response = client.post(
        f"/api/games/{uuid4()}/reward",
        json={"token": "wait-1", "coins": 3},
    )

    assert response.status_code == 404


def test_reward_endpoint_persists_the_balance(client: TestClient) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    client.post(
        f"/api/games/{created['uuid']}/reward",
        json={"token": "wait-1", "coins": 8},
    )

    response = client.get(f"/api/games/{created['uuid']}")

    assert response.json()["coins"] == 8
