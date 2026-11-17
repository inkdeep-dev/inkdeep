#!/usr/bin/env python3
"""PreToolUse policy for Bash commands executed by Inkdeep agent roles."""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path
from typing import Iterable

DENY_COMMANDS = {
    "sudo",
    "su",
    "doas",
    "gh",
    "docker",
    "podman",
    "systemctl",
    "service",
    "apt",
    "apt-get",
    "dnf",
    "yum",
    "pacman",
    "zypper",
    "shutdown",
    "reboot",
    "poweroff",
    "halt",
    "mount",
    "umount",
    "ssh",
    "scp",
    "sftp",
    "rsync",
    "nc",
    "ncat",
    "netcat",
    "socat",
    "pkill",
    "killall",
    "npx",
    "uvx",
    "wget",
}

DENY_GIT_SUBCOMMANDS = {
    "add",
    "commit",
    "push",
    "pull",
    "fetch",
    "clone",
    "checkout",
    "switch",
    "reset",
    "clean",
    "rebase",
    "merge",
    "remote",
    "config",
    "tag",
    "init",
    "apply",
    "am",
    "cherry-pick",
    "revert",
    "stash",
    "restore",
    "worktree",
    "branch",
    "notes",
    "gc",
    "prune",
    "repack",
    "update-ref",
    "symbolic-ref",
    "filter-branch",
    "submodule",
    "archive",
    "format-patch",
    "bundle",
}

SENSITIVE_SUBSTRINGS = (
    "AGENT_ROLE",
    "/.ssh",
    "/.aws",
    "/.config/gh",
    "/.config/gh-inkdeep-agent",
    "/.git-credentials",
    "/.netrc",
    "/.npmrc",
    "/.pypirc",
    "/.claude/.credentials.json",
    "/.claude.json",
    "/.claude/backups",
    "/.bash_history",
    "/.zsh_history",
    "/.python_history",
)

SENSITIVE_VARIABLES = (
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_API_KEY",
    "FCS_ONPREM_KEY",
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "GH_ENTERPRISE_TOKEN",
    "GITHUB_ENTERPRISE_TOKEN",
    "NPM_TOKEN",
    "NODE_AUTH_TOKEN",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
    "AZURE_CLIENT_SECRET",
    "GOOGLE_APPLICATION_CREDENTIALS",
)

ENV_DUMP_COMMANDS = {
    "printenv",
    "env",
    "compgen",
}

REVIEWER_WRITE_COMMANDS = {
    "tee",
    "touch",
    "mkdir",
    "rm",
    "mv",
    "cp",
    "chmod",
    "chown",
    "truncate",
    "dd",
}

INLINE_CODE_FLAGS = {
    "python": {"-c"},
    "python3": {"-c"},
    "node": {"-e", "--eval", "-p", "--print"},
    "perl": {"-e"},
    "ruby": {"-e"},
    "php": {"-r"},
}

CURL_OPTIONS_WITH_VALUE = {
    "-o",
    "-O",
    "--output",
    "--output-document",
    "-H",
    "--header",
    "-d",
    "--data",
    "--data-raw",
    "--data-binary",
    "-X",
    "--request",
    "-u",
    "--user",
    "-A",
    "--user-agent",
    "-e",
    "--referer",
    "-b",
    "--cookie",
    "-c",
    "--cookie-jar",
    "-F",
    "--form",
    "-T",
    "--upload-file",
    "--url",
}

CURL_OUTPUT_OPTIONS = {
    "-o",
    "--output",
    "--output-document",
    "--output-dir",
    "-D",
    "--dump-header",
    "-c",
    "--cookie-jar",
}

CURL_REMOTE_NAME_FLAGS = {
    "-O",
    "--remote-name",
    "--remote-name-all",
    "-J",
    "--remote-header-name",
}

WRITE_COMMANDS = {
    "cp",
    "mv",
    "tee",
    "touch",
    "mkdir",
    "rm",
    "chmod",
    "chown",
    "truncate",
    "dd",
    "ln",
    "install",
    "sed",
    "perl",
}

PROTECTED_PATH_PATTERNS = (
    re.compile(r"(?:^|/)\.claude(?:/|$)"),
    re.compile(r"(?:^|/)\.github/workflows(?:/|$)"),
    re.compile(r"(?:^|/)\.git(?:/|$)"),
    re.compile(r"(?:^|/)node_modules(?:/|$)"),
    re.compile(r"(?:^|/)\.venv(?:/|$)"),
    re.compile(r"(?:^|/)dist(?:/|$)"),
    re.compile(r"(?:^|/)\.pytest_cache(?:/|$)"),
    re.compile(r"(?:^|/)\.ruff_cache(?:/|$)"),
    re.compile(r"(?:^|/)__pycache__(?:/|$)"),
)

FAIL_PATH_MARKERS = {"|", "||", "&&", ";", "&"}


