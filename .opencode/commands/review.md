---
description: Review the current changes for bugs, security issues, and missing tests
agent: inkdeep
---

Review the current repository changes. Treat `$ARGUMENTS` as optional scope or focus.

1. Inspect `git status`, the working-tree diff, and recent commits.
2. Read the affected files together with their callers and tests.
3. Look for correctness bugs, security or privacy issues, API-contract breaks, game-state errors, and missing or weak tests. Do not report pure style preferences.
4. Run the relevant checks from `docs/development.md` when practical.
5. Return findings ordered by severity. Each finding needs a `file:line` reference, the impact, and a concrete fix. If there are no findings, say so and list any checks you could not run.

Do not edit files, commit, or push unless the user explicitly asks.
