# Deployment

The public demo is the project's front door: a static frontend on GitHub Pages calling a
single-instance API on Render's free tier, with a shared free provider key and optional
bring-your-own-key. It is meant to cost $0 and to be unable to generate a bill. The trade-off is
cold starts, lost games, and a hard daily request ceiling.

> Free tiers change. The terms below were verified on 2026-12-09 against the linked provider pages;
> re-check them before launch and update this file with the new date.

## Decision

| Piece | Choice | Cost | Card |
| --- | --- | --- | --- |
| Frontend | GitHub Pages project site, `https://inkdeep-dev.github.io/inkdeep/` | $0 for public repos | No |
| API | Render Free web service from `api/Dockerfile` | $0 (750 instance-hours/month) | No |
| Model | Groq free tier for the shared key, plus BYOK for visitors | $0 | No |
| Build/deploy | GitHub Actions for the frontend, Render for the API | $0 | No |

**The repository must be public before Pages can be enabled.** A private repository on the free
plan has no Pages site, so the Pages workflow stays gated on a repository variable until the
visibility change and the hardening in `CONTRIBUTING.md` (repository visibility) and #104 are done.
The API can be deployed while the repository is still private.

Both model paths ship at launch:

- **Shared key (default).** The visitor plays with no setup, limited by the provider's daily request
  quota and the per-IP budgets. This is the path that needs the Groq key in the Render environment.
- **Bring your own key (BYOK).** The visitor pastes a provider key in the landing panel. The API
  forwards it per request and never stores it. BYOK skips the shared budget but keeps the per-IP
  and per-game limits (`docs/architecture.md`, "Bring-your-own-key").

When the shared budget is exhausted, `GET /api/budget` reports it, the landing page opens the
personal-key form automatically, and model calls return `429` with `Retry-After` until midnight
UTC. The copy already exists in `DemoVigil` and `ByokPanel`; no deploy-time switch is needed.

## Why this stack

GitHub hosts the source, CI, and the static frontend. It cannot run the API: Pages is static and
cannot proxy `/api`, and the model call can take up to 120 seconds.

| Option | Free allowance | Card | Notes |
| --- | --- | --- | --- |
| **Render Free** | 0.1 CPU / 512 MB, 750 instance-hours per workspace per month, one instance | No | Spins down after 15 minutes idle; filesystem is ephemeral. Best no-card option. |
| Northflank Sandbox | 2 services always on, up to $20/month of resources | Yes | Best cold-start behavior if a card is acceptable. |
| Google Cloud Run | 180k vCPU-seconds, 360k GiB-seconds, 2M requests per month | Yes | Most headroom; cap instances at 1. |
| Fly.io | $1 credit without a card | Yes for the monthly credit | Smallest always-on machine costs more than the credit. |
| Oracle Always Free / e2-micro VM | Always-free VM | Yes | Manual TLS and patching; not risk-free. |
| Vercel/Netlify functions, PythonAnywhere | — | — | Request timeouts or no arbitrary ASGI; not viable. |

Render's outbound-call guard is the known risk: it may suspend a free service that makes an
unusually high volume of provider calls. The daily caps below keep normal traffic far from that
line.

## Prerequisites and order

Set the API up first: the frontend build needs its URL.

1. Repository is public; #104 secret scan and the visibility checklist are complete.
2. Render service deployed and healthy, with the environment below.
3. Pages enabled: **Settings → Pages → Source: GitHub Actions**.
4. Repository variables set: **Settings → Secrets and variables → Actions → Variables**.
5. `PAGES_ENABLED` set to `true`, then run the `Pages` workflow by hand for the first build.
6. CORS on the API set to the Pages origin, and the landing page exercised end-to-end.

## Frontend: GitHub Pages

`.github/workflows/pages.yml` builds `web/` and deploys `web/dist`. It runs as a reusable workflow
from `release.yml`, which passes the release tag, and by manual dispatch; it does not run on every
push to `main`. Both jobs skip unless `vars.PAGES_ENABLED == 'true'`, so the workflow does not fail
while the repository is private and Pages is unavailable.

