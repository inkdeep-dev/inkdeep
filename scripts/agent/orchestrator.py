#!/usr/bin/env python3
"""Run the Inkdeep agent roles in sequence and record an auditable run directory."""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNNER = REPO_ROOT / "scripts" / "agent" / "run-role.sh"
RUNS_DIR = REPO_ROOT / ".agent" / "runs"

ROLES: tuple[dict[str, Any], ...] = (
    {
        "name": "product-owner",
        "artifact": "01-product-brief.md",
        "timeout": 900,
        "writes_artifact": True,
    },
    {
        "name": "game-designer",
        "artifact": "02-game-design.md",
        "timeout": 900,
        "writes_artifact": True,
    },
    {
        "name": "developer",
        "artifact": "03-implementation.md",
        "timeout": 3600,
        "writes_artifact": True,
    },
    {
        "name": "reviewer",
        "artifact": "04-review.md",
        "timeout": 1200,
        "writes_artifact": False,
    },
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return str(value)


def git_output(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip()


def sanitize_run_id(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip(".-")
    if not cleaned:
        raise ValueError("run id must contain at least one letter or digit")
    return cleaned


def default_run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{secrets.token_hex(3)}"


def read_task(task: str | None, task_file: Path | None) -> str:
    if task and task_file:
        raise ValueError("pass either a task argument or --task-file, not both")
    if task_file:
        text = task_file.read_text(encoding="utf-8")
    elif task:
        text = task
    elif not sys.stdin.isatty():
        text = sys.stdin.read()
    else:
        raise ValueError("no task provided")
    if not text.strip():
        raise ValueError("task is empty")
    return text.strip() + "\n"


def relative(path: Path) -> str:
    try:
        return path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(path)


def build_prompt(
    role: dict[str, Any],
    task: str,
    run_dir: Path,
    prior_artifacts: list[Path],
) -> str:
    artifact = run_dir / role["artifact"]
    lines = [
        f"Run ID: {run_dir.name}",
        f"Repository root: {REPO_ROOT}",
        "",
        "Task:",
        task.strip(),
        "",
        f"Role: {role['name']}",
    ]
    if role["writes_artifact"]:
        lines.append(f"Write your primary artifact to: {relative(artifact)}")
    else:
        lines.append(
            "Return the complete review as your final response; the orchestrator will save it."
        )
    if prior_artifacts:
        lines.extend(["", "Prior role artifacts:"])
        for prior in prior_artifacts:
            lines.append(f"- {relative(prior)}")
    lines.extend(
        [
            "",
            "Repository rules:",
            "- Follow docs/adr/0001-agent-harness.md and README.md.",
            "- Do not edit .claude/ or .github/workflows/.",
            "- Do not commit, push, create pull requests, or change Git state.",
            "- Do not use sudo, Docker, system package managers, or non-local network access.",
            "- Leave all changes uncommitted for the reviewer.",
        ]
    )
    if role["name"] == "reviewer":
        lines.extend(
            [
                "",
                "Review the current uncommitted changes in the working tree.",
                "Start your final response with `Verdict: APPROVE` or `Verdict: REQUEST_CHANGES`.",
            ]
        )
    return "\n".join(lines) + "\n"


def write_manifest(run_dir: Path, manifest: dict[str, Any]) -> None:
    (run_dir / "run.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def run_role(
    role: dict[str, Any],
    prompt: str,
    run_dir: Path,
    run_id: str,
) -> dict[str, Any]:
    stdout_path = run_dir / f"{role['name']}.stdout.txt"
    stderr_path = run_dir / f"{role['name']}.stderr.txt"
    started_at = utc_now()
    started = time.monotonic()
    timed_out = False
    error = None

    env = os.environ.copy()
    env["AGENT_RUN_ID"] = run_id

    try:
        proc = subprocess.run(
            [str(RUNNER), role["name"]],
            input=prompt,
            text=True,
            capture_output=True,
            cwd=str(REPO_ROOT),
            timeout=role["timeout"],
            env=env,
            check=False,
        )
        stdout = proc.stdout
        stderr = proc.stderr
        exit_code = proc.returncode
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stdout = as_text(exc.stdout)
        stderr = as_text(exc.stderr)
        exit_code = 124
        error = f"timed out after {role['timeout']} seconds"
    except Exception as exc:
        stdout = ""
        stderr = ""
        exit_code = 1
        error = f"{type(exc).__name__}: {exc}"

    elapsed = round(time.monotonic() - started, 3)
    stdout_path.write_text(stdout, encoding="utf-8")
    stderr_path.write_text(stderr, encoding="utf-8")

    artifact_path = run_dir / role["artifact"]
    if role["writes_artifact"]:
        if exit_code == 0 and not artifact_path.exists():
            error = error or f"missing artifact {role['artifact']}"
            exit_code = 1
    elif exit_code == 0:
        if stdout.strip():
            artifact_path.write_text(stdout, encoding="utf-8")
        else:
            error = error or "reviewer returned an empty response"
            exit_code = 1

    record: dict[str, Any] = {
        "role": role["name"],
        "started_at": started_at,
        "finished_at": utc_now(),
        "seconds": elapsed,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "artifact": relative(artifact_path) if artifact_path.exists() else None,
        "stdout": relative(stdout_path),
        "stderr": relative(stderr_path),
    }
    if error:
        record["error"] = error
    return record


VERDICT_LINE = re.compile(
    r"^\s*[#>*_\s]*Verdict\s*:\s*[`*_]*\s*(APPROVE|REQUEST_CHANGES)\b",
    re.IGNORECASE | re.MULTILINE,
)


def review_verdict(run_dir: Path) -> str | None:
    artifact = run_dir / "04-review.md"
    if not artifact.exists():
        return None
    text = artifact.read_text(encoding="utf-8")
    match = VERDICT_LINE.search(text)
    if match:
        return match.group(1).upper()
    if re.search(r"\bREQUEST_CHANGES\b", text):
        return "REQUEST_CHANGES"
    if re.search(r"\bAPPROVE\b", text):
        return "APPROVE"
    return None


def run_player(
    transcript: Path,
    run_dir: Path,
    min_score: int | None,
) -> dict[str, Any]:
    player = REPO_ROOT / "scripts" / "agent" / "player.py"
    output = run_dir / "05-player-eval.json"
    command = [
        sys.executable,
        str(player),
        str(transcript),
        "--json-out",
        str(output),
    ]
    if min_score is not None:
        command.extend(["--min-score", str(min_score)])

    started = time.monotonic()
    proc = subprocess.run(
        command,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    elapsed = round(time.monotonic() - started, 3)
    (run_dir / "player.stdout.txt").write_text(proc.stdout, encoding="utf-8")
    (run_dir / "player.stderr.txt").write_text(proc.stderr, encoding="utf-8")
    return {
        "exit_code": proc.returncode,
        "seconds": elapsed,
        "output": relative(output) if output.exists() else None,
        "stdout": relative(run_dir / "player.stdout.txt"),
        "stderr": relative(run_dir / "player.stderr.txt"),
    }


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", nargs="?", help="Task brief. Reads stdin if omitted.")
    parser.add_argument("--task-file", type=Path, help="Read the task brief from a file.")
    parser.add_argument("--run-id", help="Run directory name.")
    parser.add_argument("--force", action="store_true", help="Replace an existing run directory.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print prompts without running roles.",
    )
    parser.add_argument(
        "--transcript",
        type=Path,
        help="Optional transcript JSON for the Player harness; defaults to the run directory.",
    )
    parser.add_argument(
        "--min-player-score",
        type=int,
        default=None,
        help="Fail the run if the Player score is below this value.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    if args.transcript:
        args.transcript = args.transcript.resolve()

    try:
        task = read_task(args.task, args.task_file)
        run_id = sanitize_run_id(args.run_id or default_run_id())
    except ValueError as exc:
        print(f"orchestrator: {exc}", file=sys.stderr)
        return 2

    if not RUNNER.is_file():
        print(f"orchestrator: missing {RUNNER}", file=sys.stderr)
        return 2
    if not os.access(RUNNER, os.X_OK):
        print(f"orchestrator: {RUNNER} is not executable", file=sys.stderr)
        return 2
    if not args.dry_run and not os.environ.get("FCS_ONPREM_KEY"):
        print("orchestrator: FCS_ONPREM_KEY is not set", file=sys.stderr)
        return 2

    run_dir = RUNS_DIR / run_id
    if run_dir.exists():
        if not args.force:
            print(f"orchestrator: run directory already exists: {run_dir}", file=sys.stderr)
            return 2
        if RUNS_DIR not in run_dir.resolve().parents:
            print(f"orchestrator: refusing to remove {run_dir}", file=sys.stderr)
            return 2
        shutil.rmtree(run_dir)

    if args.transcript and not args.transcript.is_file():
        print(f"orchestrator: transcript not found: {args.transcript}", file=sys.stderr)
        return 2

    prompts = []
    prior_artifacts: list[Path] = []
    for role in ROLES:
        prompts.append((role, build_prompt(role, task, run_dir, list(prior_artifacts))))
        if role["writes_artifact"]:
            prior_artifacts.append(run_dir / role["artifact"])

    if args.dry_run:
        print(
            json.dumps(
                {
                    "run_id": run_id,
                    "run_dir": str(run_dir),
                    "task": task,
                    "prompts": [
                        {"role": role["name"], "prompt": prompt} for role, prompt in prompts
                    ],
                },
                indent=2,
            )
        )
        return 0

    run_dir.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = {
        "run_id": run_id,
        "task": task,
        "started_at": utc_now(),
        "finished_at": None,
        "status": "running",
        "git_head": git_output("rev-parse", "HEAD"),
        "git_dirty": bool(git_output("status", "--porcelain")),
        "roles": [],
        "review_verdict": None,
        "player": None,
    }
    write_manifest(run_dir, manifest)

    status = "ok"
    exit_code = 0
    for role, prompt in prompts:
        print(f"orchestrator: running {role['name']}", file=sys.stderr)
        record = run_role(role, prompt, run_dir, run_id)
        manifest["roles"].append(record)
        write_manifest(run_dir, manifest)

        if record["exit_code"] != 0:
            status = "failed"
            exit_code = 1
            print(
                f"orchestrator: {role['name']} failed with exit code {record['exit_code']}",
                file=sys.stderr,
            )
            break

        if role["name"] == "reviewer":
            verdict = review_verdict(run_dir)
            manifest["review_verdict"] = verdict
            if verdict == "REQUEST_CHANGES":
                status = "changes_requested"
                exit_code = 1
            elif verdict != "APPROVE":
                status = "failed"
                exit_code = 1
                print(
                    "orchestrator: reviewer did not return a valid verdict",
                    file=sys.stderr,
                )

    if status == "ok":
        print("orchestrator: running player harness", file=sys.stderr)
        manifest["player"] = run_player(
            args.transcript or run_dir,
            run_dir,
            args.min_player_score,
        )
        write_manifest(run_dir, manifest)
        if manifest["player"]["exit_code"] != 0:
            status = "failed"
            exit_code = 1
            print("orchestrator: player harness failed", file=sys.stderr)

    manifest["finished_at"] = utc_now()
    manifest["status"] = status
    write_manifest(run_dir, manifest)
    print(str(run_dir))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
