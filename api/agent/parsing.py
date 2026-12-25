import json
import math
import re
from dataclasses import dataclass
from typing import Any

from game.core import (
    MAX_IMPROVISATION,
    MAX_RIDDLE_ANSWER_LENGTH,
    MIN_IMPROVISATION,
    ItemKind,
    Stat,
    coerce_item_kind,
    coerce_stat,
)
from game.randomness import Rarity, parse_rarity

# Loot text comes from the model, so it is bounded before it enters game state.
MAX_ITEM_NAME_LENGTH = 60
MAX_ITEM_DESCRIPTION_LENGTH = 200

# The improvisation bonus is deliberately small: the d20 still decides success.
# Its bounds live in game.core so snapshots clamp with the same range.
MAX_ASSESSMENT_NOTE_LENGTH = 80

REWARD_KEYS: tuple[str, ...] = ("reward", "item_reward", "itemReward", "item")


MAX_SENTENCE_WORDS = 30
_SENTENCE_SPLIT_PATTERNS = (
    ", and then ",
    ", and the ",
    ", and a ",
    ", and you ",
    " and then ",
    " and you ",
    " and the ",
    " and a ",
    ", but ",
    ", so ",
)


def _split_long_sentence(sentence: str) -> list[str]:
    if len(sentence.split()) <= MAX_SENTENCE_WORDS:
        return [sentence]
    # Keep quoted questions and inscriptions intact, even when they are long.
    if any(mark in sentence for mark in ('"', '“', '”')):
        return [sentence]
    for pattern in _SENTENCE_SPLIT_PATTERNS:
        index = sentence.find(pattern)
        if index == -1:
            continue
        left = sentence[:index].strip()
        right = sentence[index + len(pattern) :].strip()
        if len(left.split()) < 8 or len(right.split()) < 8:
            continue
        if not left.endswith((".", "!", "?")):
            left += "."
        right = right[0].upper() + right[1:]
        return [left, *_split_long_sentence(right)]
    return [sentence]


def _split_long_sentences(text: str) -> str:
    if len(text.split()) <= MAX_SENTENCE_WORDS:
        return text
    sentences = [
        part
        for part in re.split(r"(?<=[.!?])\s+", text.strip())
        if part
    ]
    lines: list[str] = []
    for sentence in sentences:
        lines.extend(_split_long_sentence(sentence))
    return " ".join(lines)


def normalize_semicolons(text: str) -> str:
    """Break semicolons and long run-ons without spending a repair call.

    Semicolons inside quoted speech or riddles are left untouched so an
    inscription keeps its wording.
    """
    result = text
    if ";" in text:
        parts: list[str] = []
        buffer: list[str] = []
        in_quotes = False
        for character in text:
            if character == '"':
                in_quotes = not in_quotes
            elif character == "“":
                in_quotes = True
            elif character == "”":
                in_quotes = False
            if character == ";" and not in_quotes:
                part = "".join(buffer).strip()
                if part:
                    parts.append(part)
                buffer = []
            else:
                buffer.append(character)
        tail = "".join(buffer).strip()
        if tail:
            parts.append(tail)
        if not parts:
            return ""
        result = parts[0]
        for part in parts[1:]:
            if result and not result.endswith((".", "!", "?")):
                result += "."
            result += " " + part[0].upper() + part[1:]
    return _split_long_sentences(result)


