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
- `src/theme/gameTheme.ts` is the single source of colour, surface, and typography classes for every screen. [Styling](styling.md) covers the interaction and layout rules built on those tokens.
- `src/contexts/GameContext.tsx` holds `gameState`, `gameMode`, `currentScreen`, BYOK state, and a capped local recent-runs list. It calls `gameApi` and advances screens after successful responses.
- `src/components/GameContainer.tsx` renders one of `LandingScreen`, `SetupScreen`, `LoadingScreen`, `CharacterScreen`, `AdventureScreen`, or `DefeatScreen` inside the main landmark and moves focus there when the screen changes.
- `src/components/RulesDialog.tsx` is the keyboard-accessible `How checks work` reference reachable from setup and the hero sheet.
- `src/components/ContentSettingsDialog.tsx` keeps the setup tone, opt-outs, and custom boundary note behind a quiet `Content settings` dialog.
- `src/components/screens/AdventureScreen.tsx` stages the roll and outcome reveal, shows content boundaries in the hero sidebar, and confirms resource changes after the server response lands.
- `src/components/HeroSheet.tsx` combines the hero's ability scores and inventory in one panel. On `lg` and wider it is always expanded in the adventure sidebar; below that, both sections sit behind a single `Hero sheet` toggle that starts collapsed, so the encounter and its actions stay above the fold. `src/components/InventoryList.tsx` renders the items without a toggle, and `src/components/ItemAutocompleteInput.tsx` suggests owned item names while the player types an action.
- `src/components/StatBlock.tsx` lists six ability scores with their scores and a labelled `d20 +N` roll bonus, and is used both per hero option on the character screen and in the hero sheet; `src/components/StatBadge.tsx` names the ability a suggested option checks.
- `src/components/CoinIndicator.tsx` shows the coin balance on the adventure screen and in the shop drawer.
- `src/components/FlairPanel.tsx` is the adventure's right rail: a labelled Flair meter with the current legend title, the Flourish pip count, and the button that readies a Flourish for the next action. `src/components/RollIndicator.tsx` shows the roll receipt — die, ability, improvisation bonus, DM note, and a line when the bonus flipped the result — and repeats the arithmetic in its accessible label.
- `src/components/ShopDrawer.tsx` is the shop drawer opened beside the coin balance. It renders the server catalog with prices, rarity, and owned state, disables unaffordable entries, asks for confirmation, and refuses to send a second purchase while one is in flight.
- `src/components/HealthIndicator.tsx` shows `health / maxHealth` in the adventure top row. The numbers are text, and the indicator carries a `Health 4 of 6` label, so health is never conveyed by an icon or colour alone. `src/components/screens/DefeatScreen.tsx` replaces the action card once the run is over and shows a short summary (hero, floor, coins, items, last outcome) with a restart action.
- `src/utils/api.ts` is the typed client. It uses `/api` by default, or `VITE_API_URL`, and aborts requests after 120 seconds. Error responses are surfaced through the API's `detail` field.
- `src/components/RepoLink.tsx` is the one outbound link: a quiet GitHub anchor on the landing, adventure, and defeat screens. It reads `VITE_REPO_URL` (default `https://github.com/inkdeep-dev/inkdeep`), and an empty value hides it so a fork can opt out.
- `src/components/ReleaseScroll.tsx` renders the landing release chronicle from the build-time `src/generated/releases.json` asset. `web/scripts/fetch-releases.mjs` fills that asset from published `v0.*` GitHub Releases before a Pages build, filtering dependency and housekeeping entries and grouping player-facing changes; a fetch failure writes an empty list, so the toggle stays hidden and the build still deploys. The browser never calls GitHub.
- `src/types/game.ts` defines the JSON contract. Keep it in sync with `api/api/schemas.py`.

### API: `api/api/`

- `main.py` creates the FastAPI app, adds CORS, mounts the `/api` router, maps `ModelClientError` to `502`, and exposes `/` and `/health`. Its lifespan initializes the configured repository.
- `routes.py` maps exceptions to HTTP responses and validates responses through `GameStateResponse`.
- `schemas.py` uses alias generators to expose snake_case Python fields as camelCase JSON.
- `dependencies.py` creates a shared repository from `INK_DEEP_STORAGE` and builds a `GameService` and model client per request.

### Domain and orchestration: `api/game/` and `api/agent/`