| Repository variable | Demo value | Used for |
| --- | --- | --- |
| `PAGES_ENABLED` | `true` | Gate for the build and deploy jobs |
| `VITE_API_URL` | `https://inkdeep.onrender.com` | Absolute API origin; no trailing slash |
| `VITE_SITE_URL` | `https://inkdeep-dev.github.io/inkdeep` | Canonical URL, `og:url`, social image, sitemap |
| `VITE_BASE_PATH` | `/inkdeep/` | Vite `base` for a project site |
| `VITE_REPO_URL` | optional | Backlink override; unset uses the canonical repository |

`release.yml` also passes the release tag to the Pages build as `VITE_APP_VERSION`, so the landing
screen links that tag to its release notes. A manual `Pages` run has no tag and hides the line.
Before building, the workflow runs `pnpm --dir web fetch:releases` to snapshot published `v0.*`
releases from GitHub into `web/src/generated/releases.json` for the landing release chronicle. The
token stays in CI; if the fetch fails the script writes an empty list and the build still deploys
without the chronicle. Local builds without the script use the committed empty list.

The project site lives under `/inkdeep/`, so the build sets a non-root `base`. `BrowserRouter`
uses `import.meta.env.BASE_URL` as its `basename`; without it, `/inkdeep/` falls through to the
catch-all and renders NotFound. Root-relative art paths (`/images/...`) from the static screen art
and from the API's encounter payloads are prefixed with the same base by
`web/src/utils/assetUrl.ts`. The workflow copies `dist/index.html` to `dist/404.html` so an
unknown path gets the app's NotFound screen instead of GitHub's plain 404. The app stores state in
memory and has no URLs for runs, so there are no deep links to preserve.

Build locally with the same shape before changing this:

```bash
VITE_BASE_PATH=/inkdeep/ VITE_API_URL=https://inkdeep.onrender.com \
VITE_SITE_URL=https://inkdeep-dev.github.io/inkdeep pnpm --dir web build
```

Check that `web/dist/index.html` references `/inkdeep/assets/...`, `/inkdeep/favicon.svg`, and the
absolute `og:url`. The UI does not bundle any API key: `VITE_*` values are public build inputs, and
the provider key is only ever in the Render environment.

## API: Render Free

