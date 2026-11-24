"""Turn the local scene-image miss log into deduplicated asset requests.

Read-only by default: dedupe the log and print prefilled issue links. With
``--create`` the script files the missing requests in ``inkdeep-dev/assets``
through the authenticated GitHub CLI; it never reads or stores a token itself.
Requests carry a hidden description-hash marker, so a later run skips anything
that is already filed, including issues a maintainer created from a prefilled
link.

Usage (from ``api/``):

    uv run python scripts/report_image_misses.py
    uv run python scripts/report_image_misses.py --json --limit 50
    uv run python scripts/report_image_misses.py --create --dry-run --gh gh-inkdeep
    uv run python scripts/report_image_misses.py --create --ensure-labels --gh gh-inkdeep

The runtime API only appends misses to ``asset_misses.jsonl``; it never talks
to GitHub. Filing stays a deliberate maintainer action.

Higher-scoring misses come first: they are closest to an existing image and
therefore the cheapest way to widen coverage.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

API_DIR = Path(__file__).resolve().parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from agent.settings import DEFAULT_IMAGE_MISS_LOG_PATH  # noqa: E402
from game.images import (  # noqa: E402
    ASSET_ISSUE_LABEL_SPECS,
    ASSET_ISSUE_LABELS,
    ASSET_ISSUE_REPO,
    issue_request_body,
    issue_request_title,
    prefilled_issue_url,
    record_key,
)

MARKER_RE = re.compile(r"<!--\s*inkdeep-asset-request:([0-9a-f]{64})\s*-->")
DEFAULT_MAX_CREATE = 5
GH_TIMEOUT_SECONDS = 90


class GhError(RuntimeError):
    """A GitHub CLI call failed; the message is safe to show a maintainer."""


class GhCli:
    """Thin, token-free wrapper around the authenticated ``gh`` executable."""

    def __init__(self, binary: str = "gh") -> None:
        self.binary = binary

    def _run(self, *args: str, stdin: str | None = None) -> str:
        command = [self.binary, *args]
        try:
            completed = subprocess.run(
                command,
                input=stdin,
                text=True,
                capture_output=True,
                check=False,
                stdin=subprocess.DEVNULL if stdin is None else None,
                timeout=GH_TIMEOUT_SECONDS,
            )
        except FileNotFoundError as exc:
            raise GhError(f"{self.binary!r} is not installed or not on PATH") from exc
        except subprocess.TimeoutExpired as exc:
            raise GhError(f"{self.binary} timed out after {GH_TIMEOUT_SECONDS}s") from exc
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout).strip()
            action = " ".join(args[:2])
            raise GhError(f"{self.binary} {action} failed: {detail}")
        return completed.stdout

    def list_issues(self, repo: str) -> list[dict[str, Any]]:
        raw = self._run(
            "issue",
            "list",
            "--repo",
            repo,
            "--state",
            "all",
            "--limit",
            "1000",
            "--json",
            "number,title,body,state,url",
        )
        data = json.loads(raw or "[]")
        if not isinstance(data, list):
            raise GhError(f"{self.binary} returned an unexpected issue list")
        return [item for item in data if isinstance(item, dict)]

    def list_labels(self, repo: str) -> list[str]:
        raw = self._run(
            "label",
            "list",
            "--repo",
            repo,
            "--limit",
            "200",
            "--json",
            "name",
        )
        data = json.loads(raw or "[]")
        if not isinstance(data, list):
            raise GhError(f"{self.binary} returned an unexpected label list")
        names: list[str] = []
        for item in data:
            if isinstance(item, dict) and item.get("name"):
                names.append(str(item["name"]))
        return names

    def create_label(
        self, repo: str, name: str, color: str, description: str
    ) -> None:
        self._run(
            "label",
            "create",
            name,
            "--repo",
            repo,
            "--color",
            color,
            "--description",
            description,
        )

    def create_issue(
        self, repo: str, title: str, body: str, labels: tuple[str, ...]
    ) -> str:
        args = [
            "issue",
            "create",
            "--repo",
            repo,
            "--title",
            title,
            "--body-file",
            "-",
        ]
        for label in labels:
            args.extend(("--label", label))
        raw = self._run(*args, stdin=body)
        lines = [line.strip() for line in raw.splitlines() if line.strip()]
        return lines[-1] if lines else ""


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", default=DEFAULT_IMAGE_MISS_LOG_PATH)
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the deduplicated records, or the filing summary, as JSON.",
    )
    parser.add_argument(
        "--create",
        action="store_true",
        help="File new requests in the assets repository through the GitHub CLI.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="With --create, show what would be filed or created without writing.",
    )
    parser.add_argument(
        "--repo",
        default=ASSET_ISSUE_REPO,
        help="Issues repository (default: %(default)s).",
    )
    parser.add_argument(
        "--gh",
        default=os.environ.get("INK_DEEP_GH", "gh"),
        help="GitHub CLI executable (default: $INK_DEEP_GH or gh).",
    )
    parser.add_argument(
        "--max-create",
        type=int,
        default=DEFAULT_MAX_CREATE,
        help="Most issues to file in one run (default: %(default)s).",
    )
    parser.add_argument(
        "--ensure-labels",
        action="store_true",
        help=(
            "Create the asset labels when they are missing. This is the only "
            "path that writes to the assets repository besides filing issues."
        ),
    )
    return parser.parse_args(argv)


def load_records(path: Path) -> list[dict[str, Any]]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []

    records: list[dict[str, Any]] = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict) and record.get("description"):
            records.append(record)
    return records


def dedupe(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the best-scoring copy of each description hash."""
    best: dict[str, dict[str, Any]] = {}
    for record in records:
        key = record_key(record)
        current = best.get(key)
        if current is None or float(record.get("best_score") or 0) > float(
            current.get("best_score") or 0
        ):
            best[key] = record
    return sorted(
        best.values(),
        key=lambda record: float(record.get("best_score") or 0),
        reverse=True,
    )


