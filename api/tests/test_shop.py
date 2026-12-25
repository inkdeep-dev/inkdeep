import threading
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from api.dependencies import get_game_service
from api.main import app
from game.core import Game
from game.service import (
    GameNotFound,
    GameService,
    GameStateError,
    ShopItemNotFound,
)
from game.shop import SHOP_CATALOG, SHOP_PRICES, find_shop_item

UNIQUE_ITEM_ID = "silver-lockpick"
REPEATABLE_ITEM_ID = "healing-draught"


@pytest.fixture
def client(game_service: GameService):
    app.dependency_overrides[get_game_service] = lambda: game_service
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def make_game(game_service: GameService, coins: int = 0) -> Game:
    """Create a game and give it a starting balance."""
    game = game_service.create_game("fantasy", "Mira")
    if coins:
        game.player.add_coins(coins)
        game_service.repository.save_game(game)
    return game


def fund_game(game_service: GameService, game_id: str, coins: int) -> None:
    """Give an existing game a starting balance through the repository."""
    game = game_service.repository.find_game(UUID(game_id))
    assert game is not None
    game.player.add_coins(coins)
    game_service.repository.save_game(game)


def test_new_game_starts_with_no_coins(game_service: GameService) -> None:
    game = game_service.create_game("fantasy", "Mira")

    assert game.player.coins == 0
    assert game_service.snapshot(game)["coins"] == 0


def price_of(item_id: str) -> int:
    item = find_shop_item(item_id)
    assert item is not None
    return item.price


def test_catalog_prices_follow_the_rarity_table() -> None:
    ids = [item.item_id for item in SHOP_CATALOG]

    assert len(ids) == len(set(ids))
    assert any(item.unique for item in SHOP_CATALOG)
    assert any(not item.unique for item in SHOP_CATALOG)
    for item in SHOP_CATALOG:
        assert item.price == SHOP_PRICES[item.rarity]
        assert item.price > 0
        assert item.to_item().rarity == item.rarity


def test_snapshot_includes_the_catalog(game_service: GameService) -> None:
    game = make_game(game_service)

    shop = game_service.snapshot(game)["shop"]

    assert [entry["id"] for entry in shop] == [
        item.item_id for item in SHOP_CATALOG
    ]
    silver = next(entry for entry in shop if entry["id"] == UNIQUE_ITEM_ID)
    assert silver["name"] == "Silver Lockpick"
    assert silver["price"] == price_of(UNIQUE_ITEM_ID)
    assert silver["unique"] is True
    assert silver["owned"] is False


def test_purchase_deducts_coins_and_grants_the_item(
    game_service: GameService,
) -> None:
    price = price_of(UNIQUE_ITEM_ID)
    game = make_game(game_service, coins=price + 7)

    game_service.purchase_item(game.game_id, UNIQUE_ITEM_ID)

    assert game.player.coins == 7
    assert [item.name for item in game.player.inventory] == ["Silver Lockpick"]
    snapshot = game_service.snapshot(game)
    assert snapshot["coins"] == 7
    assert [item["name"] for item in snapshot["items"]] == ["Silver Lockpick"]


def test_purchase_marks_the_item_owned(game_service: GameService) -> None:
    game = make_game(game_service, coins=price_of(UNIQUE_ITEM_ID))

    game_service.purchase_item(game.game_id, UNIQUE_ITEM_ID)

    shop = game_service.snapshot(game)["shop"]
    silver = next(entry for entry in shop if entry["id"] == UNIQUE_ITEM_ID)
    assert silver["owned"] is True


def test_purchase_rejects_insufficient_coins(game_service: GameService) -> None:
    price = price_of(UNIQUE_ITEM_ID)
    game = make_game(game_service, coins=price - 1)

    with pytest.raises(GameStateError):
        game_service.purchase_item(game.game_id, UNIQUE_ITEM_ID)

    assert game.player.coins == price - 1
    assert game.player.inventory == []
    assert game_service.snapshot(game)["coins"] == price - 1


def test_purchase_rejects_a_duplicate_unique_item(
    game_service: GameService,
) -> None:
    price = price_of(UNIQUE_ITEM_ID)
    game = make_game(game_service, coins=price * 2)

    game_service.purchase_item(game.game_id, UNIQUE_ITEM_ID)
    with pytest.raises(GameStateError):
        game_service.purchase_item(game.game_id, UNIQUE_ITEM_ID)

    assert game.player.coins == price
    assert len(game.player.inventory) == 1


def test_non_unique_items_can_be_bought_again(game_service: GameService) -> None:
    price = price_of(REPEATABLE_ITEM_ID)
    game = make_game(game_service, coins=price * 2)

    game_service.purchase_item(game.game_id, REPEATABLE_ITEM_ID)
    game_service.purchase_item(game.game_id, REPEATABLE_ITEM_ID)

    assert game.player.coins == 0
    assert [item.name for item in game.player.inventory] == [
        "Healing Draught",
        "Healing Draught",
    ]


