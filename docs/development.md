# Development

## Prerequisites

- Python 3.11 or 3.12.
- [uv](https://docs.astral.sh/uv/) 0.13.7 or compatible.
- Node.js 24 and [pnpm](https://pnpm.io/) 11.12.0. The repository pins pnpm in `package.json`.
- A model provider key (`OPENAI_API_KEY` or `GOOGLE_API_KEY`) for real play, or `INK_DEEP_MODEL=fake` for deterministic local development without credentials.

No system-level installs are required. Install tools for your user and avoid `sudo`.

## First setup

```bash
git clone https://github.com/inkdeep-dev/inkdeep.git
cd inkdeep

cd api
cp .env.example .env
# Set OPENAI_API_KEY or GOOGLE_API_KEY, or set INK_DEEP_MODEL=fake.
uv sync
```

`api/.env` is local and must never be committed. `api/agent/settings.py` loads it automatically.

For the frontend:

```bash
cd ..
pnpm install
```

## Run the app

Use two terminals from the repository root.

Backend:

```bash
cd api
uv run uvicorn api.main:app --reload --port 8000
```

Frontend:

```bash
pnpm dev
```

Open `http://localhost:8080`. Vite serves the SPA and proxies `/api` to `http://127.0.0.1:8000`. Interactive API docs are at `http://127.0.0.1:8000/docs`.

If the uv-managed Python fails during startup with an SSL initialization error, prefix the command:

```bash
OPENSSL_CONF=/dev/null uv run uvicorn api.main:app --reload --port 8000
```

## Run with Docker Compose

The repository includes a two-service Compose stack:

- `api` builds `api/Dockerfile` from `api/uv.lock`, runs as the non-root `inkdeep` user, and exposes port 8000.
- `web` builds the Vite app and serves it with nginx on port 8080. Nginx proxies `/api` to `http://api:8000`, so the browser only talks to one origin and no CORS configuration is needed.

Docker with Compose v2 is the default. Podman with `podman-compose` works too; use it in place of `docker compose` below.

Compose reads `.env` from the repository root; `api/.env` remains specific to the local `uv run uvicorn` setup. Stop any local API or Vite server on ports 8000 and 8080 first, then from the repository root:

```bash
cp compose.env.example .env
docker compose up --build
```

The first build downloads base images and packages and can take a few minutes. The defaults use `INK_DEEP_MODEL=fake` and `INK_DEEP_STORAGE=sqlite`, so no provider key is needed. Open `http://localhost:8080`; interactive API docs remain at `http://localhost:8000/docs`.

The API stores SQLite data at `/data/inkdeep.db` in the `inkdeep-data` named volume. Games survive `docker compose restart api` and a `docker compose down` followed by `docker compose up`. To start over and delete saved games:

```bash
docker compose down -v
docker compose up --build
```

To use a real provider, set the model and key in `.env` (or pass them in the environment) and rebuild:

```bash
# .env
INK_DEEP_MODEL=openai
OPENAI_API_KEY=your-key
```

```bash
docker compose up --build
```

`INK_DEEP_MODEL=auto` prefers OpenAI and falls back to Gemini when `GOOGLE_API_KEY` is set. Never commit `.env` or provider keys. The Compose stack is for local development: it is single-instance, has no authentication, and does not add TLS or a production reverse proxy.

Inspect service health with `docker compose ps`; both services define healthchecks, and the web service waits for the API to become healthy. Rebuild after changing source with `docker compose up --build`; restarting a container does not include new code.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:50c376f7b951ed88400e9fa81e8f5f1e01ac267b0351ae8da74ca53522761528 -->

To call a different API directly from the browser, set `VITE_API_URL` to the API URL when starting Vite. Add the browser UI’s origin (for example, `https://ui.example`) to `CORS_ORIGINS` on the API.

<!-- /coderabbit-ai-generated:v1 -->

## Fake model

Set `INK_DEEP_MODEL=fake` to use a deterministic model client that needs no provider key. It returns valid payloads for every model phase — encounters, resolutions, and epilogues — for local UI work and tests. The fixed dungeon premise and the hero archetypes never reach the model, so they need no fake payload. Do not enable it in a deployed environment.

The fake is a test double, not a storyteller. It derives each payload from the prompt and a per-instance call counter:

- Hero options come from the archetype pool in `api/game/archetypes.py`, not from the model.
- Encounters cycle one scene per floor (`Floor: N of M`), alternating combats with three `optionStats`-tagged actions and story scenes with no options, so consecutive floors differ.
- Resolutions read the `Dice:` verdict in the prompt: success costs no health, an ordinary failure proposes one point, and a critical failure proposes the per-event cap. Each outcome echoes the player's action when the prompt includes it.

Because it is fixed, fake-mode playtests cannot judge prose quality, scene variety beyond the small pool, or model-driven balance. Use a real provider for that. `INK_DEEP_FAKE_DELAY_MS` adds latency to each call, and `INK_DEEP_FAKE_FAIL_MODE` can force `timeout`, `invalid-json`, `http-500`, or `http-502` failures to exercise error handling.

Failed actions always cost health. The pool grows with the run length, but unlucky dice can still end a fifteen-floor fake run early, so the Playwright happy path would be flaky without pinning the dice. The e2e API is therefore started with `INK_DEEP_RNG_SEED` set to a fixed value (`web/playwright.config.ts`), which makes every game replay the same dice, loot, and encounter ids. Pick a new seed there if the pinned one starts losing a hero after a fake-model or balance change.

## Configuration

| Variable | Default | Notes |
| --- | --- | --- |
| `INK_DEEP_MODEL` | `auto` | `auto`, `openai`, `gemini`, or `fake`; fake needs no key and is for local/CI only |
| `INK_DEEP_FAKE_DELAY_MS` | `0` | Milliseconds added to each fake model call |
| `INK_DEEP_FAKE_FAIL_MODE` | `none` | `none`, `timeout`, `invalid-json`, `http-500`, or `http-502` |
| `INK_DEEP_RNG_SEED` | unset | Fixed seed for dice, loot, rarity, and encounter ids; unset keeps per-game randomness. Used by the e2e fake API |
| `OPENAI_API_KEY` | unset | Preferred provider when present |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Must be HTTPS, or HTTP on loopback only |
| `OPENAI_MODEL` | `gpt-4o-mini` | Chat-completions model |
| `OPENAI_TIMEOUT` | `120` | Seconds; supported by the client but not listed in `.env.example` |
| `OPENAI_MAX_TOKENS` | `1200` | Supported by the client but not listed in `.env.example` |
| `GOOGLE_API_KEY` | unset | Fallback when no OpenAI key is set |
| `GEMINI_MODEL` | `gemini-2.5-flash-lite` | Gemini fallback model |
| `MAX_FLOORS` | `15` | Floors per adventure |
| `MAX_REROLLS` | `3` | Shared hero reroll budget |
| `MAX_TURNS` | `40` | Per-game action cap |
| `MAX_ACTION_LENGTH` | `500` | Maximum accepted action length, capped by the Pydantic limit |
| `RATE_LIMIT_ENABLED` | `true` | Enables the in-process model-call limiter |
| `RATE_LIMIT_CALLS_PER_MINUTE` | `30` | Sliding one-minute limit per session; `0` disables |
| `RATE_LIMIT_CALLS_PER_GAME` | `60` | Lifetime model calls per game; `0` disables |
| `RATE_LIMIT_DAILY_CALLS` | `0` | UTC-day model-call budget; `0` disables |
| `CORS_ORIGINS` | `http://localhost:8080,http://127.0.0.1:8080` | Comma-separated browser origins |
| `INK_DEEP_STORAGE` | `memory` | `memory` or `sqlite` |
| `INK_DEEP_SQLITE_PATH` | `api/inkdeep.db` | SQLite file used when storage is `sqlite` |

The API returns `503` when neither provider key is configured and `INK_DEEP_MODEL` is not `fake`.

Games are held in memory by default. Set `INK_DEEP_STORAGE=sqlite` to persist them in `api/inkdeep.db` (or `INK_DEEP_SQLITE_PATH`) so they survive an API restart. SQLite is intended for local, single-instance use; run one Uvicorn worker.

The rate limiter is also in-process. It keys calls by the `X-Session-ID` header (or the client IP when absent) and does not coordinate across workers or instances. The session ID is client-controlled and is not an authentication mechanism. Use `RATE_LIMIT_DAILY_CALLS` as a spend backstop when running locally. Tests disable the limiter through the `game_service` fixture unless a test installs its own.

## Checks

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:cd23cf9c05ed2bc49d7c44c47882d6aecc54dc10dd2c58ca29c6aab1e4711a6f -->

These are the CI commands. Start the API checks from the repository root:

```bash
cd api

uv sync --frozen
uv run ruff check tests
uv run pytest -q
```
<!-- /coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:cae4c4f1cf51c5793cd945d8222c38d62d2614399686e0801ec7944f1559d2ea -->

Return to the repository root after the API checks, then run the frontend checks:

```bash
cd ..
pnpm install --frozen-lockfile

pnpm --dir web lint
pnpm --dir web test
pnpm --dir web build
```

`pnpm --dir web test` runs the Vitest component suite in `web/src/**/*.test.tsx`.
<!-- /coderabbit-ai-generated:v1 -->

### End-to-end tests

Install Chromium once, then run the suite:

```bash
pnpm --dir web exec playwright install chromium
pnpm test:e2e
```

The Playwright config starts every process the suite needs. Stop local servers on ports 8000, 8010, and 8080 first, because each entry refuses to reuse an occupied port.

| Process | Port | Configuration |
| --- | --- | --- |
| API under test | 8000 | `INK_DEEP_MODEL=fake`, in-memory storage, rate limiter off |
| Credential-free API | 8010 | `INK_DEEP_MODEL=auto` with empty keys, so model routes answer `503` |
| Vite dev server | 8080 | proxies `/api` to port 8000 |

`pnpm test:e2e:headed` runs the same suite with a visible browser. The specs use accessible roles and labels, wait on responses or visible text instead of sleeping, and start each test from a fresh game.

| Spec | Covers |
| --- | --- |
| `smoke.spec.ts` | landing page, API health, and game creation through the Vite proxy |
| `happy-path.spec.ts` | landing to epilogue across all fifteen floors, with suggested and free-form actions |
| `reroll-limit.spec.ts` | shared reroll budget disabled in the UI and rejected with `409` by the API |
| `stale-options.spec.ts` | two tabs share one game; the stale option set gets `409` and recovers without a duplicate outcome |
| `generation-failure.spec.ts` | `502` from a model call, then a successful retry |
| `missing-model.spec.ts` | `503` from the credential-free API returns the player to setup |
| `long-text.spec.ts` | long descriptions and options do not overflow at desktop or mobile widths |
| `mobile.spec.ts` | setup and one action stay reachable at 390x844 |

When the CI job fails, download the `playwright-results` artifact for the traces and screenshots of the failed attempts.

CI also builds the Compose stack with `docker compose up --build --wait` and creates a game through the web proxy.

Run all checks before committing. `build` performs the Vite production build.

## Tests

- `api/agent/fake.py` provides `FakeModel`, which returns deterministic JSON based on prompt fragments; `api/tests/conftest.py` reuses it and adds a `game_service` fixture with two floors and one reroll.
- `test_fake_model.py` covers fake factory selection, deterministic payloads, delay, and failure modes.
- `web/e2e/` holds the Playwright suite described under checks; `helpers.ts` keeps the fake-model fixtures and shared flow steps in one place.
- `test_api.py` exercises the HTTP routes with FastAPI's `TestClient`.
- `test_game_service.py` covers the full loop, reroll limits, and invalid indices.
- `test_rate_limit.py` covers limiter windows, session and game isolation, daily budgets, `429` responses, `Retry-After`, and turn/action caps.
- `test_openai_client.py`, `test_parsing.py`, and `test_review_regressions.py` cover provider and parser behavior.
- Tests must not call real providers. Add cases to the fake model if a new prompt is introduced.
- To override a FastAPI dependency in a test, use `app.dependency_overrides`.

## Code conventions

### Backend

- Python 3.11+ syntax, type hints on public functions, and Ruff with a 100-character line length.
- Request and response models live in `api/api/schemas.py`; domain logic belongs in `api/game/`; prompt text belongs in `api/agent/prompts.py`; parsing belongs in `api/agent/parsing.py`.
- Keep error types meaningful: `GameNotFound` becomes `404`, `GameStateError` becomes `409`, and generation failures become `502`.
- Preserve the camelCase response contract through the `ApiModel` alias configuration.

### Frontend

- TypeScript and functional React components.
- Keep API access in `web/src/utils/api.ts` and shared state in `web/src/contexts/GameContext.tsx`.
- Keep `web/src/types/game.ts` aligned with `GameStateResponse`.
- Use existing shadcn/ui components and Tailwind classes; avoid one-off design systems.

## Troubleshooting

- `503 No model is configured`: set `OPENAI_API_KEY` or `GOOGLE_API_KEY` in `api/.env`, or set `INK_DEEP_MODEL=fake` for local development, then restart the API.
- Fake model returns the same story every run: expected. Set `INK_DEEP_MODEL=auto` to use a real provider.
<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:d06ad44f4d163bb9c6467e74554a9194c5af9c83815b0a96c5a07d02370aa4b8 -->

- `502 Could not generate ...`: the provider rejected a response or malformed output persisted after one repair attempt. Check the model failure log for the request ID, phase, attempt, and error class. A server-generated UUID identifies each HTTP request and is shared by its initial and repair calls; model failure records exclude prompts and response values.


<!-- /coderabbit-ai-generated:v1 -->

- `409 ... changed; reload before selecting`: the option list is stale. Refresh the game state instead of reusing an old tab.
- `409 Another action is in progress`: a duplicate request is still running. Wait for it to finish.
- `429 Too many model requests...`: a rate limit was reached. Wait for the `Retry-After` seconds shown by the UI, or start a new adventure when the per-game call limit is exhausted. Local limits reset when the API restarts; distributed limits are not implemented.
<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:cea13c41cd130aa62dea1a4fbec77156f357eca67cf50e04fea1f26ac3e8ab91 -->

- `404 Game ... was not found`: the active store has no game with that ID. With the default `memory` backend, an API restart clears games; start a new game. With `sqlite`, saved games survive restarts when the same database file is used. Check `INK_DEEP_STORAGE` and `INK_DEEP_SQLITE_PATH` and confirm the original database file is still available before starting a new game.

<!-- /coderabbit-ai-generated:v1 -->
- CORS or network errors: confirm the API is on port 8000, the UI on 8080, and the origin is in `CORS_ORIGINS`. With Compose, use `http://localhost:8080` and the nginx `/api` proxy rather than calling the API from another origin.
- Compose ports already in use: stop the local Uvicorn or Vite process, or change the published ports in `compose.yaml`. The API still listens on 8000 inside the Compose network.
- Compose API is unhealthy or returns `503`: check `docker compose logs api`. The default `INK_DEEP_MODEL=fake` needs no key; a real model requires the matching provider key in `.env` or the host environment.
- Compose games disappeared after `down -v`: the named volume holds the SQLite database. Use `down` without `-v` to keep it.
- `pnpm` lockfile mismatch: install the pinned pnpm version and run `pnpm install --frozen-lockfile`; do not regenerate the lockfile unless dependencies changed.
- Port already in use: stop the old process or choose another port and update the proxy/client URL.

## Documentation and contributions

Follow `CONTRIBUTING.md` for branches, commits, and pull requests. When a change alters setup, the API contract, the game flow, or the workflow, update the matching file in `docs/` in the same change.
