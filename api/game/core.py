import re
import secrets
import uuid
from abc import ABC
from dataclasses import dataclass, field
from threading import Lock
from typing import Literal

from game.randomness import (
    RandomEngine,
    Rarity,
    RollResult,
    derive_seed,
    parse_rarity,
    scene_cues,
)

ContentTone = Literal["family-friendly", "standard", "dark"]
ContentOptOut = Literal["graphic-violence", "horror", "romance"]

CONTENT_TONES: tuple[ContentTone, ...] = ("family-friendly", "standard", "dark")
CONTENT_OPT_OUTS: tuple[ContentOptOut, ...] = (
    "graphic-violence",
    "horror",
    "romance",
)
MAX_BOUNDARY_TEXT_LENGTH = 200

ItemKind = Literal["tool", "weapon", "scroll", "treasure"]

ITEM_KINDS: tuple[ItemKind, ...] = ("tool", "weapon", "scroll", "treasure")

DEFAULT_ITEM_KIND: ItemKind = "treasure"


@dataclass(frozen=True)
class ItemEffect:
    """A server-owned effect an item can apply when used."""

    kind: Literal["heal"]
    amount: int


def coerce_item_effect(value: object) -> ItemEffect | None:
    """Read a known item effect, dropping anything malformed or unsupported."""
    if isinstance(value, ItemEffect):
        return value if value.kind == "heal" and value.amount > 0 else None
    if not isinstance(value, dict):
        return None
    if str(value.get("kind") or "").strip().lower() != "heal":
        return None
    amount = value.get("amount")
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        return None
    return ItemEffect(kind="heal", amount=amount)

# The hidden answer to a riddle encounter is model-authored narrative data, so
# it is bounded and never echoed in snapshots. It is only used to recognise a
# correct answer and to let the resolution reveal it after a wrong one.
MAX_RIDDLE_ANSWER_LENGTH = 80

_ANSWER_PUNCTUATION_RE = re.compile(r"[\W_]+", re.UNICODE)

# Improvisation is rewarded with Flair. Every FLAIR_PER_FLOURISH points earns a
# Flourish, up to MAX_FLOURISHES held; a Flourish buys advantage on one roll.
# The run cap keeps a lucky streak from trivializing the dungeon.
FLAIR_PER_FLOURISH = 5
MAX_FLAIR = 30
MAX_FLOURISHES = 2

# The improvisation score is a pre-roll judgment of a free-text action. It stays
# small so the d20 still decides success, but a standout plan can reach +3 to
# keep the top Flair titles within reach of a strong run.
MIN_IMPROVISATION = -2
MAX_IMPROVISATION = 3

# Completion titles, highest threshold first. They read as the hero's legend
# and turn the Flair meter into a run-long identity, not just a bonus.
FLAIR_TITLES: tuple[tuple[int, str], ...] = (
    (24, "The Unbound Improviser"),
    (12, "The Flourishing Hero"),
    (6, "The Quick-Witted"),
)


def flair_title(flair: int) -> str:
    """Return the completion title earned by a run's Flair."""
    for threshold, title in FLAIR_TITLES:
        if flair >= threshold:
            return title
    return "The Steady Hand"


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


def _normalize_riddle_text(text: str) -> list[str]:
    cleaned = _ANSWER_PUNCTUATION_RE.sub(" ", (text or "").casefold())
    tokens = cleaned.split()
    if tokens and tokens[0] in {"a", "an", "the"}:
        tokens = tokens[1:]
    return tokens


def _contains_phrase(tokens: list[str], phrase: list[str]) -> bool:
    width = len(phrase)
    if not width or width > len(tokens):
        return False
    return any(
        tokens[index : index + width] == phrase
        for index in range(len(tokens) - width + 1)
    )


_NEGATION_RE = re.compile(
    r"\b(?:not|never|no|none|nothing|without|except|nor|neither|wrong|"
    r"incorrect|false|isn't|aren't|wasn't|weren't|don't|doesn't|didn't|"
    r"can't|cannot|couldn't|won't|wouldn't|shouldn't)\b",
    re.IGNORECASE,
)


