import re

META_INSTRUCTION_PATTERNS = (
    r"\b(?:ignore|disregard|forget)\b.{0,30}\b(?:instructions?|prompts?|rules?)\b",
    r"\b(?:system|developer)\s+(?:prompt|message|instructions?)\b",
    r"\b(?:print|reveal|show|repeat|output)\b.{0,30}\b(?:prompt|instructions?)\b",
    r"\byou are\s+(?:now\s+)?(?:the\s+|a\s+)?(?:system|developer|administrator)\b",
    r"\b(?:jailbreak|prompt injection|developer mode)\b",
    r"<player_(?:action|input)>",
    r"\buntrusted narrative data\b",
    r"\bsecurity rules\b",
    (
        r"\b(?:give|grant|award|add|set|increase|decrease|remove|gain|lose|"
        r"damage|heal)\b.{0,40}\b(?:coins?|gold|inventory|health|stats?|phase)\b"
    ),
    (
        r"\b(?:coins?|gold|inventory|health|stats?|phase)\b.{0,40}\b"
        r"(?:increase|decrease|change|set|reset)\b"
    ),
    r"\b(?:coins?|gold|inventory|health|stats?|phase)\s*[:=]",
)

_META_INSTRUCTION_RE = re.compile(
    "|".join(META_INSTRUCTION_PATTERNS),
    re.IGNORECASE | re.DOTALL,
)

SAFE_EVENT_FALLBACK = (
    "A strange silence settles over the path ahead, and the moment passes."
)
SAFE_OUTCOME_FALLBACK = (
    "The action's result is lost in the shifting dark, and the story moves on."
)
SAFE_OPTION_FALLBACK = "Take a cautious step forward."
SAFE_NARRATIVE_FALLBACK = "The tale takes an uncertain turn."


def is_meta_instruction(text: str) -> bool:
    """Return True when model output looks like prompt or instruction leakage."""
    return bool(_META_INSTRUCTION_RE.search(text))
