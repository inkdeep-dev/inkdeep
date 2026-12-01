# Inkdeep API

FastAPI backend for Inkdeep. It generates the adventure with an LLM and enforces the game state machine.

## Stack

- Python 3.11/3.12, FastAPI, Pydantic.
- Dependencies managed by `uv` from `pyproject.toml`.
- `google-generativeai` and a standard-library OpenAI HTTP client.
- In-memory game repository.

## Setup

```bash
cd api
cp .env.example .env
# Set OPENAI_API_KEY or GOOGLE_API_KEY in .env.
uv sync
uv run uvicorn api.main:app --reload --port 8000
```

The API is at `http://127.0.0.1:8000`; docs are at `/docs`; health is at `/health`.

If startup fails with an SSL initialization error, use `OPENSSL_CONF=/dev/null` before `uv run`.

## Layout

| Path | Contents |
| --- | --- |
| `api/main.py` | FastAPI app, CORS, exception handlers, root and health routes |
| `api/routes.py` | `/api/games` endpoints |
| `api/schemas.py` | Request/response models and camelCase aliasing |
| `api/dependencies.py` | Repository/service wiring and missing-provider handling |
| `game/service.py` | Game state machine, adventure rerolls, locking, snapshots |
| `game/core.py` | `Game`, `Scenario`, `Character`, `Player`, `Event` |
| `agent/dungeon_master.py` | Prompt construction and model orchestration |
| `agent/prompts.py` | Prompt templates |
| `agent/parsing.py` | Tolerant parsing for model output |
| `agent/clients.py` | OpenAI and Gemini clients |
| `agent/settings.py` | Environment and `.env` loading |
| `db/repository.py` | Repository interface and in-memory implementation |
| `tests/` | Unit and API tests with a fake model |

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/games` | Create a game at the fixed premise with three hero options |
| `GET` | `/api/games/{uuid}` | Fetch state |
| `POST` | `/api/games/{uuid}/reroll-scenarios` | Retired; returns `409` |
| `POST` | `/api/games/{uuid}/reroll-characters` | Retired; returns `409` (removed after one release) |
| `POST` | `/api/games/{uuid}/select-scenario` | Retired; returns `409` |
| `POST` | `/api/games/{uuid}/select-character` | Select a hero and start floor 1 |
| `POST` | `/api/games/{uuid}/choice` | Resolve the active encounter |
| `POST` | `/api/games/{uuid}/reroll-check` | Reroll a failed check; the new result stands |
| `POST` | `/api/games/{uuid}/next-floor` | Advance or finish |
| `GET` | `/api/budget` | Read-only daily model budget: `enabled`, `limit`, `used`, `remaining`, `resetsAt` |

All game routes return the same camelCase state object. See `../docs/architecture.md` for the state rules and error codes.

## Configuration

Settings are read from the environment, with `api/.env` loaded as a fallback source. Important variables:

- `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL`.
- `GOOGLE_API_KEY`, `GEMINI_MODEL`.
- `MAX_FLOORS`, `MAX_REROLLS`.
- `CORS_ORIGINS`.
- `RATE_LIMIT_ENABLED`, `RATE_LIMIT_CALLS_PER_MINUTE`, `RATE_LIMIT_CALLS_PER_GAME`, `RATE_LIMIT_DAILY_CALLS`, `RATE_LIMIT_DAILY_CALLS_PER_IP`, `RATE_LIMIT_DAILY_TOKENS`, `DEMO_TOKENS_PER_RUN`, `RATE_LIMIT_GAMES_PER_HOUR`.
- `OPENAI_TIMEOUT` (default 120 seconds) and `OPENAI_MAX_TOKENS` (default 4000). Reasoning models spend part of that cap on hidden reasoning, so leave room for the reply as well.

The limiter keys model calls on the client IP. Behind a proxy, run Uvicorn with `--proxy-headers` and set `FORWARDED_ALLOW_IPS` to the proxy address or subnet.

Without either provider key, the API returns `503`.

## Tests

```bash
uv sync --frozen
uv run ruff check tests
uv run pytest -q
```

Tests use `FakeModel` from `tests/conftest.py` and never call a real provider. The frontend contract is in `../web/src/types/game.ts`.

## Notes

- `requirements.txt` is preserved from the source snapshot; its `generativeai` entry is legacy.
- The `Dockerfile` builds the API image used by the repository `compose.yaml`. It installs from `uv.lock`, runs as the non-root `inkdeep` user, exposes port 8000, and persists SQLite under `/data` when storage is enabled.
- The repository is in-memory by default and single-process; do not use it as a production service.
