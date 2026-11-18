# Inkdeep Web

React frontend for Inkdeep. It presents the screen flow and delegates all game rules to the API.

## Stack

- React 18, TypeScript, Vite.
- Tailwind CSS and shadcn/ui components.
- pnpm for dependency management.

## Setup

From the repository root:

```bash
pnpm install
pnpm dev
```

The app runs at `http://localhost:8080`. Vite proxies `/api` to `http://127.0.0.1:8000`, so start the API first.

To use another API origin, set `VITE_API_URL` when starting Vite and add that origin to the API's `CORS_ORIGINS`.

## Layout

| Path | Contents |
| --- | --- |
| `src/pages/Index.tsx` | Page entry point |
| `src/contexts/GameContext.tsx` | Game state, API orchestration, screen transitions |
| `src/components/GameContainer.tsx` | Screen switch |
| `src/components/screens/` | Landing, setup, loading, scenario, character, and adventure screens |
| `src/components/ui/` | Reusable shadcn/ui primitives |
| `src/utils/api.ts` | Typed API client with a 120-second request timeout |
| `src/types/game.ts` | JSON contract shared with the backend |

## Screen flow

```text
landing -> setup -> loading -> scenario -> character -> adventure -> complete
```

The context owns `gameState` and `currentScreen`. A successful API response replaces the state; errors are surfaced to the current screen.

## Checks

```bash
pnpm --dir web lint
pnpm --dir web build
```

There is no browser test suite yet. `build` is the TypeScript/Vite verification step.

## API contract

Keep `src/types/game.ts` aligned with `../api/api/schemas.py` and `../docs/architecture.md`. In particular, do not rename camelCase fields or drop `scenarioOptionSetId` / `characterOptionSetId`; stale selections are rejected with `409`.

## Notes

The frontend was originally generated from a Lovable/shadcn template. Unused UI primitives may remain; avoid adding a second component system or a new state library.
