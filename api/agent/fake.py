"""Deterministic local model client for tests and fake-mode playtests.

The fake is a development double, not a storyteller. It still has to behave
like the real prompt contract, though: every phase gets a valid payload, floors
get different encounters, a reroll returns different scenario options, and a
resolution follows the dice and echoes the player's action. Everything is
derived from the prompt and a per-instance call counter, so a run is
reproducible while a playtest still sees some variety.
"""

import json
import re
import time
from dataclasses import dataclass

from agent.clients import (
    ModelClient,
    ModelConfigurationError,
    ModelProviderError,
    ModelResponseError,
    ModelTransportError,
)
from agent.settings import (
    DEFAULT_FAKE_DELAY_MS,
    DEFAULT_FAKE_FAIL_MODE,
    VALID_FAKE_FAIL_MODES,
)

# The scenario-options prompt is identical for a fresh game and a reroll, so the
# fake rotates a fixed pool instead of reading the (absent) game seed.
SCENARIO_POOL = (
    "A silent monastery above the clouds.",
    "A drowned city beneath a red moon.",
    "A moving fortress in the desert.",
    "A hollow mountain that breathes once an hour.",
    "A library where the books read their visitors.",
    "A caravan of lanterns crossing a frozen sea.",
)
SCENARIO_OPTION_COUNT = 3
CHARACTER_OPTIONS = (
    "A patient archivist who reads locked books.",
    "A retired duelist with a borrowed sword.",
    "A cheerful smuggler with a haunted map.",
)
# Each hero option ships its own stat block, so the fake covers the object
# payload the character-options prompt asks for.
CHARACTER_STATS = (
    {
        "strength": 8,
        "dexterity": 10,
        "constitution": 10,
        "intelligence": 16,
        "wisdom": 14,
        "charisma": 14,
    },
    {
        "strength": 15,
        "dexterity": 14,
        "constitution": 13,
        "intelligence": 10,
        "wisdom": 10,
        "charisma": 10,
    },
    {
        "strength": 10,
        "dexterity": 15,
        "constitution": 11,
        "intelligence": 12,
        "wisdom": 10,
        "charisma": 14,
    },
)


@dataclass(frozen=True)
class FakeEncounter:
    """One floor's canned encounter, in the shape the event prompt asks for."""

    description: str
    event_type: str
    options: tuple[str, ...] = ()
    option_stats: tuple[str | None, ...] = ()
    difficulty: int = 10
    stat: str | None = None
    reward: dict[str, str] | None = None

    def payload(self) -> dict[str, object]:
        return {
            "description": self.description,
            "type": self.event_type,
            "options": list(self.options),
            "optionStats": list(self.option_stats),
            "difficulty": self.difficulty,
            "stat": self.stat,
            "reward": self.reward,
        }


# The floor's number picks the encounter, so consecutive floors stay different.
# Floor 1 keeps the bridge the review and end-to-end tests were written against.
ENCOUNTERS = (
    FakeEncounter(
        description="A rusted bridge groans above a bottomless chasm.",
        event_type="combat",
        options=("Cross carefully", "Cut the ropes", "Call out"),
        option_stats=("dexterity", "strength", None),
        difficulty=10,
    ),
    FakeEncounter(
        description="A blind ferryman waits in a boat that has no oars.",
        event_type="text",
        difficulty=11,
        stat="wisdom",
    ),
    FakeEncounter(
        description="Drowned bells begin to toll beneath the flooded stair.",
        event_type="text",
        difficulty=12,
        stat="charisma",
        reward={
            "name": "Tideworn Bell Clapper",
            "description": "A green-bronze clapper that still hums with the tide.",
            "kind": "treasure",
        },
    ),
    FakeEncounter(
        description="A stone sentinel wakes and blocks the only archway.",
        event_type="combat",
        options=("Duck under its arm", "Shove it back", "Read the runes aloud"),
        option_stats=("dexterity", "strength", "intelligence"),
        difficulty=13,
        stat="strength",
        reward={
            "name": "Sentinel's Keystone",
            "description": "A carved wedge of stone, still warm from the sentinel.",
            "kind": "treasure",
        },
    ),
    FakeEncounter(
        description="A market of mirrors sells back the memories it borrows.",
        event_type="text",
        difficulty=12,
        stat="charisma",
    ),
    FakeEncounter(
        description="An ash wyrm uncoils from the chimney of a burnt lighthouse.",
        event_type="combat",
        options=("Roll beneath the tail", "Brace the door", "Shout a name it knows"),
        option_stats=("dexterity", "constitution", "charisma"),
        difficulty=14,
        stat="dexterity",
        reward={
            "name": "Wyrm-Scale Lantern",
            "description": "A lantern paned with a single black scale.",
            "kind": "tool",
        },
    ),
)
EPILOGUE_TEXT = "The hero returns changed, and the road behind is quiet."
INVALID_JSON_RESPONSE = "This response is deliberately not valid JSON."

_FLOOR_PATTERN = re.compile(r"Floor:\s*(\d+)\s+of\s+(\d+)")
_VERDICT_PATTERN = re.compile(
    r"Dice:[^\n]*?:\s*(critical success|critical failure|success|failure)\."
)
_PLAYER_ACTION_PATTERN = re.compile(r"<player_action>(.*?)</player_action>", re.DOTALL)