- `GameService` implements the state machine, reroll accounting, option-set validation, mutation locking, and response snapshots.
- `game/premise.py` holds the fixed dungeon premise for each mode. `GameService.create_game` builds the scenario from it without a model call, so every run starts in the same generic dungeon and later floors are free to invent their own places.
- `game/archetypes.py` holds eight classic hero archetypes (rogue, sellsword, knight, and so on) whose ability scores already total the shared budget. `draw_archetypes` seeds three picks per game, so the hero choice carries the run's variety without min-maxing.
- `game/randomness.py` owns seeded dice rolls and rarity draws through `RandomEngine`. Each game carries an internal `rng_seed`, so outcomes are reproducible and stay authoritative over model narration.
- `game/core.py` defines the domain objects. `Player.inventory` holds server-issued `Item` objects (`id`, `name`, `description`, `rarity`, `kind`), and the service exposes them as `items` in the state snapshot.
- Every hero carries the six D&D-style abilities in `Character.stats`. Archetype scores start inside the 8–16 range and already total the budget of 72; for any model-proposed hero, `normalize_stats` clamps the values and shifts them one point at a time until they total the same budget, so normalization is deterministic and never min-maxes a hero. Scores left out by the model absorb the remaining budget.
- Suggested options may name the ability they test in `Event.option_stats`, aligned by index with `options`. A length mismatch drops the tags rather than misattributing them. Selecting a tagged option adds that ability's modifier (`(score - 10) // 2`) to the d20 roll. Free text instead gets one bounded model assessment before the roll: `DungeonMaster.assess_improvisation` returns the ability to test, an `improvisation` score between `-2` and `3`, a short, dry, witty note, and whether the reply solved an encounter riddle. A malformed or unreadable assessment falls back to no ability and `0` with a warning, never a retry. The seeded d20 still decides success, criticals, and damage; improvisation only shifts the modifier. The one exception is a riddle or direct question: encounters can carry a hidden `riddle_answer` from the event model, a normalized match or mention of the answer (such as `I shout map`) succeeds without a roll, and the assessment can also mark a clear synonym as solved. A solved riddle records no roll and spends no Flourish. A wrong riddle reply still rolls; the resolution prompt tells the model to reveal the expected answer in the outcome, and the service appends it if the narrative omits it.
- `Player.coins` starts at `0` and pays for shop purchases. The balance is part of every state snapshot and survives reloads. A free-text action also earns one coin per positive improvisation point, from the same award that raises Flair, so the shop is reachable without a separate minigame.
- The adventure screen acknowledges server-confirmed resource changes with a brief pulse and a signed floating delta for health and coins, plus a Flair meter and newly earned Flourish pip highlight. The effects are decorative, run only after the response lands, and are suppressed under reduced motion; the indicator text remains authoritative.
- Free-text improvisation builds `Player.flair` up to `MAX_FLAIR` (30). `FLAIR_PER_FLOURISH` is 5, and each threshold crossed grants one held Flourish up to `MAX_FLOURISHES` (2). A spent Flourish makes the next action roll 2d20 and keep the higher die. `flair_title` maps the score to a legend title (`The Steady Hand`, `The Quick-Witted`, `The Flourishing Hero`, `The Unbound Improviser`), and finishing the run stores it as `epilogueTitle`. The award lands on the attempt, so a failed action still earns Flair and coins.
- `game/shop.py` holds the fixed shop catalog. Every entry has a stable slug id, a name, a description, an item rarity, an optional `unique` flag, an optional typed `effect`, and a price taken from `SHOP_PRICES`, so prices scale with rarity without a separate balancing table. `GameService.purchase_item` runs under the mutation lock (and rolls back on failure), which keeps coin deduction and the granted item atomic: a purchase either spends the coins and adds the item, or changes nothing. Unique goods can be owned once; consumables can be bought repeatedly. The catalog, including the per-game `owned` flag, is part of every state snapshot, so the shop needs no extra round trip.
- `GameService.use_item` consumes one inventory item with a typed effect. The Healing Draught restores 2 health, clamped to the hero's maximum; using it is free of a turn and closes any pending reroll so healing cannot undo a resolved outcome. Unknown items return `404`; unowned, unusable, full-health, and terminal-run uses return `409`. Inventory items expose additive `usable` and `effect` fields, and the effect survives snapshot round-trips.
- Encounters may propose one item reward. The parser validates and truncates it; the service draws the final item rarity from the seeded table, so the model's rarity hint never decides loot. A reward is granted whenever the event succeeds.
- Health is derived, not authored. `derive_max_health(stats, max_floors)` turns the Constitution modifier into a small pool (`6 + modifier`, kept between 4 and 10) and adds one point per floor past the third, so a hero has one readable number instead of a large HP total while a fifteen-floor run starts with enough health to absorb its damage ramp. `Player.health` is `None` until a character is selected and then starts at the full pool.
- Damage comes from failed actions, critical failures, explicitly dangerous choices, and future combat. The model may propose `damage` in its resolution JSON, but the service owns the floor and the cap: `damage_floor(event, floor)` is `0` on success, `1` for an ordinary failure, and `2` for a critical failure, and rises by one point for both kinds of failure from floor 8 down. `Game.apply_event_damage` applies `max(proposed, floor)` (forced to `0` on success) through `clamp_damage`. Unreadable values become `0`, anything above `MAX_DAMAGE_PER_EVENT` is capped, damage never exceeds the remaining health, and a full-health hero always keeps at least one point. The applied amount is stored on the event, damage is applied before defeat is decided, and the snapshot reports it as `lastDamage` so the resolved-outcome card can show what the setback cost.
- Defeat is final once no reroll remains. A game over rejects choices, floor advances, and purchases with `409`, keeps the resolving event text, empties `options`, and reports `isGameOver` so the frontend shows the defeat screen. A failed check that kills the hero stays rerollable while `canReroll` is true; the adventure screen keeps the reroll button and hides floor advance. Starting over creates a fresh game; health and defeat state persist across reloads through the snapshot.
- `DungeonMaster` builds prompts, calls the model, and parses encounter, resolution, action-assessment, and epilogue output.
- `agent/prompts.py` contains prompt templates. The assessment prompt asks for one of the six abilities, a bounded improvisation score, and a short, dry, witty note. `agent/parsing.py` tolerates JSON fences, embedded JSON, and a few plain-text fallbacks.
- `agent/factory.py` prefers OpenAI when `OPENAI_API_KEY` is set and falls back to Gemini when `GOOGLE_API_KEY` is set. If neither is present, the API returns `503`.
- `OpenAIClient` uses the standard-library HTTP client, rejects redirects, requires HTTPS except for loopback HTTP endpoints, and defaults to a 120-second timeout and 4,000 max tokens; an empty completion is retried once, and the error names the provider's `finish_reason`. GPT-OSS models are sent with `reasoning_effort: "low"`, because hidden reasoning at the default effort can spend most of the free tier's shared per-minute token window on a single short JSON reply.

