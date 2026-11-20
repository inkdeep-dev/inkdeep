import uuid

import pytest
from fastapi.testclient import TestClient

from api.dependencies import get_game_service
from api.main import app
from db.snapshot import game_from_dict, game_to_dict
from game.core import Game, Item, Player
from game.service import GameService


@pytest.fixture
def client(game_service: GameService):
    app.dependency_overrides[get_game_service] = lambda: game_service
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_item_defaults() -> None:
    item = Item(name="Rope")
    assert item.description == ""
    assert item.rarity == "common"
    assert item.kind == "treasure"
    assert isinstance(item.item_id, uuid.UUID)


def test_item_coerces_rarity_and_kind() -> None:
    item = Item(name="Charm", rarity=" Legendary ", kind="WEAPON")
    assert item.rarity == "legendary"
    assert item.kind == "weapon"

    fallback = Item(name="Oddity", rarity="mythic", kind="spaceship")
    assert fallback.rarity == "common"
    assert fallback.kind == "treasure"


def test_item_requires_a_name() -> None:
    with pytest.raises(ValueError):
        Item(name="   ")


def test_player_inventory_helpers() -> None:
    player = Player(player_name="Mira")
    rope = player.add_item(Item(name="Old Rope", description="Frayed but strong."))

    assert player.inventory == [rope]
    assert player.find_item(str(rope.item_id)) is rope
    assert player.find_item("old rope") is rope
    assert player.find_item("OLD ROPE") is rope
    assert player.find_item("Lantern") is None
    assert player.find_item("") is None
    assert player.has_item("Old Rope") is True
    assert player.has_item("Lantern") is False


def test_snapshot_and_round_trip_include_items() -> None:
    game = Game(player=Player(player_name="Mira"))
    item = game.player.add_item(
        Item(name="Sunstone", description="Warm to the touch.", rarity="rare", kind="treasure")
    )

    payload = game_to_dict(game)
    restored = game_from_dict(payload)

    assert payload["game"]["player"]["inventory"][0]["id"] == str(item.item_id)
    assert len(restored.player.inventory) == 1
    restored_item = restored.player.inventory[0]
    assert restored_item.item_id == item.item_id
    assert restored_item.name == "Sunstone"
    assert restored_item.description == "Warm to the touch."
    assert restored_item.rarity == "rare"
    assert restored_item.kind == "treasure"


def test_old_snapshot_without_inventory_defaults_to_empty() -> None:
    payload = game_to_dict(Game(player=Player(player_name="Mira")))
    del payload["game"]["player"]["inventory"]

    restored = game_from_dict(payload)

    assert restored.player.inventory == []


def test_snapshot_item_payload_uses_api_shape(game_service: GameService) -> None:
    game = game_service.create_game("fantasy", "Mira")
    assert game_service.snapshot(game)["items"] == []

    game = game_service.get_game(game.game_id)
    game.player.add_item(
        Item(name="Brass Key", description="Opens the river gate.", rarity="uncommon", kind="tool")
    )

    items = game_service.snapshot(game)["items"]

    assert items == [
        {
            "id": str(game.player.inventory[0].item_id),
            "name": "Brass Key",
            "description": "Opens the river gate.",
            "rarity": "uncommon",
            "kind": "tool",
        }
    ]


def test_api_returns_items(client: TestClient, game_service: GameService) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    game = game_service.get_game(uuid.UUID(created["uuid"]))
    game.player.add_item(Item(name="Lantern", description="Still burning."))

    response = client.get(f"/api/games/{created['uuid']}")

    assert response.status_code == 200
    body = response.json()
    assert body["items"] == [
        {
            "id": str(game.player.inventory[0].item_id),
            "name": "Lantern",
            "description": "Still burning.",
            "rarity": "common",
            "kind": "treasure",
        }
    ]


def test_api_returns_empty_items_for_new_games(client: TestClient) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    assert created["items"] == []
