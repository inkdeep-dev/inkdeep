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

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:33211fa1bc4b6941cd31d90d03b3ed36bed32f852029ffa43163904a11fc0fcc -->

To use another API origin, set `VITE_API_URL` to the API URL when starting Vite. Add the browser UI’s origin (for example, `https://ui.example`) to the API's `CORS_ORIGINS`.

<!-- /coderabbit-ai-generated:v1 -->

Set `VITE_REPO_URL` at build time to repoint the GitHub backlink (default `https://github.com/inkdeep-dev/inkdeep`); an empty value hides it.

Set `VITE_APP_VERSION` at build time to show the release tag in the landing screen's colophon, linked to that release's notes. Unset or blank hides the line, which is what local and manual builds do.

Set `VITE_BASE_PATH` at build time for a hosting path other than the origin root, for example `/inkdeep/` for a GitHub Pages project site. `BrowserRouter` uses `import.meta.env.BASE_URL` as its `basename`, so the app matches routes under that prefix. The Pages workflow in `.github/workflows/pages.yml` sets it and deploys `dist/`; see [Deployment](../docs/deployment.md).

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
pnpm --dir web test
pnpm --dir web build
pnpm test:e2e
```

`build` is the TypeScript/Vite verification step. The Playwright suite runs the play loop against the deterministic fake model.

## Social metadata

`index.html` uses `%SITE_URL%` for the canonical URL, structured data, and the social image. The build replaces it with `VITE_SITE_URL`, falling back to the GitHub Pages project site (`https://inkdeep-dev.github.io/inkdeep`), and emits `sitemap.xml` plus `robots.txt` from the same origin. Set `VITE_SITE_URL` to the deployed origin when hosting elsewhere, then check that `dist/index.html` contains absolute URLs.

## API contract

Keep `src/types/game.ts` aligned with `../api/api/schemas.py` and `../docs/architecture.md`. In particular, do not rename camelCase fields or drop `scenarioOptionSetId` / `characterOptionSetId`; stale selections are rejected with `409`.

## Notes

The UI primitives under `src/components/ui/` are the only component system; avoid adding a second one or a new state library.