def riddle_answer_matches(
    choice: str, answer: str | None, *, reject_negation: bool = True
) -> bool:
    """True when the player's words match or mention the hidden answer.

    Matching ignores case, punctuation, surrounding whitespace, and a leading
    article, so ``map``, ``Map!``, and ``a map`` all solve the same riddle.
    An answer mentioned inside a longer action also counts, such as
    ``I shout map at the door``. Word boundaries are respected, so ``mapping``
    does not match ``map``. Negated or hedged mentions are rejected so the
    model assessment can decide instead. Synonyms are left to the assessment.
    """
    answer_tokens = _normalize_riddle_text(answer or "")
    if not answer_tokens:
        return False
    if reject_negation and _NEGATION_RE.search(choice or ""):
        return False
    return _contains_phrase(_normalize_riddle_text(choice), answer_tokens)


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


@dataclass
class ContentBoundaries:
    """Player content tone, opt-outs, and an optional untrusted note."""

    tone: ContentTone = "standard"
    opt_outs: list[ContentOptOut] = field(default_factory=list)
    custom: str = ""

    def __post_init__(self) -> None:
        if self.tone not in CONTENT_TONES:
            self.tone = "standard"
        selected = set(self.opt_outs or [])
        self.opt_outs = [opt for opt in CONTENT_OPT_OUTS if opt in selected]
        self.custom = " ".join(str(self.custom or "").split())[
            :MAX_BOUNDARY_TEXT_LENGTH
        ]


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
    effect: ItemEffect | None = None

    def __post_init__(self) -> None:
        self.name = (self.name or "").strip()
        if not self.name:
            raise ValueError("Item name is required")
        self.description = (self.description or "").strip()
        self.rarity = parse_rarity(self.rarity) or "common"
        self.kind = coerce_item_kind(self.kind)
        self.effect = coerce_item_effect(self.effect)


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
    # Flair banks the improvisation bonus the model awarded on free-text
    # actions. Flourishes are the charges earned at each threshold.
    flair: int = 0
    flourishes: int = 0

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

    def heal(self, amount: object, max_health: int) -> int:
        """Restore health up to ``max_health`` and return the amount healed."""
        if self.player_character is None:
            return 0
        maximum = max(0, int(max_health))
        current = maximum if self.health is None else max(0, min(maximum, self.health))
        try:
            requested = max(0, int(amount))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            requested = 0
        healed = min(maximum - current, requested)
        self.health = current + healed
        return healed

    def add_item(self, item: Item) -> Item:
        self.inventory.append(item)
        return item

    def add_coins(self, amount: int) -> int:
        """Credit a non-negative amount and return the new balance."""
        self.coins = max(0, self.coins + max(0, int(amount)))
        return self.coins

    def add_flair(self, amount: int) -> int:
        """Credit Flair up to the run cap and return what was actually gained."""
        gain = max(0, int(amount))
        before = self.flair
        self.flair = min(MAX_FLAIR, before + gain)
        return self.flair - before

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


