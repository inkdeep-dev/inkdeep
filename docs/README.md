# Documentation

Start with the root `AGENTS.md` for the working agreement, then use the guide that matches the task.

| Document | Use it for |
| --- | --- |
| [Vision](vision.md) | Product goals, player experience, pillars, and non-goals |
| [Architecture](architecture.md) | System components, game flow, API contract, and current limitations |
| [Styling](styling.md) | Theme tokens, interaction states, typography, layout invariants, and accessibility |
| [Development](development.md) | Local setup, environment variables, checks, and troubleshooting |
| [Deployment](deployment.md) | Free demo hosting decision, configuration, cold-start trade-off, and runbook |
| [Contributing](../CONTRIBUTING.md) | Branches, commits, issues, labels, and pull requests |
| [Agent guide](../AGENTS.md) | Rules for opencode sessions and AI-assisted commits |

## Reading paths

- New contributor: this page, `vision.md`, `development.md`, then `architecture.md`.
- Backend change: `architecture.md` and the relevant files under `api/`.
- Frontend change: `architecture.md`, `styling.md`, `web/src/types/game.ts`, and the affected screen.
- Review: `architecture.md`, the changed diff, and the tests that cover it.
- Deploying the demo: `deployment.md`, then `architecture.md` for the limits it relies on.
- Backlog work: `vision.md`, `architecture.md`, and the existing GitHub issues.

## Keeping docs current

Update the relevant guide in the same change that alters setup, the API contract, the game flow, or the contributor workflow. Prefer short, verifiable statements over design aspirations.