class FakeModel(ModelClient):
    """Deterministic local model client for tests and development."""

    def __init__(
        self,
        *,
        success: bool = True,
        delay_ms: int = DEFAULT_FAKE_DELAY_MS,
        fail_mode: str = DEFAULT_FAKE_FAIL_MODE,
        damage: int = 0,
    ) -> None:
        if delay_ms < 0:
            raise ModelConfigurationError("Fake model delay must not be negative")
        if damage < 0:
            raise ModelConfigurationError("Fake model damage must not be negative")
        normalized_fail_mode = fail_mode.strip().lower()
        if normalized_fail_mode not in VALID_FAKE_FAIL_MODES:
            raise ModelConfigurationError(
                f"Invalid fake model failure mode {fail_mode!r}; "
                f"expected one of {sorted(VALID_FAKE_FAIL_MODES)}"
            )
        self.calls: list[str] = []
        self.success = success
        self.delay_ms = delay_ms
        self.fail_mode = normalized_fail_mode
        self.damage = damage
        self._scenario_turn = 0

    def get_response(self, prompt: str) -> str:
        self.calls.append(prompt)
        if self.delay_ms:
            time.sleep(self.delay_ms / 1000)

        if self.fail_mode == "timeout":
            raise ModelTransportError("Fake model timed out")
        if self.fail_mode == "invalid-json":
            return INVALID_JSON_RESPONSE
        if self.fail_mode in {"http-500", "http-502"}:
            status = self.fail_mode.removeprefix("http-")
            raise ModelProviderError(f"Fake model returned HTTP {status}")

        lowered = prompt.lower()
        if "three distinct scenario options" in lowered:
            return self._json_list(self._scenario_options())
        if "three distinct hero character options" in lowered:
            return self._json_object(
                [
                    {"description": description, "stats": stats}
                    for description, stats in zip(CHARACTER_OPTIONS, CHARACTER_STATS)
                ]
            )
        if "create the next encounter" in lowered:
            return self._json_object(self._encounter(prompt).payload())
        if "generate a bizarre or dramatic event" in lowered:
            return ENCOUNTERS[1].description
        if "resolve the player's action" in lowered:
            return self._json_object(self._resolution(prompt))
        if "determine the outcome of an event" in lowered:
            return "true" if self.success else "false"
        if "conclude the event" in lowered:
            return self._outcome(None, self.success)
        if "epilogue" in lowered:
            return EPILOGUE_TEXT
        if "generate a very short and vivid scenario" in lowered:
            return SCENARIO_POOL[0]
        if "create a unique character" in lowered:
            return CHARACTER_OPTIONS[0]
        raise ModelResponseError("Fake model received an unexpected prompt")

    def _scenario_options(self) -> list[str]:
        """Return a rotating window of the scenario pool.

        The create and reroll prompts are byte-identical, so a call counter is
        the only way a reroll can differ. Consecutive windows differ, and the
        cycle is longer than the default reroll budget.
        """
        start = self._scenario_turn % len(SCENARIO_POOL)
        self._scenario_turn += 1
        return [
            SCENARIO_POOL[(start + offset) % len(SCENARIO_POOL)]
            for offset in range(SCENARIO_OPTION_COUNT)
        ]

    @staticmethod
    def _encounter(prompt: str) -> FakeEncounter:
        match = _FLOOR_PATTERN.search(prompt)
        floor = int(match.group(1)) if match else 1
        return ENCOUNTERS[(floor - 1) % len(ENCOUNTERS)]

    def _resolution(self, prompt: str) -> dict[str, object]:
        """Narrate the dice verdict and never propose damage on a success."""
        verdict = self._verdict(prompt)
        if verdict is None:
            success = self.success
        else:
            success = verdict in {"success", "critical success"}
        if success:
            damage = 0
        elif self.damage:
            # Tests and targeted playtests can force a proposal; the service
            # still clamps it to the per-event cap.
            damage = self.damage
        else:
            # A failed action always costs health; a critical failure proposes
            # the per-event cap. The service enforces its own floor anyway.
            damage = 3 if verdict == "critical failure" else 1
        return {
            "success": success,
            "outcome": self._outcome(self._player_action(prompt), success),
            "damage": damage,
        }

    @staticmethod
    def _verdict(prompt: str) -> str | None:
        match = _VERDICT_PATTERN.search(prompt)
        return match.group(1) if match else None

    @staticmethod
    def _player_action(prompt: str) -> str | None:
        # Recent history also carries `player_action` blocks, and the action
        # being resolved comes last.
        matches = _PLAYER_ACTION_PATTERN.findall(prompt)
        if not matches:
            return None
        # The prompt JSON-encodes the action inside the block, so undo that.
        try:
            action = json.loads(matches[-1])
        except ValueError:
            action = matches[-1]
        return action.strip() if isinstance(action, str) and action.strip() else None

    @staticmethod
    def _outcome(action: str | None, success: bool) -> str:
        subject = f'The hero commits to "{action}"' if action else "The hero commits"
        if success:
            return f"{subject} and it works. The way ahead opens."
        return f"{subject} and it fails. The path turns against the hero."

    @staticmethod
    def _json_list(values: list[str]) -> str:
        return json.dumps(values)

    @staticmethod
    def _json_object(value: object) -> str:
        return json.dumps(value)
