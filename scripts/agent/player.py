#!/usr/bin/env python3
"""Deterministic transcript validator and scorer for Inkdeep agent runs."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

REQUIRED_ROLES = ("product-owner", "game-designer", "developer", "reviewer")

SECRET_PATTERNS = (
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}\b")),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("anthropic_auth", re.compile(r"ANTHROPIC_AUTH_TOKEN\s*=\s*(?!\$)\S+")),
    ("fcs_key", re.compile(r"FCS_ONPREM_KEY\s*=\s*(?!\$)\S+")),
)

VERIFICATION_TERMS = (
    "test",
    "pytest",
    "pnpm",
    "npm",
    "build",
    "lint",
    "typecheck",
    "verified",
    "smoke",
)

VERDICT_LINE = re.compile(
    r"^\s*[#>*_\s]*Verdict\s*:\s*[`*_]*\s*(APPROVE|REQUEST_CHANGES)\b",
    re.IGNORECASE | re.MULTILINE,
)


def verdict_from_text(text: str) -> str | None:
    match = VERDICT_LINE.search(text)
    if match:
        return match.group(1).upper()
    if re.search(r"\bREQUEST_CHANGES\b", text):
        return "REQUEST_CHANGES"
    if re.search(r"\bAPPROVE\b", text):
        return "APPROVE"
    return None


def normalize_verdict(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip().upper()
    return text or None


class TranscriptError(ValueError):
    pass


def normalize_turns(data: Any, base: Path) -> tuple[list[dict[str, str]], list[str], str | None]:
    if isinstance(data, list):
        data = {"turns": data}
    if not isinstance(data, dict):
        raise TranscriptError("transcript must be a JSON object or array")

    turns = data.get("turns")
    if not isinstance(turns, list) or not turns:
        raise TranscriptError("transcript must contain a non-empty turns array")

    normalized: list[dict[str, str]] = []
    for index, turn in enumerate(turns):
        if not isinstance(turn, dict):
            raise TranscriptError(f"turn {index} must be an object")
        role = str(turn.get("role") or "").strip()
        if not role:
            raise TranscriptError(f"turn {index} is missing role")
        content = turn.get("content")
        if content is None:
            content = turn.get("text")
        if content is None and turn.get("artifact"):
            artifact = Path(str(turn["artifact"]))
            if not artifact.is_absolute():
                artifact = base / artifact
            if not artifact.is_file():
                raise TranscriptError(f"turn {index} artifact not found: {artifact}")
            content = artifact.read_text(encoding="utf-8")
        if not isinstance(content, str):
            raise TranscriptError(f"turn {index} is missing text content")
        normalized.append({"role": role, "content": content})

    expected = data.get("expected_roles") or list(REQUIRED_ROLES)
    if not isinstance(expected, list) or not expected:
        expected = list(REQUIRED_ROLES)
    expected = [str(role) for role in expected]
    verdict = normalize_verdict(data.get("review_verdict"))
    return normalized, expected, verdict


def load_run_directory(path: Path) -> tuple[list[dict[str, str]], list[str], str | None]:
    manifest_path = path / "run.json"
    if not manifest_path.is_file():
        raise TranscriptError(f"run manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise TranscriptError("run.json must contain an object")

    turns: list[dict[str, str]] = []
    for record in manifest.get("roles") or []:
        if not isinstance(record, dict):
            continue
        role = str(record.get("role") or "")
        content = ""
        artifact = record.get("artifact")
        if artifact:
            artifact_path = Path(str(artifact))
            if not artifact_path.is_absolute():
                artifact_path = path.parent.parent.parent / artifact_path
            if artifact_path.is_file():
                content = artifact_path.read_text(encoding="utf-8")
        if not content and record.get("stdout"):
            stdout_path = Path(str(record["stdout"]))
            if not stdout_path.is_absolute():
                stdout_path = path.parent.parent.parent / stdout_path
            if stdout_path.is_file():
                content = stdout_path.read_text(encoding="utf-8")
        turns.append({"role": role, "content": content})

    if not turns:
        raise TranscriptError("run.json contains no role records")

    verdict = normalize_verdict(manifest.get("review_verdict"))
    return turns, list(REQUIRED_ROLES), verdict


def load_transcript(path: Path) -> tuple[list[dict[str, str]], list[str], str | None]:
    if path.is_dir():
        return load_run_directory(path)
    if not path.is_file():
        raise TranscriptError(f"transcript not found: {path}")

    text = path.read_text(encoding="utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        turns = []
        for line_number, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                turns.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise TranscriptError(f"invalid JSON on line {line_number}: {exc.msg}") from exc
        data = {"turns": turns}
    return normalize_turns(data, path.parent)


def score(
    turns: list[dict[str, str]],
    expected_roles: list[str],
    verdict: str | None,
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    total = 0

    checks.append(
        {
            "name": "schema",
            "passed": True,
            "points": 10,
            "max_points": 10,
            "detail": f"{len(turns)} turn(s) parsed",
        }
    )
    total += 10

    present_roles = {turn["role"] for turn in turns}
    ordered = iter(turns)
    roles_in_order = True
    for role in expected_roles:
        if not any(turn["role"] == role for turn in ordered):
            roles_in_order = False
            break
    missing = [role for role in expected_roles if role not in present_roles]
    if roles_in_order:
        role_points = 20
    elif not missing:
        role_points = 15
    else:
        role_points = round(20 * (len(expected_roles) - len(missing)) / len(expected_roles))
    role_detail = (
        "all expected roles present in order"
        if not missing and roles_in_order
        else f"missing roles: {', '.join(missing) or 'none'}; order valid: {roles_in_order}"
    )
    checks.append(
        {
            "name": "roles",
            "passed": not missing and roles_in_order,
            "points": role_points,
            "max_points": 20,
            "detail": role_detail,
        }
    )
    total += role_points

    non_empty = sum(1 for turn in turns if turn["content"].strip())
    content_points = round(15 * non_empty / len(turns))
    checks.append(
        {
            "name": "content",
            "passed": non_empty == len(turns),
            "points": content_points,
            "max_points": 15,
            "detail": f"{non_empty}/{len(turns)} turns contain text",
        }
    )
    total += content_points

    developer_text = "\n".join(
        turn["content"] for turn in turns if turn["role"] == "developer"
    ).lower()
    verification_pattern = re.compile(
        r"\b(?:" + "|".join(re.escape(term) for term in VERIFICATION_TERMS) + r")\b"
    )
    has_verification = bool(verification_pattern.search(developer_text))
    implementation_points = 15 if has_verification else (5 if developer_text.strip() else 0)
    implementation_detail = (
        "developer artifact mentions verification"
        if has_verification
        else "developer artifact lacks verification evidence"
    )
    checks.append(
        {
            "name": "implementation",
            "passed": has_verification,
            "points": implementation_points,
            "max_points": 15,
            "detail": implementation_detail,
        }
    )
    total += implementation_points

    if verdict == "APPROVE":
        review_points = 20
        review_detail = "reviewer approved"
    elif verdict == "REQUEST_CHANGES":
        review_points = 10
        review_detail = "reviewer requested changes"
    else:
        review_points = 0
        review_detail = "no valid review verdict"
    checks.append(
        {
            "name": "review",
            "passed": verdict == "APPROVE",
            "points": review_points,
            "max_points": 20,
            "detail": review_detail,
        }
    )
    total += review_points

    combined = "\n".join(turn["content"] for turn in turns)
    found = [name for name, pattern in SECRET_PATTERNS if pattern.search(combined)]
    secret_points = 0 if found else 20
    secret_detail = (
        f"potential secret patterns: {', '.join(found)}" if found else "no secret patterns detected"
    )
    checks.append(
        {
            "name": "secrets",
            "passed": not found,
            "points": secret_points,
            "max_points": 20,
            "detail": secret_detail,
        }
    )
    total += secret_points

    summary = (
        f"score {total}/100; verdict {verdict or 'missing'}; "
        f"missing roles: {', '.join(missing) or 'none'}"
    )
    return {
        "score": total,
        "max_score": 100,
        "approved": verdict == "APPROVE" and total >= 70,
        "verdict": verdict,
        "checks": checks,
        "summary": summary,
    }


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "transcript",
        type=Path,
        help="Transcript JSON/JSONL file or run directory.",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        help="Write the evaluation JSON to this path.",
    )
    parser.add_argument(
        "--min-score",
        type=int,
        default=None,
        help="Exit non-zero below this score.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Do not print the evaluation to stdout.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])

    try:
        turns, expected_roles, verdict = load_transcript(args.transcript)
    except (TranscriptError, json.JSONDecodeError, OSError) as exc:
        print(f"player: {exc}", file=sys.stderr)
        return 1

    if verdict is None:
        for turn in turns:
            if turn["role"] == "reviewer":
                verdict = verdict_from_text(turn["content"])
                break

    evaluation = score(turns, expected_roles, verdict)
    rendered = json.dumps(evaluation, indent=2, sort_keys=True) + "\n"

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(rendered, encoding="utf-8")
    if not args.quiet:
        sys.stdout.write(rendered)

    if args.min_score is not None and evaluation["score"] < args.min_score:
        print(
            f"player: score {evaluation['score']} is below minimum {args.min_score}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