def fail(reason: str) -> None:
    payload = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        },
        "systemMessage": f"Blocked by Inkdeep Bash guard: {reason}",
    }
    print(json.dumps(payload), file=sys.stderr)
    sys.exit(2)


def tokens_for(command: str) -> list[str]:
    try:
        return shlex.split(command, posix=True)
    except ValueError:
        return command.split()


def has_token(tokens: Iterable[str], name: str) -> bool:
    return any(token == name for token in tokens)


def repo_root() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve(strict=False)


def is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def is_protected_path(raw: str) -> bool:
    return any(pattern.search(raw) for pattern in PROTECTED_PATH_PATTERNS)


def check_write_target(raw: str, root: Path) -> None:
    cleaned = raw.strip("'\"")
    if not cleaned or cleaned.startswith("-") or cleaned.startswith("&"):
        return
    if cleaned in {"/dev/null", "/dev/stdout", "/dev/stderr"}:
        return
    if is_protected_path(cleaned):
        fail("writes to protected paths are not allowed")
    if "$" in cleaned or "`" in cleaned:
        fail("dynamic write targets are not allowed")

    expanded = os.path.expandvars(os.path.expanduser(cleaned))
    path = Path(expanded)
    if not path.is_absolute():
        path = root / path
    path = path.resolve(strict=False)
    if not is_relative_to(path, root) and not is_relative_to(path, Path("/tmp")):
        fail("writes outside the repository and /tmp are not allowed")


def check_write_targets(tokens: list[str], root: Path) -> None:
    for index, token in enumerate(tokens):
        if token in WRITE_COMMANDS:
            for argument in tokens[index + 1 :]:
                if argument in FAIL_PATH_MARKERS:
                    break
                if argument.startswith("-"):
                    continue
                if token == "dd" and argument.startswith("of="):
                    check_write_target(argument[3:], root)
                    continue
                check_write_target(argument, root)

        if token == "curl":
            if any(candidate in CURL_REMOTE_NAME_FLAGS for candidate in tokens[index + 1 :]):
                fail("curl remote-name flags are not allowed; use an explicit -o path")
            for cursor in range(index + 1, len(tokens)):
                candidate = tokens[cursor]
                if candidate in FAIL_PATH_MARKERS:
                    break
                if candidate in CURL_OUTPUT_OPTIONS and cursor + 1 < len(tokens):
                    check_write_target(tokens[cursor + 1], root)


def check_package_commands(tokens: list[str]) -> None:
    for index, token in enumerate(tokens):
        remaining = tokens[index + 1 :]
        if token in {"pip", "pip3"} and remaining[:1] == ["install"]:
            fail("dependency installation is not allowed")
        if token == "uv":
            if "install" in remaining and any(
                subcommand in remaining for subcommand in {"pip", "tool", "python"}
            ):
                fail("dependency installation is not allowed")
            if "--with" in remaining:
                fail("downloading packages at runtime is not allowed")
            for subcommand in remaining:
                if subcommand == "lock" and "--check" in tokens:
                    continue
                if subcommand in {"add", "remove", "lock", "sync"} and "--frozen" not in tokens:
                    fail("dependency changes require a human; use --frozen where supported")
        if token in {"pnpm", "npm", "yarn"}:
            if token == "yarn" and not remaining:
                fail("dependency installation requires --frozen-lockfile")
            for subcommand in remaining:
                if subcommand in {"add", "remove"}:
                    fail("dependency changes require a human")
                if subcommand in {"install", "i"} and "--frozen-lockfile" not in tokens:
                    if not (token == "npm" and "ci" in remaining):
                        fail("dependency installation requires --frozen-lockfile")
            if token in {"pnpm", "yarn"} and "dlx" in remaining:
                fail("downloading packages at runtime is not allowed")


def git_subcommand(tokens: list[str]) -> str | None:
    for index, token in enumerate(tokens):
        if token != "git":
            continue
        cursor = index + 1
        while cursor < len(tokens):
            candidate = tokens[cursor]
            if candidate in {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}:
                cursor += 2
                continue
            if candidate.startswith("-"):
                cursor += 1
                continue
            return candidate
    return None


def check_rm(tokens: list[str]) -> None:
    for index, token in enumerate(tokens):
        if token != "rm":
            continue
        cursor = index + 1
        flags: list[str] = []
        while cursor < len(tokens) and tokens[cursor].startswith("-"):
            flags.append(tokens[cursor])
            cursor += 1
        targets = tokens[cursor:]
        recursive = any("r" in flag or "R" in flag for flag in flags)
        force = any("f" in flag for flag in flags)
        if not (recursive and force):
            continue
        for target in targets:
            expanded = target.rstrip("/") or "/"
            if expanded in {"/", "~", "$HOME", "${HOME}", ".", "..", "*"}:
                fail("recursive force deletion of a top-level path is not allowed")
            if expanded.startswith(("/home", "~", "$HOME", "${HOME}")):
                fail("recursive force deletion under home directories is not allowed")


