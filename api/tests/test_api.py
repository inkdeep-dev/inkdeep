from collections.abc import Iterator
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from api.dependencies import get_game_service
from api.main import app
from game.core import MAX_DAMAGE_PER_EVENT
from game.randomness import RollResult
from game.service import GameService


@pytest.fixture
def client(game_service: GameService) -> Iterator[TestClient]:
    app.dependency_overrides[get_game_service] = lambda: game_service
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_adventure_api_flow(client: TestClient) -> None:
    response = client.post("/api/games", json={"mode": "fun", "heroName": "Bo"})
    assert response.status_code == 201
    body = response.json()
    assert body["heroName"] == "Bo"
    assert body["mode"] == "fun"
    # The dungeon premise is fixed, so there is nothing to choose at setup.
    assert body["scenarios"] == []
    assert body["scenarioDescription"]
    assert len(body["characters"]) == 3
    game_id = body["uuid"]

    response = client.post(f"/api/games/{game_id}/select-character",
        json={"index": 0, "optionSetId": body["characterOptionSetId"]},)
    assert response.status_code == 200
    body = response.json()
    assert body["adventureText"] == "A rusted bridge groans above a bottomless chasm."
    assert body["encounterType"] == "combat"
    assert len(body["options"]) == 3
    assert body["encounterResolved"] is False
    assert body["lastDamage"] is None
    health_before = body["health"]

    response = client.post(f"/api/games/{game_id}/choice", json={"choice": "Cross carefully"})
    assert response.status_code == 200
    body = response.json()
    assert body["encounterResolved"] is True
    assert body["lastChoice"] == "Cross carefully"
    assert body["lastOutcome"]
    roll = body["lastRoll"]
    assert 1 <= roll["die"] <= 20
    # The drawn encounter rarity can raise the difficulty above the model's hint.
    assert roll["dc"] == body["difficulty"]
    # The dice, not the model, decide the result.
    assert roll["success"] is body["lastOutcomeSuccess"]
    assert roll["total"] == roll["die"] + roll["modifier"]
    # A setback costs health; the snapshot reports the amount the service applied.
    if body["lastOutcomeSuccess"]:
        assert body["lastDamage"] == 0
        assert body["health"] == health_before
    else:
        assert 1 <= body["lastDamage"] <= MAX_DAMAGE_PER_EVENT
        assert body["health"] == health_before - body["lastDamage"]

    response = client.post(f"/api/games/{game_id}/next-floor")
    assert response.status_code == 200
    assert response.json()["currentFloor"] == 2


def test_reroll_check_route(
    client: TestClient, game_service: GameService
) -> None:
    body = client.post("/api/games", json={"heroName": "Mira"}).json()
    game_id = body["uuid"]
    selected = client.post(
        f"/api/games/{game_id}/select-character",
        json={"index": 0, "optionSetId": body["characterOptionSetId"]},
    )
    assert selected.status_code == 200
    assert selected.json()["canReroll"] is False

    game = game_service.get_game(UUID(game_id))
    with patch.object(
        game,
        "action_roll",
        return_value=RollResult(
            die=2, modifier=0, total=2, dc=20, success=False, critical=False
        ),
    ):
        failed = client.post(
            f"/api/games/{game_id}/choice", json={"choice": "Cross carefully"}
        )
    assert failed.status_code == 200
    assert failed.json()["canReroll"] is True
    assert failed.json()["currentRerolls"] == 0

    with patch.object(
        game,
        "action_roll",
        return_value=RollResult(
            die=20, modifier=0, total=20, dc=20, success=True, critical=True
        ),
    ):
        rerolled = client.post(f"/api/games/{game_id}/reroll-check")
    assert rerolled.status_code == 200
    payload = rerolled.json()
    assert payload["currentRerolls"] == 1
    assert payload["canReroll"] is False
    assert payload["rerolledFrom"]["die"] == 2
    assert payload["lastRoll"]["die"] == 20

    assert client.post(f"/api/games/{game_id}/reroll-check").status_code == 409
    # The retired hero-reroll route keeps answering 409.
    assert client.post(f"/api/games/{game_id}/reroll-characters").status_code == 409


def test_get_game_returns_current_state(client: TestClient) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    response = client.get(f"/api/games/{created['uuid']}")
    assert response.status_code == 200
    assert response.json()["uuid"] == created["uuid"]


def test_missing_game_returns_404(client: TestClient) -> None:
    response = client.get(f"/api/games/{uuid4()}")
    assert response.status_code == 404


def test_invalid_action_returns_409(client: TestClient) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    response = client.post(
        f"/api/games/{created['uuid']}/choice",
        json={"choice": "Look around"},
    )
    assert response.status_code == 409


def test_invalid_request_returns_422(client: TestClient) -> None:
    response = client.post("/api/games", json={"heroName": "   "})
    assert response.status_code == 422


def test_api_rejects_stale_option_set(client: TestClient) -> None:
    body = client.post("/api/games", json={"heroName": "Mira"}).json()
    game_id = body["uuid"]
    displayed = body["characterOptionSetId"]
    selected = client.post(
        f"/api/games/{game_id}/select-character",
        json={"index": 0, "optionSetId": displayed},
    )
    assert selected.status_code == 200
    assert selected.json()["characters"] == []
    response = client.post(
        f"/api/games/{game_id}/select-character",
        json={"index": 0, "optionSetId": displayed},
    )
    assert response.status_code == 409
    assert client.get(f"/api/games/{game_id}").json() == selected.json()
    assert client.post(
        f"/api/games/{game_id}/select-character", json={"index": 0}
    ).status_code == 422


@pytest.mark.parametrize("path", ["select-scenario", "reroll-scenarios"])
def test_scenario_routes_report_a_fixed_dungeon(
    client: TestClient, path: str
) -> None:
    body = client.post("/api/games", json={"heroName": "Mira"}).json()
    game_id = body["uuid"]
    response = client.post(
        f"/api/games/{game_id}/{path}",
        json={"index": 0, "optionSetId": body["scenarioOptionSetId"]},
    )
    assert response.status_code == 409
