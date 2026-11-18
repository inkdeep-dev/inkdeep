# Contributing to Inkdeep

Inkdeep is a small, AI-assisted project. Contributions should be focused, reviewable, and tested. Read `docs/architecture.md` before changing the game flow or API contract.

## Before you start

- Search the open issues and pull requests first.
- Use the bug or feature issue form for larger changes. Small fixes can go straight to a branch.
- Make the scope explicit: problem, proposed behavior, acceptance criteria, and a test plan.
- Do not include API keys, `.env` contents, or personal data in issues, commits, or screenshots.

## Branches

Start from an up-to-date `main`:

```bash
git checkout main
git pull --no-edit
git checkout -b type/description
```

Use lowercase kebab-case names with a type prefix, for example `fix/42-stale-option-set` or `feat/language-selector`. Never commit directly to `main`.

For parallel issue work, use a Git worktree and keep its directory out of version control.

## Commits

Use [Conventional Commits](https://www.conventionalcommits.org/):

```text
type(optional-scope): subject
```

Allowed types: `feat`, `fix`, `docs`, `chore`, `test`, `refactor`, `build`, `ci`, `style`, `perf`, `revert`, and `deps`. Keep the subject lowercase, imperative, and under about 72 characters. Add a body only when the reason or migration needs explanation.

This repository distinguishes human-authored and AI-generated commits:

- Human-authored commits use Tim Adams as author and committer.
- AI-generated commits use the project machine account as author, Tim Adams as committer, and the accountability trailers.

See the exact command and identities in `AGENTS.md`. Do not invent a generic bot identity. Never rewrite already-merged commits to change their committer.

Only commit, push, or open a pull request when the work is ready and you have permission to do so.

## Pull requests

1. Rebase or merge `main` as needed, resolve conflicts, and re-run the checks.
2. Fill in the pull request template.
3. Keep the description short: one sentence about the change, then the issue reference. Use `Closes #N` only when the pull request fully resolves the issue; otherwise use `Related to #N` and state the gap.
4. Include UI screenshots or a short recording for visible frontend changes.
5. Note any check you could not run and why.
6. Link the issue, not just the branch name.

A pull request is ready when CI is green, the change is scoped, tests cover the behavior, and the docs are updated when setup, API, or workflow changed.

## Review expectations

Reviews prioritize:

- Correctness and game-state consistency.
- Security, secret handling, and untrusted input/model output.
- API-contract compatibility between `api/api/schemas.py` and `web/src/types/game.ts`.
- Regression coverage and missing edge cases.
- Whether the change is the smallest reasonable solution.

Style-only preferences should not block a pull request unless they affect readability or consistency.

## Labels

Use the issue templates where possible. Maintainers apply the final labels.

| Label | Use |
| --- | --- |
| `bug` | Reproducible incorrect behavior |
| `enhancement` | New feature or improvement |
| `documentation` | Docs, guides, or comments |
| `chore` | Maintenance without behavior change |
| `area: backend` | FastAPI, domain, persistence |
| `area: frontend` | React, UI, client state |
| `area: agent` | Prompts, model clients, parsing |
| `area: infra` | CI, tooling, repository setup |
| `area: content` | Scenarios, copy, game text |
| `status: needs-triage` | Not yet scoped or prioritized |
| `status: ready` | Scoped and available to work on |
| `status: blocked` | Waiting on a dependency or decision |
| `good first issue` | Small, well-scoped entry point |

## Definition of done

- The behavior matches the issue's acceptance criteria.
- Relevant tests are added or updated, and the CI commands in `docs/development.md` pass.
- No secrets, generated artifacts, or unrelated edits are included.
- The API contract and documentation are updated if they changed.
- The pull request references the issue and explains any remaining risk.