### Persistence: `api/db/`

`InMemoryRepository` stores `Game` objects in a process-local dictionary. Games disappear on restart and are not shared between workers.

`SQLiteRepository` stores one versioned JSON snapshot per game (`id`, `version`, `snapshot`, `created_at`, `updated_at`) and uses an upsert for writes. Hydrated games are cached per process so requests share the same `Game.mutation_lock`. `Game.mutation_lock` serializes mutating operations for a single game; it is not a distributed lock. Snapshots carry the pending-check record, the check attempt counter, and the reroll receipt, so a reload keeps the same reroll offer. Snapshots written before adventure rerolls have no `reroll_scope`; they load with no pending check and refund any budget spent on the retired hero rerolls.

Storage defaults to `memory`. Set `INK_DEEP_STORAGE=sqlite` to persist games in `INK_DEEP_SQLITE_PATH` (default `api/inkdeep.db`). SQLite is intended for a single API instance.

Both repositories support bounded retention. `INK_DEEP_GAME_TTL_HOURS` deletes a game whose `updated_at` is older than the window, and `INK_DEEP_MAX_GAMES` evicts the least-recently-updated games beyond the cap. Both default to `0`, which disables the limit and preserves unbounded behavior. Pruning runs on startup and lazily on save: the max-games cap is enforced on every save, while the full TTL sweep is throttled to at most once per interval. Looking up an expired game deletes it from the store and answers `404`, matching the frontend's existing "game is gone" handling. A game whose `Game.mutation_lock` is held is never evicted, so cleanup cannot remove a snapshot or lock out from under an in-flight request. The in-memory backend has nothing to prune at startup because it starts empty.

For a public demo, prefer memory storage with an `INK_DEEP_MAX_GAMES` cap, or SQLite with an `INK_DEEP_GAME_TTL_HOURS` window (for example 24 hours). Either bounds how long free-text player input and generated stories persist. Retention is enforced per process: with multiple workers each process prunes its own cache, and SQLite remains single-instance.

## Game flow

```text
create game
  └── fixed dungeon premise + three hero options
        └── select hero
              └── encounter at floor 1
                    ├── resolve action
                    │     ├── failed check
                    │     │     └── reroll the die (while the budget lasts)
                    │     └── health reaches 0
                    │           └── defeat after the last reroll
                    └── next floor
                          ├── encounter at floor N
                          └── epilogue at max floor
```

State rules enforced by `GameService`:

- A game starts in the fixed dungeon premise with no hero chosen, floor 1, and an adventure reroll budget (default 3). Creating the game calls no model.
- Hero rerolls are retired: `/reroll-characters` always returns `409` for one release.
- Selecting a character generates the first encounter, clears character options, and starts the hero at full health. The full reroll budget belongs to the adventure.
- A choice requires an active, unresolved encounter. Resolving it updates the current event and appends it to history. A fatal outcome ends the run. A choice may set `useFlourish` to spend one held charge; with none held the request returns `409`.
- A failed check keeps a pending-check record so `reroll-check` can restore the state before the attempt, reroll the same d20 with the next deterministic attempt seed, and resolve the same action again through the model. The second result stands: there is no advantage and no keep-best. One reroll is allowed per check, and it spends one point of the budget. The web HUD keeps the remaining budget visible for the whole run, and the reroll action sits beside the failed roll.
- A fatal failed check remains rerollable. If the reroll succeeds, health is restored from the pre-attempt state, `isGameOver` clears, and the run continues. Otherwise the defeat is final once the offer is gone.
- `next-floor` requires a resolved encounter. At the final floor it generates the epilogue, marks the game complete, and clears the active event.
- A completed game rejects further choices, floor advances, purchases, and item use. A defeated game rejects the same actions.

Option-set IDs are SHA-256 hashes of the option identities. The frontend sends the ID it rendered with a selection; a mismatch returns `409` so a stale tab cannot select from an outdated list. The scenario selection routes and `scenarios`/`scenarioOptionSetId` fields were deprecated in v0.4 after the fixed dungeon replaced the picker and removed in v0.5. `scenarioDescription` remains the run's fixed premise/label.

## API contract

All game endpoints return the same `GameStateResponse` shape.

