# Security policy

Inkdeep is a single-player text adventure. It has no user accounts or authentication and does not store sensitive data. The API binds game state to an unguessable UUID, so treat a game URL as a capability: anyone with the UUID can act on that game.

## Supported versions

Only the latest commit on `main` receives security fixes. Tagged releases and older commits are not supported.

## Reporting a vulnerability

Report vulnerabilities privately with GitHub Security Advisories:

https://github.com/inkdeep-dev/inkdeep/security/advisories/new

Do not open a public issue for a suspected vulnerability. Do not paste API keys, `.env` contents, session tokens, or personal data into an issue, pull request, screenshot, or log. If you believe a credential leaked, report its location only; maintainers will rotate it.

This is a small volunteer project, so replies may take a few days. We will confirm the report, agree on a disclosure timeline, and credit you if you want.

## Scope

In scope:

- The FastAPI backend and React frontend in this repository.
- Prompt construction, parsing of model output, and validation of player input.
- Rate limiting, secret handling, Docker images, and CI workflows.
- Anything that lets one player read or change another game's state.

Out of scope:

- Vulnerabilities in model providers (OpenAI, Google) or their infrastructure.
- Findings that require a compromised local machine or browser.
- Missing hardening on the local development server; it is not a production deployment.
- Denial of service through normal, rate-limited use.

## Secrets

Provider API keys are read from the server environment (`OPENAI_API_KEY`, `GOOGLE_API_KEY`) and are never sent to the browser. `.env` files, SQLite databases, and model miss logs are git-ignored and excluded from Docker build contexts. Report any tracked or logged credential immediately.
