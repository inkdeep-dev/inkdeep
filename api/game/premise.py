"""The fixed dungeon premise every run shares.

A generated scenario tended to harden into one specific place, and every later
encounter had to keep serving that place. A generic dungeon premise leaves the
model free to invent whatever the next floor needs, so the setting stays static
while the adventure does not.
"""

from __future__ import annotations

import uuid

from game.core import Scenario

_NAMESPACE = uuid.UUID("6f9a1d2e-4b7c-5a83-9e10-2c4d6b8f0a13")

PREMISES: dict[str, str] = {
    "fantasy": (
        "You descend into the Undermarch, an ancient dungeon of shifting halls, "
        "buried vaults, and patient things that have waited a long time for company. "
        "Each floor sinks deeper, and the dark grows more certain of itself."
    ),
    "fun": (
        "You descend into the Undermarch, a dungeon with opinions: the stairs move "
        "when they feel unappreciated, the treasure has a union, and something in the "
        "walls keeps humming a song you almost know. Every floor is deeper, stranger, "
        "and slightly worse at being a dungeon."
    ),
}


def premise_mode(funny_mode: bool) -> str:
    """Return the premise key for a game mode."""
    return "fun" if funny_mode else "fantasy"


def premise_text(funny_mode: bool = False) -> str:
    """Return the fixed premise shown to the player."""
    return PREMISES[premise_mode(funny_mode)]


def build_scenario(funny_mode: bool = False) -> Scenario:
    """Build the static scenario for a new game.

    The id is derived from the premise rather than random, so the same mode
    always yields the same scenario and a snapshot round-trips unchanged.
    """
    mode = premise_mode(funny_mode)
    return Scenario(
        funny_mode=funny_mode,
        scenario_description=PREMISES[mode],
        scenario_id=uuid.uuid5(_NAMESPACE, f"inkdeep:dungeon:{mode}"),
    )
