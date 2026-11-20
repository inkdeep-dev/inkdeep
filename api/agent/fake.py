import time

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

SCENARIO_OPTIONS = (
    "A silent monastery above the clouds.",
    "A drowned city beneath a red moon.",
    "A moving fortress in the desert.",
)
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
EVENT_DESCRIPTION = "A rusted bridge groans above a bottomless chasm."
EVENT_OPTIONS = ("Cross carefully", "Cut the ropes", "Call out")
EVENT_OPTION_STATS = ("dexterity", "strength", None)
INVALID_JSON_RESPONSE = "This response is deliberately not valid JSON."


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
        if "three distinct scenario options" in lowered:
            return self._json_list(SCENARIO_OPTIONS)
        if "three distinct hero character options" in lowered:
            return self._json_object(
                [
                    {"description": description, "stats": stats}
                    for description, stats in zip(CHARACTER_OPTIONS, CHARACTER_STATS)
                ]
            )
        if "create the next encounter" in lowered:
            return self._json_object(
                {
                    "description": EVENT_DESCRIPTION,
                    "type": "combat",
                    "options": list(EVENT_OPTIONS),
                    "optionStats": list(EVENT_OPTION_STATS),
                }
            )
        if "generate a bizarre or dramatic event" in lowered:
            return EVENT_DESCRIPTION
        if "resolve the player's action" in lowered:
            return self._json_object(
                {
                    "success": self.success,
                    "outcome": "The bridge holds, but something answers from below.",
                    "damage": self.damage,
                }
            )
        if "determine the outcome of an event" in lowered:
            return "true" if self.success else "false"
        if "conclude the event" in lowered:
            return "The bridge holds, but something answers from below."
        if "epilogue" in lowered:
            return "The hero returns changed, and the road behind is quiet."
        if "generate a very short and vivid scenario" in lowered:
            return SCENARIO_OPTIONS[0]
        if "create a unique character" in lowered:
            return CHARACTER_OPTIONS[0]
        raise ModelResponseError("Fake model received an unexpected prompt")

    @staticmethod
    def _json_list(values: tuple[str, ...]) -> str:
        import json

        return json.dumps(list(values))

    @staticmethod
    def _json_object(value: object) -> str:
        import json

        return json.dumps(value)
