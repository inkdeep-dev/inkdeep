import secrets
import uuid
from abc import ABC
from dataclasses import dataclass, field
from threading import Lock
from typing import Literal

from game.randomness import (
    REWARD_DROP_CHANCE,
    RandomEngine,
    RollResult,
    Rarity,
    derive_seed,
    parse_rarity,
)

ItemKind = Literal["tool", "weapon", "scroll", "treasure"]

ITEM_KINDS: tuple[ItemKind, ...] = ("tool", "weapon", "scroll", "treasure")

DEFAULT_ITEM_KIND: ItemKind = "treasure"


def coerce_item_kind(value: object) -> ItemKind:
    """Normalize an item kind, falling back to ``treasure``."""
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in ITEM_KINDS:
            return normalized  # type: ignore[return-value]
    return DEFAULT_ITEM_KIND


Stat = Literal[
    "strength",
    "dexterity",
    "constitution",
    "intelligence",
    "wisdom",
    "charisma",
]

STATS: tuple[Stat, ...] = (
    "strength",
    "dexterity",
    "constitution",
    "intelligence",
    "wisdom",
    "charisma",
)


def coerce_stat(value: object) -> Stat | None:
    """Normalize an ability name, or ``None`` when it is not one of the six."""
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in STATS:
            return normalized  # type: ignore[return-value]
    return None


@dataclass
class Scenario:
    """
    Class object holding basic scenario information.
    """

    funny_mode: bool = False
    scenario_description: str | None = None
    scenario_id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class Character:
    """
    Class object holding basic character information.
    """

    character_name: str = ""
    character_description: str | None = None
    character_id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class Item:
    """
    Class object holding a single inventory item.
    """

    name: str
    description: str = ""
    rarity: Rarity = "common"
    kind: ItemKind = "treasure"
    item_id: uuid.UUID = field(default_factory=uuid.uuid4)

    def __post_init__(self) -> None:
        self.name = (self.name or "").strip()
        if not self.name:
            raise ValueError("Item name is required")
        self.description = (self.description or "").strip()
        self.rarity = parse_rarity(self.rarity) or "common"
        self.kind = coerce_item_kind(self.kind)


@dataclass
class Player:
    """
    Class object holding basic player information.
    """

    player_name: str
    player_character: Character | None = None
    player_id: uuid.UUID = field(default_factory=uuid.uuid4)
    inventory: list[Item] = field(default_factory=list)

    def add_item(self, item: Item) -> Item:
        self.inventory.append(item)
        return item

    def find_item(self, identifier: str) -> Item | None:
        """Find an item by id or case-insensitive name."""
        needle = str(identifier).strip()
        if not needle:
            return None
        needle_lower = needle.lower()
        for item in self.inventory:
            if str(item.item_id) == needle or item.name.lower() == needle_lower:
                return item
        return None

    def has_item(self, identifier: str) -> bool:
        return self.find_item(identifier) is not None


class Event(ABC):
    """
    Class object holding basic event information.
    """

    def __init__(self) -> None:
        self.event_id = uuid.uuid4()
        self.event_description: str | None = None
        self.event_type: str = "text"
        self.options: list[str] = []
        self.player_input: str | None = None
        self.event_success: bool | None = None
        self.event_outcome: str | None = None
        self.difficulty: int = 10
        self.primary_stat: Stat | None = None
        self.roll: RollResult | None = None
        self.rarity: Rarity = "common"
        # Candidate loot proposed by the model. The service decides whether it
        # drops and draws its final rarity when the encounter is resolved.
        self.reward: Item | None = None


@dataclass
class Game:
    """
    Class object holding basic game session information.
    """

    mode: str = "fantasy"
    player: Player = field(default_factory=lambda: Player(player_name="Hero"))
    scenario: Scenario | None = None
    max_rerolls: int = 3
    max_floors: int = 10
    current_rerolls: int = 0
    current_floor: int = 1
    turn_count: int = 0
    scenario_options: list[Scenario] = field(default_factory=list)
    character_options: list[Character] = field(default_factory=list)
    current_event: Event | None = None
    event_history: list[Event] = field(default_factory=list)
    is_game_complete: bool = False
    epilogue: str | None = None
    game_id: uuid.UUID = field(default_factory=uuid.uuid4)
    rng_seed: int | None = None
    mutation_lock: Lock = field(default_factory=Lock, init=False, repr=False, compare=False)

    def ensure_rng_seed(self) -> int:
        """Return the game's random seed, creating one for older sessions."""
        if self.rng_seed is None:
            self.rng_seed = secrets.randbits(63)
        return self.rng_seed

    def action_roll(self, event: Event, modifier: int = 0) -> RollResult:
        """Roll for one action against the event's difficulty.

        The sub-seed is derived from stable game state, so the same action on the
        same turn always resolves the same way and no generator state has to be
        persisted.
        """
        seed = derive_seed(
            self.ensure_rng_seed(),
            "action",
            self.current_floor,
            self.turn_count,
            event.event_id,
        )
        return RandomEngine(seed).roll_d20(modifier=modifier, dc=event.difficulty)

    def event_rarity(self, floor: int | None = None) -> Rarity:
        """Draw the encounter rarity for a floor from the seeded table.

        One draw per floor keeps the encounter rare or common for its whole
        lifetime, even if generation has to be retried.
        """
        target = max(1, int(self.current_floor if floor is None else floor))
        seed = derive_seed(self.ensure_rng_seed(), "event-rarity", target)
        return RandomEngine(seed).choose_rarity(depth=target)

    def reward_item(self, event: Event) -> Item | None:
        """Draw the loot an event hands out, or ``None`` when nothing drops.

        The model only proposes a reward. The drop chance depends on the
        encounter's rarity and the final item rarity comes from the seeded
        table, so the same resolved event always grants the same item.
        """
        reward = event.reward
        if reward is None:
            return None
        depth = max(1, self.current_floor)
        seed = derive_seed(
            self.ensure_rng_seed(), "reward", depth, event.event_id
        )
        engine = RandomEngine(seed)
        drop_chance = REWARD_DROP_CHANCE.get(
            event.rarity, REWARD_DROP_CHANCE["common"]
        )
        if not engine.chance(drop_chance):
            return None
        return Item(
            name=reward.name,
            description=reward.description,
            kind=reward.kind,
            rarity=engine.choose_rarity(depth=depth),
        )

    @property
    def n_rerolls(self) -> int:
        return self.max_rerolls - self.current_rerolls

    @property
    def hero_name(self) -> str:
        return self.player.player_name

    @property
    def character(self) -> Character | None:
        return self.player.player_character
