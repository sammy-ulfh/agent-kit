---
name: setup-check
description: Read-only check that Linear matches .agent-kit/config.toml — team key, project, workflow statuses and labels — plus the local doctor. Changes nothing. Use for "/setup-check", "is Linear set up for agents?".
---

# Setup check (read-only)

**Change nothing**: no issue, label, status or file is created or edited. Only read.

1. `python3 .agent-kit/hooks/kitconfig.py show` — note team key, project, the four
   states, the three labels and the issue types.
2. `scripts/agent-doctor.sh` — local checks (git, gh, branches, hooks, tools). Report its
   result as is.
3. Through the `linear` MCP server (read tools only, e.g. `list_teams`/`get_team`,
   `list_projects`, `list_issue_statuses`, `list_issue_labels`; use whatever read tools the
   server offers if names differ):
   - the team with that **key** exists and you can read it;
   - the **project** exists in that team (exact name);
   - each configured **state** exists with that exact name in the team's workflow, and
     the `in_review` state is reachable (the GitHub integration usually sets it);
   - each configured **label** (`ready`, `needs_human`, `found`) and one label per
     **issue type** exist (team or workspace labels).
   - If the MCP server is not connected or not authenticated, say so (Claude Code: `/mcp`).
4. Report a table: check · expected · found · ✓/✗, then the exact manual steps to fix
   each ✗ (Linear Settings → Teams → <team> → Statuses / Labels; GitHub integration:
   "PR opened → In Review"). Do not fix anything yourself.
