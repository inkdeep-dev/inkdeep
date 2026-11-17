#!/usr/bin/env python3
"""PreToolUse policy for file reads and writes executed by Inkdeep agent roles."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

READ_TOOLS = {"Read"}
WRITE_TOOLS = {"Write", "Edit", "NotebookEdit"}

SENSITIVE_DIRS = (
    ".ssh",
    ".aws",
    ".config/gh",
    ".config/gh-inkdeep-agent",
    ".claude/backups",
)

SENSITIVE_FILES = (
    ".git-credentials",
    ".netrc",
    ".npmrc",
    ".pypirc",
    ".claude/.credentials.json",
    ".claude.json",
    ".bash_history",
    ".zsh_history",
    ".python_history",
    ".config/git/credentials",
)

PROTECTED_WRITE_DIRS = (
    ".git",
    ".claude",
    ".github/workflows",
    "node_modules",
    ".venv",
    "dist",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
)


def fail(reason: str) -> None:
    payload = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        },
        "systemMessage": f"Blocked by Inkdeep path guard: {reason}",
    }
    print(json.dumps(payload), file=sys.stderr)
    sys.exit(2)


def is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def resolve_path(raw: str, cwd: str) -> Path:
    expanded = os.path.expandvars(os.path.expanduser(raw))
    candidate = Path(expanded)
    if not candidate.is_absolute():
        candidate = Path(cwd) / candidate
    return candidate.resolve(strict=False)


def is_sensitive(path: Path) -> bool:
    home = Path.home()
    for relative in SENSITIVE_DIRS:
        root = (home / relative).resolve(strict=False)
        if path == root or is_relative_to(path, root):
            return True
    for relative in SENSITIVE_FILES:
        target = (home / relative).resolve(strict=False)
        if path == target:
            return True
    if (
        path.name == ".env"
        or path.name.endswith(".env")
        or (path.name.startswith(".env.") and path.name != ".env.example")
    ):
        return True
    if path.name in {"id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"}:
        return True
    if path.suffix.lower() in {".pem", ".key", ".p12", ".pfx"}:
        return True
    if path.name in {".bash_history", ".zsh_history", ".python_history"}:
        return True
    return False


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return

    if payload.get("hook_event_name") != "PreToolUse":
        return

    tool_name = payload.get("tool_name") or ""
    if tool_name not in READ_TOOLS | WRITE_TOOLS:
        return

    tool_input = payload.get("tool_input") or {}
    raw_path = (
        tool_input.get("file_path") or tool_input.get("notebook_path") or tool_input.get("path")
    )
    if not raw_path:
        return

    cwd = payload.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    repo_root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or cwd).resolve(strict=False)
    path = resolve_path(str(raw_path), cwd)
    role = os.environ.get("AGENT_ROLE", "")
    writing = tool_name in WRITE_TOOLS

    if is_sensitive(path):
        fail("access to a credential, secret, or private key path is not allowed")

    if not writing:
        return

    if role == "reviewer":
        fail("reviewer runs are read-only")

    if role in {"product-owner", "game-designer"}:
        allowed = [repo_root / "docs", repo_root / ".agent"]
        if not any(is_relative_to(path, root) for root in allowed):
            fail(f"{role} may only write under docs/ and .agent/")

    if not is_relative_to(path, repo_root) and not is_relative_to(path, Path("/tmp")):
        fail("writes outside the repository and /tmp are not allowed")

    relative = path.relative_to(repo_root) if is_relative_to(path, repo_root) else None
    if relative is not None:
        relative_text = f"/{relative.as_posix()}/"
        for protected in PROTECTED_WRITE_DIRS:
            if f"/{protected}/" in relative_text:
                fail(f"writes to protected path {protected}/ are not allowed")


if __name__ == "__main__":
    main()
