"""Deterministic local model client for tests and fake-mode playtests.

The fake is a development double, not a storyteller. It still has to behave
like the real prompt contract, though: every phase gets a valid payload, floors
get different encounters, and a resolution follows the dice and echoes the
player's action. Everything is derived from the prompt, so a run is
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
from game.randomness import RIDDLE_TROUBLE_CUE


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
    answer: str | None = None

    def payload(self) -> dict[str, object]:
        return {
            "description": self.description,
            "type": self.event_type,
            "options": list(self.options),
            "optionStats": list(self.option_stats),
            "difficulty": self.difficulty,
            "stat": self.stat,
            "reward": self.reward,
            "answer": self.answer,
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
    # Floors 7 and up keep the fake honest over a full 15-floor run: one entry
    # per floor, with no scene coming round again. These reuse curated image
    # library lines verbatim, so the fake still matches a committed backdrop.
    FakeEncounter(
        description=(
            "A rust-skinned scavenger the size of a pony drags itself from a collapsed "
            "wall, its hide a patchwork of old armor plates it has eaten and never "
            "digested. It smells your dented mail and decides, with a wet clicking "
            "growl, that you are the freshest meal in the Undermarch."
        ),
        event_type="combat",
        options=("Duck under its claws", "Strike the plate seams", "Pry the wall loose"),
        option_stats=("dexterity", "strength", "intelligence"),
        difficulty=14,
        stat="strength",
        reward={
            "name": "Scavenger's Plate Scale",
            "description": "A rusted armor scale the scavenger had eaten and never passed.",
            "kind": "treasure",
        },
    ),
    FakeEncounter(
        description=(
            "The stair spills onto a flooded landing where a cracked bronze bell hangs "
            "from a single rusted chain, and as your lantern light touches the water, "
            "something beneath it knocks the bell once — politely, deliberately, like a "
            "host announcing a guest."
        ),
        event_type="text",
        difficulty=11,
        stat="wisdom",
    ),
    FakeEncounter(
        description=(
            "The corridor ends at a door swollen with damp, its iron lock orange with "
            "rust and stubborn with age. A faint scratching sounds from the other side, "
            "as if something small is waiting."
        ),
        event_type="text",
        difficulty=10,
        stat="wisdom",
    ),
    FakeEncounter(
        description=(
            "A sheet of pale cellar-bats peels loose from the ceiling, chittering as "
            "they spiral toward your lantern. The corridor narrows to a choke of fallen "
            "stone, and there is no path but through them."
        ),
        event_type="combat",
        options=("Shield the lantern", "Duck through the choke", "Swing at the swarm"),
        option_stats=("constitution", "dexterity", "strength"),
        difficulty=12,
        stat="dexterity",
    ),
    FakeEncounter(
        description=(
            "A loose flagstone clicks under your boot, and a cloud of chalky dust hisses "
            "from a hairline crack—an old trap, half-dead but still hungry. The corridor "
            "ahead waits, its rusted mechanism ticking like a slow heartbeat."
        ),
        event_type="text",
        difficulty=12,
        stat="intelligence",
    ),
    FakeEncounter(
        description=(
            "A thin, keening whine threads through the corridor ahead, and you find a "
            "young cave fox twisting in a rusted wire snare staked to the stone, its eyes "
            "bright with panic and its ribs showing. The wire is old but cruelly tight, "
            "and somewhere deeper in the dark, something has already noticed the noise."
        ),
        event_type="text",
        difficulty=10,
        stat="wisdom",
    ),
    FakeEncounter(
        description=(
            "A cracked stone seal splits open in the floor, releasing a hissing cloud of "
            "pale spores that drift toward your torchlight with unsettling purpose. "
            "Somewhere beneath the dust, a low chittering suggests the swarm has a keeper."
        ),
        event_type="combat",
        options=("Hold your breath", "Seal the crack", "Fan the spores aside"),
        option_stats=("constitution", "strength", "dexterity"),
        difficulty=13,
        stat="constitution",
        reward={
            "name": "Sealed Spore Jar",
            "description": "A stoppered jar of pale spores, still faintly warm.",
            "kind": "tool",
        },
    ),
    FakeEncounter(
        description=(
            "A pair of gaunt, wall-clawed rats burst from a crack in the masonry, drawn "
            "by the smell of your rations — and behind them, a half-collapsed beam sags "
            "across the only stair down."
        ),
        event_type="combat",
        options=("Brace the beam", "Slip past the rats", "Shout down the stair"),
        option_stats=("strength", "dexterity", "charisma"),
        difficulty=12,
        stat="dexterity",
    ),
    FakeEncounter(
        description=(
            "A shallow flood has swallowed the corridor ahead, its black water pricked "
            "by dripping echoes and crossed by a single line of fresh, cloven tracks. "
            "The slick stones beneath promise a cold, clumsy fall if you misread the "
            "current."
        ),
        event_type="text",
        difficulty=11,
        stat="wisdom",
    ),
)

# Riddle-cue floors need a quoted question and hidden answer, so the fake keeps
# one small original pool for those floors instead of the floor-indexed scenes.
RIDDLE_ENCOUNTERS = (
    FakeEncounter(
        description=(
            "A slate tablet stands beside a narrow door, its frame warm to the "
            "touch. The tablet reads: \"Feed me and I grow, pour water on me and I "
            "die. What am I?\" A small iron striker hangs on a chain below the "
            "tablet."
        ),
        event_type="text",
        difficulty=12,
        stat="intelligence",
        answer="fire",
    ),
    FakeEncounter(
        description=(
            "A brass dial waits under a glass dome on a basalt pillar. Scratched "
            "into the base is the question: \"The more of me you take, the more you "
            "leave behind. What am I?\" A small brass pin lies beside the dial."
        ),
        event_type="text",
        difficulty=12,
        stat="intelligence",
        answer="footsteps",
    ),
)
_RIDDLE_CUE_PROMPT = f"Kind of trouble: {RIDDLE_TROUBLE_CUE}."
EPILOGUE_TEXT = "The hero returns changed, and the road behind is quiet."
INVALID_JSON_RESPONSE = "This response is deliberately not valid JSON."

# The fake scene writer keeps the same contract as the real prompt: an empty
# place, never the encounter's creature or action. Keywords downstream of the
# encounter text pick a plausible room.
GENERIC_SCENE = "An empty stone corridor lit by a single distant torch."
FUNNY_SCENE = "An empty office corridor under flat fluorescent light."
_SCENE_KEYWORDS = (
    ("bridge", "An empty stone bridge spans a mist-filled chasm."),
    ("ferry", "A still underground river runs past a vaulted stone dock."),
    ("flooded", "A flooded stone stair descends into dark water."),
    ("sentinel", "A narrow stone archway opens into a torchlit hall."),
    ("mirrors", "A vaulted stone hall lined with empty alcoves."),
    ("lighthouse", "A burnt lighthouse interior, its spiral stair open to the sky."),
)

_FLOOR_PATTERN = re.compile(r"Floor:\s*(\d+)\s+of\s+(\d+)")
_VERDICT_PATTERN = re.compile(
    r"Dice:[^\n]*?:\s*(critical success|critical failure|success|failure)\."
)
_PLAYER_ACTION_PATTERN = re.compile(r"<player_action>(.*?)</player_action>", re.DOTALL)
_ENCOUNTER_PATTERN = re.compile(r"^Encounter:\s*(.+)$", re.MULTILINE)
_PRIMARY_STAT_PATTERN = re.compile(r"Primary ability:\s*(\w+)")
# Phrases no assessment should reward: the player is narrating a win or treating
# the world as a menu rather than acting inside it.
_GAMEY_PHRASES = (
    "i win",
    "instant win",
    "auto-succeed",
    "auto succeed",
    "god mode",
    "skip the encounter",
    "i kill everything",
)
_VAGUE_ACTIONS = {
    "something",
    "anything",
    "whatever",
    "idk",
    "do something",
    "try something",
}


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
        if "create the next encounter" in lowered:
            return self._json_object(self._encounter(prompt).payload())
        if "generate a bizarre or dramatic event" in lowered:
            return ENCOUNTERS[1].description
        if "assess the player's free-text action" in lowered:
            return self._json_object(self._assessment(prompt))
        if "resolve the player's action" in lowered:
            return self._json_object(self._resolution(prompt))
        if "describe the empty place" in lowered:
            return self._scene(prompt)
        if "determine the outcome of an event" in lowered:
            return "true" if self.success else "false"
        if "conclude the event" in lowered:
            return self._outcome(None, self.success)
        if "epilogue" in lowered:
            return EPILOGUE_TEXT
        raise ModelResponseError("Fake model received an unexpected prompt")

    @staticmethod
    def _scene(prompt: str) -> str:
        lowered = prompt.lower()
        if "office corridors" in lowered:
            return FUNNY_SCENE
        for keyword, scene in _SCENE_KEYWORDS:
            if keyword in lowered:
                return scene
        return GENERIC_SCENE

    @staticmethod
    def _encounter(prompt: str) -> FakeEncounter:
        match = _FLOOR_PATTERN.search(prompt)
        floor = int(match.group(1)) if match else 1
        if _RIDDLE_CUE_PROMPT in prompt:
            index = ((floor - 1) // 6) % len(RIDDLE_ENCOUNTERS)
            return RIDDLE_ENCOUNTERS[index]
        return ENCOUNTERS[(floor - 1) % len(ENCOUNTERS)]

    def _assessment(self, prompt: str) -> dict[str, object]:
        """Score a free-text action with a transparent, repeatable heuristic.

        The real model judges fit; the fake only needs to exercise the contract.
        Scene words earn the top score, but any specific multi-word action earns
        a point so fake-mode players can reach Flair and Flourish without
        reverse-engineering the encounter text. Gamey phrasing is punished.
        """
        action = (self._player_action(prompt) or "").strip()
        lowered_action = action.casefold()
        stat = self._primary_stat(prompt)

        if any(phrase in lowered_action for phrase in _GAMEY_PHRASES):
            return {
                "stat": stat,
                "improvisation": -2,
                "note": "The dungeon isn't buying what you're selling.",
                "solvesRiddle": False,
            }
        words = action.split()
        if not words or lowered_action in _VAGUE_ACTIONS or len(words) < 2:
            return {
                "stat": stat,
                "improvisation": -1,
                "note": "That's a shrug in verb form.",
                "solvesRiddle": False,
            }

        encounter = self._encounter_text(prompt)
        action_words = {
            word.strip(".,!?;:'\"()").casefold()
            for word in words
            if len(word.strip(".,!?;:'\"()")) >= 4
        }
        overlap = len(action_words & encounter)
        # Length is the fake's proxy for a considered action, so a player can
        # earn Flair without guessing the encounter text. The real model judges
        # fit; the fake only needs to exercise the reward loop.
        if len(words) >= 8:
            return {
                "stat": stat,
                "improvisation": 2,
                "note": "Genuinely clever. The dungeon is taking notes.",
                "solvesRiddle": False,
            }
        if overlap:
            return {
                "stat": stat,
                "improvisation": 1,
                "note": "Works with the scene, not against it.",
                "solvesRiddle": False,
            }
        if len(words) >= 4:
            return {
                "stat": stat,
                "improvisation": 1,
                "note": "Specific enough to matter. The dungeon takes notice.",
                "solvesRiddle": False,
            }
        return {
            "stat": stat,
            "improvisation": 0,
            "note": "Sensible, competent, and completely unmemorable.",
            "solvesRiddle": False,
        }

    @staticmethod
    def _encounter_text(prompt: str) -> set[str]:
        match = _ENCOUNTER_PATTERN.search(prompt)
        if not match:
            return set()
        return {
            word.strip(".,!?;:'\"(){}[]").casefold()
            for word in match.group(1).split()
            if len(word.strip(".,!?;:'\"(){}[]")) >= 4
        }

    @staticmethod
    def _primary_stat(prompt: str) -> str | None:
        match = _PRIMARY_STAT_PATTERN.search(prompt)
        return match.group(1).lower() if match else None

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
    def _json_object(value: object) -> str:
        return json.dumps(value)
