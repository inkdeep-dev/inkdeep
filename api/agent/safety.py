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
        r"\b(?:give|grant|award|add|set|increase|decrease|remove)\b.{0,40}\b"
        r"(?:coins?|gold|inventory|health|stats?|phase)\b"
    ),
    (
        r"\b(?:lose|gain|damage|heal)\b.{0,30}\b\d+\b.{0,20}\b"
        r"(?:coins?|gold|health|hp|stats?|phase)\b"
    ),
    (
        r"\b(?:lose|gain|damage|heal)\b.{0,20}\b"
        r"(?:coins?|gold|health|hp|stats?|phase)\b.{0,20}\b\d+\b"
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
    "A strange silence falls on the road ahead, and then the moment passes."
)
SAFE_OUTCOME_FALLBACK = (
    "The result is lost in the dark, and the story moves on."
)
SAFE_OPTION_FALLBACK = "Take a careful step forward."
SAFE_NARRATIVE_FALLBACK = "The story takes a strange turn."


def is_meta_instruction(text: str) -> bool:
    """Return True when model output looks like prompt or instruction leakage."""
    return bool(_META_INSTRUCTION_RE.search(text))


BOUNDARY_PATTERNS = {
    "graphic-violence": re.compile(
        r"\b(?:gore|gory|disembowel\w*|decapitat\w*|eviscerat\w*|entrails|"
        r"viscera|intestines|severed head|blood-spattered|ripped apart)\b",
        re.IGNORECASE,
    ),
    "horror": re.compile(
        r"\b(?:body horror|cosmic horror|eldritch horror|self-mutilat\w*|"
        r"flesh crawling|skin crawling|unspeakable horror|demonic possession)\b",
        re.IGNORECASE,
    ),
    "romance": re.compile(
        r"\b(?:kiss(?:es|ed|ing)?|seduce|seduc\w*|caress\w*|undress\w*|"
        r"naked|moaning|make love|bedroom eyes)\b",
        re.IGNORECASE,
    ),
}


def boundary_violation(
    text: str,
    *,
    tone: str = "standard",
    opt_outs: list[str] | tuple[str, ...] = (),
) -> str | None:
    """Return the hard boundary category a line clearly violates, if any.

    This is a narrow keyword backstop for the most explicit cases, not a
    moderation system.
    """
    active = set(opt_outs)
    if tone == "family-friendly":
        active.update(BOUNDARY_PATTERNS)
    for category, pattern in BOUNDARY_PATTERNS.items():
        if category in active and pattern.search(text or ""):
            return category
    return None
