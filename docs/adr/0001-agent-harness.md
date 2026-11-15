# ADR 0001: Agent harness and Phase 0 setup

- Status: Accepted
- Date: 2026-11-15

## Context

Inkdeep needs a reproducible development environment for autonomous, AI-assisted work. The project uses a zero-cost model gateway and must remain operable without root access or Docker.

## Decision

- Use Claude Code as the primary headless harness. Keep opencode and Codex CLI as fallbacks.
- Route Claude Code through the FHGenie Anthropic-compatible gateway using `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN` from the environment, and explicit model IDs.
- Use `deepseek-ai/DeepSeek-V4.1-Flash` for the Product Owner, Game Designer, and Developer roles; `nvidia/GLM-5.3-NVFP4` for the Reviewer; and `deepseek-ai/DeepSeek-V4-Flash-0731` for utility work.
- Disable thinking for the initial gateway integration. Re-enable it only after a controlled compatibility test.
- Use four Claude Code roles: Product Owner, Game Designer, Developer, and Reviewer. Implement the Player as a Python evaluation harness rather than an LLM role.
- Run headless roles with `bypassPermissions` plus deny rules and guard hooks. Treat hooks as policy, not as an OS sandbox.
- Keep `.claude/` and `.github/workflows/` human-controlled. Agents must not edit these paths.
- Use a fine-grained GitHub token for orchestrator push and pull-request operations so agent-created pull requests trigger CI.
- Execute Phase 0A before enabling agent automation, CI, or the self-hosted runner.

## Consequences

- The harness remains swappable because orchestration lives outside Claude Code.
- Gateway and thinking compatibility must be validated before relying on autonomous runs.
- The same GitHub account creates and reviews agent pull requests, so a check-based review gate replaces formal approval.
- Minimal setup requires no root access, system packages, or Docker.
