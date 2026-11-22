"""Classic hero archetypes offered at the start of every run.

The scenario is fixed, so the hero choice carries the run's variety. Each
archetype is a classic fantasy trope with a stat block that already spends the
shared point budget exactly, which means the pool can never hand out an unfair
or min-maxed hero.
"""

from __future__ import annotations

import random
from collections.abc import Collection
from dataclasses import dataclass

from game.core import Character, Stat


@dataclass(frozen=True)
class Archetype:
    """One ready-made hero build the player can choose."""

    key: str
    name: str
    blurb: str
    stats: dict[Stat, int]

    @property
    def description(self) -> str:
        """The text the player and the model see for this build."""
        return f"{self.name}: {self.blurb}"

    def to_character(self, hero_name: str) -> Character:
        """Turn the archetype into the game's character object."""
        return Character(
            character_name=hero_name,
            character_description=self.description,
            stats=dict(self.stats),
            archetype=self.key,
        )


# Every block below sums to ``STAT_BUDGET`` and stays inside the 8-16 range, so
# ``Character.normalize_stats`` keeps it verbatim instead of rebalancing it.
ARCHETYPES: tuple[Archetype, ...] = (
    Archetype(
        key="rogue",
        name="Rogue",
        blurb=(
            "A quick-fingered survivor of alleys and locked rooms, always first "
            "through a door and last to explain why."
        ),
        stats={
            "strength": 10,
            "dexterity": 16,
            "constitution": 12,
            "intelligence": 13,
            "wisdom": 11,
            "charisma": 10,
        },
    ),
    Archetype(
        key="sellsword",
        name="Sellsword",
        blurb=(
            "A hardened mercenary who has fought for coin in a dozen petty wars "
            "and can read a fight before it starts."
        ),
        stats={
            "strength": 15,
            "dexterity": 13,
            "constitution": 14,
            "intelligence": 10,
            "wisdom": 11,
            "charisma": 9,
        },
    ),
    Archetype(
        key="knight",
        name="Knight",
        blurb=(
            "An oathbound warrior in dented plate who still keeps a promise made "
            "to someone long gone."
        ),
        stats={
            "strength": 14,
            "dexterity": 10,
            "constitution": 15,
            "intelligence": 10,
            "wisdom": 12,
            "charisma": 11,
        },
    ),
    Archetype(
        key="ranger",
        name="Ranger",
        blurb=(
            "A patient tracker who reads footprints, weather, and the mood of a "
            "forest better than any map."
        ),
        stats={
            "strength": 12,
            "dexterity": 15,
            "constitution": 12,
            "intelligence": 10,
            "wisdom": 14,
            "charisma": 9,
        },
    ),
    Archetype(
        key="cleric",
        name="Cleric",
        blurb=(
            "A wandering healer whose prayers close wounds and whose mace ends "
            "arguments."
        ),
        stats={
            "strength": 12,
            "dexterity": 9,
            "constitution": 13,
            "intelligence": 10,
            "wisdom": 16,
            "charisma": 12,
        },
    ),
    Archetype(
        key="wizard",
        name="Wizard",
        blurb=(
            "A scholar of the arcane with a scorched spellbook and a bad habit of "
            "testing theories in person."
        ),
        stats={
            "strength": 8,
            "dexterity": 11,
            "constitution": 10,
            "intelligence": 16,
            "wisdom": 15,
            "charisma": 12,
        },
    ),
    Archetype(
        key="barbarian",
        name="Barbarian",
        blurb=(
            "A mountain-raised fighter who solves most problems by hitting them "
            "once, and very hard."
        ),
        stats={
            "strength": 16,
            "dexterity": 12,
            "constitution": 15,
            "intelligence": 8,
            "wisdom": 11,
            "charisma": 10,
        },
    ),
    Archetype(
        key="bard",
        name="Bard",
        blurb=(
            "A silver-tongued performer whose songs bend a room and whose jokes "
            "have talked the party out of more fights than their swords won."
        ),
        stats={
            "strength": 9,
            "dexterity": 13,
            "constitution": 10,
            "intelligence": 13,
            "wisdom": 11,
            "charisma": 16,
        },
    ),
)


def draw_archetypes(
    rng: random.Random,
    count: int = 3,
    exclude: Collection[str] = (),
) -> list[Archetype]:
    """Draw ``count`` distinct archetypes, avoiding the excluded keys.

    A reroll passes the keys already on offer, so the new hand is genuinely
    different instead of occasionally repeating itself. When exclusions leave
    too few candidates the full pool is used again.
    """
    if count < 1:
        raise ValueError("count must be at least 1")
    excluded = {str(key).strip().lower() for key in exclude}
    pool = [archetype for archetype in ARCHETYPES if archetype.key not in excluded]
    if len(pool) < count:
        pool = list(ARCHETYPES)
    return rng.sample(pool, count)
