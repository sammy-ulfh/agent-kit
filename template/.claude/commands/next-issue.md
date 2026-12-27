---
description: Work the next agent-ready Linear issue end to end (one issue), or the issue given
argument-hint: "[ISSUE-ID]"
---

Use the `linear-issue-workflow` skill to work exactly **one** issue, then stop and report.

- Issue: $ARGUMENTS (if empty, choose the next one as the skill describes).
- Finish with: the PR URL (or why you stopped), the Linear status you left, and the
  verification and independent review results. Do not start another issue unless the human asks.
