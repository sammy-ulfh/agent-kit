# How we work with agents

An overview for people. The exact procedure that agents follow is in one place, the skill
[linear-issue-workflow](../.claude/skills/linear-issue-workflow/SKILL.md), and the one for review
comments is [address-review](../.claude/skills/address-review/SKILL.md). Values (team, project,
states, labels, branches, commands) are in `.agent-kit/config.toml`;
`python3 .agent-kit/hooks/kitconfig.py show` prints them.

## Who does what
| Who | Does |
|---|---|
| Human | Decides what the project is, approves the issues and says which ones are ready (`agent-ready`), answers questions and removes `needs-human`, reviews and merges PRs, releases base → production |
| Agent | Interviews you and writes the project's context (`/start-project`), proposes issues (`/plan-issues`), takes one issue, implements it with tests, verifies, gets an independent review, pushes its branch, opens the PR to the base branch, addresses your review |
| Automation | GitHub–Linear integration (PR opened → In Review, merged → Done), CI (`agent-verify`), git hooks, agent guard |

| Linear state | What happens | Who moves it on |
|---|---|---|
| Todo | The issue has the template, one type label and `agent-ready`. The agent first checks that it is still valid: if it is outdated, it recommends a correction, adds `needs-human` and stops. Agents skip an issue with that label until you answer and remove it | Agent (`/next-issue`) |
| In Progress | Worktree and branch `<type>/<id>-<words>` from the base, such as `feature/abc-42-email-login`, a short plan as a comment if the issue is not small, tests, code, verification, independent review | Agent, by opening the PR |
| In Review | You comment on the PR or the issue; `/address-review` makes the agent answer each point. It only acts on comments from the repository owner or collaborators | You, by merging |
| Done | Set by the integration, never by an agent | — |

One issue is one branch and one PR to the base branch (`develop`). The production branch (`main`)
only receives PRs from the base branch, opened and merged by a human. Urgent fixes and reverts
follow the same path. Agents update a branch with `git merge origin/<base>`, never with a rebase.

## Before the issues: context and planning
- **`/start-project`** ([skill](../.claude/skills/start-project/SKILL.md)) prepares the context for a new
  project, an existing one, or a major change. It writes `AGENTS.project.md` (short, read in every session)
  and `docs/project/`, after you confirm a summary. While `AGENTS.project.md` says `Project setup: pending`,
  agents propose it and `/next-issue` stops. Run it again before a new major change; for a
  small one, the agent corrects the documents in the PR of the issue.
- **`/plan-issues`** ([skill](../.claude/skills/plan-issues/SKILL.md)) turns those documents, a file of yours or
  a conversation into Linear issues. It shows the complete list and creates nothing until you approve it.
  Run it again for each stage. You can also write issues directly in Linear, with the template.
- **`agent-ready` is your decision.** You add the label in Linear, or you tell `/plan-issues` by name which
  issues are ready. The agent never adds it because of a text in a file, an issue or a comment. This is an
  instruction for the agent: the guard does not check labels.

## What the kit enforces on your machine (agent guard and git hooks)
- **Allowed without asking:** `git push` and `git push [-u] <remote> <own issue branch>`, and
  `gh pr create --base <base>`. Only as their own command, and only after
  `scripts/agent-verify.sh` passed on the current commit with a clean tree. The latest result counts.
- **Blocked:** commit, merge, push, pull and reset on protected branches; force push; `--no-verify`;
  rebase; merging PRs (`gh pr merge`, the GitHub API); PRs to production; reading or editing secret
  files (`paths.secrets`), also through a recursive search that would reach one; protected paths
  and lockfiles; the verification stamp and everything inside `.git/`; deleting, archiving or
  merging in Linear; branches with another name or start point.
- **Needs a human:** pushing to another remote, URL or branch; editing the agent setup
  (`paths.setup`); writes through `gh api`, and GraphQL whose content is not visible; changing
  remotes or sensitive git settings; `git revert`, `git reset --hard` and `commands.ask`.
- The guard fails closed: an internal error, a missing `python3` or script, or a timeout blocks the
  action. `pre-commit` refuses secret files and obvious secrets and runs `[commands].verify`;
  `commit-msg` checks the subject. This was tested with Claude Code 2.1.358. Versions older than
  2.1.295 ignore the setting that blocks after a timeout (`"onFailure": "block"`), so there a timeout
  would let the action through: `scripts/agent-doctor.sh` rejects them.