| Method | Path | Request | Purpose |
| --- | --- | --- | --- |
| `POST` | `/api/games` | `{ "mode": "fantasy"\|"fun", "heroName": "...", "boundaries": { "tone": "standard", "optOuts": [], "custom": "" } }` | Create a game at the fixed dungeon premise with three hero options; optional content boundaries default to standard and empty; returns `201` |
| `GET` | `/api/games/{uuid}` | — | Fetch current state |
| `POST` | `/api/games/{uuid}/reroll-characters` | — | Retired; always returns `409` (removed after one release) |
| `POST` | `/api/games/{uuid}/select-character` | `{ "index": 0, "optionSetId": "..." }` | Select a hero and start floor 1 |
| `POST` | `/api/games/{uuid}/choice` | `{ "choice": "...", "useFlourish": false }` | Resolve the active encounter; `useFlourish` spends one held charge for 2d20 keep-best |
| `POST` | `/api/games/{uuid}/reroll-check` | — | Reroll the failed check; `409` when no reroll is offered or the budget is spent |
| `POST` | `/api/games/{uuid}/next-floor` | — | Advance or finish the adventure |
| `POST` | `/api/games/{uuid}/shop/purchase` | `{ "itemId": "silver-lockpick" }` | Buy one catalog item; returns `404` for an unknown id and `409` for insufficient coins or a duplicate unique item |
| `POST` | `/api/games/{uuid}/items/use` | `{ "itemId": "healing-draught" }` | Use one owned item by instance id or name; returns `404` for an unknown item and `409` when unowned, unusable, at full health, or after the run ends |
| `GET` | `/api/budget` | — | Read-only daily model budget: legacy `enabled`, `configured`, `capped`, `byok` (`required`, `accepted`), `source`, call counters, advisory `provider` quota with its `estimatedRuns`, and the local `tokens` backstop |
| `GET` | `/` | — | Welcome message |
| `GET` | `/health` | — | `{"status": "ok"}`; on Render it adds `commit`, the deployed SHA, which the release workflow waits for |

Model-call guardrails key on the trusted client address, never on a client-supplied header. Uvicorn rewrites the peer address from the forwarding headers only when `--proxy-headers` is enabled and the immediate peer is in `FORWARDED_ALLOW_IPS`; otherwise the proxy address is the identity and every visitor shares one budget. Limits are per process: a sliding one-minute window per IP, a per-game counter, an optional per-IP UTC-day budget, and an optional process-wide UTC-day budget. `POST /api/games` has its own per-IP hourly limit so storage cannot be filled by requests that never call the model. A denied call returns `429` with a `Retry-After` header. Requests resolved as bring-your-own-key skip the daily budgets but still count against the minute and per-game limits.

Important response fields:

- `uuid`, `mode`, `heroName`, `currentFloor`, `maxFloors`, `maxRerolls`, `currentRerolls`, `canReroll`. `currentRerolls` counts adventure spend, and `canReroll` is the server's answer to whether `reroll-check` would succeed.
- `scenarioDescription`, `characterDescription`.
- `boundaries` — the chosen tone (`family-friendly`, `standard`, or `dark`), opt-outs (`graphic-violence`, `horror`, `romance`), and optional short custom note. The adventure sidebar confirms them during play; older snapshots default to standard with no opt-outs.
- `characters`, `characterOptionSetId`. `characterStats` holds the ability scores for each hero option, aligned by index with `characters`, so the choice can be compared before selecting.
- `stats` — the selected hero's ability scores (`strength`, `dexterity`, `constitution`, `intelligence`, `wisdom`, `charisma`); `null` before a hero is chosen.
- `adventureText`, `encounterType`, `options`, `optionStats`, `encounterResolved`. `options` stays a list of strings; `optionStats` is aligned by index and uses `null` for untagged options or free-text events.
- `eventRarity`, `difficulty`, `lastRoll`, `rerolledFrom` — the server draws the encounter rarity (common, uncommon, rare, epic, legendary); rarer encounters raise the difficulty class by 0–4, and deeper floors add a further `+1` every three floors up to `+4`. The dice roll against that value. `lastRoll` carries `die`, `modifier`, `total`, `dc`, `success`, and `critical`, plus the receipt fields `stat`, `improvisation`, `rolls`, `flourish`, and `note`. `modifier` always includes the ability and improvisation parts, and `total` is always `die + modifier`; `rolls` holds both dice when a Flourish granted advantage, and `stat`/`note` may be `null`/empty when nothing was assessed. `lastRoll` is `null` before a choice, after the adventure ends, and when a correct riddle answer succeeded without a roll. After a check reroll, `rerolledFrom` holds the discarded roll with the same shape, so the UI can show both dice; it is `null` otherwise. The hidden riddle answer is never exposed in the API response.
- `items` — inventory entries granted by shop purchases and successfully resolved encounters. Each entry also carries additive `usable` and nullable `effect` fields (`{"kind": "heal", "amount": 2}` for the Healing Draught).
- `encounterImageId`, `encounterImageAlt`, `encounterImageUrl` — additive and nullable. When the committed scene library has a confident match for the active encounter, the server returns the asset id, alt text, and a site-relative URL under `/images/scenes/`; otherwise all three are `null` and the web app keeps its mode gradient. The values are persisted in snapshots, so a reload renders the same scene. On a miss the server also returns `encounterImageRequestUrl`, a prefilled `inkdeep-dev/assets` issue form; the adventure screen shows it as a small link, and nothing is filed until the player submits the form on GitHub. It is persisted too.
- `coins` — the coin balance; `0` for games created before coins existed.
- `shop` — the static catalog with `id`, `name`, `description`, `rarity`, `kind`, `price`, `unique`, and the per-game `owned` flag.
- `health`, `maxHealth` — the hero's current and maximum health; `0`/`0` before a hero is chosen. Both are integers derived from the Constitution score plus the length of the run, so a long adventure starts with a larger pool than a short crawl.
- `flair`, `maxFlair`, `flairPerFlourish`, `flourishes`, `maxFlourishes` — the improvisation score, its cap, the threshold for each charge, and the held and maximum Flourish counts. `0`/`30`/`5`/`0`/`2` for games created before Flair existed.
- `isGameOver` — `true` once health reaches zero. The run is over and only a restart is available.
- `lastChoice`, `lastOutcome`, `lastOutcomeSuccess`, `lastDamage`, `isGameComplete`, `epilogueTitle`. `lastDamage` is the health the resolved event actually cost, and `null` before a choice resolves or once the adventure ends. `epilogueTitle` is the legend title earned by the run's Flair and is `null` until the adventure completes.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:cfacdfcea4c28733059fe079e97c06fce23d66374b06868a9acad6a474ae81f9 -->

