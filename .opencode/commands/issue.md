---
description: Take an issue from worktree to merged pull request
agent: inkdeep
---

Load the `issue-to-merge` skill and follow it end to end.

Treat `$ARGUMENTS` as the issue: a number (`168`), a URL, or pasted issue text, plus any extra instructions. If `$ARGUMENTS` is empty, ask for the issue before doing anything else.

The invocation of this command is the approval to create the worktree and branch, commit, push, open the pull request, and merge it once CI is green.
