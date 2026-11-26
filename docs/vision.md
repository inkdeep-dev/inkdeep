# Vision

Inkdeep is a zero-prep, AI-run solo dungeon crawler. A player names a hero, picks a classic archetype, and then descends through a short adventure where the dungeon master, encounters, outcomes, and epilogue are generated on demand.

## Who it is for

- Players who want a complete text adventure in one sitting without scheduling a group.
- People who enjoy improvisational choices and seeing a story react to them.
- Contributors interested in a small, readable example of an LLM-backed web application.

## Product pillars

1. **Emergent but coherent.** Every run is unique, while the fixed dungeon premise, hero, recent events, and floor count keep the story grounded.
2. **Choice matters.** Players can use a suggested action or write their own. Actions resolve into a success or setback and shape the next encounter.
3. **Low friction.** No account, install, or preparation is needed to start a run.
4. **Distinct tone.** Fantasy mode plays the dungeon straight; Fun mode turns the same dungeon into something absurd.
5. **Visible craftsmanship.** The project is intentionally AI-assisted, with reviewable changes, tests, and a documented workflow.

## Visual language

- **Two moods, one skeleton.** Fantasy is warm ivory on charcoal with an antique-gold accent; Fun keeps its light parchment palette and a rounder voice. Layout, hierarchy, and interaction stay identical between modes.
- **Editorial restraint.** The interface should read like a printed adventure: serif display and narrative, small uppercase labels, hairline rules, generous negative space. Gold is the only accent.
- **Text before ornament.** Icons and art support a label; they never replace one, and colour never carries meaning alone.
- **No drift.** New surfaces reuse the existing tokens, type scale, and interaction states instead of introducing a new look.

[Styling](styling.md) holds the enforceable version of these rules.

## Experience loop

1. Pick Fantasy or Fun mode and enter a hero name.
2. Choose one of three classic hero archetypes.
3. Resolve encounters across the configured number of floors, using suggested actions or free-form input. A failed check can be rerolled a limited number of times, and the new result stands.
4. Read the generated epilogue after the final floor.

## Current non-goals

- Accounts, authentication, multiplayer, and shared persistent worlds.
- Production-scale storage or deployment.
- Native mobile clients.
- Monetization, moderation systems, or enterprise controls.
- Asset-heavy art, audio, or animation pipelines.
- A fixed multi-agent role hierarchy for development.

## Success signals

- A player can finish a run without reloading or losing the current state.
- The story stays consistent with the fixed dungeon premise, the hero, and recent events.
- Provider failures produce a clear error and do not corrupt the game state.
- The API contract stays stable between the backend and frontend.
- Contributors can set up, test, and review a change from the documentation.

## Direction

Near-term work is organized around the open backlog: language selection, items and character stats, random events, frontend layout fixes, icons and images, background music, and Playwright system tests. New work should strengthen the core loop or remove a concrete player-facing obstacle before adding a new surface area.