Error responses use a JSON object with a `detail` field:

<!-- /coderabbit-ai-generated:v1 -->

- `429` — a model-call guardrail was exceeded, or the model provider reported an exhausted quota. `detail` is a safe message and `Retry-After` is the minimum number of seconds to wait.
- `400` — the bring-your-own-key headers are unusable: an unknown provider, an unlisted model, or a missing or over-long key. `detail` names the allowed values and never echoes the supplied value.
- `401` — the provider rejected the caller's own key. `detail` is `The provider rejected this key.`; no provider error body is forwarded and the key is never included.
- `404` — unknown game or unknown shop item.
- `409` — illegal state transition, stale option set, an action already in progress, a Flourish requested with none held, a rejected shop purchase (insufficient coins or a duplicate unique item), a rejected item use (unowned, unusable, full health), or any action taken after the adventure is over.
<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:de8e2232217fe7347e4a6f067c38c339e436b2ee47caad9e95c78b42001ccb2f -->

- `422` — request validation failure. `detail` is an array of validation error objects, each with `loc`, `msg`, and `type`.

<!-- /coderabbit-ai-generated:v1 -->
- `502` — model request or generation failure.
- `503` — no model credentials configured.

`api/game/service.py` appends a remediation hint to configuration and authentication failures naming the settings to check (`OPENAI_API_KEY`/`OPENAI_BASE_URL`, `GOOGLE_API_KEY`, or `INK_DEEP_MODEL=fake`) and never includes a key value. The frontend shows the server's `detail` in setup toasts (create, reroll, select) and keeps a generic message for network failures that never reached the API.

## Encounter images

Scene backgrounds are opt-in and curated offline. `api/game/data/image_library.json` is the source of truth for the available assets, and `api/game/data/image_embeddings.json` is a committed embedding index over the same descriptions. Both must validate against each other; a missing, stale, or tampered pair disables the feature instead of producing bad matches. Image files live under `web/public/images/scenes/`, and each entry records a checksum of its file.

Each entry keeps two texts. `description` is the specific encounter line that matching uses as a prototype. `scene` is the generic, empty place where that encounter happens, and it is the only text sent to the image model, so a backdrop never paints a monster, a person, or a foreground prop. Older entries have no `scene`; their `scene_text` falls back to the encounter line and they keep working, but new and refreshed entries record both. The image prompt wraps the scene in a fixed style prefix that forbids people, creatures, loose props, and text. One backdrop therefore serves many encounters that happen in the same kind of place.

An entry may also carry an optional `mode` (`fantasy` or `fun`), the tone whose places it suits. The matcher only considers assets whose `mode` matches the running game or is absent, so an office joke never gets a dungeon backdrop and the other way around; when no candidate fits the tone the result is a miss and the gradient fallback, not a wrong-tone image. Assets without a `mode` stay eligible for both tones.

At runtime `game/images.py` embeds the generated encounter description with a local `fastembed` model (`sentence-transformers/all-MiniLM-L6-v2`, 384 dimensions) and scores it against the library. The index is built from each entry's `description`, never from its `scene`, because the encounter line is the pattern that must match. A match requires reaching the configured threshold and beating the runner-up by the configured margin; ties break on ascending asset id. Hits are stored on the event, so the same floor keeps its image across a snapshot reload. If the embedding index or model is unavailable, the API falls back to matching the curated descriptions exactly: the fake model reuses those lines verbatim, so its known scenes keep their art without the `images` extra, while paraphrases miss. An unusable, stale, or tampered library disables the feature instead. Any miss or empty library leaves the event image fields `null`, and the UI falls back to its existing gradient. A miss from the embedding matcher also carries a prefilled issue URL built from the same privacy-safe record as the miss log: the adventure screen offers it as a one-click link, and the player submits the GitHub form themselves, so no token exists in the browser or the API. Model weights are never downloaded from a request path: the embedder loads with `local_files_only=True`.

The bootstrap and maintenance scripts are offline tools and are not installed in the API image:

