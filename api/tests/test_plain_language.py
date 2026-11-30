"""Player-facing text must stay clear without becoming complicated.

These tests guard the prompts and the fixed copy that no model rewrites. The
model's own output is checked in live runs, since no unit test can judge it.
"""

import re

from agent.prompts import (
    ACTION_ASSESSMENT,
    ACTION_RESOLUTION,
    DETERMINE_EVENT_OUTCOME,
    EPILOGUE_GENERATION,
    EVENT_GENERATION,
    EVENT_GENERATION_JSON,
    EVENT_SCHEMA,
    PLAIN_LANGUAGE_RULES,
    PLAIN_OPTION_RULES,
)
from agent.safety import (
    SAFE_EVENT_FALLBACK,
    SAFE_NARRATIVE_FALLBACK,
    SAFE_OPTION_FALLBACK,
    SAFE_OUTCOME_FALLBACK,
)
from game.archetypes import ARCHETYPES
from game.premise import PREMISES
from game.shop import SHOP_CATALOG

PLAYER_PROMPTS = (
    EVENT_GENERATION,
    EVENT_GENERATION_JSON,
    ACTION_ASSESSMENT,
    ACTION_RESOLUTION,
    DETERMINE_EVENT_OUTCOME,
    EPILOGUE_GENERATION,
)

FIXED_COPY = {
    **PREMISES,
    **{archetype.key: archetype.blurb for archetype in ARCHETYPES},
    **{item.item_id: item.description for item in SHOP_CATALOG},
    "event_fallback": SAFE_EVENT_FALLBACK,
    "outcome_fallback": SAFE_OUTCOME_FALLBACK,
    "option_fallback": SAFE_OPTION_FALLBACK,
    "narrative_fallback": SAFE_NARRATIVE_FALLBACK,
}

MAX_SENTENCE_WORDS = 20


def split_sentences(text: str) -> list[str]:
    return [part for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part]


def test_every_player_prompt_requires_plain_language() -> None:
    for prompt in PLAYER_PROMPTS:
        assert PLAIN_LANGUAGE_RULES in prompt


def test_event_prompts_require_short_options() -> None:
    for prompt in (EVENT_GENERATION_JSON, EVENT_SCHEMA):
        assert PLAIN_OPTION_RULES in prompt


def test_fixed_copy_uses_short_sentences() -> None:
    for key, text in FIXED_COPY.items():
        for sentence in split_sentences(text):
            words = len(sentence.split())
            assert words <= MAX_SENTENCE_WORDS, (
                f"{key}: sentence has {words} words: {sentence}"
            )


def test_fixed_copy_avoids_hard_punctuation() -> None:
    for key, text in FIXED_COPY.items():
        assert ";" not in text, key
        assert "—" not in text, key
