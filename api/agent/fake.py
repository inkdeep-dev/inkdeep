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
EVENT_DESCRIPTION = "A rusted bridge groans above a bottomless chasm."
INVALID_JSON_RESPONSE = "This response is deliberately not valid JSON."


class FakeModel(ModelClient):
    """Deterministic local model client for tests and development."""

    def __init__(
        self,
        *,
        success: bool = True,
        delay_ms: int = DEFAULT_FAKE_DELAY_MS,
        fail_mode: str = DEFAULT_FAKE_FAIL_MODE,
    ) -> None:
        if delay_ms < 0:
            raise ModelConfigurationError("Fake model delay must not be negative")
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
            return self._json_list(CHARACTER_OPTIONS)
        if "create the next encounter" in lowered:
            return self._json_object(
                {
                    "description": EVENT_DESCRIPTION,
                    "type": "combat",
                    "options": ["Cross carefully", "Cut the ropes", "Call out"],
                }
            )
        if "generate a bizarre or dramatic event" in lowered:
            return EVENT_DESCRIPTION
        if "resolve the player's action" in lowered:
            return self._json_object(
                {
                    "success": self.success,
                    "outcome": "The bridge holds, but something answers from below.",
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
    def _json_object(value: dict[str, object]) -> str:
        import json

        return json.dumps(value)