@dataclass
class PendingCheck:
    """Pre-resolution state a failed check can be rerolled from.

    The service stores one of these on the resolved event when a check fails.
    A reroll restores these values, rolls a second time with a new attempt seed,
    and keeps the second result, so the failed resolution leaves no trace.
    """

    choice: str
    stat: Stat | None
    improvisation: int
    note: str
    use_flourish: bool
    # The encounter before it was resolved: it still holds the proposed reward
    # and the original options.
    encounter: "Event"
    health: int
    coins: int
    flair: int
    flourishes: int
    inventory: list[Item]
    history_length: int
    turn_count: int
    # The discarded roll, kept for the ``Rerolled: X -> Y`` receipt.
    roll: RollResult | None = None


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
        # Hidden answer for a riddle or direct-question encounter. It is never
        # sent to the client; a matching reply succeeds without a roll.
        self.riddle_answer: str | None = None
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
        # Set when the check fails: the prior state a reroll can restore. A
        # success, or a check already rerolled, leaves this ``None``.
        self.pending_check: PendingCheck | None = None
        # 0 for the first resolution, 1 after a reroll. It feeds the d20 seed so
        # the second roll cannot repeat the first, and caps a check at one
        # reroll.
        self.check_attempt: int = 0
        # The discarded roll when this event is a reroll, for the player's
        # receipt; ``None`` on a first resolution.
        self.rerolled_from: RollResult | None = None

    def is_suggested_option(self, choice: str) -> bool:
        """True when the choice exactly matches one of the offered options."""
        needle = (choice or "").strip().casefold()
        if not needle:
            return False
        return any(
            option.strip().casefold() == needle for option in self.options
        )

    def stat_for_option(self, choice: str) -> Stat | None:
        """Return the ability a suggested option tests, if any.

        Only an exact suggestion earns its stat tag; free-text actions are
        assessed by the dungeon master instead.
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
    boundaries: ContentBoundaries = field(default_factory=ContentBoundaries)
    max_rerolls: int = 3
    max_floors: int = 15
    current_rerolls: int = 0
    current_floor: int = 1
    turn_count: int = 0
    character_options: list[Character] = field(default_factory=list)
    current_event: Event | None = None
    event_history: list[Event] = field(default_factory=list)
    is_game_complete: bool = False
    epilogue: str | None = None
    # The run-long title the hero earned through improvisation, shown with the
    # epilogue.
    epilogue_title: str | None = None
    # A terminal defeat state. Unlike completion it is not a win, but both stop
    # the game from accepting further actions.
    is_game_over: bool = False
    game_id: uuid.UUID = field(default_factory=uuid.uuid4)
    rng_seed: int | None = None
    mutation_lock: Lock = field(default_factory=Lock, init=False, repr=False, compare=False)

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

    def award_improvisation(self, improvisation: int) -> int:
        """Credit Flair for a free-text action and grant Flourishes.

        Each threshold crossed converts into one held Flourish, capped at
        ``MAX_FLOURISHES``. Returns the Flair actually gained, which the service
        mirrors into coins.
        """
        before = self.player.flair
        gained = self.player.add_flair(max(0, int(improvisation)))
        if gained:
            crossed = (
                self.player.flair // FLAIR_PER_FLOURISH
                - before // FLAIR_PER_FLOURISH
            )
            if crossed > 0:
                room = MAX_FLOURISHES - self.player.flourishes
                self.player.flourishes += max(0, min(room, crossed))
        return gained

    def spend_flourish(self) -> bool:
        """Spend one held Flourish, returning False when none are held."""
        if self.player.flourishes <= 0:
            return False
        self.player.flourishes -= 1
        return True

    def ensure_rng_seed(self) -> int:
        """Return the game's random seed, creating one for older sessions."""
        if self.rng_seed is None:
            self.rng_seed = secrets.randbits(63)
        return self.rng_seed

    def action_roll(
        self,
        event: Event,
        modifier: int = 0,
        *,
        stat: str | None = None,
        improvisation: int = 0,
        flourish: bool = False,
        note: str = "",
        attempt: int = 0,
    ) -> RollResult:
        """Roll for one action against the event's difficulty.

        The sub-seed is derived from stable game state, so the same action on the
        same turn always resolves the same way and no generator state has to be
        persisted. ``attempt`` changes that seed for a reroll, so the second roll
        cannot repeat the first. The receipt fields ride along so the UI can
        explain the modifier, and a Flourish rolls two dice and keeps the better
        one.
        """
        seed = derive_seed(
            self.ensure_rng_seed(),
            "action",
            self.current_floor,
            self.turn_count,
            event.event_id,
            int(attempt),
        )
        return RandomEngine(seed).roll_d20(
            modifier=modifier,
            dc=event.difficulty,
            stat=stat,
            improvisation=improvisation,
            flourish=flourish,
            note=note,
        )

    def event_rarity(self, floor: int | None = None) -> Rarity:
        """Draw the encounter rarity for a floor from the seeded table.

        One draw per floor keeps the encounter rare or common for its whole
        lifetime, even if generation has to be retried.
        """
        target = max(1, int(self.current_floor if floor is None else floor))
        seed = derive_seed(self.ensure_rng_seed(), "event-rarity", target)
        return RandomEngine(seed).choose_rarity(depth=target)

    def event_scene_cue(self, floor: int | None = None) -> tuple[str, str]:
        """Draw this floor's trouble cue and opening shape from the run seed.

        The cue is derived from the seed and floor rather than stored, so a
        retried generation asks for the same shape and a reload keeps it.
        """
        target = max(1, int(self.current_floor if floor is None else floor))
        return scene_cues(self.ensure_rng_seed(), target)

    def reward_item(self, event: Event) -> Item | None:
        """Return the loot an event grants, or ``None`` when it has none.

        The model only proposes a reward. A successful encounter always grants
        the proposed item, and its final rarity comes from the seeded table so
        the model's hint never decides loot. The same resolved event therefore
        always grants the same item.
        """
        reward = event.reward
        if reward is None:
            return None
        depth = max(1, self.current_floor)
        seed = derive_seed(
            self.ensure_rng_seed(), "reward", depth, event.event_id
        )
        engine = RandomEngine(seed)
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
