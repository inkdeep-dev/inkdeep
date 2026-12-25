import uuid
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from agent.dungeon_master import DungeonMaster
from agent.fake import FakeModel
from api.dependencies import get_game_service
from api.main import app
from db.repository import InMemoryRepository
from db.snapshot import game_from_dict, game_to_dict
from game.core import Game, Item, ItemEffect, Player
from game.randomness import RollResult
from game.service import GameService, GameStateError, ItemNotFound
from game.shop import find_shop_item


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
            "usable": False,
            "effect": None,
        }
    ]


def test_snapshot_and_api_expose_a_usable_effect() -> None:
    game = Game(player=Player(player_name="Mira"))
    game.player.add_item(
        Item(
            name="Healing Draught",
            rarity="common",
            kind="treasure",
            effect=ItemEffect(kind="heal", amount=2),
        )
    )

    restored = game_from_dict(game_to_dict(game))

    assert restored.player.inventory[0].effect == ItemEffect(kind="heal", amount=2)


def test_legacy_item_without_effect_loads_unusable() -> None:
    payload = game_to_dict(Game(player=Player(player_name="Mira")))
    payload["game"]["player"]["inventory"] = [
        {
            "id": str(uuid.uuid4()),
            "name": "Old Charm",
            "description": "",
            "rarity": "common",
            "kind": "treasure",
        }
    ]

    restored = game_from_dict(payload)

    assert restored.player.inventory[0].effect is None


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
            "usable": False,
            "effect": None,
        }
    ]


def test_api_returns_empty_items_for_new_games(client: TestClient) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    assert created["items"] == []


def _ready_game(service: GameService) -> Game:
    game = service.create_game("fantasy", "Mira")
    service.select_character(
        game.game_id, 0, service.snapshot(game)["characterOptionSetId"]
    )
    return service.get_game(game.game_id)


def test_healing_draught_has_a_typed_heal_effect() -> None:
    draught = find_shop_item("healing-draught")
    assert draught is not None
    assert draught.effect == ItemEffect(kind="heal", amount=2)
    assert draught.to_item().effect == ItemEffect(kind="heal", amount=2)


def test_use_item_heals_clamps_duplicates_and_rejects_full_health(
    game_service: GameService,
) -> None:
    game = _ready_game(game_service)
    draught = find_shop_item("healing-draught")
    assert draught is not None
    first = game.player.add_item(draught.to_item())
    game.player.add_item(draught.to_item())
    game.player.health = game.max_health - 1

    game_service.use_item(game.game_id, str(first.item_id))

    assert game.player.health == game.max_health
    assert len(game.player.inventory) == 1
    remaining = game.player.inventory[0]
    with pytest.raises(GameStateError, match="already full"):
        game_service.use_item(game.game_id, str(remaining.item_id))
    assert game.player.inventory == [remaining]


def test_use_item_rejects_unknown_unowned_and_unusable_items(
    game_service: GameService,
) -> None:
    game = _ready_game(game_service)
    game.player.health = game.max_health - 3

    with pytest.raises(ItemNotFound):
        game_service.use_item(game.game_id, "no-such-item")
    with pytest.raises(GameStateError, match="do not own"):
        game_service.use_item(game.game_id, "healing-draught")
    cloak = find_shop_item("travelers-cloak")
    assert cloak is not None
    game.player.add_item(cloak.to_item())
    with pytest.raises(GameStateError, match="cannot be used"):
        game_service.use_item(game.game_id, cloak.name)
    assert game.player.health == game.max_health - 3


def test_use_item_rejects_terminal_runs(game_service: GameService) -> None:
    game = _ready_game(game_service)
    draught = find_shop_item("healing-draught")
    assert draught is not None
    game.player.add_item(draught.to_item())
    game.player.health = game.max_health - 1
    game.is_game_complete = True

    with pytest.raises(GameStateError, match="already complete"):
        game_service.use_item(game.game_id, draught.name)
    game.is_game_complete = False
    game.is_game_over = True
    with pytest.raises(GameStateError, match="over"):
        game_service.use_item(game.game_id, draught.name)


def test_using_an_item_closes_the_reroll_window() -> None:
    service = GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(FakeModel(success=False)),
        max_floors=2,
        max_rerolls=1,
        rng_seed=160,
    )
    game = _ready_game(service)
    draught = find_shop_item("healing-draught")
    assert draught is not None
    game.player.add_item(draught.to_item())
    choice = game.current_event.options[0]
    with patch.object(
        game,
        "action_roll",
        return_value=RollResult(
            die=2, modifier=0, total=2, dc=20, success=False, critical=False
        ),
    ):
        service.make_choice(game.game_id, choice)
    assert game.current_event.pending_check is not None
    game.player.health = max(1, game.player.health or 0)
    if game.player.health >= game.max_health:
        game.player.health = game.max_health - 1

    service.use_item(game.game_id, draught.name)

    assert game.current_event.pending_check is None
    with pytest.raises(GameStateError, match="no failed check"):
        service.reroll_check(game.game_id)


def test_api_use_item_heals_and_reports_the_effect(
    client: TestClient, game_service: GameService
) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    game_service.select_character(
        uuid.UUID(created["uuid"]),
        0,
        created["characterOptionSetId"],
    )
    game = game_service.get_game(uuid.UUID(created["uuid"]))
    draught = find_shop_item("healing-draught")
    assert draught is not None
    item = game.player.add_item(draught.to_item())
    game.player.health = game.max_health - 2
    game_service.repository.save_game(game)

    response = client.post(
        f"/api/games/{created['uuid']}/items/use",
        json={"itemId": str(item.item_id)},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["health"] == game.max_health
    assert body["items"] == []
    assert response.json()["shop"][1]["id"] == "healing-draught"


def test_api_use_item_returns_404_and_409(
    client: TestClient, game_service: GameService
) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()

    missing = client.post(
        f"/api/games/{created['uuid']}/items/use",
        json={"itemId": "no-such-item"},
    )
    unowned = client.post(
        f"/api/games/{created['uuid']}/items/use",
        json={"itemId": "healing-draught"},
    )

    assert missing.status_code == 404
    assert unowned.status_code == 409


def test_api_item_payload_shows_usable_effect(
    client: TestClient, game_service: GameService
) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    game_service.select_character(
        uuid.UUID(created["uuid"]),
        0,
        created["characterOptionSetId"],
    )
    game = game_service.get_game(uuid.UUID(created["uuid"]))
    draught = find_shop_item("healing-draught")
    assert draught is not None
    game.player.add_item(draught.to_item())

    items = client.get(f"/api/games/{created['uuid']}").json()["items"]

    assert items[0]["usable"] is True
    assert items[0]["effect"] == {"kind": "heal", "amount": 2}
