import json
import re
from dataclasses import dataclass
from typing import Any

from game.randomness import Rarity, parse_rarity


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
class ParsedEvent:
    """Event payload as returned by the model, before the service validates it."""

    description: str
    event_type: str
    options: list[str]
    difficulty: int | None = None
    stat: str | None = None
    rarity: Rarity | None = None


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

    return ParsedEvent(
        description=description.strip(),
        event_type=event_type,
        options=options,
        difficulty=_coerce_difficulty(data.get("difficulty")),
        stat=stat,
        rarity=parse_rarity(raw_rarity),
    )


class _ResolutionObject(dict):
    def __init__(self, pairs):
        super().__init__(pairs)
        self.success_count = sum(key == "success" for key, _ in pairs)


def parse_resolution(text: str) -> tuple[bool, str]:
    outcome = _strip_code_fences(text)
    verdict = re.match(r"^(true|false|success|failure)\s*[:.\-]\s*\S", outcome, re.IGNORECASE)
    if verdict:
        return verdict.group(1).lower() in {"true", "success"}, outcome

    data = json.loads(outcome, object_pairs_hook=_ResolutionObject)
    if isinstance(data, _ResolutionObject) and data.success_count > 1:
        raise ValueError("Resolution response contains duplicate success verdicts")
    if not isinstance(data, dict) or not isinstance(data.get("success"), bool):
        raise ValueError("Resolution response must contain a boolean success verdict")
    for key in ("outcome", "description", "narrative"):
        outcome = data.get(key)
        if isinstance(outcome, str) and outcome.strip():
            return data["success"], outcome.strip()
    raise ValueError("Model response did not contain an outcome")