def _strip_code_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def extract_json(text: str, *, allow_embedded: bool = True) -> Any:
    cleaned = _strip_code_fences(text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        if not allow_embedded:
            raise ValueError("Model response did not contain a complete JSON document") from None

    decoder = json.JSONDecoder()
    for index, character in enumerate(cleaned):
        if character not in "[{":
            continue
        try:
            value, _ = decoder.raw_decode(cleaned[index:])
            return value
        except json.JSONDecodeError:
            continue
    raise ValueError("Model response did not contain valid JSON")


def _coerce_difficulty(value: object) -> int | None:
    """Read a difficulty hint, ignoring anything that is not a plain number."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


@dataclass(frozen=True)
class ParsedReward:
    """An item reward proposed by the model, before the service draws its rarity."""

    name: str
    description: str = ""
    kind: ItemKind = "treasure"
    rarity: Rarity | None = None


def _parse_reward(value: object) -> ParsedReward | None:
    """Validate an optional reward, dropping it instead of failing the event.

    A malformed reward never invalidates the encounter: the model did not have
    to offer loot, so the event simply has none.
    """
    if not isinstance(value, dict):
        return None

    name = value.get("name")
    if not isinstance(name, str) or not name.strip():
        return None

    description = value.get("description")
    if description is None:
        description = ""
    if not isinstance(description, str):
        return None

    kind = value.get("kind")
    if kind is not None and not isinstance(kind, str):
        return None

    return ParsedReward(
        name=name.strip()[:MAX_ITEM_NAME_LENGTH],
        description=description.strip()[:MAX_ITEM_DESCRIPTION_LENGTH],
        kind=coerce_item_kind(kind),
        # The rarity is only a hint; an unknown value is dropped, not fatal.
        rarity=parse_rarity(value.get("rarity")),
    )


@dataclass(frozen=True)
class ParsedEvent:
    """Event payload as returned by the model, before the service validates it."""

    description: str
    event_type: str
    options: list[str]
    difficulty: int | None = None
    stat: str | None = None
    rarity: Rarity | None = None
    reward: ParsedReward | None = None
    option_stats: tuple[Stat | None, ...] = ()
    riddle_answer: str | None = None


def _parse_riddle_answer(value: object) -> str | None:
    """Read a hidden riddle answer, dropping anything unusable."""
    if not isinstance(value, str):
        return None
    answer = " ".join(value.split())[:MAX_RIDDLE_ANSWER_LENGTH].strip()
    return answer or None


def _parse_option_stats(raw_stats: object, options: list[str]) -> tuple[Stat | None, ...]:
    """Align one ability tag per option, dropping the list on a mismatch.

    Nothing depends on the tags, so a malformed or misaligned list never
    invalidates the encounter: the options simply roll without a modifier.
    """
    if not isinstance(raw_stats, list) or len(raw_stats) != len(options):
        return ()
    return tuple(coerce_stat(value) for value in raw_stats)


def parse_event(text: str) -> ParsedEvent:
    try:
        data = extract_json(text)
    except ValueError:
        description = _strip_code_fences(text)
        if not description:
            raise ValueError("Model response did not contain an event")
        return ParsedEvent(
            description=normalize_semicolons(description),
            event_type="text",
            options=[],
        )

    if not isinstance(data, dict):
        raise ValueError("Event response must be a JSON object")

    description = data.get("description") or data.get("event")
    if not isinstance(description, str) or not description.strip():
        raise ValueError("Event response did not contain a description")

    event_type = str(data.get("type") or data.get("encounterType") or "text").lower()
    if event_type not in {"text", "combat"}:
        event_type = "combat" if data.get("options") else "text"

    raw_options = data.get("options", [])
    if not isinstance(raw_options, list):
        raise ValueError("Event options must be a list")
    if any(not isinstance(option, str) for option in raw_options):
        raise ValueError("Event options must be strings")
    options = list(raw_options)

    if event_type == "combat" and not options:
        options = ["Attack", "Defend", "Try something clever"]

    raw_stat = data.get("stat") or data.get("primary_stat") or data.get("primaryStat")
    stat = raw_stat.strip().lower() if isinstance(raw_stat, str) and raw_stat.strip() else None

    # The model may suggest a rarity; the service still draws the real one.
    raw_rarity = data.get("rarity") or data.get("event_rarity") or data.get("eventRarity")

    reward = None
    for key in REWARD_KEYS:
        if key in data:
            reward = _parse_reward(data.get(key))
            break

    raw_answer = data.get(
        "answer",
        data.get("riddleAnswer", data.get("riddle_answer")),
    )

    return ParsedEvent(
        description=normalize_semicolons(description.strip()),
        event_type=event_type,
        options=options,
        difficulty=_coerce_difficulty(data.get("difficulty")),
        stat=stat,
        rarity=parse_rarity(raw_rarity),
        reward=reward,
        option_stats=_parse_option_stats(
            data.get("optionStats", data.get("option_stats")),
            options,
        ),
        riddle_answer=_parse_riddle_answer(raw_answer),
    )


class _ResolutionObject(dict):
    def __init__(self, pairs):
        super().__init__(pairs)
        self.success_count = sum(key == "success" for key, _ in pairs)


@dataclass(frozen=True)
class ParsedResolution:
    """A parsed action resolution, including any damage the model proposed."""

    success: bool
    outcome: str
    damage: int = 0


def _coerce_damage(value: object) -> int:
    """Read a non-negative damage proposal, defaulting to none."""
    if isinstance(value, bool):
        return 0
    try:
        damage = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0
    return max(0, damage)


def parse_resolution_detail(text: str) -> ParsedResolution:
    """Parse a resolution response, keeping the proposed damage."""
    outcome = _strip_code_fences(text)
    verdict = re.match(r"^(true|false|success|failure)\s*[:.\-]\s*\S", outcome, re.IGNORECASE)
    if verdict:
        return ParsedResolution(
            success=verdict.group(1).lower() in {"true", "success"},
            outcome=normalize_semicolons(outcome),
        )

    data = json.loads(outcome, object_pairs_hook=_ResolutionObject)
    if isinstance(data, _ResolutionObject) and data.success_count > 1:
        raise ValueError("Resolution response contains duplicate success verdicts")
    if not isinstance(data, dict) or not isinstance(data.get("success"), bool):
        raise ValueError("Resolution response must contain a boolean success verdict")
    damage = _coerce_damage(
        data.get("damage", data.get("hpDamage", data.get("hp_damage")))
    )
    for key in ("outcome", "description", "narrative"):
        outcome = data.get(key)
        if isinstance(outcome, str) and outcome.strip():
            return ParsedResolution(
                success=data["success"],
                outcome=normalize_semicolons(outcome.strip()),
                damage=damage,
            )
    raise ValueError("Model response did not contain an outcome")


def parse_resolution(text: str) -> tuple[bool, str]:
    """Parse a resolution response into its verdict and narrative."""
    parsed = parse_resolution_detail(text)
    return parsed.success, parsed.outcome


@dataclass(frozen=True)
class ParsedAssessment:
    """A bounded pre-roll judgment of how well a free-text action fits."""

    stat: Stat | None
    improvisation: int
    note: str = ""
    # True only when the encounter asked a riddle or direct question and the
    # player's answer solved it; a solved riddle skips the die roll.
    solves_riddle: bool = False


def _coerce_improvisation(value: object) -> int | None:
    """Read an improvisation score, clamping it to the supported range."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            return None
    else:
        return None
    if not math.isfinite(number):
        return None
    return max(MIN_IMPROVISATION, min(MAX_IMPROVISATION, int(round(number))))


def parse_action_assessment(text: str) -> ParsedAssessment:
    """Parse the advisory assessment that feeds the improvisation bonus.

    The call is advisory, so this is strict only about the score: anything else
    that is malformed degrades to no ability and no note rather than failing
    the turn.
    """
    data = extract_json(text)
    if not isinstance(data, dict):
        raise ValueError("Assessment response must be a JSON object")
    score = _coerce_improvisation(
        data.get("improvisation", data.get("bonus", data.get("flair")))
    )
    if score is None:
        raise ValueError("Assessment response must contain an improvisation score")

    raw_stat = data.get("stat", data.get("ability"))
    stat = coerce_stat(raw_stat) if isinstance(raw_stat, str) else None
    raw_note = data.get("note", data.get("reason"))
    note = ""
    if isinstance(raw_note, str):
        note = " ".join(raw_note.split())[:MAX_ASSESSMENT_NOTE_LENGTH].strip()
    raw_solved = data.get(
        "solvesRiddle",
        data.get("solves_riddle", data.get("solved")),
    )
    return ParsedAssessment(
        stat=stat,
        improvisation=score,
        note=note,
        solves_riddle=raw_solved is True,
    )
