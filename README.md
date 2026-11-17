# Inkdeep

Inkdeep is an AI-driven text adventure. This repository contains the Phase 0 monorepo bootstrap and the imported backend and React prototypes.

## Layout

```text
apps/api   Python/FastAPI backend prototype
apps/web   React/Vite frontend prototype
```

## Quick start

### API

```bash
cd apps/api
uv sync
uv run uvicorn api.main:app --reload --port 8000
```

### Web

```bash
pnpm install
pnpm --dir apps/web dev
```

The web prototype currently uses mock data and does not require the API to render.

## Phase 0 status

- The backend and frontend are imported as source snapshots. Application code has not been refactored.
- `apps/api/pyproject.toml` is the active Python dependency definition.
- `apps/api/requirements.txt` is preserved from the source snapshot. Its `generativeai` entry is legacy.
- `apps/api/Dockerfile` is preserved from the source snapshot and is not used. Its `app.main:app` command is known to be broken.
- The frontend uses `pnpm`; the source lockfiles are not retained.

## AI-assisted development

This project is intentionally built with an AI-assisted, "vibe coding" workflow. The primary harness is `opencode`; work proceeds incrementally, using subagents for exploration or parallel tasks rather than a fixed multi-role pipeline.

Human-authored commits use Tim Adams as author. AI-generated commits are authored by the dedicated `inkdeep-agent` machine account, with Tim Adams as committer and `Signed-off-by` for human accountability:

```text
Author: inkdeep-agent <356970495+inkdeep-agent@users.noreply.github.com>
Committer: Tim Adams <tim-adams@gmx.net>
Signed-off-by: Tim Adams <tim-adams@gmx.net>
Assisted-by: opencode
```

GitHub only credits authors and co-authors whose email is linked to a GitHub account. Unlinked `Co-authored-by` trailers do not appear in the contributors graph.
