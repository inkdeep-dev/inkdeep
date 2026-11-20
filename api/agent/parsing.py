import json
import re
from dataclasses import dataclass
from typing import Any

from game.core import ItemKind, Stat, coerce_item_kind, coerce_stat
from game.randomness import Rarity, parse_rarity

# Loot text comes from the model, so it is bounded before it enters game state.
MAX_ITEM_NAME_LENGTH = 60
MAX_ITEM_DESCRIPTION_LENGTH = 200

REWARD_KEYS: tuple[str, ...] = ("reward", "item_reward", "itemReward", "item")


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


def _fallback_lines(text: str) -> list[str]:
    lines: list[str] = []
    for raw_line in _strip_code_fences(text).splitlines():
        line = re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", raw_line).strip()
        line = line.strip('"').strip("'").strip()
        if line:
            lines.append(line)
    return lines


def parse_string_list(
    text: str,
    *,
    expected: int = 3,
    keys: tuple[str, ...] = ("scenarios", "characters", "options", "items"),
) -> list[str]:
    try:
        data = extract_json(text)
    except ValueError:
        data = None

    values: list[Any] | None = None
    if isinstance(data, list):
        values = data
    elif isinstance(data, dict):
        for key in keys:
            candidate = data.get(key)
            if isinstance(candidate, list):
                values = candidate
                break

    if values is None:
        values = _fallback_lines(text)

    if any(not isinstance(value, str) for value in values):
        raise ValueError("Option entries must be strings")
    strings = [value.strip() for value in values if value.strip()]
    if len(strings) < expected:
        raise ValueError(
            f"Expected at least {expected} options, received {len(strings)}"
        )
    return strings[:expected]


@dataclass(frozen=True)
class ParsedCharacterOption:
    """One hero option: a description plus its proposed ability scores."""

    description: str
    stats: dict[str, object]


def _parse_character_entry(value: object) -> ParsedCharacterOption:
    if isinstance(value, str):
        return ParsedCharacterOption(description=value.strip(), stats={})
    if isinstance(value, dict):
        description = value.get("description") or value.get("character")
        if not isinstance(description, str) or not description.strip():
            raise ValueError("Character option description must be a string")
        raw_stats = value.get("stats")
        # The service normalizes scores; the parser only checks the container.
        stats = raw_stats if isinstance(raw_stats, dict) else {}
        return ParsedCharacterOption(description=description.strip(), stats=stats)
    raise ValueError("Character options must be strings or objects")


def parse_character_options(
    text: str, *, expected: int = 3
) -> list[ParsedCharacterOption]:
    """Parse hero options, accepting both plain strings and objects with stats."""
    try:
        data = extract_json(text)
    except ValueError:
        data = None

    values: list[Any] | None = None
    if isinstance(data, list):
        values = data
    elif isinstance(data, dict):
        candidate = data.get("characters")
        if isinstance(candidate, list):
            values = candidate
    if values is None:
        values = _fallback_lines(text)

    options = [
        option
        for option in (_parse_character_entry(value) for value in values)
        if option.description
    ]
    if len(options) < expected:
        raise ValueError(
            f"Expected at least {expected} options, received {len(options)}"
        )
    return options[:expected]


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
        return ParsedEvent(description=description, event_type="text", options=[])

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

    return ParsedEvent(
        description=description.strip(),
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
            outcome=outcome,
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
                outcome=outcome.strip(),
                damage=damage,
            )
    raise ValueError("Model response did not contain an outcome")


def parse_resolution(text: str) -> tuple[bool, str]:
    """Parse a resolution response into its verdict and narrative."""
    parsed = parse_resolution_detail(text)
    return parsed.success, parsed.outcome
