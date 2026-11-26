"""Seeded randomness helpers shared by rolls, loot, and event rarity.

The service owns every random outcome. Model output may suggest a result, but the
values produced here are the ones the API persists and the UI displays.
"""

from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass
from typing import Final, Literal, Mapping, TypeVar

Rarity = Literal["common", "uncommon", "rare", "epic", "legendary"]

RARITIES: Final[tuple[Rarity, ...]] = (
    "common",
    "uncommon",
    "rare",
    "epic",
    "legendary",
)

# Odds of each rarity for a single draw. Values are relative and normalized by
# ``weighted_choice``, so they do not have to sum to a fixed total.
RARITY_WEIGHTS: Final[dict[Rarity, int]] = {
    "common": 60,
    "uncommon": 25,
    "rare": 10,
    "epic": 4,
    "legendary": 1,
}

# Rarer encounters are harder: the bonus raises the encounter's difficulty class.
RARITY_DC_BONUS: Final[dict[Rarity, int]] = {
    "common": 0,
    "uncommon": 1,
    "rare": 2,
    "epic": 3,
    "legendary": 4,
}

# Chance that a proposed item reward is actually offered by an encounter.
# Ordinary encounters rarely hand out loot; landmark ones usually do.
REWARD_DROP_CHANCE: Final[dict[Rarity, float]] = {
    "common": 0.2,
    "uncommon": 0.3,
    "rare": 0.4,
    "epic": 0.55,
    "legendary": 0.7,
}

MIN_DC = 5
MAX_DC = 20

# Each step of floors adds a point of difficulty, up to a cap. The ramp lives
# here with the other numeric tuning so the service and the model agree on it.
FLOOR_DC_STEP = 3
MAX_FLOOR_DC_BONUS = 4

T = TypeVar("T")


def parse_rarity(value: object) -> Rarity | None:
    """Return a normalized rarity, or ``None`` when the value is not one."""
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in RARITIES:
            return normalized  # type: ignore[return-value]
    return None


def clamp_dc(dc: int) -> int:
    """Clamp a difficulty class to the supported range."""
    return max(MIN_DC, min(MAX_DC, int(dc)))


