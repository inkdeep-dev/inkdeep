---
name: Issue to Merge
description: Take a pasted Inkdeep issue (number, URL, or issue text) through worktree, implementation, checks, pull request, CI, and merge. Use when the user posts an issue and wants it finished end to end without further prompting.
---

Run the full loop for exactly one Inkdeep issue: branch and worktree, implementation, verification, commit, pull request, CI watch, merge. The user who invokes this skill has already approved committing, pushing, opening a pull request, and merging on green CI.

Repository: `inkdeep-dev/inkdeep`, default branch `main`.

## Input

The issue is whatever the user posted: a number (`#168`, `168`), a URL, or pasted issue text, optionally with extra instructions.

1. If the input is text without a number, search existing issues first (`github-inkdeep` `search_issues`) to find the matching issue.
2. Read the issue body and comments, and note labels and acceptance criteria.
3. If no issue exists for pasted text, ask the user whether to create one. Never create or edit issues silently.
4. If the issue is already closed, already has an open pull request, or is too ambiguous to implement without a design decision, stop and report instead of guessing.

State the issue number, title, and the acceptance criteria you will satisfy, then continue without waiting for approval.

## 1. Branch and worktree

Start from current `origin/main`, never from a dirty working tree.

```bash
git fetch origin main
```

Branch name: `<type>/<issue>-<slug>`, lowercase kebab-case, types from `CONTRIBUTING.md` (`fix`, `feat`, `docs`, `chore`, `test`, `refactor`, `build`, `ci`, `style`, `perf`, `deps`, `revert`). Example: `fix/168-demo-budget-runs`.

Preferred in OpenCode:

```js
const { directory } = await tools.opencode.worktree_create({ name: "<issue>-<slug>" });
await tools.opencode.session.move({ directory });
```

Do not run commands that depend on the new directory in the same `execute` call as the move. Verify with `git rev-parse --show-toplevel` afterwards.

Fallback without the worktree tool:

```bash
git worktree add ../inkdeep-<issue> -b <type>/<issue>-<slug> origin/main
```

In either case, make sure the worktree is on the new branch, not a detached HEAD:

```bash
git switch -c <type>/<issue>-<slug> origin/main   # only if HEAD is detached
git branch --show-current
```

Keep the worktree outside version control. Record its path for the final report.

## 2. Implement

- Read `AGENTS.md`, then `docs/architecture.md` for game flow or API work, `docs/styling.md` for UI work.
- Inspect the actual implementation before editing; targeted searches and reads, no guessing.
- Keep the change scoped to the issue. No unrelated refactors, renames, or new dependencies without a concrete reason.
- Preserve the frontend/backend contract: camelCase JSON, option-set IDs, the screen flow, and the `409` behavior for stale options.
- Follow existing patterns: schemas in `api/api/`, domain logic in `api/game/`, prompts and parsing in `api/agent/`, React context and screens in `web/src/`.
- Add or update tests for the behavior, including the edge cases the issue names.
- Update docs when setup, API, or workflow changed.
- Never read, print, or commit `api/.env` or provider keys. Never use `sudo`, force-push, or push to `main`.
- If the issue turns out to span independent backend and frontend work, or needs a product decision, stop and report the split instead of expanding scope.

## 3. Verify

Run the checks for the areas you touched, from `docs/development.md` and the pull request template:

```bash
(cd api && uv run ruff check tests && uv run pytest -q)
pnpm --dir web lint
pnpm --dir web test
pnpm --dir web build
pnpm test:e2e
```

`pnpm test:e2e` needs Playwright Chromium; run it when the change touches the user flow and skip it only with a stated reason. On macOS the uv-managed Python may need `OPENSSL_CONF=/dev/null`. Never claim a check passed unless it ran.

Commit only when the tree contains just the intended change:

```bash
git add -A
git status
GIT_AUTHOR_NAME="inkdeep-agent" \
GIT_AUTHOR_EMAIL="356970495+inkdeep-agent@users.noreply.github.com" \
GIT_COMMITTER_NAME="$(git config user.name)" \
GIT_COMMITTER_EMAIL="$(git config user.email)" \
git commit \
  -m "<type>(<scope>): <subject>" \
  -m "Assisted-by: opencode" \
  -m "Signed-off-by: $(git config user.name) <$(git config user.email)>"
```

Subject lowercase, imperative, under about 72 characters. Several focused commits are fine; no caches, generated files, or secrets.

## 4. Push and open the pull request

```bash
git push -u origin <type>/<issue>-<slug>
```

If the push fails with authentication, run `gh-inkdeep auth setup-git` once and retry. Do not echo tokens.

Create the pull request with the repository template in `.github/pull_request_template.md`:

- **Summary** — one sentence about the change.
- **Related issue** — `Closes #N` when the issue is fully resolved, otherwise `Related to #N` plus the gap.
- **Verification** — check only the commands that actually ran.
- **Notes** — skipped checks, screenshots for visible UI changes, remaining risk.

Use the `gh-inkdeep` wrapper, never plain `gh`:

```bash
gh-inkdeep pr create --base main --head <branch> --title "<type>(<scope>): <subject>" --body "<body>"
```

If `gh-inkdeep` is unavailable or unauthenticated, use the `github-inkdeep` MCP tools (`create_pull_request`) instead. Record the pull request number and URL.

## 5. Watch CI

Required checks are `api`, `web`, `e2e`, and `compose` from `.github/workflows/ci.yml`.

```bash
gh-inkdeep pr checks <n> --watch --fail-fast
```

Bound the watch to about 30 minutes. Without the CLI, poll `github-inkdeep` `pull_request_read` with `method: "get_check_runs"` at most 20 times, at least 60 seconds apart, using `sleep` in the shell instead of a tight loop.

Rules:

- All checks must conclude `success` before merging.
- `skipped`, `neutral`, `cancelled`, `timed_out`, `action_required`, and `startup_failure` are not green.
- On failure, read the failing job log (`gh-inkdeep run view <run-id> --log-failed`), fix only what belongs to this issue, push, and watch again. Stop after two fix rounds and report the failure with the failing job and log excerpt.
- Never bypass CI with admin merge, force push, `--no-verify`, or by editing workflow files to make a check pass.
- If `main` moved and the branch conflicts, merge `origin/main` into the branch, resolve conflicts deliberately, re-run the affected checks, and push.

## 6. Merge

Merge only when every condition holds:

- all required checks are green on the latest commit,
- the pull request is mergeable and not a draft,
- no `CHANGES_REQUESTED` review is outstanding,
- the diff still contains only issue-related changes.

```bash
gh-inkdeep pr merge <n> --merge --delete-branch
```

This repository's history uses merge commits; do not squash or rebase unless the user asks. Without the CLI, call `github-inkdeep` `merge_pull_request` with `merge_method: "merge"` and the current head SHA as `expectedHeadSha`. Confirm afterwards that the pull request reports `merged: true`.

Leave the worktree in place unless the user asks for cleanup; the session lives there.

## Stop conditions

Report instead of continuing when: the issue is unclear, duplicated, or already resolved; a design or product decision is required; CI is still red after two fix rounds; conflicts need judgment beyond the issue; or a secret would have to be read, printed, or committed.

## Report

Close with a short summary: issue and acceptance criteria, branch and worktree path, commits, pull request link, which checks ran and their result, merge result, and any remaining risk.
