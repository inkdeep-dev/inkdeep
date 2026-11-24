import secrets
import uuid
from abc import ABC
from dataclasses import dataclass, field
from threading import Lock
from typing import Literal

from game.randomness import (
    REWARD_DROP_CHANCE,
    RandomEngine,
    Rarity,
    RollResult,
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


# Every hero shares one point budget, so stat blocks stay fair without the
# model having to balance them. Six stats between 8 and 16 make 72 reachable.
STAT_BUDGET = 72
STAT_MIN = 8
STAT_MAX = 16
DEFAULT_STAT_VALUE = 12


def default_stats() -> dict[Stat, int]:
    """A neutral stat block that already matches the budget."""
    return {stat: DEFAULT_STAT_VALUE for stat in STATS}


def _coerce_stat_value(value: object) -> int:
    """Read one ability score, falling back to a neutral value."""
    if isinstance(value, bool):
        return DEFAULT_STAT_VALUE
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return DEFAULT_STAT_VALUE
    return DEFAULT_STAT_VALUE


def normalize_stats(raw: object = None) -> dict[Stat, int]:
    """Return a fair stat block within the shared budget.

    Values are read case-insensitively and clamped to 8-16. Scores the model
    left out are filled to absorb the remaining budget, so a hero with one high
    ability keeps it instead of being flattened. Any residual imbalance is then
    raised or lowered one point at a time, lowest first and highest first
    respectively, with ``STATS`` order breaking ties. The result is
    deterministic and never min-maxes a hero.
    """
    specified: dict[Stat, int] = {}
    if isinstance(raw, dict):
        lookup = {str(key).strip().lower(): value for key, value in raw.items()}
        for stat in STATS:
            if stat in lookup:
                value = _coerce_stat_value(lookup[stat])
                specified[stat] = min(STAT_MAX, max(STAT_MIN, value))

    missing = [stat for stat in STATS if stat not in specified]
    if not missing:
        values = dict(specified)
    else:
        # Share what is left of the budget across the scores the model skipped.
        remaining = STAT_BUDGET - sum(specified.values())
        remaining = max(STAT_MIN * len(missing), remaining)
        remaining = min(STAT_MAX * len(missing), remaining)
        base, extra = divmod(remaining, len(missing))
        values = dict(specified)
        for index, stat in enumerate(missing):
            values[stat] = base + (1 if index < extra else 0)

    order = {stat: index for index, stat in enumerate(STATS)}
    total = sum(values.values())
    while total < STAT_BUDGET:
        stat = min(
            (item for item in STATS if values[item] < STAT_MAX),
            key=lambda item: (values[item], order[item]),
        )
        values[stat] += 1
        total += 1
    while total > STAT_BUDGET:
        stat = min(
            (item for item in STATS if values[item] > STAT_MIN),
            key=lambda item: (-values[item], order[item]),
        )
        values[stat] -= 1
        total -= 1
    return values


def stat_modifier(value: int) -> int:
    """D&D-style ability modifier, from -1 at 8 to +3 at 16."""
    return (int(value) - 10) // 2


# Health stays a compact pool rather than a large hit-point bag. The
# constitution modifier nudges it by a couple of points either way, and a run
# longer than a short crawl adds one point per extra floor: the pool grows with
# the adventure so the deeper floors have room to hurt without ending the run.
HEALTH_BASE = 6
MIN_MAX_HEALTH = 4
MAX_MAX_HEALTH = 10
# A short run keeps the compact pool; every floor past this adds one point.
HEALTH_BASELINE_FLOORS = 3
# One event can only ever cost a few points, so a run of bad rolls cannot erase
# the hero in a single turn.
MAX_DAMAGE_PER_EVENT = 3
# A failed check always costs the hero health: the outcome says the action had
# a price, so the service guarantees it instead of trusting a model to remember.
# An ordinary failure costs one point, and a critical failure costs more while
# staying under the per-event cap.
FAILURE_DAMAGE_FLOOR = 1
CRITICAL_FAILURE_DAMAGE_FLOOR = 2
# The dungeon gets less forgiving well before the last floor, so a long run
# keeps its teeth once the hero has gear and levels of experience behind them.
DEEP_FLOOR_THRESHOLD = 8
DEEP_FAILURE_DAMAGE_FLOOR = 2
DEEP_CRITICAL_FAILURE_DAMAGE_FLOOR = 3


def run_length_health(max_floors: int | None) -> int:
    """Return the extra health a run of ``max_floors`` floors grants the hero.

    The pool has to cover the damage a full run deals out, so it grows one point
    per floor beyond ``HEALTH_BASELINE_FLOORS``. A short adventure keeps the
    compact pool, and a missing or unreadable floor count adds nothing.
    """
    try:
        floors = int(max_floors)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0
    return max(0, floors - HEALTH_BASELINE_FLOORS)


def derive_max_health(stats: dict[Stat, int] | None, max_floors: int | None = None) -> int:
    """Derive the hero's health pool from their constitution and run length."""
    constitution = DEFAULT_STAT_VALUE
    if isinstance(stats, dict):
        constitution = _coerce_stat_value(stats.get("constitution", DEFAULT_STAT_VALUE))
    health = HEALTH_BASE + stat_modifier(constitution)
    pool = max(MIN_MAX_HEALTH, min(MAX_MAX_HEALTH, health))
    return pool + run_length_health(max_floors)


def clamp_damage(
    value: object,
    *,
    current_health: int,
    max_health: int,
) -> int:
    """Clamp a proposed amount of damage to a safe, survivable range.

    The model only proposes damage. The service owns the numbers: nothing
    negative, nothing above the per-event cap, never more than the hero has
    left, and never lethal while the hero is at full health.
    """
    if isinstance(value, bool):
        return 0
    try:
        damage = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0

    current = max(0, int(current_health))
    maximum = max(0, int(max_health))
    damage = max(0, min(MAX_DAMAGE_PER_EVENT, damage))
    damage = min(damage, current)
    if current >= maximum:
        damage = min(damage, max(0, maximum - 1))
    return damage


# Wait-time minigames pay a few coins per round. The server never trusts the
# claimed amount, so the cap is the only thing keeping the balance sane.
MAX_REWARD_COINS = 50
# Claim tokens are remembered so a retried request cannot credit twice. Only
# the most recent tokens are kept, which is plenty for in-flight retries.
MAX_REWARD_TOKENS = 200


def clamp_reward(value: object) -> int:
    """Clamp a claimed minigame reward to the creditable range."""
    if isinstance(value, bool):
        return 0
    try:
        coins = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0
    return max(0, min(MAX_REWARD_COINS, coins))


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
    stats: dict[Stat, int] = field(default_factory=default_stats)
    # The archetype the hero was built from, so a reroll can avoid repeating
    # the builds already on offer. Empty for heroes from older snapshots.
    archetype: str = ""

    def __post_init__(self) -> None:
        # The model only proposes scores; the budget is enforced here.
        self.stats = normalize_stats(self.stats)

    def modifier(self, stat: Stat) -> int:
        """Return the d20 modifier for one of the hero's abilities."""
        return stat_modifier(self.stats.get(stat, DEFAULT_STAT_VALUE))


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
    coins: int = 0
    # ``None`` means "not established yet"; the snapshot shows a full pool for
    # a chosen hero, and older snapshots load without a health field.
    health: int | None = None

    def reset_health(self, max_health: int) -> int:
        """Restore the hero to the given pool and return the new health."""
        self.health = max(0, int(max_health))
        return self.health

    def apply_damage(self, amount: object, max_health: int) -> int:
        """Apply clamped damage against ``max_health`` and return what was taken."""
        if self.player_character is None:
            return 0
        maximum = max(0, int(max_health))
        current = maximum if self.health is None else max(0, min(maximum, self.health))
        applied = clamp_damage(
            amount,
            current_health=current,
            max_health=maximum,
        )
        self.health = current - applied
        return applied

    def add_item(self, item: Item) -> Item:
        self.inventory.append(item)
        return item

    def add_coins(self, amount: int) -> int:
        """Credit a non-negative amount and return the new balance."""
        self.coins = max(0, self.coins + max(0, int(amount)))
        return self.coins

    def spend_coins(self, amount: int) -> bool:
        """Deduct a non-negative amount when the balance covers it."""
        cost = max(0, int(amount))
        if self.coins < cost:
            return False
        self.coins -= cost
        return True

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
        # Suggested options may name the ability they test. The list is aligned
        # by index with ``options``; a mismatch means no stat tags are applied.
        self.option_stats: list[Stat | None] = []
        self.roll: RollResult | None = None
        self.rarity: Rarity = "common"
        # Candidate loot proposed by the model. The service decides whether it
        # drops and draws its final rarity when the encounter is resolved.
        self.reward: Item | None = None
        # Damage the model proposed for this outcome. The service clamps it and
        # stores the amount actually applied.
        self.damage: int = 0
        # Fixed scene image chosen offline for this encounter description. It
        # stays ``None`` whenever the library has no confident match, and the
        # UI falls back to its gradient.
        self.image_id: str | None = None
        self.image_alt: str | None = None
        self.image_url: str | None = None
        # Prefilled asset-request form when no image matched.  The UI offers
        # it as a one-click link; the server never files anything itself.
        self.image_request_url: str | None = None

    def stat_for_option(self, choice: str) -> Stat | None:
        """Return the ability a suggested option tests, if any.

        Only an exact suggestion earns its stat tag; free-text actions stay at
        the neutral ``+0`` modifier.
        """
        needle = (choice or "").strip().casefold()
        if not needle or len(self.option_stats) != len(self.options):
            return None
        for option, stat in zip(self.options, self.option_stats):
            if option.strip().casefold() == needle:
                return stat
        return None


def damage_floor(event: "Event", floor: int = 1) -> int:
    """Return the minimum damage an event's outcome must cost the hero.

    Success is free. A plain failure costs one point, and a critical failure
    costs more; the model may propose a higher number, and ``clamp_damage``
    still caps it. From ``DEEP_FLOOR_THRESHOLD`` down, the dungeon charges one
    point more for both kinds of failure.
    """
    if event.event_success is not False:
        return 0
    deep = int(floor) >= DEEP_FLOOR_THRESHOLD
    roll = event.roll
    if roll is not None and roll.verdict == "critical failure":
        return (
            DEEP_CRITICAL_FAILURE_DAMAGE_FLOOR
            if deep
            else CRITICAL_FAILURE_DAMAGE_FLOOR
        )
    # A resolved failure with no roll on record (an older snapshot) still cost
    # the hero something.
    return DEEP_FAILURE_DAMAGE_FLOOR if deep else FAILURE_DAMAGE_FLOOR


@dataclass
class Game:
    """
    Class object holding basic game session information.
    """

    mode: str = "fantasy"
    player: Player = field(default_factory=lambda: Player(player_name="Hero"))
    scenario: Scenario | None = None
    max_rerolls: int = 3
    max_floors: int = 15
    current_rerolls: int = 0
    current_floor: int = 1
    turn_count: int = 0
    scenario_options: list[Scenario] = field(default_factory=list)
    character_options: list[Character] = field(default_factory=list)
    current_event: Event | None = None
    event_history: list[Event] = field(default_factory=list)
    is_game_complete: bool = False
    epilogue: str | None = None
    # A terminal defeat state. Unlike completion it is not a win, but both stop
    # the game from accepting further actions.
    is_game_over: bool = False
    game_id: uuid.UUID = field(default_factory=uuid.uuid4)
    rng_seed: int | None = None
    reward_tokens: list[str] = field(default_factory=list)
    mutation_lock: Lock = field(default_factory=Lock, init=False, repr=False, compare=False)

    def claim_reward(self, token: str, coins: int) -> int:
        """Credit a minigame reward once, returning what was actually credited.

        The token makes the claim idempotent: a retried or duplicated request
        earns nothing after the first success. Older tokens are dropped so the
        remembered set cannot grow without bound.
        """
        key = (token or "").strip()
        if not key or key in self.reward_tokens:
            return 0
        self.reward_tokens.append(key)
        del self.reward_tokens[:-MAX_REWARD_TOKENS]
        amount = clamp_reward(coins)
        if amount:
            self.player.add_coins(amount)
        return amount

    @property
    def max_health(self) -> int:
        """The hero's full pool: their stats plus the length of the run."""
        character = self.player.player_character
        if character is None:
            return 0
        return derive_max_health(character.stats, self.max_floors)

    def reset_health(self) -> int:
        """Restore the chosen hero to full health."""
        return self.player.reset_health(self.max_health)

    def apply_event_damage(self, event: Event) -> int:
        """Clamp the event's proposed damage, apply it, and flag defeat.

        The service owns the floor: a success never costs health, and a failure
        always costs at least ``damage_floor(event)`` no matter what the model
        proposed. Deeper floors raise that minimum. The event keeps the amount
        actually taken so the history and snapshot do not echo a number the
        model invented.
        """
        proposed = event.damage
        if event.event_success:
            proposed = 0
        else:
            proposed = max(proposed, damage_floor(event, self.current_floor))
        applied = self.player.apply_damage(proposed, self.max_health)
        event.damage = applied
        if self.player.health == 0 and self.player.player_character is not None:
            self.is_game_over = True
        return applied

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