def filed_keys(issues: list[dict[str, Any]]) -> set[str]:
    """Collect the hidden request markers from existing issues."""
    keys: set[str] = set()
    for issue in issues:
        for match in MARKER_RE.finditer(str(issue.get("body") or "")):
            keys.add(match.group(1))
    return keys


def _print_records(records: list[dict[str, Any]]) -> None:
    for index, record in enumerate(records, start=1):
        score = record.get("best_score", "?")
        print(f"{index}. score={score} nearest={record.get('nearest_id') or 'none'}")
        print(f"   {record['description']}")
        print(f"   {prefilled_issue_url(record)}")
        print()
    print(f"{len(records)} request(s). Open a link to prefill the issue form.")


def main(argv: list[str] | None = None, *, gh: Any | None = None) -> int:
    args = parse_args(argv)
    records = dedupe(load_records(Path(args.log)))[: max(0, args.limit)]
    if not records:
        print(f"No image misses found in {args.log}.")
        return 0

    if not args.create:
        if args.json:
            print(json.dumps(records, indent=2, ensure_ascii=False))
        else:
            _print_records(records)
        return 0

    client = gh if gh is not None else GhCli(args.gh)
    try:
        already_filed = filed_keys(client.list_issues(args.repo))
        existing_labels = set(client.list_labels(args.repo))
    except GhError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    pending = [record for record in records if record_key(record) not in already_filed]
    skipped = len(records) - len(pending)
    pending = pending[: max(0, args.max_create)]

    if not pending:
        summary = {
            "dry_run": args.dry_run,
            "repo": args.repo,
            "skipped_already_filed": skipped,
            "would_create_labels": [],
            "created_labels": [],
            "created": [],
            "failed": [],
        }
        if args.json:
            print(json.dumps(summary, indent=2, ensure_ascii=False))
        else:
            print(f"No new requests: {skipped} already filed in {args.repo}.")
        return 0

    missing = [label for label in ASSET_ISSUE_LABELS if label not in existing_labels]
    if missing and not args.ensure_labels:
        print(
            "error: missing labels in "
            f"{args.repo}: {', '.join(missing)}. "
            "Rerun with --ensure-labels to create them.",
            file=sys.stderr,
        )
        return 2

    if args.dry_run:
        summary = {
            "dry_run": True,
            "repo": args.repo,
            "skipped_already_filed": skipped,
            "would_create_labels": missing,
            "would_file": [
                {
                    "key": record_key(record),
                    "title": issue_request_title(record),
                }
                for record in pending
            ],
        }
        if args.json:
            print(json.dumps(summary, indent=2, ensure_ascii=False))
        else:
            for label in missing:
                print(f"would create label: {label}")
            for record in pending:
                print(f"would file: {issue_request_title(record)}")
            print(
                f"{len(pending)} issue(s) to file, {skipped} already filed"
                f" in {args.repo}."
            )
        return 0

    for label in missing:
        color, description = ASSET_ISSUE_LABEL_SPECS[label]
        try:
            client.create_label(args.repo, label, color, description)
        except GhError as exc:
            print(f"error: could not create label {label!r}: {exc}", file=sys.stderr)
            return 2
        print(f"created label: {label}")

    created: list[dict[str, str]] = []
    failed: list[dict[str, str]] = []
    for record in pending:
        key = record_key(record)
        try:
            url = client.create_issue(
                args.repo,
                issue_request_title(record),
                issue_request_body(record),
                ASSET_ISSUE_LABELS,
            )
        except GhError as exc:
            failed.append({"key": key, "error": str(exc)})
            continue
        created.append({"key": key, "url": url})

    summary = {
        "dry_run": False,
        "repo": args.repo,
        "skipped_already_filed": skipped,
        "created_labels": missing,
        "created": created,
        "failed": failed,
    }
    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        for issue in created:
            print(f"filed: {issue['url']}")
        for issue in failed:
            print(f"failed: {issue['key']}: {issue['error']}", file=sys.stderr)
        print(
            f"{len(created)} filed, {len(failed)} failed, "
            f"{skipped} already filed in {args.repo}."
        )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
