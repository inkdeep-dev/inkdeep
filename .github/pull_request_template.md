## Summary

One sentence describing the change.

## Related issue

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:33418b5d7c04a641f0cf5875f381cdf9af10983e493ba0d083d77a16ce62d723 -->

Use `Closes #N` when fully resolving an existing issue, `Related to #N` for partial work, or “No related issue” for a small fix without an issue.

<!-- /coderabbit-ai-generated:v1 -->

## Verification

- [ ] `cd api && uv run ruff check tests`
- [ ] `cd api && uv run pytest -q`
- [ ] `pnpm --dir web lint`
- [ ] `pnpm --dir web test`
- [ ] `pnpm --dir web build`

## Notes

Anything reviewers should know, including skipped checks, screenshots for UI changes, or remaining risk.