def check_redirections(command: str, role: str, root: Path) -> None:
    command = re.sub(r">\|", "> ", command)
    for match in re.finditer(r"(?<![<0-9])>{1,2}\s*([^\s;&|]+)", command):
        target = match.group(1).strip("'\"")
        if not target or target.startswith("&"):
            continue
        check_write_target(target, root)
        if target in {"/dev/null", "/dev/stdout", "/dev/stderr"} or target.startswith("/tmp/"):
            continue
        if role == "reviewer":
            fail("reviewer runs are read-only and may not redirect output to files")


def check_reviewer_writes(tokens: list[str]) -> None:
    if "sed" in tokens and any(token == "-i" or token.startswith("-i") for token in tokens):
        fail("reviewer runs are read-only and may not edit files with sed -i")
    if "perl" in tokens and any(token in {"-i", "-pi", "-pni"} for token in tokens):
        fail("reviewer runs are read-only and may not edit files with perl -i")
    for token in tokens:
        if token in REVIEWER_WRITE_COMMANDS:
            fail(f"reviewer runs are read-only and may not run {token}")
        flags = INLINE_CODE_FLAGS.get(token)
        if flags and any(flag in tokens for flag in flags):
            fail("reviewer runs are read-only and may not execute inline code")


def is_local_host(host: str) -> bool:
    host = re.sub(r"^https?://", "", host, flags=re.IGNORECASE)
    return bool(re.match(r"^(localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(?::\d+)?(?:/|$)", host))


def check_network(tokens: list[str], command: str) -> None:
    urls = re.findall(r"https?://[^\s'\"]+", command)
    for url in urls:
        local_url = re.match(
            r"https?://(localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(?::\d+)?(?:/|$)",
            url,
        )
        if not local_url:
            fail("network access is limited to localhost")

    for index, token in enumerate(tokens):
        if token not in {"curl", "wget"}:
            continue
        cursor = index + 1
        while cursor < len(tokens):
            candidate = tokens[cursor]
            if candidate in {"|", "||", "&&", ";", "&"}:
                break
            if candidate.startswith("-"):
                if candidate in CURL_OPTIONS_WITH_VALUE:
                    cursor += 2
                else:
                    cursor += 1
                continue
            if candidate.startswith("$"):
                fail("network access through shell variables is not allowed")
            if not is_local_host(candidate):
                fail("network access is limited to localhost")
            break


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return

    if payload.get("hook_event_name") != "PreToolUse":
        return
    if payload.get("tool_name") != "Bash":
        return

    command = (payload.get("tool_input") or {}).get("command") or ""
    if not command.strip():
        return

    role = os.environ.get("AGENT_ROLE", "")
    tokens = tokens_for(command)
    root = repo_root()

    for token in tokens:
        if token in DENY_COMMANDS:
            fail(f"{token} is not available to agent roles")

    subcommand = git_subcommand(tokens)
    if subcommand in DENY_GIT_SUBCOMMANDS:
        fail(f"git {subcommand} is controlled by the orchestrator")
    if "git" in tokens and any(token.startswith("alias.") for token in tokens):
        fail("git aliases are not allowed in agent commands")

    check_rm(tokens)
    if "find" in tokens and "-delete" in tokens:
        fail("find -delete is not allowed")
    check_package_commands(tokens)
    check_write_targets(tokens, root)

    if any(token in ENV_DUMP_COMMANDS for token in tokens):
        if "env" not in tokens or tokens == ["env"]:
            fail("dumping process environment is not allowed")
    if re.search(r"\b(?:export\s+-p|declare\s+-x|set)\s*(?:$|[;&|])", command):
        fail("dumping process environment is not allowed")
    if "cat" in tokens and any("/proc/" in token and "environ" in token for token in tokens):
        fail("reading process environment files is not allowed")

    for variable in SENSITIVE_VARIABLES:
        if re.search(rf"\$\{{?{re.escape(variable)}\b", command):
            fail(f"referencing the secret variable {variable} is not allowed")
        if re.search(rf"\b{variable}\s*=", command):
            fail(f"setting the secret variable {variable} is not allowed")

    for sensitive in SENSITIVE_SUBSTRINGS:
        if sensitive in command:
            fail("access to a credential or history path is not allowed")

    if re.search(r"\.env(?!\.example)(?=[./\s'\"]|$)", command):
        fail("reading or writing .env files other than .env.example is not allowed")

    check_network(tokens, command)

    if "kill" in tokens and any(token in {"-1", "-9"} for token in tokens):
        fail("broad process termination is not allowed")

    check_redirections(command, role, root)

    if role == "reviewer":
        if "wget" in tokens:
            fail("reviewer runs are read-only and may not download files")
        if "curl" in tokens and any(
            token in CURL_OUTPUT_OPTIONS or token in CURL_REMOTE_NAME_FLAGS for token in tokens
        ):
            fail("reviewer runs are read-only and may not download files")
        check_reviewer_writes(tokens)


if __name__ == "__main__":
    main()
