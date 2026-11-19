# Architecture

## System at a glance

```text
Browser
  └── React SPA (web/)
        ├── GameProvider + screens
        └── gameApi client
              │  /api (Vite proxy in development)
              ▼
        FastAPI (api/)
          ├── routes + Pydantic schemas
          ├── GameService (state machine)
          ├── DungeonMaster (prompt orchestration)
          └── ModelClient
                ├── OpenAIClient
                └── GeminiModelClient (fallback)
          └── Repository
                ├── InMemoryRepository
                └── SQLiteRepository
```

The browser owns presentation and screen navigation. The API owns game state and all model calls. The model supplies narrative content, but `GameService` decides which operations are legal and what the next state is.

## Components

### Frontend: `web/`

- `src/pages/Index.tsx` mounts the game.
- `src/contexts/GameContext.tsx` holds `gameState`, `gameMode`, and `currentScreen`. It calls `gameApi` and advances screens after successful responses.
- `src/components/GameContainer.tsx` renders one of `LandingScreen`, `SetupScreen`, `LoadingScreen`, `ScenarioScreen`, `CharacterScreen`, or `AdventureScreen`.
- `src/utils/api.ts` is the typed client. It uses `/api` by default, or `VITE_API_URL`, and aborts requests after 120 seconds. Error responses are surfaced through the API's `detail` field.
- `src/types/game.ts` defines the JSON contract. Keep it in sync with `api/api/schemas.py`.

### API: `api/api/`

- `main.py` creates the FastAPI app, adds CORS, mounts the `/api` router, maps `ModelClientError` to `502`, and exposes `/` and `/health`. Its lifespan initializes the configured repository.
- `routes.py` maps exceptions to HTTP responses and validates responses through `GameStateResponse`.
- `schemas.py` uses alias generators to expose snake_case Python fields as camelCase JSON.
- `dependencies.py` creates a shared repository from `INK_DEEP_STORAGE` and builds a `GameService` and model client per request.

### Domain and orchestration: `api/game/` and `api/agent/`

- `GameService` implements the state machine, reroll accounting, option-set validation, mutation locking, and response snapshots.
- `DungeonMaster` builds prompts, calls the model, and parses scenario, character, encounter, resolution, and epilogue output.
- `agent/prompts.py` contains prompt templates. `agent/parsing.py` tolerates JSON fences, embedded JSON, and a few plain-text fallbacks.
- `agent/factory.py` prefers OpenAI when `OPENAI_API_KEY` is set and falls back to Gemini when `GOOGLE_API_KEY` is set. If neither is present, the API returns `503`.
- `OpenAIClient` uses the standard-library HTTP client, rejects redirects, requires HTTPS except for loopback HTTP endpoints, and defaults to a 120-second timeout and 1,200 max tokens.

### Persistence: `api/db/`

`InMemoryRepository` stores `Game` objects in a process-local dictionary. Games disappear on restart and are not shared between workers.

`SQLiteRepository` stores one versioned JSON snapshot per game (`id`, `version`, `snapshot`, `created_at`, `updated_at`) and uses an upsert for writes. Hydrated games are cached per process so requests share the same `Game.mutation_lock`. `Game.mutation_lock` serializes mutating operations for a single game; it is not a distributed lock.

Storage defaults to `memory`. Set `INK_DEEP_STORAGE=sqlite` to persist games in `INK_DEEP_SQLITE_PATH` (default `api/inkdeep.db`). SQLite is intended for a single API instance.

## Game flow

```text
create game
  └── three scenario options
        ├── reroll scenarios (while allowed)
        └── select scenario
              └── three character options
                    ├── reroll characters (while allowed)
                    └── select character
                          └── encounter at floor 1
                                ├── resolve action
                                └── next floor
                                      ├── encounter at floor N
                                      └── epilogue at max floor
```

State rules enforced by `GameService`:

