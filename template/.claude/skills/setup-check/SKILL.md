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
3. **Which Linear server?** Look at the names of your own tools, `mcp__<server>__<tool>`, also the
   ones that you must load first. List every server with "linear" in its name, in any case.
   - The one of the project is `linear`, and `.mcp.json` must give it the address
     `https://mcp.linear.app/mcp`. Report the server that you use and that address. Say that a server also called
     `linear` in the person's own settings would replace it: `claude mcp get linear` shows the one in use.
   - Another one → ⚠. If there are several, name them all and use only `linear`. Explain it to the person:
     - `claude_ai_Linear` is the Linear connector of their own Claude account, not of this project. It can reach more teams
       than the login of `linear`, or another workspace, and its tools are not in the allow list. A plugin is similar.
     - Recommend using only `linear` here. To turn off the other one: `/mcp`, choose it and disable it. That is only for
       this project and this person, and the connector stays in their account
       ([docs](https://code.claude.com/docs/en/mcp)). You do not do it.
   - `linear` is missing, not connected or not authenticated → ✗, with the step: Claude Code, `/mcp`.
     Do not check the rest through another server.
4. Through that server, only with tools that read (list or get teams, projects, statuses and labels;
   the names change between versions):
   - the team with that **key** exists and you can read it;
   - the **project** exists in that team (exact name);
   - each configured **state** exists with that exact name in the team's workflow, and
     the `in_review` state is reachable (the GitHub integration usually sets it);
   - each configured **label** (`ready`, `needs_human`, `found`) and one label per
     **issue type** exist (team or workspace labels).
5. Report a table: check · expected · found · ✓/✗, then the exact manual steps to fix
   each ✗ (Linear Settings → Teams → <team> → Statuses / Labels; GitHub integration:
   "PR opened → In Review"). Do not fix anything yourself.
