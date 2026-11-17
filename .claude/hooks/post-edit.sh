#!/usr/bin/env bash
set -euo pipefail

cat >/dev/null

repo_root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
cd "$repo_root"

if ! git diff --check; then
  echo "Inkdeep post-edit check failed: whitespace errors in the working tree." >&2
  exit 2
fi

changed="$(
  {
    git diff --name-only
    git diff --cached --name-only
  } | sort -u
)"

if printf '%s\n' "$changed" | grep -qE '^(\.claude/|\.github/workflows/)'; then
  echo "Inkdeep post-edit check failed: protected paths were modified." >&2
  exit 2
fi