- A game starts with no selected scenario or character, floor 1, and a shared reroll budget (default 3).
- Scenario rerolls are only legal before a hero is chosen; rerolling after a scenario selection clears that selection. Character rerolls are only legal after a scenario is selected and before a hero is chosen. Both consume the same budget.
- Selecting a scenario generates character options and resets floor, event, history, and ending state.
- Selecting a character generates the first encounter and clears character options.
- A choice requires an active, unresolved encounter. Resolving it updates the current event and appends it to history.
- `next-floor` requires a resolved encounter. At the final floor it generates the epilogue, marks the game complete, and clears the active event.
- A completed game rejects further choices and floor advances.

Option-set IDs are SHA-256 hashes of the option identities. The frontend sends the ID it rendered with a selection; a mismatch returns `409` so a stale tab cannot select from an outdated list.

## API contract

All game endpoints return the same `GameStateResponse` shape.

| Method | Path | Request | Purpose |
| --- | --- | --- | --- |
| `POST` | `/api/games` | `{ "mode": "fantasy"\|"fun", "heroName": "..." }` | Create a game and generate scenario options; returns `201` |
| `GET` | `/api/games/{uuid}` | — | Fetch current state |
| `POST` | `/api/games/{uuid}/reroll-scenarios` | — | Replace scenario options |
| `POST` | `/api/games/{uuid}/reroll-characters` | — | Replace character options |
| `POST` | `/api/games/{uuid}/select-scenario` | `{ "index": 0, "optionSetId": "..." }` | Select a scenario |
| `POST` | `/api/games/{uuid}/select-character` | `{ "index": 0, "optionSetId": "..." }` | Select a hero and start floor 1 |
| `POST` | `/api/games/{uuid}/choice` | `{ "choice": "..." }` | Resolve the active encounter |
| `POST` | `/api/games/{uuid}/next-floor` | — | Advance or finish the adventure |
| `GET` | `/` | — | Welcome message |
| `GET` | `/health` | — | `{"status": "ok"}` |

Important response fields:

- `uuid`, `mode`, `heroName`, `currentFloor`, `maxFloors`, `maxRerolls`, `currentRerolls`.
- `scenarioDescription`, `characterDescription`.
- `scenarios`, `scenarioOptionSetId`, `characters`, `characterOptionSetId`.
- `adventureText`, `encounterType`, `options`, `encounterResolved`.
- `lastChoice`, `lastOutcome`, `lastOutcomeSuccess`, `isGameComplete`.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:cfacdfcea4c28733059fe079e97c06fce23d66374b06868a9acad6a474ae81f9 -->

Error responses use a JSON object with a `detail` field:

<!-- /coderabbit-ai-generated:v1 -->

- `404` — unknown game.
- `409` — illegal state transition, stale option set, or an action already in progress.
<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:de8e2232217fe7347e4a6f067c38c339e436b2ee47caad9e95c78b42001ccb2f -->

- `422` — request validation failure. `detail` is an array of validation error objects, each with `loc`, `msg`, and `type`.

<!-- /coderabbit-ai-generated:v1 -->
- `502` — model request or generation failure.
- `503` — no model credentials configured.

## Model output handling

- Scenario and character options are requested as JSON arrays of three strings. The parser also accepts an object with known keys and line-based fallback text.
- Encounters are requested as `{description, type, options}`. A non-JSON response becomes a text encounter; an unknown type becomes `combat` only if options are present; combat without options gets three default actions.
- Action resolution is requested as `{success: boolean, outcome: string}`. The parser also accepts a leading `true`/`false`/`success`/`failure` verdict and rejects duplicate `success` keys.
- The epilogue is plain narrative text.
- Event prompts include the scenario, hero, floor, and the last three resolved events for continuity.
- Parse and schema failures get one repair call containing the invalid output and expected schema. Transport, provider, authentication, and configuration errors are not repaired. A failed repair returns `502` before any game state changes.

## Operational limits

- No authentication, accounts, or rate limiting.
- CORS is configured from `CORS_ORIGINS`; defaults allow the local Vite origins only.
- The API is intended for local or single-instance use. Storage defaults to memory, where a restart loses every game. SQLite persistence can be enabled for restarts but does not add multi-instance locking.
- Model calls can be slow; the frontend waits up to 120 seconds.
- The project has backend unit/API tests and web lint/build checks, but no end-to-end browser test yet.