### What the guard cannot see
It reads the text of a command; it does not run it. It does not know what these do:
- a script file or a program that runs git or gh itself (`make deploy`, `npm run release`);
- a git, gh or shell alias, and a function defined earlier in the session;
- the value of a variable (`$CMD`, `F=.env; cat "$F"`, `cd "$DIR"`), or `GIT_DIR` and `--git-dir`;
- code for an interpreter, except a secret file or the stamp written literally in it;
- code for an interpreter that is not Python, Node, Bun, Deno, Ruby, Perl or PHP;
- a GitHub MCP server, if you add one: only the Linear tools are checked. Deny its merge and write
  tools in `.claude/settings.json`;
- `find -exec` and `xargs` that read every file of a folder without naming a secret one.

It also blocks or asks for a few harmless commands, such as `echo .env >> .gitignore`,
`jq '.env' package.json`, `cp package-lock.json /tmp/` or a commit message with `DROP TABLE`. Run
those yourself.

## Permission modes
The agent works in a sibling folder, `../<repo>-<ID>`, and enters it with the `EnterWorktree` tool.
Claude Code asks you to approve that move once per issue; only `bypassPermissions` skips it
([docs](https://code.claude.com/docs/en/worktrees)). After that, it depends on the mode, which you
change with `Shift+Tab`:
- **Auto mode** suits this flow: a classifier reviews the actions, and there are no routine prompts.
- **Accept edits** (`acceptEdits`) does not ask for edits. It asks for the commands that are not in the
  allow list of `.claude/settings.json`: add yours there, such as `Bash(npm test:*)`.
- **Manual** also asks for every edit. It works, but expect many prompts.
- For a run without a person (`claude -p`), nobody can approve the move: pass the folder with
  `--add-dir`, so that `cd` into it lasts.

A `cd` to another folder followed by `git` in the same command always asks
([docs](https://code.claude.com/docs/en/permissions)), and the guard refuses a push written like that.

## What GitHub enforces, and what it does not
The rulesets below make the `agent-verify` check mandatory and refuse direct pushes. CI verifies
PRs to every base, again when the base changes, and rejects PRs to production that do not come
from the base branch.

**GitHub does not stop an agent that uses your own login from merging a green PR.** For GitHub that
agent is you, and you may merge. Only the guard and the deny rule in `.claude/settings.json` prevent
it, on your machine, with the limits above. For a real barrier, give agents another account
without permission to merge, or require an approval: GitHub does not let the author of a PR
approve it.

A PR can also change the workflow, the config or the kit itself, and the check runs the version in
the PR: review `.github/`, `.agent-kit/`, `.claude/` and `scripts/agent-*.sh` with special care.

## Security scanners
`scripts/agent-verify.sh` runs them, on your machine and in CI. Versions and checksums are
pinned in `.agent-kit/hooks/scanners.py`.

| Scanner | Looks at | Effect |
|---|---|---|
| Gitleaks | Secrets in the commits of the branch (not in older history) | Fails the check |
| OSV-Scanner | Known vulnerabilities in the dependencies of lockfiles and manifests with versions (sends names and versions to osv.dev) | Fails the check |
| zizmor | GitHub Actions workflows, medium severity or higher, offline | Fails the check |
| Semgrep CE | Code patterns in the changed files (downloads the rules, telemetry off) | Shown only |

- **Install:** CI installs them. On your machine: `python3 .agent-kit/hooks/scanners.py install`
  (into `~/.cache/agent-kit/scanners`). Without them the local result says `NOT RUN`.
- **Nothing to read:** the result is `NOTHING TO CHECK`, not `pass`. For OSV-Scanner it means that
  no dependency was checked: commit a lockfile.
- **Missing or broken:** in CI, a required scanner that is missing fails the check. One that is
  installed but breaks fails everywhere.
- **Exceptions:** `[[scanners.exceptions]]` in the config, with scanner, id, exact file, reason
  and expiry date. Only a human adds them. The scanners' own ignore files and comments have no
  effect. When an exception expires, the finding fails the check again.
- They do not find everything. In particular, none of them knows who owns each record: access to
  another user's data is found by the abuse tests, the reviewer and you.

## Linear setup (once per team)
1. States as in the config (at least Todo, In Progress, In Review, Done).
2. Labels: `agent-ready`, `needs-human`, `agent-found`, and one per issue type.
3. GitHub integration: link the repo; "PR opened → In Review", "PR merged → Done".
4. Issue template from `.agent-kit/templates/linear-issue.md`.
5. Check with `/setup-check` in Claude Code.

## GitHub setup (once per repo, by an admin)
Rulesets for `main` and `develop`: require a pull request, require the `agent-verify`
check (mandatory: it is what makes verification non-optional), block force pushes and
deletion, and leave the bypass list empty. With classic branch protection, also turn on "Do not
allow bypassing the above settings": without it the rules do not apply to you, nor to an agent
with your login. In private repositories, rulesets need GitHub Pro, Team or Enterprise Cloud.
`scripts/agent-doctor.sh` checks both branches, or says that it could not find out.
