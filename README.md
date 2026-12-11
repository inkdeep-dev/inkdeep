<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.webp">
    <img src="docs/assets/banner-light.webp" alt="Inkdeep: a hooded adventurer on a candlelit dungeon stair, with the Inkdeep wordmark in gold lettering" width="880">
  </picture>
</p>

[![CI](https://github.com/inkdeep-dev/inkdeep/actions/workflows/ci.yml/badge.svg)](https://github.com/inkdeep-dev/inkdeep/actions/workflows/ci.yml)
[![License: AGPL v3](https://img.shields.io/badge/license-AGPL_v3-blue.svg)](LICENSE)

# About

Inkdeep is a solo text adventure with an LLM as the dungeon master. Name a hero, pick a classic
archetype, and descend a fixed fifteen-floor dungeon. You can take a suggested action or type
whatever you want to try, and the dungeon writes the encounters, evaluates outcomes based on your actions, generates random items and loot, all while keeping your adventure coherent and fun. 

## Public demo

The free demo deploys the frontend to GitHub Pages at <https://inkdeep-dev.github.io/inkdeep/> and the API to Render's free tier, with a shared free model key plus an optional bring-your-own-key. Hosting decisions, configuration, limits, cold-start behavior, and the runbook are in [Deployment](docs/deployment.md). Pages is enabled; the site goes live once the API service exists and `VITE_API_URL` is set.

## How a run works

1. Pick **Fantasy** or **Fun** mode and name your hero.
2. Choose one of three classic archetypes, each with its own ability scores.
3. Resolve encounters with a suggested action or your own words. A dice roll in the background combined with the dungeon masters evaluation of your action decides the outcome.
4. Collect loot, spend coins, build Flair (earned by creative actions), and reach the stories outcome for an epilogue on the final floor.

## Screenshots

| Landing | Choose your hero |
| --- | --- |
| ![Inkdeep landing screen with the gold gate mark](docs/screenshots/landing.webp) | ![Inkdeep hero selection screen with three classic archetypes](docs/screenshots/character.webp) |
| ![Inkdeep adventure screen: the hero offers a sandwich to a pack of rats, and the dungeon master reacts](docs/screenshots/adventure.webp) | ![Inkdeep journey's end screen with the generated epilogue and a summary of the run](docs/screenshots/epilogue.webp) |


# Run it locally

You need Python 3.11 or 3.12 with [uv](https://docs.astral.sh/uv/), Node.js 24 with
[pnpm](https://pnpm.io/), and either an `OPENAI_API_KEY`/`GOOGLE_API_KEY` or a local LLM deployment.

```bash
cd api
cp .env.example .env
# Set OPENAI_API_KEY (or GOOGLE_API_KEY) in .env. No key? Use INK_DEEP_MODEL=fake.
uv sync
uv run uvicorn api.main:app --reload --port 8000
```

In a second terminal from the repository root:

```bash
pnpm install
pnpm dev
```

Open <http://localhost:8080>. The web app proxies `/api` to the API, and interactive API docs are at
<http://127.0.0.1:8000/docs>.

`INK_DEEP_MODEL=fake` gives a deterministic, credential-free model for local play and tests. See
[Development](docs/development.md#fake-model) for failure-mode controls. If the uv-managed Python
fails with an SSL initialization error, prefix the API command with `OPENSSL_CONF=/dev/null`.

### Run with Docker Compose

Docker Compose serves the frontend from nginx and runs the API without local Python or Node. The
stack uses the fake model by default and keeps games in a named volume.

```bash
cp compose.env.example .env
docker compose up --build
```

Open <http://localhost:8080>. Stop the stack with `docker compose down`, or delete the saved games
with `docker compose down -v`.

## Working on it

Inkdeep is built in the open with an AI-assisted workflow. Contributions are welcome: start with
[CONTRIBUTING.md](CONTRIBUTING.md) for branches, commits, and review expectations, and
[`docs/`](docs/README.md) for the architecture, game flow, and styling rules. Report security issues
privately as described in [SECURITY.md](SECURITY.md).

```bash
# API checks, from the repository root
(cd api && uv run ruff check tests && uv run pytest -q)

# Web checks
pnpm --dir web lint
pnpm --dir web test
pnpm --dir web build
pnpm test:e2e
```

## Status

Inkdeep is an early, single-player web app, not a production service. The API has no accounts or
authentication, keeps games in memory or in a local SQLite file, and can run on a shared demo budget
or a player-supplied key. See [Architecture](docs/architecture.md) for the API contract, state
rules, and current limits.