def test_purchase_rejects_a_completed_adventure(game_service: GameService) -> None:
    price = price_of(UNIQUE_ITEM_ID)
    game = make_game(game_service, coins=price)
    game.is_game_complete = True

    with pytest.raises(GameStateError, match="already complete"):
        game_service.purchase_item(game.game_id, UNIQUE_ITEM_ID)

    assert game.player.coins == price
    assert game.player.inventory == []


def test_purchase_rejects_an_unknown_item(game_service: GameService) -> None:
    game = make_game(game_service, coins=100)

    with pytest.raises(ShopItemNotFound):
        game_service.purchase_item(game.game_id, "no-such-item")

    assert game.player.coins == 100
    assert game.player.inventory == []


def test_purchase_rejects_an_unknown_game(game_service: GameService) -> None:
    with pytest.raises(GameNotFound):
        game_service.purchase_item(uuid4(), UNIQUE_ITEM_ID)


def test_purchase_is_trimmed_before_lookup(game_service: GameService) -> None:
    price = price_of(UNIQUE_ITEM_ID)
    game = make_game(game_service, coins=price)

    game_service.purchase_item(game.game_id, f"  {UNIQUE_ITEM_ID}  ")

    assert game.player.coins == 0


def test_concurrent_purchases_cannot_overspend(game_service: GameService) -> None:
    price = price_of(UNIQUE_ITEM_ID)
    # Exactly enough for one purchase.
    game = make_game(game_service, coins=price)
    barrier = threading.Barrier(2)
    outcomes: list[bool] = []

    def buy() -> None:
        barrier.wait()
        try:
            game_service.purchase_item(game.game_id, UNIQUE_ITEM_ID)
        except GameStateError:
            outcomes.append(False)
        else:
            outcomes.append(True)

    threads = [threading.Thread(target=buy) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert outcomes.count(True) == 1
    assert game.player.coins == 0
    assert len(game.player.inventory) == 1
    # The saved snapshot agrees with the in-memory game.
    assert game_service.repository.find_game(game.game_id).player.coins == 0


def test_purchase_endpoint_returns_the_updated_state(
    client: TestClient, game_service: GameService
) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    price = price_of(UNIQUE_ITEM_ID)
    fund_game(game_service, created["uuid"], price)

    response = client.post(
        f"/api/games/{created['uuid']}/shop/purchase",
        json={"itemId": UNIQUE_ITEM_ID},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["coins"] == 0
    assert [item["name"] for item in body["items"]] == ["Silver Lockpick"]
    silver = next(entry for entry in body["shop"] if entry["id"] == UNIQUE_ITEM_ID)
    assert silver["owned"] is True


def test_purchase_endpoint_rejects_insufficient_coins(client: TestClient) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()

    response = client.post(
        f"/api/games/{created['uuid']}/shop/purchase",
        json={"itemId": UNIQUE_ITEM_ID},
    )

    assert response.status_code == 409
    state = client.get(f"/api/games/{created['uuid']}").json()
    assert state["coins"] == 0
    assert state["items"] == []


def test_purchase_endpoint_rejects_a_duplicate(
    client: TestClient, game_service: GameService
) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    price = price_of(UNIQUE_ITEM_ID)
    fund_game(game_service, created["uuid"], price)
    body = {"itemId": UNIQUE_ITEM_ID}

    first = client.post(f"/api/games/{created['uuid']}/shop/purchase", json=body)
    second = client.post(f"/api/games/{created['uuid']}/shop/purchase", json=body)

    assert first.status_code == 200
    assert second.status_code == 409
    assert second.json()["detail"]
    assert len(client.get(f"/api/games/{created['uuid']}").json()["items"]) == 1


def test_purchase_endpoint_rejects_a_completed_adventure(
    client: TestClient, game_service: GameService
) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()
    fund_game(game_service, created["uuid"], price_of(UNIQUE_ITEM_ID))
    game = game_service.repository.find_game(UUID(created["uuid"]))
    assert game is not None
    game.is_game_complete = True
    game_service.repository.save_game(game)

    response = client.post(
        f"/api/games/{created['uuid']}/shop/purchase",
        json={"itemId": UNIQUE_ITEM_ID},
    )

    assert response.status_code == 409
    assert "already complete" in response.json()["detail"]


def test_purchase_endpoint_returns_404_for_an_unknown_item(
    client: TestClient,
) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()

    response = client.post(
        f"/api/games/{created['uuid']}/shop/purchase",
        json={"itemId": "no-such-item"},
    )

    assert response.status_code == 404


def test_purchase_endpoint_returns_404_for_an_unknown_game(
    client: TestClient,
) -> None:
    response = client.post(
        f"/api/games/{uuid4()}/shop/purchase",
        json={"itemId": UNIQUE_ITEM_ID},
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"itemId": ""},
        {"itemId": "x" * 65},
        {"itemId": 5},
    ],
)
def test_purchase_endpoint_rejects_malformed_payloads(
    client: TestClient, body: dict
) -> None:
    created = client.post("/api/games", json={"heroName": "Mira"}).json()

    response = client.post(
        f"/api/games/{created['uuid']}/shop/purchase", json=body
    )

    assert response.status_code == 422