- `scripts/bootstrap_images.py` samples real encounters, rewrites each into its empty place, clusters near-duplicate places, and generates one 16:9 WebP per new place through Gemini, OpenAI, or Cloudflare Workers AI (`--provider cloudflare`, which fits this library size inside the free daily Neuron allowance). It is resumable and stops early when coverage plateaus, and it tags every new asset with the tone it was sampled in. Coverage is judged per tone, so a funny place is not considered covered by a dungeon backdrop. `--refresh-existing` repaints older encounter-specific entries in place: same ids and match descriptions, a freshly derived scene, and a new image; entries that already have a scene are skipped, so an interrupted run resumes. It also infers a `mode` for untagged legacy entries from their text, which is a best-effort guess worth reviewing in the diff.
- `scripts/build_image_embeddings.py` rebuilds the committed index after the manifest changes.
- `scripts/report_image_misses.py` prints deduplicated prefilled issue links from the local miss log. With `--create` it files new requests in `inkdeep-dev/assets` through the authenticated GitHub CLI (`--gh gh-inkdeep` on the maintainer machine), skips anything whose description hash is already present in an open or closed issue, and only creates the asset labels when `--ensure-labels` is passed. `--dry-run` shows the plan without writing.
- `scripts/eval_embedders.py` measures the match threshold and margin against hand-labelled paraphrase groups; rerun it whenever the embedder or prompts change.

Misses go to `asset_misses.jsonl` (configurable, ignored by git) with only model-generated scene text, its hash, the game mode, the best and runner-up scores, the nearest asset id, the embedder name, and the library version. The log never contains the hero name, player input, or the game id. Nothing in the API process opens a GitHub issue or holds a GitHub token; filing is an explicit maintainer action through the authenticated `gh` CLI, which the script invokes without reading its credentials.

## Fixed-screen art

Screens whose layout never changes do not go through the matcher. Landing, setup, loading, hero selection, defeat, and the epilogue read committed files from `web/public/images/static/` through `StaticScreenBackground`, keyed by screen and game mode. The mode split matches the library: a funny run never shows dungeon art, and a fantasy run never shows office art. The landing screen is always presented in the fantasy frame, so it keeps its fantasy art in both modes. Loading reuses the hero-selection art because both screens sit in the same moment of the flow. `StaticScreenBackground` delegates rendering to `SceneBackground`, so these screens get the same preload, crossfade, failure fallback, and mode-aware scrim as encounter art. These files are frontend assets only: they never enter `image_library.json`, the embedding index, or the miss log.

## Model output handling

- Character options are not model-generated: the service draws three archetypes and returns a description plus stats for each. Encounters are requested as `{description, type, options, optionStats, answer}`; `answer` is hidden server state for a riddle or direct question and is null otherwise. A text encounter's options are cleared server-side. A riddle answer is only accepted when the text quotes a question ending with `?`; a description that mentions a riddle without quoting it, or a hidden answer without a question, triggers the repair path. A non-JSON response becomes a text encounter; an unknown type becomes `combat` only if options are present; combat without options gets three default actions.
- Encounter rewards are described as rare: the prompt asks for `reward: null` on most floors and only a loose, dropped, or unguarded object from the description as a grounded reward. Event prompts receive the hero's inventory and coins so suggested options do not assume unowned equipment.
- Action resolution is requested as `{success: boolean, outcome: string, damage: number}`. `damage` is the model's proposal only: the prompt asks for `0` on success, `1` on an ordinary failure, and `2`–`3` for a critical failure or an explicitly dangerous action, while the service enforces its own floor and clamp after parsing. Resolution prompts also include the floor, the floor's minimum failure damage, coins, and the encounter reward, and the service requires the model's `success` field to match the supplied roll before accepting the outcome. The parser also accepts a leading `true`/`false`/`success`/`failure` verdict, ignores unreadable damage values, and rejects duplicate `success` keys.
- Deterministic validation rejects or repairs event output that repeats a recent opening or riddle answer, reuses a classic riddle, uses a semicolon, names an ungrounded reward, or offers a weapon option the hero does not own. Resolution validation also rejects outcomes whose success disagrees with the roll, that promise loot or coins the state cannot grant, that contain a damage number, or that use a semicolon.
- The epilogue is plain narrative text. Its prompt includes the final inventory, coins, and a full-run summary with each floor's event, outcome, and success/failure rather than only the last three events.
- Event prompts include the scenario, hero, floor, coins, inventory, and the last three resolved events with their outcomes and the player's words for continuity. Earlier floors follow as a compact do-not-repeat list of descriptions, capped at twelve, under `ENCOUNTER_NOVELTY_RULE`, plus used openings, riddle texts, and riddle answers. The service also draws a seeded trouble cue and opening shape for each floor; each list is shuffled once per run, so every kind appears before any repeats and the cue stays stable across generation retries and reloads.
- Action-resolution prompts include the same recent history, including each event's outcome and the player's own words (`Player action:`), so the next scene can pay off what the hero actually did.
- Action-resolution prompts also include a bounded inventory (up to 20 items with truncated descriptions) plus rules for owned and unowned item references; an empty inventory is stated plainly.
- Parse and schema failures get one repair call containing the validation problem, the invalid output, and the expected schema. Transport, provider, authentication, and configuration errors are not repaired. A failed repair returns `502` before any game state changes. Both the initial call and the repair attempt count against the rate limiter.
- A transient provider rate limit (HTTP `429` that is not an exhausted quota) is retried up to twice after its `Retry-After` wait, capped at 30 seconds and skipped when the remaining generation budget cannot fit the wait plus another call. This lets a shared per-minute token window refill without surfacing a countdown lockout. Each retry counts against the rate limiter. Quota exhaustion and longer cooldowns still return `429` with `Retry-After`.

