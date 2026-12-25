# Contributing to Inkdeep

Inkdeep is a small, AI-assisted project. Contributions should be focused, reviewable, and tested. Read `docs/architecture.md` before changing the game flow or API contract, and `docs/styling.md` before changing the interface.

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

- Human-authored commits use the repository owner's configured Git identity as author and committer.
- AI-generated commits use the project machine account as author and the repository owner's configured Git identity as committer, with the accountability trailers.

See the exact command in `AGENTS.md`. Do not invent a generic bot identity. Never rewrite already-merged commits to change their committer.

Only commit, push, or open a pull request when the work is ready and you have permission to do so.

## Pull requests

1. Rebase or merge `main` as needed, resolve conflicts, and re-run the checks.
2. Fill in the pull request template.
<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:2f954c88319a1e9f3ed1f4b60c4ec8229769abc68938c1a3838748212ac96191 -->

3. Keep the description short: one sentence about the change, then the issue reference when applicable. Use `Closes #N` only when the pull request fully resolves an existing issue; otherwise use `Related to #N` and state the gap. For small fixes without a related issue, write “No related issue.”

<!-- /coderabbit-ai-generated:v1 -->
4. Include UI screenshots or a short recording for visible frontend changes.
5. Note any check you could not run and why.
<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:7bf097e98f96718a84355652e7002fcdeaefd53a47f0f1b10fbd7c15e72e4a29 -->

6. When there is a related issue, link it, not just the branch name.

<!-- /coderabbit-ai-generated:v1 -->

A pull request is ready when CI is green, the change is scoped, tests cover the behavior, and the docs are updated when setup, API, or workflow changed.

## Review expectations

Reviews prioritize:

- Correctness and game-state consistency.
- Security, secret handling, and untrusted input/model output.
- API-contract compatibility between `api/api/schemas.py` and `web/src/types/game.ts`.
- Regression coverage and missing edge cases.
- Whether the change is the smallest reasonable solution.

Style-only preferences should not block a pull request unless they affect readability or consistency.

## Security

Report suspected vulnerabilities privately as described in [SECURITY.md](SECURITY.md); do not open a public issue. Never commit API keys, `.env` contents, session tokens, personal data, or screenshots that contain them.

### Repository visibility

The repository is intended to be public, including `.opencode/`, `AGENTS.md`, and `docs/`. They document the AI-assisted workflow and are part of the project's visible craftsmanship. Keep them free of secrets, personal data, and internal-only details.

The repository currently stays private on a free plan, which does not offer branch protection, secret scanning, push protection, Dependabot alerts, or CodeQL. When it becomes public, a maintainer must:

- Enable secret scanning and push protection.
- Enable Dependabot alerts and security updates. `.github/dependabot.yml` covers version updates.
- Enable CodeQL default setup for Python and TypeScript.
- Protect `main`: require a pull request, require the CI checks (`api`, `web`, `e2e`, `compose`), and reject force pushes.
- Protect release tags (`v*`) from deletion and force updates.
- Keep the default GitHub Actions token read-only.

Run a full-history secret scan before changing repository visibility.

## Labels

Use the issue templates where possible. Maintainers apply the final labels.

| Label | Use |
| --- | --- |
| `bug` | Reproducible incorrect behavior |
| `enhancement` | New feature or improvement |
| `documentation` | Docs, guides, or comments |
| `chore` | Maintenance without behavior change |
| `no-changelog` | Exclude a housekeeping PR from generated release notes |
| `area: backend` | FastAPI, domain, persistence |
| `area: frontend` | React, UI, client state |
| `area: agent` | Prompts, model clients, parsing |
| `area: infra` | CI, tooling, repository setup |
| `area: content` | Encounter and prompt content, copy, game text |
| `status: needs-triage` | Not yet scoped or prioritized |
| `status: ready` | Scoped and available to work on |
| `status: blocked` | Waiting on a dependency or decision |
| `good first issue` | Small, well-scoped entry point |

## Releases

Release notes are generated from merged pull requests with `gh-inkdeep release create
vX.Y.Z --generate-notes --target main`. `.github/release.yml` omits dependency updates
(Dependabot and the dependency labels) and any PR labelled `no-changelog`. Add that
label to CI-only, repository setup, or documentation housekeeping changes that a player
does not need to hear about.

## Keeping docs true

A change that alters the game loop, API contract, screens, or backlog priority must update the matching
document and this guide in the same pull request. Prefer short, verifiable statements over design
aspirations, and leave old issues in place rather than rewriting history.

## Definition of done

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:0d368469dbac713b08fa56a5047b79610b0ad9238fe13b07816b8d8b5fb8687c -->

- The behavior matches the issue's acceptance criteria, or the stated scope for a small fix without an issue.

<!-- /coderabbit-ai-generated:v1 -->
- Relevant tests are added or updated, and the CI commands in `docs/development.md` pass.
- No secrets, generated artifacts, or unrelated edits are included.
- The API contract and documentation are updated if they changed.
<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:99f4f255a56c274673ea5a1bc9bb2e2cb3b2b9023bdfa9519fa09c38909d8201 -->

- The pull request references the issue when applicable, or states “No related issue,” and explains any remaining risk.

<!-- /coderabbit-ai-generated:v1 -->