Create a **Web Service** from the repository, runtime **Docker**, root directory `api/`, branch
`main`, plan **Free**, health check path `/health`. The image runs as a non-root user, binds to
`$PORT` (Render's default is `10000`), and enables Uvicorn proxy headers.

| Variable | Demo value | Why |
| --- | --- | --- |
| `OPENAI_API_KEY` | the Groq key | Secret. Only in Render, never in the repo or the workflow. |
| `INK_DEEP_MODEL` | `openai` | Uses the OpenAI-compatible client against Groq's endpoint. |
| `OPENAI_BASE_URL` | `https://api.groq.com/openai/v1` | Groq's OpenAI-compatible API. |
| `OPENAI_MODEL` | `openai/gpt-oss-20b` | Free-tier Groq model also offered to BYOK. Groq retires models; check `GET /openai/v1/models` before changing it. |
| `OPENAI_TIMEOUT` | `120` | Matches the frontend's 120-second request budget. |
| `INK_DEEP_IMAGES_ENABLED` | `true` | Matches encounter scene backdrops against the committed library. The API image installs the `images` extra and pre-populates the embedding-model cache, so the matcher works offline; if loading still fails, turns keep the gradient instead of erroring. |
| `CORS_ORIGINS` | `https://inkdeep-dev.github.io` | Exact Pages origin: no path, no trailing slash. |
| `INK_DEEP_STORAGE` | `memory` | The filesystem is ephemeral; SQLite would be lost anyway. |
| `INK_DEEP_MAX_GAMES` | `100` | Bounds stored games and generated stories. |
| `INK_DEEP_GAME_TTL_HOURS` | `24` | Drops idle games even if the cap is not reached. |
| `RATE_LIMIT_CALLS_PER_MINUTE` | `30` | Per-IP burst guard. |
| `RATE_LIMIT_CALLS_PER_GAME` | `60` | One run cannot run away with the budget. |
| `RATE_LIMIT_GAMES_PER_HOUR` | `20` | Bounds game creation, which skips model calls. |
| `MAX_FLOORS` | `10` | A run that types an action on every floor spends 31 model calls; 15 floors cost 46, which leaves no room in the free provider's request window for a second visitor. |
| `RATE_LIMIT_DAILY_TOKENS` | `200000` | Silent backstop, never shown as the demo budget. Groq publishes no daily token ceiling — its request headers are per day and its token header is per minute — so only the request quota is displayed. |
| `RATE_LIMIT_DAILY_CALLS_PER_IP` | `40` | One complete 10-floor run (31 calls) with room for rerolls and a retry. |
| `FORWARDED_ALLOW_IPS` | `*` | Render's proxy terminates TLS and sets the visitor IP. The instance is not directly reachable, so trusting the platform proxy is safe here. |

Leave `RATE_LIMIT_DAILY_CALLS` at `0`: Groq's own request cap is the backstop and the number the UI
shows. The token cap stays configured as a silent second backstop, but it is never displayed.
Keep one instance — every limiter is per process, and Render Free does not scale anyway.

The API image includes the `images` extra and a pre-populated MiniLM embedding-model cache (about
100 MB), so `INK_DEEP_IMAGES_ENABLED=true` matches encounter backdrops without runtime downloads.
The model loads once at startup. If the 512 MB instance cannot hold it, set the flag to `false`
instead of rebuilding; turns fall back to the gradient or the exact matcher.

Requests, not tokens, are what one run spends most of. Measured with the deterministic fake model,
a run that types an action on every floor costs 31 provider calls at `MAX_FLOORS=10` and 46 at
`MAX_FLOORS=15`: one encounter per floor, plus an improvisation assessment and a resolution for
free text, plus the first encounter. Suggested options save the assessment call, so they cost 26
calls at 10 floors. The provider window observed on the demo reported 100 requests per reset, which
covers two free-text runs at 10 floors and a third when players use the suggested options; at 15
floors a second visitor would find the window nearly empty.

The per-IP cap has to exceed one run's cost as well. The demo's 40 calls handle a 10-floor
free-text run (31 calls) and leave nine for rerolls and repairs, while a 15-floor run needed 46 and
could never finish (#168).

The tighter free-tier ceiling is the provider's **8,000 tokens per minute**. GPT-OSS spends hidden
reasoning tokens on every reply, so at the default effort one encounter plus one resolution could
exhaust the minute window and lock out a player on floor 3. The client therefore requests
`reasoning_effort: "low"` for GPT-OSS models, and the dungeon master retries a transient `429` after
its short `Retry-After` wait (up to twice, at most 30 seconds) instead of immediately returning a
lockout. Long cooldowns and quota exhaustion still arrive as `429` with `Retry-After`.

The server also divides the provider's remaining requests by the same per-run estimate, so
`GET /api/budget` reports full runs and never promises more than the request window can pay for.

`GET /health` is the health check. `GET /api/budget` never spends a model call and is the quickest
way to confirm the caps are live.

### CORS

The deployed frontend is a different origin, so the API must allow exactly the Pages origin. A
wrong value fails as an opaque browser error, not a server error.

```bash
curl -i -X OPTIONS https://inkdeep.onrender.com/api/games \
  -H 'Origin: https://inkdeep-dev.github.io' \
  -H 'Access-Control-Request-Method: POST' \
  -H 'Access-Control-Request-Headers: content-type,x-provider,x-provider-key'
```

Expect `access-control-allow-origin: https://inkdeep-dev.github.io`. If the header is `*` or a
different origin, `CORS_ORIGINS` is wrong. Do not add the site path; origins have no trailing slash.

## Cold start and state

Render spins a free service down after 15 minutes without inbound traffic and wakes it on the next
request, showing a Render loading page only to direct navigations. Our frontend is cross-origin, so
the first `/api/budget` or `POST /api/games` simply waits; the loading screen covers it with
"Waking the dungeon — the free demo sleeps between visitors." after a few seconds.

Measured on 2026-12-11 with the health-check path cleared: the first request after more than 15
minutes idle took **17.9 s**, and `/api/budget` reported `used: 0`, confirming a new process. Render
documents about one minute as the upper bound.

The deployed service keeps the HTTP health check on `/health`, which changes the picture. Render
probes it every ~5 s, those probes are ordinary inbound HTTP, and they reset the idle timer: as
observed, the instance stays up around the clock and visitors normally skip the wake time entirely.
That is a side effect of the readiness check, not an external keep-alive ping, and no external ping
is used. It does spend instance-hours: an always-on service uses about 720 of the workspace's 750
free hours per month, leaving roughly 30 for deploy overlaps. If the allowance gets tight or a
second free service is added, clear the health-check path in the service settings; the demo then
sleeps between visitors and the cold-start behavior below applies again.

The first request after a spin-down also pays the wake time on top of the model call, and the
frontend abandons a request after 120 seconds. A cold start plus a call that reaches
`OPENAI_TIMEOUT` therefore fails in the browser even though the server finishes it. With the health
check in place this only happens after a restart; without it, warm the demo (open the site and wait
for the landing budget line) before showing it to anyone.

Because the filesystem is ephemeral and storage is `memory`, every spin-down, restart, or redeploy
discards all games. A player who pauses mid-run for more than 15 minutes gets a `404` on the next
action and must start over; the client already maps a missing game to "Saved adventure not found".
This is accepted for the demo (see #76 for resume across restarts).

To measure the wake time again, clear the health-check path, wait more than 15 minutes, then run:

```bash
time curl -fsS https://inkdeep.onrender.com/health
```

Restore the path afterwards so the demo stays warm.

### Model and budget behavior to verify live

- A short transient provider rate limit is absorbed by a server-side retry after its `Retry-After`
  wait; a persistent or long provider rate limit still reaches the browser as `429` with
  `Retry-After`, never as `502`.
- A bad provider key returns `401` "The provider rejected this key." for BYOK, without echoing the
  key; a broken shared key is a deploy error, not a visitor error.
- `GET /api/budget` reports the provider's own request quota, the full runs it still pays for
  (`provider.estimatedRuns`), plus the local counters and `source`. The landing page shows only
  the provider figures; the token counter stays a backstop.
- BYOK traffic leaves the shared counters unchanged.

## Security

- The provider key exists only in the Render environment. No workflow, repository variable, or
  `VITE_*` input carries it; repository variables are public build inputs.
- `CORS_ORIGINS` is an allowlist, not `*`, so a third-party page cannot call the API with a
  visitor's browser context. The API has no auth: anyone can call it directly, and only the rate
  limits apply.
- BYOK keys are held in request scope, never logged or persisted; see `docs/architecture.md` and
  `SECURITY.md`. Visitors should use a scoped or spend-limited key.
- Rotate the shared key on any suspicion; logs are visible to anyone with dashboard access.
- The Render deploy hook is a secret too: it can start a build, but it cannot read the service
  environment or change settings. Keep it in the `RENDER_DEPLOY_HOOK` Actions secret, never in a
  workflow file or a variable.

## Runbook

### One-time setup

1. Merge to `main` only with green CI.
2. In Render: **New → Web Service**, connect the repository, branch `main`, runtime Docker, root
   `api/`, plan Free.
3. Add the environment from the table above, then deploy.
4. Set **Auto-Deploy** to `Off`. Deploys must come from the release workflow, not from every merge:
   an auto-deploy restarts the instance and wipes every in-memory game and the daily budget. A
   deploy hook still works with Auto-Deploy off.
5. Create a deploy hook: Render → the service → **Settings → Deploy Hook**, copy the URL.
6. Store it as the `RENDER_DEPLOY_HOOK` secret in **Settings → Secrets and variables → Actions →
   Secrets**. The URL can deploy the service, so it is a secret; nothing else reads it.
7. Set `PAGES_ENABLED=true` and the `VITE_*` variables, then run the `Pages` workflow by hand for
   the first build.

### Deploy a release

Merging to `main` deploys nothing. The demo moves only when a release is published, so the API and
the site always run the same commit.

1. Merge to `main` with green CI.
2. Publish a release from the tip of `main`:

   ```bash
   gh-inkdeep release create v0.4.0 --generate-notes --target main
   ```

   Or run the `Release` workflow by hand and pass an existing tag.
3. The workflow POSTs the Render deploy hook, waits until `/health` reports the release commit,
   checks `/api/budget`, then rebuilds Pages from the same tag.
4. Confirm the release:

   ```bash
   curl -fsS https://inkdeep.onrender.com/health   # "commit" must be the release SHA
   curl -fsS https://inkdeep.onrender.com/api/budget
   ```

   Then open the site, start a run, and confirm the API calls succeed with no CORS error.

Render deploys the tip of its configured branch, not an arbitrary tag. If `main` moved past the
release commit, the workflow fails and prints both SHAs; re-cut the release from the new tip.

### Roll back

- **API:** Render keeps the two most recent deploys. **Deploys → Rollback** on the previous
  successful deploy. A deploy hook always builds the branch tip, so re-releasing an old tag does
  not roll the API back.
- **Frontend:** re-run the `Pages` workflow from an earlier tag, or revert the offending commit on
  `main` and publish a patch release. Pages keeps the deployed artifact, not a history of sites.
- After a rollback, re-check `/health`, `/api/budget`, and one full run.

### Rotate the provider key

1. Create a new key in the provider console.
2. Replace `OPENAI_API_KEY` in Render and save; Render redeploys.
3. Confirm `/health` and one full run.
4. Revoke the old key.
5. Confirm no key text appears in Render logs or in an error response.

### Logs and metrics

Use Render's log stream. Watch for provider errors, `429` volume, and spin-down/restart lines. Logs
never contain keys or provider bodies; if one does, treat it as a security incident and rotate.

### Take the demo down

1. Render: **Suspend** the service (or delete it to free the workspace slot). Waking the URL is no
   longer possible.
2. GitHub: **Settings → Pages → Unpublish**, then clear `PAGES_ENABLED` (or delete the variables).
3. Revoke the provider key.
4. Update the README so it no longer presents a live demo.

## Status against #105

Done in the repository:

- [x] Written decision with frontend host, API host, model provider, cost, and risk.
- [x] Repository public; Pages enabled with the GitHub Actions source; `VITE_SITE_URL` and `VITE_BASE_PATH` set.
- [x] Pages workflow gated on `PAGES_ENABLED`, behind the visibility prerequisite.
- [x] Vite `base`, router `basename`, and `404.html` fallback for the project site.
- [x] `api/Dockerfile` binds to `$PORT` for Render and keeps the `/health` check.
- [x] Cold-start copy on the loading screen.
- [x] Runbook for deploy, rollback, rotation, logs, and shutdown.
- [x] README links to the deployment doc and the demo URL; the UI links back to the repository
      (#108).
- [x] Launch model paths and the exhausted-budget behavior stated above.
- [x] BYOK constraints recorded in `docs/architecture.md` and `SECURITY.md` (#107).
- [x] API deployed at `https://inkdeep.onrender.com` with the environment above.
- [x] `VITE_API_URL` and `PAGES_ENABLED` set; the Pages workflow deployed the site.
- [x] README demo link confirmed reachable.
- [x] Cold start measured: 17.9 s, with the health-check path cleared so the instance could sleep.
- [x] `release.yml` deploys the API through the Render deploy hook and the site from the same tag;
      `main` merges deploy nothing.

Nothing on the list is open.

Live checks on 2026-12-11: `/health` answered `200`; the Pages origin passed the CORS
preflight; the first encounter generated in 2.1 s; the shared token meter moved from 0 to 1,823
tokens for one encounter, and a short run used 5,568; Groq's quota headers appeared in
`/api/budget`; a cold start after 15 idle minutes took 17.9 s and reset the in-memory budget to
`used: 0`. The provider `429` mapping was confirmed against Groq directly, not yet under the demo's
own caps.

## Out of scope

- Custom domain, multi-region, uptime SLA, accounts or auth.
- Persistent cross-restart storage; that needs an external database.
- Moving off the single-process rate limiter, or scaling past one instance.
