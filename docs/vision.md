# Vision

Inkdeep is a zero-prep, AI-run solo dungeon crawler. A player names a hero, chooses a scenario and a character, and then plays through a short adventure where the dungeon master, encounters, outcomes, and epilogue are generated on demand.

## Who it is for

- Players who want a complete text adventure in one sitting without scheduling a group.
- People who enjoy improvisational choices and seeing a story react to them.
- Contributors interested in a small, readable example of an LLM-backed web application.

## Product pillars

1. **Emergent but coherent.** Every run is unique, while the scenario, hero, recent events, and floor count keep the story grounded.
2. **Choice matters.** Players can use a suggested action or write their own. Actions resolve into a success or setback and shape the next encounter.
3. **Low friction.** No account, install, or preparation is needed to start a run.
4. **Distinct tone.** Fantasy mode plays the premise straight; Fun mode embraces absurd, non-fantasy settings.
5. **Visible craftsmanship.** The project is intentionally AI-assisted, with reviewable changes, tests, and a documented workflow.

## Experience loop

1. Pick Fantasy or Fun mode and enter a hero name.
2. Choose one of three generated scenarios, with a limited number of rerolls.
3. Choose one of three generated heroes, sharing the same reroll budget.
4. Resolve encounters across the configured number of floors, using suggested actions or free-form input.
5. Read the generated epilogue after the final floor.

## Current non-goals

- Accounts, authentication, multiplayer, and shared persistent worlds.
- Production-scale storage or deployment.
- Native mobile clients.
- Monetization, moderation systems, or enterprise controls.
- Asset-heavy art, audio, or animation pipelines.
- A fixed multi-agent role hierarchy for development.

## Success signals

- A player can finish a run without reloading or losing the current state.
- The story stays consistent with the chosen scenario, hero, and recent events.
- Provider failures produce a clear error and do not corrupt the game state.
- The API contract stays stable between the backend and frontend.
- Contributors can set up, test, and review a change from the documentation.

## Direction

Near-term work is organized around the open backlog: language selection, items and character stats, random events, frontend layout fixes, icons and images, background music, compute-time minigames, and Playwright system tests. New work should strengthen the core loop or remove a concrete player-facing obstacle before adding a new surface area.