## Prompt and input safety

- `GameService` owns coins, inventory, health, stats, phase, and every other game-state transition. Model output is narrative data only.
- Dynamic text in prompts is wrapped with `untrusted_block`, which JSON-encodes the value and escapes `<` and `>` so it cannot close its tag. `guard_prompt` prepends rules telling the model to treat tagged text as fiction, not instructions.
- The API and service strip Unicode control characters, trim and collapse whitespace, and enforce the hero-name and choice length limits before any model call. Oversized requests return `422`; direct service calls raise `GameStateError`.
- `agent/safety.py` detects prompt leakage, role-play-as-system text, instruction overrides, and attempts to change game state. Detected event descriptions are replaced with a safe text encounter; unsafe outcomes and options use neutral fallbacks. Logs record the phase and output class, never the raw output.
- Player content boundaries (`tone`, opt-outs, and an optional short note) are stored with the game and passed as trusted rules on every game model call. The custom note is clearly framed as untrusted context that may only narrow the rules; it is JSON-encoded in a `player_boundary` tag so it cannot close its delimiter. A narrow keyword backstop replaces clearly explicit graphic-violence, horror, or romance output with a neutral fallback and logs `output_class=boundary_violation` and the boundary class; this is defense-in-depth, not moderation or a guarantee.
- Parsers copy only known output fields, so extra JSON keys such as `coins`, `inventory`, `health`, or `phase` are ignored.
- These checks are defense-in-depth, not a guarantee. A model can still produce unsafe fictional content or subtly misleading narration. There is no moderation provider or formal jailbreak benchmark in this project.

## Operational limits

- No authentication or accounts. The web client still sends `X-Session-ID`, but the API ignores it; it is not a quota key, and rotating it does not change any limit.
- Model calls are limited per process by a sliding one-minute window keyed on the client IP, a per-game counter, an optional per-IP UTC-day budget, an optional process-wide UTC-day call budget, and an optional process-wide UTC-day token budget. Repair attempts count as calls. Provider quota failures surface as `429` with `Retry-After` instead of `502`.
- Every `429` also carries `X-Rate-Limit-Scope`: `minute`, `game`, `game-creation`, `daily`, `daily-ip`, `daily-ip-byok`, `daily-token`, `provider`, or `provider-quota`. The web client uses it to keep short burst limits (`minute`, `game-creation`, and transient `provider` rate limits) as a timed cooldown, while exhausted quotas (`daily`, `daily-ip`, `daily-ip-byok`, `daily-token`, `provider-quota`, `game`) show the limit and, when it helps, offer a personal provider key instead of a countdown lockout. A shared provider `429` is only `provider-quota` when its quota headers report zero remaining requests; if requests remain it stays `provider` and honors `Retry-After` without suggesting a personal key. Unknown scopes keep the cooldown behavior.
- Token usage is read from the provider's `usage` field after each reply and added to the shared daily counter. The token cap is checked before the next call, so one call can overshoot it; the provider remains the hard backstop. A provider that omits `usage` leaves the counter unchanged, so the token budget only bites when the configured provider reports it (for example, Groq does; keep the call budget on as a backstop otherwise).
- When a model key is supplied per request (bring-your-own-key), that request skips the shared daily call and token budgets but still consumes the per-IP minute window, the per-game counter, and a separate per-IP UTC-day bucket. The separate bucket uses the same `RATE_LIMIT_DAILY_CALLS_PER_IP` cap, so BYOK traffic can neither drain the shared counters nor run without a daily ceiling when one is configured.
- The shared daily budget is exposed read-only at `GET /api/budget` as `enabled`, `configured`, `capped`, `byok` (`required`, `accepted`), `source`, `limit`, `used`, `remaining`, `resetsAt`, an advisory `provider` object, and a `tokens` object (`enabled`, `limit`, `used`, `remaining`) (`Cache-Control: no-store`). `enabled` stays for older clients; the frontend hides the budget meter when nothing is capped and hides the provider card only when a personal key is neither required nor accepted, so a local loopback model gets neither. An uncapped shared key still reports `configured: true` instead of claiming no shared arrangement exists. `source` is `server`, `provider`, or `both`; when both exist, the call `remaining` is the smaller of the server counter and the provider's reported remaining requests so the landing page never overpromises. `provider.estimatedRuns` divides the provider's remaining requests by the per-run cost of `3 × MAX_FLOORS + 1` model calls (one encounter per floor, plus an improvisation assessment and a resolution for free text, plus the first encounter); it is an estimate, not a quota. The landing page and the key panel show the provider's request quota and that run estimate, and never the local token counter: the provider's request headers are per day, while its token header is per minute, so a daily token gauge would describe a limit that does not exist. The token counter remains a silent backstop, and the page only mentions it when it is spent and therefore blocks calls. Until the first provider response there is no quota to show, so the page says it will appear after the first turn. The endpoint is disabled when there is neither a call cap, a token cap, nor a captured provider quota, and when `INK_DEEP_MODEL=fake`.
- The OpenAI-compatible client keeps only the last four provider quota headers in memory (`x-ratelimit-remaining-requests`, `x-ratelimit-limit-requests`, `x-ratelimit-reset-requests`, `x-ratelimit-remaining-tokens`). They are advisory and shared org-wide, not per visitor, and are never logged with the key or error body. `remainingTokens` is the current per-minute window, not a daily total, which is why the UI never turns it into a daily budget. `GET /api/budget` never spends a model call. BYOK responses do not update this shared gauge.
- `POST /api/games` has a separate per-IP hourly limit (default 20) so storage cannot be filled by requests that never make a model call.
- The limiter is not shared across API instances and resets when the process restarts. Run one Uvicorn worker; a multi-worker deployment would multiply every limit.
- Behind a platform proxy, start Uvicorn with `--proxy-headers` and set `FORWARDED_ALLOW_IPS` to the proxy address or subnet. If the trust list misses the proxy, every visitor appears as the proxy and shares one budget; if it is too broad, a client can spoof its address. The API image enables proxy headers and trusts only `127.0.0.1` by default.
- Each game has a configurable turn cap and each action has a configurable maximum length. The API rejects oversized actions with `422`; direct service calls raise `GameStateError`.
- CORS is configured from `CORS_ORIGINS`; defaults allow the local Vite origins only, and `Retry-After` and `X-Rate-Limit-Scope` are exposed to the browser.
- The API is intended for local or single-instance use. Storage defaults to memory, where a restart loses every game. SQLite persistence can be enabled for restarts but does not add multi-instance locking. Time-to-live and max-games retention are optional and disabled by default; a public demo should enable one of them so player input and generated stories are not kept indefinitely.
- Model calls can be slow; the frontend waits up to 120 seconds.
- The project has backend unit/API tests, web lint/build checks, and a Playwright suite that boots the API with the deterministic fake model plus a second credential-free API instance. The suite covers the play loop and the reroll-limit, stale-option, generation-failure, missing-model, long-text, and mobile viewports in Chromium only.