def floor_dc_bonus(floor: int) -> int:
    """Extra difficulty the dungeon adds on deeper floors.

    The first floor is unchanged, then every ``FLOOR_DC_STEP`` floors add a
    point until the cap, so a long run keeps escalating without making the last
    floors unwinnable.
    """
    depth = max(1, int(floor))
    return min(MAX_FLOOR_DC_BONUS, (depth - 1) // FLOOR_DC_STEP)


def derive_seed(seed: int, *parts: object) -> int:
    """Derive a stable sub-seed for one roll or draw.

    Hashing keeps the stream reproducible across processes without storing
    generator state in the game snapshot.
    """
    material = ":".join([str(seed), *(str(part) for part in parts)])
    digest = hashlib.sha256(material.encode()).digest()
    return int.from_bytes(digest[:8], "big")


def weighted_choice(rng: random.Random, weights: Mapping[T, float]) -> T:
    """Pick one key from ``weights`` with probability proportional to its weight."""
    if not weights:
        raise ValueError("weights must not be empty")

    total = 0.0
    for key, weight in weights.items():
        if isinstance(weight, bool) or not isinstance(weight, (int, float)):
            raise ValueError(f"weight for {key!r} must be a number")
        if not math.isfinite(weight) or weight < 0:
            raise ValueError(f"weight for {key!r} must be finite and non-negative")
        total += weight

    if total <= 0:
        raise ValueError("total weight must be positive")

    threshold = rng.random() * total
    cumulative = 0.0
    last: T | None = None
    for key, weight in weights.items():
        cumulative += weight
        last = key
        if threshold < cumulative:
            return key
    # Only reachable through floating point rounding at the top of the range.
    assert last is not None
    return last


@dataclass(frozen=True)
class RollResult:
    """Outcome of a single d20 roll, with the receipt the player sees.

    ``modifier`` stays the total applied to the die so ``total == die +
    modifier`` always holds. ``improvisation`` is the part of that modifier the
    model awarded for a free-text action, and the ability part is the
    difference. ``rolls`` records every die rolled, which is two when a Flourish
    grants advantage and the higher one became ``die``.
    """

    die: int
    modifier: int
    total: int
    dc: int
    success: bool
    critical: bool
    stat: str | None = None
    improvisation: int = 0
    rolls: tuple[int, ...] = ()
    flourish: bool = False
    note: str = ""

    def as_dict(self) -> dict[str, object]:
        return {
            "die": self.die,
            "modifier": self.modifier,
            "total": self.total,
            "dc": self.dc,
            "success": self.success,
            "critical": self.critical,
            "stat": self.stat,
            "improvisation": self.improvisation,
            "rolls": list(self.rolls),
            "flourish": self.flourish,
            "note": self.note,
        }

    @property
    def verdict(self) -> str:
        """Short label for the outcome, including natural 1s and 20s."""
        if self.die == 20:
            return "critical success"
        if self.die == 1:
            return "critical failure"
        return "success" if self.success else "failure"

    def describe(self) -> str:
        """Plain-language sentence the model can narrate around."""
        if self.flourish and len(self.rolls) > 1:
            dice = " and ".join(str(value) for value in self.rolls)
            opening = f"2d20 rolled {dice}, kept {self.die}"
        else:
            opening = f"d20 rolled {self.die}"
        ability = f" using {self.stat}" if self.stat else ""
        return (
            f"{opening} {self.modifier:+d} = {self.total} against DC {self.dc}"
            f"{ability}: {self.verdict}."
        )


class RandomEngine:
    """Deterministic source of gameplay randomness for one game."""

    def __init__(self, seed: int, rng: random.Random | None = None) -> None:
        self.seed = seed
        self._rng = rng if rng is not None else random.Random(seed)

    def roll_d20(
        self,
        modifier: int = 0,
        dc: int = 10,
        *,
        stat: str | None = None,
        improvisation: int = 0,
        flourish: bool = False,
        note: str = "",
    ) -> RollResult:
        """Roll a d20 against ``dc``; natural 1s and 20s are critical.

        A Flourish rolls two dice and keeps the higher one, so the kept die is
        the one that decides criticals and the total.
        """
        dc = clamp_dc(dc)
        rolls = (self._rng.randint(1, 20),)
        if flourish:
            rolls = (*rolls, self._rng.randint(1, 20))
        die = max(rolls)
        total = die + int(modifier)
        critical = die in (1, 20)
        if die == 20:
            success = True
        elif die == 1:
            success = False
        else:
            success = total >= dc
        return RollResult(
            die=die,
            modifier=int(modifier),
            total=total,
            dc=dc,
            success=success,
            critical=critical,
            stat=stat,
            improvisation=int(improvisation),
            rolls=rolls,
            flourish=flourish,
            note=note,
        )

    @staticmethod
    def rarity_weights(depth: int) -> dict[Rarity, float]:
        """Weights for the current floor.

        Deeper floors slowly shift the odds away from everyday encounters
        toward the rare end of the table.
        """
        if depth < 1:
            raise ValueError("depth must be at least 1")
        steps = min(depth - 1, 9)
        return {
            "common": max(20, 60 - 4 * steps),
            "uncommon": 25,
            "rare": 10 + 2 * steps,
            "epic": 4 + steps,
            "legendary": 1 + steps / 2,
        }

    def choose_rarity(
        self,
        depth: int = 1,
        weights: Mapping[Rarity, float] | None = None,
    ) -> Rarity:
        """Draw a rarity, optionally overriding the depth-based weights."""
        table = self.rarity_weights(depth) if weights is None else weights
        return weighted_choice(self._rng, table)

    def chance(self, probability: float) -> bool:
        """Return True with the given probability."""
        if isinstance(probability, bool) or not isinstance(probability, (int, float)):
            raise ValueError("probability must be a number")
        if not math.isfinite(probability) or not 0.0 <= probability <= 1.0:
            raise ValueError("probability must be between 0 and 1")
        return self._rng.random() < probability
