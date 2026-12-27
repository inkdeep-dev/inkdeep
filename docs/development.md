# Development

## Prerequisites

- Python 3.11 or 3.12.
- [uv](https://docs.astral.sh/uv/) 0.13.7 or compatible.
- Node.js 24 and [pnpm](https://pnpm.io/) 11.29.0. The repository pins pnpm in `package.json`.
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

The public demo is a different shape — a static frontend on GitHub Pages calling a cross-origin API on Render. See [Deployment](deployment.md) for the hosting decision, configuration, cold-start trade-off, and runbook.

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
- Free-text assessments use a transparent heuristic so fake-mode play can earn Flair: one word or vague phrasing scores `-1`, gamey claims score `-2`, any action of four or more words scores `+1`, and eight or more words scores `+2`. Scene-word overlap also earns `+1`. Two- or three-word generic actions score `0`. The real model still judges actual fit.

Because it is fixed, fake-mode playtests cannot judge prose quality, scene variety beyond the small pool, or model-driven balance. Use a real provider for that. `INK_DEEP_FAKE_DELAY_MS` adds latency to each call, and `INK_DEEP_FAKE_FAIL_MODE` can force `timeout`, `invalid-json`, `http-500`, or `http-502` failures to exercise error handling.

Failed actions always cost health. The pool grows with the run length, but unlucky dice can still end a fifteen-floor fake run early, so the Playwright happy path would be flaky without pinning the dice. The e2e API is therefore started with `INK_DEEP_RNG_SEED` set to a fixed value (`web/playwright.config.ts`), which makes every game replay the same dice, loot, and encounter ids. Pick a new seed there if the pinned one starts losing a hero after a fake-model or balance change.

## Scene images

Encounter backgrounds are disabled by default. To work on them, install the runtime extra and the offline tooling, then enable the feature:

```bash
cd api

uv sync --extra images
uv sync --extra image-bootstrap
INK_DEEP_IMAGES_ENABLED=true uv run uvicorn api.main:app --reload --port 8000
```

The embedding model is loaded with `local_files_only=True`, so the API never downloads weights on a request path. Fetch the model once into the cache (or bake it into an image) before enabling the feature:

```bash
cd api

uv run --extra images python scripts/build_image_embeddings.py --allow-download
```

The index records the embedder version, and the runtime rejects an index built with a different `fastembed` version, silently falling back to exact-description matching. After any `uv.lock` bump of `fastembed`, rerun the script and commit the regenerated index; `tests/test_images.py` fails when the committed index and the lockfile drift apart.

The committed library ships with a small starter set; the feature still stays off unless `INK_DEEP_IMAGES_ENABLED=true`, and unmatched encounters keep the gradient fallback. When the `images` extra (or the cached model) is unavailable, the API matches the committed descriptions exactly instead of embedding, so `INK_DEEP_MODEL=fake` still gets its known scene art without any extra install; paraphrases need the embedder. `scripts/bootstrap_images.py` grows the library against a real image provider; each generated image spends provider credits or free-tier quota. Sampling can be exercised for free:

```bash
cd api

# No image calls, no file writes.
uv run --extra image-bootstrap python scripts/bootstrap_images.py --fake --dry-run --runs 5

# Real run: uses Cloudflare Workers AI when its credentials are present,
# otherwise GOOGLE_API_KEY (Gemini) or OPENAI_API_KEY.
uv run --extra image-bootstrap python scripts/bootstrap_images.py --runs 40 --max-images 60
```

Cloudflare Workers AI includes a free daily allowance of 10,000 Neurons, enough for roughly 170 `flux-1-schnell` images at the default four steps. The rest of this section only applies if you want that free provider.

#### Cloudflare setup

1. Sign up at <https://dash.cloudflare.com/sign-up/workers-and-pages>. The Workers Free plan needs no card.
2. Copy the Account ID: **Account home** → `Ctrl/Cmd + K` → `Copy account ID`, or **Workers & Pages** → **Account Details**. It is a 32-character hex string.
3. Create the token: open **Workers AI** → **Use REST API** → **Create a Workers AI API Token**, or use **My Profile → API Tokens → Create Token → Custom token** with the account permission **Workers AI: Read** and **Workers AI: Edit**. Copy it immediately; Cloudflare shows it once.
4. Put both values in `api/.env` (gitignored) and never in a commit, issue, or chat:

```dotenv
CLOUDFLARE_ACCOUNT_ID=your-32-character-account-id
CLOUDFLARE_API_TOKEN=your-token
# CLOUDFLARE_IMAGE_MODEL=@cf/black-forest-labs/flux-1-schnell
```

`.env` is loaded automatically by the bootstrap script. For a one-off run you can export the same two variables in your shell instead. If a token leaks, roll it under **My Profile → API Tokens**.

Start with a small sample to check the style before spending the full daily allowance:

```bash
cd api

uv run --extra image-bootstrap python scripts/bootstrap_images.py \
  --provider cloudflare --runs 3 --samples-per-run 2 --max-images 6
```

`--provider auto` (the default) prefers Cloudflare, then Gemini, then OpenAI, based on which credentials are set. `CLOUDFLARE_IMAGE_MODEL` overrides the model; the default is `@cf/black-forest-labs/flux-1-schnell`, whose weights are Apache 2.0. Entries generated this way record `license: "generated (flux-1-schnell)"`. These variables are read only by the bootstrap script, never by the API.

The script writes WebP files to `web/public/images/scenes/`, appends validated entries to the manifest, and rebuilds the embedding index after each new image. It resumes from the committed manifest, so rerunning it continues coverage instead of duplicating scenes. Each sample is split into the encounter line, which becomes the match prototype, and the empty place where it happens, which becomes the image prompt; duplicates are judged on the place, so several encounters can share one backdrop. Every new entry is tagged with the tone it was sampled in (`fantasy` or `fun`), and coverage is checked per tone, so a funny place is not treated as covered by a dungeon backdrop. Review the generated files before committing them: a backdrop should show only the general place, with no creatures, people, foreground props, or text.

Both tones share one library. The matcher filters candidates to the running game's mode (or entries with no mode), so if only dungeon art is close enough, a funny encounter keeps the gradient instead of borrowing the wrong place. When you add an entry by hand, set `mode` when the art is tone-specific and omit it only if it genuinely fits both.

An older library whose entries were painted from whole encounters can be migrated in place:

```bash
cd api

uv run --extra image-bootstrap python scripts/bootstrap_images.py \
  --provider cloudflare --refresh-existing --max-images 40
```

This keeps every id, file name, and match description, derives a scene for each entry, repaints its WebP, and rewrites `scene`, `alt`, `name`, and the checksum. It also infers a `mode` for untagged entries from their text; that guess is deliberately conservative, so skim the manifest diff and correct any entry it mislabels. Entries that already carry a `scene` are skipped, so an interrupted run (for example on a provider `429`, which the script retries twice with backoff) simply resumes on the next invocation. A tagging-only migration with no repaint is just the same command against an already-painted library. Use `--dry-run` first to print the derived scenes without spending image credits.

When an encounter description misses, the API appends a privacy-safe record to `api/asset_misses.jsonl` (or `INK_DEEP_IMAGE_MISS_LOG`). The adventure screen also shows a small "No art for this scene yet — request it" link on that floor; it opens the same prefilled issue form, and the player submits it on GitHub. List the deduplicated requests with their prefilled issue links:

```bash
cd api

uv run python scripts/report_image_misses.py
```

`--json` prints the raw records for a maintainer batch. Filing issues is opt-in and stays a maintainer action:

```bash
cd api

# Show what would be filed; writes nothing.
uv run python scripts/report_image_misses.py --create --dry-run --gh gh-inkdeep

# Create the asset labels once, then file up to five new requests.
uv run python scripts/report_image_misses.py --create --ensure-labels --gh gh-inkdeep
```

`--create` uses the already-authenticated GitHub CLI, so the script never reads or stores a token. It checks every open and closed issue in `inkdeep-dev/assets` for the hidden `inkdeep-asset-request:<hash>` marker and skips requests that are already filed, including issues a maintainer created from a prefilled link. `--max-create` caps issues per run (default 5), `--repo` changes the target, and `INK_DEEP_GH` sets the CLI executable. Missing labels are an error unless `--ensure-labels` is passed, which creates them explicitly. The API process itself never creates GitHub issues and never needs a GitHub token.

Match quality depends on the embedding model and the wording the dungeon master produces, so the threshold and margin are calibrated offline rather than guessed:

```bash
cd api

# Needs the model in the cache; --allow-download fetches it once.
uv run --extra images python scripts/eval_embedders.py
```

The script scores hand-written paraphrase groups, reports precision/recall at the active threshold, and prints the best-F1 threshold. `--hash` runs the same wiring check with no model download. Update `INK_DEEP_IMAGE_MATCH_THRESHOLD` and `INK_DEEP_IMAGE_MATCH_MARGIN` when the recommendation moves away from the defaults.

The API image installs base dependencies only, so scene images stay off in Docker. A container that should serve art needs a Dockerfile variant that runs `uv sync --extra images` and bakes the embedding model into the image, because the runtime never downloads weights.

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
| `OPENAI_TIMEOUT` | `120` | Seconds before a request is abandoned |
| `OPENAI_MAX_TOKENS` | `4000` | Response token cap; reasoning tokens count toward it |
| `GOOGLE_API_KEY` | unset | Fallback when no OpenAI key is set |
| `GEMINI_MODEL` | `gemini-2.5-flash-lite` | Gemini fallback model |
| `CLOUDFLARE_ACCOUNT_ID` | unset | Bootstrap only: Workers AI image generation |
| `CLOUDFLARE_API_TOKEN` | unset | Bootstrap only: token with Workers AI access |
| `CLOUDFLARE_IMAGE_MODEL` | `@cf/black-forest-labs/flux-1-schnell` | Bootstrap only: Workers AI image model |
| `MAX_FLOORS` | `15` | Floors per adventure |
| `MAX_REROLLS` | `3` | Adventure reroll budget |
| `MAX_TURNS` | `40` | Per-game action cap |
| `MAX_ACTION_LENGTH` | `500` | Maximum accepted action length, capped by the Pydantic limit |
| `RATE_LIMIT_ENABLED` | `true` | Enables the in-process model-call limiter |
| `RATE_LIMIT_CALLS_PER_MINUTE` | `30` | Sliding one-minute limit per client IP; `0` disables |
| `RATE_LIMIT_CALLS_PER_GAME` | `60` | Lifetime model calls per game; `0` disables |
| `RATE_LIMIT_DAILY_CALLS` | `0` | Process-wide UTC-day model-call budget; `0` disables |
| `RATE_LIMIT_DAILY_CALLS_PER_IP` | `0` | Per-IP UTC-day model-call budget; `0` disables |
| `RATE_LIMIT_DAILY_TOKENS` | `0` | Process-wide UTC-day model-token budget counted from provider `usage`; `0` disables |
| `RATE_LIMIT_GAMES_PER_HOUR` | `20` | Per-IP game creations per hour; `0` disables |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | Proxy addresses trusted for forwarding headers when Uvicorn runs with `--proxy-headers` |
| `CORS_ORIGINS` | `http://localhost:8080,http://127.0.0.1:8080` | Comma-separated browser origins |
| `INK_DEEP_STORAGE` | `memory` | `memory` or `sqlite` |
| `INK_DEEP_SQLITE_PATH` | `api/inkdeep.db` | SQLite file used when storage is `sqlite` |
| `INK_DEEP_GAME_TTL_HOURS` | `0` | Delete games not updated within this many hours; `0` disables |
| `INK_DEEP_MAX_GAMES` | `0` | Keep at most this many games, evicting the least recently updated; `0` disables |
| `INK_DEEP_IMAGES_ENABLED` | `false` | Enables encounter scene backgrounds once the library and embedding index validate |
| `INK_DEEP_IMAGE_LIBRARY` | `api/game/data/image_library.json` | Committed scene manifest |
| `INK_DEEP_IMAGE_EMBEDDINGS` | `api/game/data/image_embeddings.json` | Committed vector index; must match the manifest checksum |
| `INK_DEEP_IMAGE_EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Local `fastembed` model |
| `INK_DEEP_IMAGE_EMBEDDING_DIMENSIONS` | `384` | Must match the committed vectors |
| `INK_DEEP_IMAGE_EMBEDDING_CACHE` | unset | Model cache directory; must be pre-populated, requests never download |
| `INK_DEEP_IMAGE_MATCH_THRESHOLD` | `0.45` | Minimum cosine score for a match |
| `INK_DEEP_IMAGE_MATCH_MARGIN` | `0.03` | Minimum gap over the runner-up |
| `INK_DEEP_IMAGE_MISS_LOG` | `api/asset_misses.jsonl` | Privacy-safe local miss log; empty disables it |

The API returns `503` when neither provider key is configured and `INK_DEEP_MODEL` is not `fake`.

Games are held in memory by default. Set `INK_DEEP_STORAGE=sqlite` to persist them in `api/inkdeep.db` (or `INK_DEEP_SQLITE_PATH`) so they survive an API restart. SQLite is intended for local, single-instance use; run one Uvicorn worker.

Retention is optional and disabled by default. Set `INK_DEEP_GAME_TTL_HOURS` to delete games idle longer than the window, and/or `INK_DEEP_MAX_GAMES` to cap the store by evicting the least-recently-updated games. Both work with either backend, prune on startup and lazily on save, and answer `404` for a game they have removed. For a public demo, use memory storage with a max-games cap (for example `INK_DEEP_MAX_GAMES=100`) or SQLite with a TTL (for example `INK_DEEP_GAME_TTL_HOURS=24`), so free-text input and generated stories are bounded. Retention is per process; a multi-worker deployment multiplies the cap and each process prunes its own cache.

The rate limiter is also in-process. It keys calls by the client IP and does not coordinate across workers or instances. `X-Session-ID` is no longer a quota key. Behind a proxy, run Uvicorn with `--proxy-headers` and set `FORWARDED_ALLOW_IPS` to the proxy address or subnet; otherwise every visitor shares the proxy's budget. Set `RATE_LIMIT_DAILY_CALLS` for a process-wide spend backstop and `RATE_LIMIT_DAILY_CALLS_PER_IP` so one caller cannot exhaust the shared budget. `RATE_LIMIT_DAILY_TOKENS` adds a process-wide token backstop counted from the provider's `usage` field; it is checked before the next call, so one call can overshoot it. The UI never shows that cap, because the provider's request headers are per day while its token header is per minute. `GET /api/budget` instead divides the provider's remaining requests by `3 × MAX_FLOORS + 1`, the per-run cost of a free-text adventure, so the landing page reports full runs and not just requests. `RATE_LIMIT_GAMES_PER_HOUR` bounds stored games separately, and `GET /api/budget` reports the shared daily counters. Tests disable the limiter through the `game_service` fixture unless a test installs its own.

A single-instance public demo can start from a configuration like this, then tune it against the provider quota:

```dotenv
RATE_LIMIT_CALLS_PER_MINUTE=6
RATE_LIMIT_CALLS_PER_GAME=60
RATE_LIMIT_DAILY_CALLS=200
RATE_LIMIT_DAILY_CALLS_PER_IP=30
RATE_LIMIT_DAILY_TOKENS=200000
RATE_LIMIT_GAMES_PER_HOUR=10
INK_DEEP_STORAGE=memory
INK_DEEP_MAX_GAMES=100
FORWARDED_ALLOW_IPS=10.0.0.0/8
```

The `INK_DEEP_MAX_GAMES` cap complements the per-IP creation limit: it bounds the store across every visitor, including games that were abandoned after creation. With SQLite, use `INK_DEEP_GAME_TTL_HOURS` instead (or as well) and still run a single worker.

The API image already starts Uvicorn with `--proxy-headers`. Set `FORWARDED_ALLOW_IPS` to the exact proxy address or subnet; a wildcard trusts any client to spoof its address. The limits reset on restart, and a second worker multiplies every one of them.

## Model timing logs

Every model phase writes one structured info record from `agent.dungeon_master`:

```text
Model phase phase=action resolution duration_ms=1840.2 outcome=ok model=gpt-4o-mini repair=False
```

`outcome` is `ok`, `parse_error`, `repaired`, `transport_error`, or `config_error`; repair attempts log with `phase=repair` and `repair_attempted=true`. Failures also include `error_class`. The records never contain prompts, responses, player text, or keys. Run the API and filter the lines to inspect latency:

```bash
cd api
uv run uvicorn api.main:app --reload --port 8000 2>&1 | grep "Model phase"
```

Compare `duration_ms` with the 60-second rate-limit window and the browser's 120-second request timeout when diagnosing a slow turn.

## Release chronicle data

The landing screen's release scroll reads `web/src/generated/releases.json`, which is committed as
`[]`. A release build refreshes it from the GitHub Releases API:

```bash
pnpm --dir web fetch:releases
```

The script keeps published `v0.*` releases newest first, strips dependency and housekeeping PRs,
and groups player-facing headlines. It degrades to an empty list and still exits successfully when
GitHub is unavailable. Tests cover the parser with a fixture and never call GitHub.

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
| `reroll-limit.spec.ts` | failed checks spend the adventure budget, the second result stands, and the retired hero reroll route returns `409` |
| `stale-options.spec.ts` | two tabs share one game; the stale option set gets `409` and recovers without a duplicate outcome |
| `generation-failure.spec.ts` | `502` from a model call, then a successful retry |
| `missing-model.spec.ts` | `503` from the credential-free API returns the player to setup |
| `long-text.spec.ts` | long descriptions and options do not overflow at desktop or mobile widths |
| `mobile.spec.ts` | setup and one action stay reachable at 390x844 |

When the CI job fails, download the `playwright-results` artifact for the traces and screenshots of the failed attempts.

### Accessibility checks

`web/e2e/accessibility.spec.ts` runs automatically with the Playwright suite. It walks the core flow with
the keyboard alone, checks that every enabled control has an accessible name on landing, setup, hero
selection, and adventure, verifies reduced-motion durations, and checks 320 px / 200%-zoom-equivalent
layouts for horizontal overflow.

Manual spot check when changing shared controls or layout:

- Tab through landing, setup, hero selection, adventure, shop, rules, and defeat; every control has a
  visible focus ring and a readable name, and modals/drawers trap focus and return it on close.
- Complete one floor with Enter/Space only.
- Enable reduced motion and confirm dice, cards, resource pulses, and transitions do not animate.
- Check success, failure, health, rarity, and coin states with colour ignored; text or labels carry the
  meaning.
- At 320 px and 200% zoom, no screen scrolls horizontally and the primary action stays reachable.

CI also builds the Compose stack with `docker compose up --build --wait` and creates a game through the web proxy.

Run all checks before committing. `build` performs the Vite production build.

## Tests

- `api/agent/fake.py` provides `FakeModel`, which returns deterministic JSON based on prompt fragments; `api/tests/conftest.py` reuses it and adds a `game_service` fixture with two floors and one reroll.
- `test_fake_model.py` covers fake factory selection, deterministic payloads, delay, and failure modes.
- `web/e2e/` holds the Playwright suite described under checks; `helpers.ts` keeps the fake-model fixtures and shared flow steps in one place.
- `test_api.py` exercises the HTTP routes with FastAPI's `TestClient`.
- `test_game_service.py` covers the full loop, reroll limits, and invalid indices.
- `test_rate_limit.py` covers IP windows, game isolation, daily and per-IP budgets, BYOK buckets, game-creation limits, provider `429` mapping, `Retry-After`, and turn/action caps.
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

- `502 ... empty response (finish_reason='length')`: a reasoning model spent its output budget on hidden reasoning before writing the reply. Raise `OPENAI_MAX_TOKENS`; the default is `4000`, and the client retries an empty completion once before the turn fails.
- `502 Could not generate ...`: the provider rejected a response or malformed output persisted after one repair attempt. Check the model failure log for the request ID, phase, attempt, and error class. A server-generated UUID identifies each HTTP request and is shared by its initial and repair calls; model failure records exclude prompts and response values.


<!-- /coderabbit-ai-generated:v1 -->

- `409 ... changed; reload before selecting`: the option list is stale. Refresh the game state instead of reusing an old tab.
- `409 Another action is in progress`: a duplicate request is still running. Wait for it to finish.
- `429`: a model-call guardrail was reached, or the provider quota is exhausted. Wait for the `Retry-After` seconds shown by the UI, or start a new adventure when the per-game call limit is exhausted. The shared daily budget resets at UTC midnight; all counters reset when the API restarts, and distributed limits are not implemented.
<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:cea13c41cd130aa62dea1a4fbec77156f357eca67cf50e04fea1f26ac3e8ab91 -->

- `404 Game ... was not found`: the active store has no game with that ID. With the default `memory` backend, an API restart clears games; start a new game. With `sqlite`, saved games survive restarts when the same database file is used. Check `INK_DEEP_STORAGE` and `INK_DEEP_SQLITE_PATH` and confirm the original database file is still available before starting a new game. A previously valid game can also return `404` after it exceeds `INK_DEEP_GAME_TTL_HOURS` or is evicted by `INK_DEEP_MAX_GAMES`; start a new game.

<!-- /coderabbit-ai-generated:v1 -->
- CORS or network errors: confirm the API is on port 8000, the UI on 8080, and the origin is in `CORS_ORIGINS`. With Compose, use `http://localhost:8080` and the nginx `/api` proxy rather than calling the API from another origin.
- Compose ports already in use: stop the local Uvicorn or Vite process, or change the published ports in `compose.yaml`. The API still listens on 8000 inside the Compose network.
- Compose API is unhealthy or returns `503`: check `docker compose logs api`. The default `INK_DEEP_MODEL=fake` needs no key; a real model requires the matching provider key in `.env` or the host environment.
- Compose games disappeared after `down -v`: the named volume holds the SQLite database. Use `down` without `-v` to keep it.
- `pnpm` lockfile mismatch: install the pinned pnpm version and run `pnpm install --frozen-lockfile`; do not regenerate the lockfile unless dependencies changed.
- Port already in use: stop the old process or choose another port and update the proxy/client URL.
- E2E expectations fail on floor or reroll counts: the Playwright config pins `MAX_FLOORS=15` and `MAX_REROLLS=3` for its own servers; if a spec still disagrees, check that `web/e2e/helpers.ts` and `playwright.config.ts` use the same defaults as `api/agent/settings.py`.

## Documentation and contributions

Follow `CONTRIBUTING.md` for branches, commits, and pull requests. When a change alters setup, the API contract, the game flow, or the workflow, update the matching file in `docs/` in the same change.