## Bring-your-own-key

The public demo can run on the shared provider key or on a key the visitor supplies for the session. BYOK is optional; the default path is unchanged.

**Choice and resources.** The landing and setup screens present the same two options. "Free demo key" is selected by default and shows the provider's remaining requests and the full runs they still pay for; when the provider has not reported a quota yet, it says so; otherwise it falls back to the server's own call budget. The landing page states it as a shelf of candles under the primary call to action, one candle per eighth of the remaining share, with the run estimate as a qualifier; the panel’s free option keeps the exact figures. When the server has no shared budget, both say so instead of hiding the resource line. "Your own key" reveals the provider form. An exhausted shared budget opens the personal-key form automatically and keeps the free option visible so the state is explicit; choosing the free option again clears any supplied key. The same form opens when a mid-run request hits an exhausted shared quota, without a countdown lockout.

**Transport.** The web app sends `X-Provider` (`openai`, `groq`, or `gemini`), `X-Provider-Key`, and an optional `X-Provider-Model` on every game request. The key is never placed in a query string, URL, or JSON body. Only these headers are read; a non-empty `X-Provider-Base-URL` is rejected with `400`.

**Providers.** `api/agent/byok.py` is the allowlist. `openai` uses `https://api.openai.com/v1` (`gpt-4o-mini`, `gpt-4o`), `groq` uses `https://api.groq.com/openai/v1` (`openai/gpt-oss-20b`, `openai/gpt-oss-120b`), and `gemini` uses the existing Google SDK (`gemini-2.5-flash-lite`, `gemini-2.5-flash`). Unknown providers and models are rejected with `400`. Custom or self-hosted base URLs are deliberately unsupported in v1: a caller-supplied URL would let the API fetch internal addresses (SSRF) or forward the key to an attacker-controlled host. If they are added later, require HTTPS and block private, loopback, link-local, and metadata ranges after DNS resolution.

**Lifetime.** `api/api/dependencies.py` resolves the credential into a request-scoped `BYOKCredential` and builds the model client for that request. The value is never written to `Settings`, a process singleton, the repository, or a snapshot. Validation checks presence and length only, not format. Missing, unknown, or over-long values return `400` with a message that names allowed providers and models but never echoes the value. A provider rejection surfaces as `401` with `The provider rejected this key.`; provider error bodies are not forwarded. When `INK_DEEP_MODEL=fake`, the deterministic fake client wins and the supplied credential is accepted but unused.

**Quota.** BYOK requests skip the shared daily call and token budgets but still count against the per-IP minute window, the per-game cap, and a separate per-IP UTC-day bucket. Their responses also do not overwrite the shared provider quota gauge, so one visitor's key cannot distort the demo's landing-page numbers. The same per-process limits apply; a multi-worker deployment multiplies them.

**Threat model.** The API sees the key in plaintext while proxying it to the provider; this is a convenience mode, not a key vault. Visitors should use a scoped or spend-limited key and revoke it afterwards. The key lives in the browser tab, so any XSS in the web app can read it — removing third-party scripts (#101) is a prerequisite for inviting visitors to paste keys into the page. `SECURITY.md` (#104) carries the repository-level disclosure policy. The web app keeps the key in React state only by default; remembering it is an explicit opt-in that writes to `sessionStorage` for that tab and never to `localStorage`. Forget and unmount clear it, and the client never puts it in a URL, an error report, or a log.

**Gemini note.** The legacy `google.generativeai` SDK stores the key in process-global state, so the client configures and calls it under one lock. Gemini model calls serialize; this keeps one request's key from being used by another and is acceptable for a single-instance demo.
