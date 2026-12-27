# Maintaining agent-kit

For people who change the kit. What it does is in the [README](README.md), and how to install and
update it in [SETUP.md](SETUP.md).

## How it is built

| Part | Where | Key points |
|---|---|---|
| Install and update | `copier.yml`, `scripts/agent-update.sh`, `integrate.py` | From `main` with an explicit `--vcs-ref main`. The answers are validated. Files that already exist are merged by `scripts/agent-setup.sh`. Codex and Antigravity are one question, off by default |
| Config | `.agent-kit/config.toml`, `kitconfig.py` (also `ruleset`: the GitHub rules as JSON) | The only source of values. Every key is required, except the two lists of examples (`commands.forbidden`, `scanners.exceptions`). Unknown keys are errors, and with an invalid config the guard blocks |
| Guard | `pre_tool_guard.py` (rules), `shell.py` (splits a command into simple ones) | Allow list for `git push` and `gh pr create`, which must run as their own command. Everything else is allowed unless a rule recognises a problem |
| Verification | `scripts/agent-verify.sh` → `verify.py` | Scanners, then the project's commands, without git's local variables. The stamp `<git-common-dir>/agent-kit/verified/<sha>` exists only while the latest result of that commit is a pass |
| Git hooks | `.agent-kit/githooks/`, `git_hooks.py` | Secret files, obvious secrets (prints file, line and kind, never the value), commit message |
| CI | `.github/workflows/agent-verify.yml` | Job `agent-verify`: every PR, again when its base changes. PRs to production only from the base branch |
| Worktrees | `scripts/agent-worktree.sh` → `worktree.py` | `../<repo>-<ID>`, from `origin/develop` with `--no-track`. A branch that is already on the remote gets its upstream |
| Doctor | `scripts/agent-doctor.sh` → `doctor.py` | Read-only. Checks the versions of Git and Claude Code, the lockfiles and the branch name. One line per GitHub rule and branch, with its reason. The level `later` is for what a later step of SETUP.md solves, and does not count as a problem |
| Project context | `.claude/skills/start-project/`, `AGENTS.project.md.jinja` | Instructions only, no code. The status is the line `Project setup: pending` or `done`: `AGENTS.common.md` and the skills look for those exact words. A file without the line, from an older install, is not pending |
| Planning | `.claude/skills/plan-issues/` | Instructions only. It creates nothing without approval, and adds `agent-ready` only to the issues that the user names |
| Procedure | `.claude/skills/` | `linear-issue-workflow` owns it. What only some projects need is in the `references/` of each skill, and is read when it is necessary. `docs/agent-process.md` is the overview and has the list of what the guard cannot see |
| Independent review | `.claude/agents/change-reviewer.md` | Read, Grep and Glob only. At most 3 correction rounds, by instruction |

All these paths are inside `template/`, except `copier.yml`. Only `template/` is installed in projects:
the tests and the documents in the root are not. The text of the root `LICENSE` is the only exception:
`template/.agent-kit/LICENSE.jinja` includes it, so the authors are written once. It never touches the `LICENSE` of a project.

## Change it and test it

There are two permanent branches. `develop` has the work that is not published yet. **Merging into `main` publishes
the kit**: every install and every update takes the latest commit of `main`. There are no tags, releases or changelog.

1. Start a branch from `develop`, commit and run the tests:

   ```bash
   git switch -c <your-branch> develop
   python3 -m unittest discover -s tests
   tests/e2e.sh                 # uses the committed HEAD; `tests/e2e.sh update` runs one scenario
   ```
2. Merge it into `develop`, and push it, because Copier takes the kit from its remote address:

   ```bash
   git switch develop && git merge --ff-only <your-branch>
   git push origin develop
   ```
3. Test `develop` in a real project, on a branch of that project. Use the first command to install the kit, or the second
   one to update it:

   ```bash
   copier copy --trust --vcs-ref develop https://github.com/sammy-ulfh/agent-kit.git .
   copier update --trust --vcs-ref develop
   ```

   Do not use `scripts/agent-update.sh` for this: it always takes `main`, and fails with a second `--vcs-ref`.
