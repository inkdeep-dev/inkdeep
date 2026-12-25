"""Static shop catalog.

Prices follow the shared rarity table, so the shop needs no balancing pass
when the loot tables change. The catalog is fixed content: no rotation, no
dynamic pricing, and no model involvement.
"""

from dataclasses import dataclass

from game.core import Item, ItemEffect, ItemKind
from game.randomness import Rarity

# Cost of one item at each rarity. The steps stay small enough that a handful
# of purchases feel reachable, and rare goods stay aspirational.
SHOP_PRICES: dict[Rarity, int] = {
    "common": 10,
    "uncommon": 20,
    "rare": 35,
    "epic": 60,
    "legendary": 100,
}


@dataclass(frozen=True)
class ShopItem:
    """One purchasable entry in the catalog."""

    item_id: str
    name: str
    description: str
    rarity: Rarity
    kind: ItemKind = "treasure"
    # Unique goods can be owned once. Consumables may be bought again.
    unique: bool = True
    effect: ItemEffect | None = None

    @property
    def price(self) -> int:
        return SHOP_PRICES[self.rarity]

    def to_item(self) -> Item:
        """Build the inventory item a purchase grants."""
        return Item(
            name=self.name,
            description=self.description,
            rarity=self.rarity,
            kind=self.kind,
            effect=self.effect,
        )

    def as_dict(self, owned: bool = False) -> dict:
        return {
            "id": self.item_id,
            "name": self.name,
            "description": self.description,
            "rarity": self.rarity,
            "kind": self.kind,
            "price": self.price,
            "unique": self.unique,
            "owned": owned,
        }


SHOP_CATALOG: tuple[ShopItem, ...] = (
    ShopItem(
        item_id="travelers-cloak",
        name="Traveler's Cloak",
        description="Waxed wool that sheds rain and, if you believe the seller, arrows.",
        rarity="common",
        kind="tool",
    ),
    ShopItem(
        item_id="healing-draught",
        name="Healing Draught",
        description="A bitter medicine that tastes a little like pine. Buy as many as you dare.",
        rarity="common",
        kind="treasure",
        unique=False,
        effect=ItemEffect(kind="heal", amount=2),
    ),
    ShopItem(
        item_id="silver-lockpick",
        name="Silver Lockpick",
        description="A slim pick that never bends, or so its maker claims.",
        rarity="uncommon",
        kind="tool",
    ),
    ShopItem(
        item_id="ember-scroll",
        name="Ember Scroll",
        description="A page that stays warm to the touch, even in the rain.",
        rarity="rare",
        kind="scroll",
    ),
    ShopItem(
        item_id="oathblade",
        name="Oathblade",
        description="A sword that hums when a promise is about to break.",
        rarity="epic",
        kind="weapon",
    ),
    ShopItem(
        item_id="crown-of-tides",
        name="Crown of Tides",
        description="A gold crown covered in salt. It remembers every coast it has seen.",
        rarity="legendary",
        kind="treasure",
    ),
)

_SHOP_BY_ID: dict[str, ShopItem] = {item.item_id: item for item in SHOP_CATALOG}

# Shop ids are short slugs, and the request schema enforces the same bound.
MAX_SHOP_ITEM_ID_LENGTH = 64


def find_shop_item(item_id: object) -> ShopItem | None:
    """Look up a catalog entry by its stable id."""
    if not isinstance(item_id, str):
        return None
    return _SHOP_BY_ID.get(item_id.strip())
