---
description: Review the current changes for bugs, security issues, and missing tests
agent: inkdeep
---

Review the current repository changes. Treat `$ARGUMENTS` as optional scope or focus.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:2a66ee4c82d9f771518d6d328e3b8c6d96ce16bed654f5eafef31189344808b3 -->

1. Inspect `git status`, the working-tree diff (`git diff`), the staged diff (`git diff --cached`), and recent commits.

<!-- /coderabbit-ai-generated:v1 -->
2. Read the affected files together with their callers and tests.
3. Look for correctness bugs, security or privacy issues, API-contract breaks, game-state errors, and missing or weak tests. Do not report pure style preferences.
4. Run the relevant checks from `docs/development.md` when practical.
5. Return findings ordered by severity. Each finding needs a `file:line` reference, the impact, and a concrete fix. If there are no findings, say so and list any checks you could not run.

Do not edit files, commit, or push unless the user explicitly asks.