4. If it works, publish it:

   ```bash
   git switch main && git merge --ff-only develop
   git push origin main
   ```

- `tests/e2e.sh` works in temporary folders with local remotes and a fake `gh`. It needs
  [uv](https://docs.astral.sh/uv/) or `COPIER=<command>`, and network access: it downloads the real scanners.
- The scenario `workflow` runs every command of `/next-issue` and `/address-review` through the installed
  guard and then for real. When you change a skill, change it too.
- The kit supports Python 3.11 or later: run the unit tests on 3.11 too, for example with
  `uv run --no-project --python 3.11 python -m unittest discover -s tests`.
- A test must fail without the code it covers: put the defect back for a moment and check it.

**The guard grows only because of a real failure:** something that an agent did, or a normal command that was
refused. Do not add rules for imagined cases. Add the commands to the tables in `tests/test_guard.py`: both the
ones that must be refused and the everyday ones that must work.

### Details of the installation

- **Source.** Copier stores the address in `.copier-answers.yml` (`_src_path`) and uses it for every
  update. A local path would break updates for collaborators, other clones and CI. If the kit is private, git
  must be able to fetch it (`gh auth setup-git`).
- **`--vcs-ref main`** (or `develop`, to test) is what makes the update work: without it, Copier prefers a tag if one exists, and
  without tags it can stay on the old commit.
- **Install without questions:** add `--defaults -d project_name=... -d linear_team_key=... -d linear_project=...`.
  In this mode Copier stops if a file of the kit already exists: use
  `--skip <path>`.
- **`CLAUDE.md` as a link to `AGENTS.md`**, or the other way round, works, with one block for both.
- **The commands are not an installer question any more**: `/start-project` finds them and tries them. Projects that
  were installed before have them in their answers, so `config.toml.jinja` still reads `install_commands` and
  `verify_commands`. Without that, their next update would empty both lists. The scenario `update` covers it.
- **During an update**, Copier also runs the setup in two temporary copies, one with the installed version of the
  kit and one with the new one. Their output appears next to the real one.

## Pinned tools

| Tool | Version | License | What to know | Decision |
|---|---|---|---|---|
| [Gitleaks](https://github.com/gitleaks/gitleaks) | 8.30.1 | MIT | The author only publishes security patches now and recommends moving to Betterleaks, his new project. [CVE-2026-63728](https://osv.dev/vulnerability/CVE-2026-63728) is fixed in 8.30.1 | Required. Plan a replacement |
| [OSV-Scanner](https://github.com/google/osv-scanner/releases) | 2.7.1 | Apache-2.0 | Active, no advisories. 2.8.1 was 4 days old at the last review, so the older version was pinned | Required. `fix` is never run |
| [zizmor](https://github.com/zizmorcore/zizmor/security/advisories/GHSA-f42p-wjw5-97qh) | 1.33.1 | MIT | Active. GHSA-f42p-wjw5-97qh (tokens in debug logs) affected 1.27.0 and is fixed in 1.28.0 | Required, offline, medium severity or higher |
| [Semgrep CE](https://github.com/semgrep/semgrep) | 1.190.0 | LGPL-2.1 (engine) | Active, no advisories, but it pins versions of `mcp` and `wcmatch` with known vulnerabilities | Advisory. Those two are replaced with fixed versions. Its rules have [their own license](https://docs.semgrep.dev/licensing.md): they are downloaded when it runs, not copied. Telemetry off |

Also pinned, by full SHA: `actions/checkout` v7.0.1 and `actions/setup-python` v7.1.0.

Two behaviours of Gitleaks that the kit corrects: it exits with 0 when git fails (treated as broken), and it
does not look at merge commits (`--remerge-diff` is added, which needs Git 2.36).

### How to review them

The last review was on **2026-12-26**. Repeat it about every three months, or when a real failure justifies it.

1. For each tool, look in its official repository: releases, license and security advisories. Look also in the
   GitHub Advisory Database, and search the web for compromises. Not finding one does not prove there is none.
2. Prefer a version that has been public for some days over one that has just come out.
3. Change the version and the checksums in `scanners.py`. For Semgrep, follow the header of
   `semgrep-requirements.txt`.
4. Update the action SHAs in `agent-verify.yml`, and the `setup-node` example in [TROUBLESHOOTING.md](TROUBLESHOOTING.md#the-tools-that-github-needs).
5. Check the sources and the date in `risks.md`, and the date and the table above.
6. Run `tests/e2e.sh`: the scenario `scanners` downloads the new versions, and checks that each one still finds
   its synthetic flaw.

**Which layer finds each synthetic flaw** (a small Flask file and a workflow):

| Flaw | Found by | Not found by |
|---|---|---|
| Fake AWS key, deleted in a later commit and marked `gitleaks:allow` | Gitleaks (blocks) | — |
| `requests==2.19.1` | OSV-Scanner (blocks), including its indirect dependencies | — |
| Workflow with `pull_request_target`, a mutable tag and a PR title in `run:` | zizmor (blocks), even with an inline ignore comment | — |
| SQL built with user input | Semgrep (**advice only: it does not block**) | The three required scanners |
| Access to another user's invoice | The reviewer agent (tried by hand, not in `tests/e2e.sh`) | **All four scanners** |

## Not verified

**Confirmed in the first real test**, with real services on Linux, so no longer in this list: the installation in an existing
project, an update without conflicts, the four scanners, the `agent-verify` check on GitHub, limiting the Linear login to
one team, and the issue moving to `In Review` and `Done`. `/start-project` also ran for real, for a major change in an
existing project, but in the version before the documentation changes that came out of this test.

1. **`/next-issue`, `/plan-issues` and `/address-review` in full**, with real services and a real person. On
   2026-12-27, `/start-project`, `/plan-issues` and `/next-issue` ran with real Claude Code 2.1.358 (Sonnet 5.6) on small
   temporary projects, but with a fake Linear server, a fake `gh`, a local remote and another model as the user.
   `/address-review` was not run. These runs are not in `tests/`: they need an account, and their answers change each time. After the first real installation, `/start-project` ran again on a project with code, a
   `CLAUDE.md` that contradicted the kit, two lockfiles and a vulnerable dependency, up to the delivery, and
   `/setup-check` ran with each naming style of Linear's tools, alone and with a second Linear server. The same fakes were used.
2. **The deny rules of `.claude/settings.json`** with their `!` exceptions: the format comes from the
   documentation. The guard applies the same rule on its own.
3. **The GitHub ruleset.** The command that creates it was compared with the API docs, and never sent to GitHub.
4. **Replies in review threads** on the real GitHub, **and the exact names in the menus** of Linear and GitHub. The steps of
   SETUP.md for them come from the official docs. Only these names were seen in the real Linear: `New label`,
   `N labels inherited from workspace`, the two descriptions of the template and `Default properties`. The docs are those of
   [Linear](https://linear.app/docs/github),
   [GitHub](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/creating-rulesets-for-a-repository)
   and [Claude Code](https://code.claude.com/docs/en/mcp), read on 2026-12-27. What they do not confirm is marked "Not verified" there.
5. **Doctor against protected branches of your own.** The logic has tests with fake GitHub answers, including the
   bypass cases.
6. **The limit of 3 correction rounds.** It is an instruction; no hook enforces it.
7. **That Claude Code loads `CLAUDE.md` with its imports in an installed project.** One-minute check: open `claude`
   there, accept the trust dialog, put a canary word in `AGENTS.project.md` and ask for it without tools.
8. **macOS and ARM.** Their downloads are pinned, with the checksums GitHub publishes, but were not run. The tests ran on
   Linux x86_64, with Copier 9.19.2 and Python 3.11 and 3.14: other versions were not tried.
9. **Codex and Antigravity.** They have no `change-reviewer`: the skill tells them to write "Independent review:
   not done".
10. **Linear tool names.** Linear's docs do not list them. In December 2026 its server changed from names such as
    `save_issue` and `merge_diff` to `CreateIssue`, `UpdateIssue` and `MergePullRequest`, and some clients still see the old
    ones. The names in `LINEAR_TOOLS` (`integrate.py`) come from use and from public reports, read on 2026-12-27:
    [names of the new style](https://github.com/qgadrian/aidrian/issues/1212), [old and new](https://github.com/c0d3ster/nightlight/pull/200)
    and [a list of the old style](https://www.runlayer.com/integrations/mcp/linear). A wrong name only makes Claude Code ask. The
    blocks work by pattern (`delete`, `archive`, `merge`…), for any server with "linear" in its name.
11. **How much the reviewer misses in real code.** It was only tried in a few runs, on a small app with obvious flaws.
    On 2026-12-27, with Claude Code 2.1.358 (Sonnet 5.6), it reviewed three synthetic changes once each. In a webhook
    without a signature or protection against repeats, and in a purchase that trusted the price of the browser, it found
    those flaws as `important`. In a correct webhook it reported no security problem, only a real gap in a test
    (`minor`). No finding was false, but many line numbers were wrong: see the known defects. The rows for caches and
    personal data were not tried with the reviewer.
12. **The LLM risks in `risks.md`** were checked against their source only at title level. The main rules of the other
    rows were checked against the linked pages (OWASP, GitHub, Stripe and NIST). For payments, only Stripe's own docs were
    read: other providers differ.

## Known limits

**By design**
- **GitHub does not stop an agent that uses your own login from merging a green PR.** Locally, only the guard and
  the deny rule prevent it. A real barrier needs another account for agents, or a required approval.
- **Without a ruleset that requires `agent-verify`, the check informs but does not stop a merge.** In private
  repositories, rulesets need
  [GitHub Pro, Team or Enterprise Cloud](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets).
- **A PR can weaken its own check**, because CI runs the workflow, config and scripts of the PR. Review `.github/`,
  `.agent-kit/`, `.claude/` and `scripts/agent-*.sh` yourself.
- **The guard reads the text of a command.** It cannot see inside scripts, aliases or variables: the list is in
  [How we work with agents](template/docs/agent-process.md.jinja), "What the guard cannot see". A person can always skip local
  hooks.
- Gitleaks looks at the commits of the branch, not at older history. OSV-Scanner skips `.agent-kit/`, whose only
  dependencies are Semgrep's; the e2e test checks those.
- A new advisory can turn the check red without any change of yours. Update, or add an exception with an expiry date.
- OSV-Scanner sends dependency names and versions to osv.dev, and Semgrep downloads its rules. An offline
  `agent-verify.sh` with OSV-Scanner installed fails.
- A deleted PR template comes back on the next update, because Copier recreates the files it is told to keep.
- Nothing here makes code completely secure.

- **`agent-ready` is protected by an instruction, not by the guard.** The Linear tools that create and edit issues are
  allowed without asking, and the guard does not look at labels. The same is true for "wait for the approval before
  creating issues". To be asked each time, add `mcp__linear__save_issue`, `mcp__linear__CreateIssue` and
  `mcp__linear__UpdateIssue` to `ask` in `.claude/settings.json`: it has priority over `allow`.
- **`/start-project` depends on the model.** It is told to separate facts from assumptions and to write nothing before
  the confirmation. The guard only makes Claude Code ask before each edit of `AGENTS.project.md`, the config and the
  workflow, not of `docs/project/`. Read what it writes.

**Known defects, not fixed**

| What happens | Impact |
|---|---|
| Moving, deleting or restoring whole setup folders is allowed without asking: `mv .claude /tmp/x`, `git rm -r .agent-kit`, `git checkout HEAD~1 -- .agent-kit`, `cp x .claude/`. A single file of the setup does ask, also with `git rm` and `git mv` | An agent can switch off its own guard by accident. It shows in the PR diff, and in the next `agent-setup.sh --check` |
| These harmless commands are denied: `echo .env >> .gitignore`, `git check-ignore .env`, `test -f .env`, `ls -la .env`, `jq '.env' package.json`, `tar --exclude=.env …`, `cp package-lock.json /tmp/`. These ask: `cp AGENTS.md /tmp/`, `grep -rn 'DROP TABLE' db`, a commit message with `drop table` | Annoying, not unsafe: run them yourself or say yes |
| Setup stops half-way when `.gitignore`, `AGENTS.md` or `CLAUDE.md` is not UTF-8. A verification command that prints other bytes also ends in an error | The install fails with a traceback, before the git hooks are enabled. Convert the file to UTF-8 and run setup again |
| The doctor shows ✗ for a project that calls the kit's hooks from its own `.git/hooks`, and for commands that start with a shell builtin such as `source` | A ✗ that you cannot fix. Ignore it after checking by hand |
| Setup deletes a hook of yours if it is inside the kit's own `PreToolUse` entry, adds removed allow rules again, keeps the old `git merge` rule after a change of base branch, and rewrites CRLF files with LF | Keep your hooks in their own entry, and put stricter rules in `deny` or `ask`, which setup keeps |
| The rules in `commands.ask` look at the text from its start: `git -C . clean -fdx`, `git -C . stash drop`, `/bin/rm -rf build` and `rm --recursive build` do not ask, but `git clean -fdx` and `rm -rf build` do | Untracked files or a stash can be lost without a question. From inside the repository, deleting the worktree, the main checkout or a folder above them with `rm -r` is refused; from another folder it is not recognised |
| `rg --hidden KEY` is refused also when git ignores `.env`, although `rg` would skip it | Annoying, not unsafe: use `git grep` |
| `git worktree add ../foo` is allowed, and creates a branch `foo` from the current commit | The guard refuses to push it without your approval, because its name is not valid |
| `scripts/agent-worktree.sh` does not recover a **locked** worktree whose folder was deleted, and does not reopen a remote branch in a clone made with `--single-branch` | Run `git worktree unlock <path>` first, or fetch the branch by hand |
| CI compares only the name of the branch: a PR to `main` from the `develop` of a **fork** passes that rule | Only for repositories that accept forks. A human still merges, and GitHub shows the fork |
| When the installation of Semgrep stops half-way, for example because the disk is full, `scanners.py install` can say later that it is already installed | Semgrep shows `BROKEN (advisory)`. Delete its folder in `~/.cache/agent-kit/scanners` and install it again |
| `change-reviewer` often gives the line of the diff file instead of the line of the code file: seen in the three runs of 2026-12-27 | The line can be past the end of the file. The path and the scenario were right: look for the code that it describes |
| A wrong placeholder in `branches.worktree_path` is not reported as a config error | `scripts/agent-worktree.sh` stops with a `KeyError` |

## Left for later

Ideas from the first real installation that were not done, with the reason:

| Idea | Why not now |
|---|---|
| A baseline mode, which accepts every finding that was already there | It would hide old vulnerabilities, and a new one in the same package. An exception per advisory, with an end date, is more work but each one is a decision |
| Exceptions for a whole package | The same reason: they would also accept the next advisory |
| Scheduled scans | They need a workflow that runs without a PR, and somebody who reads the result. Until then, a new advisory shows up in the next PR |
| Reuse the result of a verification | The stamp already avoids running it again for the same commit. More than that can deliver code that nobody checked |
| Change how the scanners are downloaded | The pinned versions and checksums work. It needs its own review |
| `/plan-issues` proposes `needs-human` for issues that change the guard, the CI or security settings, and waits for the answer | `agent-ready` is already a decision of the person for each issue, and the guard asks before it changes those files |

## Technical decisions

| Decision | Reason |
|---|---|
| The allow list names each Linear tool, without wildcards, in both naming styles | A wildcard also allows the tools that Linear adds later. Setup deletes the old wildcards of the kit |
| A Linear tool that approves, submits or changes a pull request asks, and is not blocked | It can be what the person wants. Merging is always blocked |
| Reference files inside a skill | `/start-project` is read in every run, but old rules, lockfiles or the first delivery are only in some |
| The installer renders `agent-process.md` and the issue template | They show the real team key. If the key changes later, only the examples are old |
| A person creates the ruleset, with a command that the config generates | The JSON cannot have a wrong name, and changing the protection of the repo is not a decision of the agent |
| `git push` and `gh pr create` only as their own command and by exact name; `git push origin HEAD` is refused too | The guard checks the branch and the stamp before the command starts, so nothing may change them in between. An allow list is short and fails on the safe side |
| The agent enters the worktree with `EnterWorktree` instead of `cd X && ...` | The worktree is outside the project folder, and there Claude Code resets a `cd` after each command. Inside a worktree it also blocks edits to the main checkout |
| A splitter for shell commands (`shell.py`) instead of regular expressions | Quotes, comments, heredocs and `$(...)` cannot be told apart with patterns, which leaves gaps and blocks harmless text. What it cannot read is refused |
| `git config`, `git remote` and `git -c` changes that decide which hooks run or where a push goes ask or are refused | Otherwise a plain `git push` could go anywhere |
| Review comments: `OWNER` and `COLLABORATOR`, and `MEMBER` only with write access | In an organisation, GitHub shows `MEMBER` also for people without access to the repository |
| Exceptions live only in `config.toml` (scanner, id, exact file, reason, expiry date); the scanners' own ignore files and comments are switched off | One place, always with an expiry date, and editing it asks for human approval. Four formats could not guarantee that |
| Only the pinned version in `~/.cache/agent-kit/scanners` is used, never one from PATH | The version and the checksum are certain, and nothing is installed in the project |
| Locally, a missing scanner says `NOT RUN` and does not block; a broken one does | Nothing is installed on a computer without permission, and CI runs them anyway. The PR report shows `NOT RUN` |
| Scanners do not run in `pre-commit`, which keeps its quick secret patterns | Commits stay fast. The full secret scan runs before the push |
| Scanners run before the project's commands | In CI, no code from the PR has run yet, apart from the kit's own |
| The reviewer has no Bash; it gets the diff in a file | With Bash it could change files, so it would not be read-only |
| For the reviewer, an absurd input that ends in an error but harms nobody is `minor` | With a wider definition of `important`, it asked for corrections that nobody needs |
| No tool measures complexity | Size is a warning, not a limit. The reviewer judges it, without adding a dependency per language |
| `scripts/agent-update.sh` accepts extra Copier options | Without them it runs the exact command. The tests need `--defaults` |
| `AGENTS.md`, `CLAUDE.md`, `.claude/settings.json`, `.mcp.json` and `.gitignore` are merged by `agent-setup.sh`, not rendered by Copier | It is the way to update the kit's part without overwriting yours |
| The status of the project setup is a line in `AGENTS.project.md` | Agents already read that file in every session, a person sees it, and an update never touches it. It needs no code and no other file |
| Without code, `kitconfig.py check` is the provisional verification | With no command, the kit refuses every delivery, also the installation. This one is real, needs nothing else, and the first issue replaces it |
| `/next-issue` compares the issue with `<remote>/<base>` before claiming it | The checkout of the person can be behind. Before the claim, nothing has to be undone |
| `/start-project`, `/plan-issues`, `/address-review` and `/setup-check` are skills without a command file | A skill takes priority over a command with the same name |
| Branches are created with `--no-track` from `origin/develop` | Otherwise a plain `git push` would target `develop` |
| `risks.md` summarises its sources and links to them | Short enough to read before a change, and each rule can be checked |

The formats of the kit's files come from the official docs of
[Claude Code](https://code.claude.com/docs/en/sub-agents),
[Copier](https://copier.readthedocs.io/en/stable/configuring/#vcs_ref),
[GitHub rules](https://docs.github.com/en/rest/repos/rules) and each scanner.
