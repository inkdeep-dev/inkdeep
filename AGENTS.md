# Inkdeep agent guide

Read this file first. It is the working agreement for every opencode session in this repository. Deeper references live in `docs/` and `CONTRIBUTING.md`.

## Project

Inkdeep is an AI-driven solo text adventure. The FastAPI backend generates scenarios, heroes, encounters, outcomes, and epilogues through an LLM. The React frontend guides the player through the game loop.

- `api/` — Python 3.11/3.12, FastAPI, Pydantic, uv.
- `web/` — React 18, TypeScript, Vite, Tailwind, shadcn/ui, pnpm.
- `docs/` — vision, architecture, and development guides.
- `.github/` — CI and contribution templates.

## Repository map

- `api/agent/` — model clients, prompts, parsing, and the `DungeonMaster`.
- `api/api/` — FastAPI app, routes, schemas, and dependency wiring.
- `api/game/` — game domain objects and the `GameService` state machine.
- `api/db/` — repository interface and in-memory implementation.
- `api/tests/` — backend tests using a fake model; no network calls.
- `web/src/contexts/` — game state and API orchestration.
- `web/src/components/screens/` — landing, setup, loading, scenario, character, and adventure screens.
- `web/src/types/` — the frontend/backend JSON contract.
- `web/src/utils/api.ts` — typed API client.

## Commands

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:fe831e985bccba39a58affd9b65ed550b4a8383cba6c7c03e29f7317caaca6d4 -->

Start the API from the repository root in a dedicated terminal; Uvicorn keeps running:

```bash
cd api
uv sync
uv run uvicorn api.main:app --reload --port 8000
```

Run API checks from the repository root in a separate terminal:

```bash
(cd api && uv run ruff check tests && uv run pytest -q)
```

Start the web app from the repository root in another terminal:

```bash
pnpm install
pnpm --dir web dev
```

Run web checks from the repository root in a separate terminal:

```bash
pnpm --dir web lint
pnpm --dir web build
```

<!-- /coderabbit-ai-generated:v1 -->

The web app runs at `http://localhost:8080` and proxies `/api` to `http://127.0.0.1:8000`. If the uv-managed Python fails with an SSL initialization error, prefix the command with `OPENSSL_CONF=/dev/null`.

## Change rules

- Work from an up-to-date `main`; use `type/description` branch names.
- Inspect the code before editing. Keep changes scoped to the request.
- Do not add dependencies, rename public API fields, or change the game state machine without a concrete reason.
- Keep the API response in camelCase. The frontend depends on `scenarioOptionSetId`, `characterOptionSetId`, and the existing nullable fields.
- Never read, print, or commit `api/.env` or provider keys. Update `.env.example` when adding a non-secret setting.
- Never use `sudo`, install system packages, or modify system configuration. Use user-space tools.
- Do not commit generated files, caches, or secrets.
- Tests must not call real model providers.
- Do not commit, push, or open a pull request unless the user asks.

## Prompt design

- Prompts exist to enable a fun, creative, surprising, non-repetitive story first. Keep that goal ahead of mechanical compliance.
- Solve prompt issues with the smallest lever. Prefer tighter existing wording, scene cues, deterministic normalization or fallback, and tests over appending more rules, banned-word lists, or formatting micro-rules.
- When a prompt rule is genuinely needed, replace or consolidate existing text instead of growing the prompt. Do not add long restriction lists unless a measured failure cannot be fixed elsewhere.
- Reserve strict validation for safety, state integrity, and structural contracts. Stylistic preferences should not trigger extra repair calls or hard-fail a run.
- Validate prompt changes with unit tests and, when practical, a short live run against a model comparable to the live demo.

## Commit policy

Human-authored commits use the repository owner's configured Git identity as author and committer.

AI-generated commits use the dedicated machine account as author and the repository owner's configured Git identity as committer, with both accountability trailers. Run the identity checks first:

```bash
git var GIT_AUTHOR_IDENT
git var GIT_COMMITTER_IDENT
```

Then commit with explicit environment variables:

```bash
GIT_AUTHOR_NAME="inkdeep-agent" \
GIT_AUTHOR_EMAIL="356970495+inkdeep-agent@users.noreply.github.com" \
GIT_COMMITTER_NAME="$(git config user.name)" \
GIT_COMMITTER_EMAIL="$(git config user.email)" \
git commit \
  -m "type(scope): subject" \
  -m "Assisted-by: opencode" \
  -m "Signed-off-by: $(git config user.name) <$(git config user.email)>"
```

Use Conventional Commits: `feat`, `fix`, `docs`, `chore`, `test`, `refactor`, `build`, `ci`, `style`, `perf`, `revert`, or `deps`. Keep the subject lowercase, imperative, and under about 72 characters.

GitHub-created squash or rebase merge commits use GitHub as the committer. Do not rewrite merged history to change its committer; the local commit rule applies to commits created in this checkout.

## GitHub

Use the `gh-inkdeep` wrapper for this repository. Do not use plain `gh`.

Before opening a pull request, inspect the diff, the recent commits, and the relevant issue. Keep the PR description short and reference the issue with `Closes #N` only when the change fully resolves it.

## Security

- Do not expose credentials in logs, screenshots, issues, or PRs.
- Treat model output and player input as untrusted. Preserve the app's validation and error handling.
- The API has no authentication and keeps games in memory; do not describe it as production-ready.

## Documentation

- `README.md` — project overview and quick start.
- `docs/vision.md` — product direction and non-goals.
- `docs/architecture.md` — components, game flow, API contract, and limitations.
- `docs/styling.md` — theme tokens, interaction states, typography, and layout rules.
- `docs/development.md` — setup, environment, tests, and troubleshooting.
- `CONTRIBUTING.md` — contribution workflow, labels, and review expectations.
