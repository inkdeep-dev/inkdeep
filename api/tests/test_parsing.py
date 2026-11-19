import json

import pytest

from agent.parsing import extract_json, parse_event, parse_resolution, parse_string_list


def test_extract_json_handles_code_fences() -> None:
    assert extract_json('```json\n{"success": true}\n```') == {"success": True}


def test_extract_json_finds_embedded_object() -> None:
    assert extract_json('Result: {"success": false} done') == {"success": False}


def test_parse_string_list_falls_back_to_lines() -> None:
    text = "1. First option\n2. Second option\n3. Third option"
    assert parse_string_list(text) == [
        "First option",
        "Second option",
        "Third option",
    ]


def test_parse_string_list_rejects_short_results() -> None:
    with pytest.raises(ValueError):
        parse_string_list('["Only one"]')


def test_parse_event_supplies_combat_fallback_options() -> None:
    description, event_type, options = parse_event(
        '{"description": "A dragon wakes.", "type": "combat"}'
    )
    assert description == "A dragon wakes."
    assert event_type == "combat"
    assert options == ["Attack", "Defend", "Try something clever"]


def test_parse_event_accepts_plain_text() -> None:
    description, event_type, options = parse_event("A quiet room with one door.")
    assert description == "A quiet room with one door."
    assert event_type == "text"
    assert options == []


def test_parse_resolution_reads_json() -> None:
    assert parse_resolution('{"success": false, "outcome": "The rope snaps."}') == (
        False,
        "The rope snaps.",
    )


def test_parse_resolution_reads_plain_text() -> None:
    success, outcome = parse_resolution("False: the lock refuses to turn.")
    assert success is False
    assert outcome == "False: the lock refuses to turn."


@pytest.mark.parametrize("entry", [None, 1, True, {}, [], 1.5])
@pytest.mark.parametrize("key", [None, "scenarios", "characters", "options", "items"])
def test_parse_string_list_rejects_non_string_entries(entry, key):
    values = ["First", "Second", entry]
    text = json.dumps(values if key is None else {key: values})
    with pytest.raises(ValueError, match="must be strings"):
        parse_string_list(text)
