# Troubleshooting

Find the message that you see. The steps are in [SETUP.md](SETUP.md), and the limits of the kit in
[MAINTAINING.md](MAINTAINING.md#known-limits).

## When you install

| What you see | Why | What to do |
|---|---|---|
| `Write a YAML list, e.g. ["npm test"]` | The answer is not a list | Add the brackets and the quotes |
| `Interactive session required` | Copier found a file with the same name and cannot ask you | Run it in a normal terminal, or keep your file with `--skip <path>`. If it stopped half-way, delete the new files that `git status` shows, and start again |
| `The project already has git hooks` or `core.hooksPath is ...` | You use your own Git hooks (Husky, for example), and the kit does not replace them | Call `.agent-kit/githooks/pre-commit` from your `pre-commit` hook, and `.agent-kit/githooks/commit-msg "$1"` from your `commit-msg` hook |
| The setup ends with `UnicodeDecodeError` | `.gitignore`, `AGENTS.md` or `CLAUDE.md` is not saved as UTF-8 | Convert it to UTF-8 and run `scripts/agent-setup.sh` again |
| `config error: ... unknown key` or `missing key` | A key of `.agent-kit/config.toml` is misspelled or was deleted | Correct the key in the message |

## When you commit or push

| What you see | Why | What to do |
|---|---|---|
| `Commit subject does not follow ...` | The message needs a type and the issue ID | Write it like `fix: round the total (ABC-7)` |
| `Checks passed, but running them left files that git does not ignore` | Your tests or build create files | Add those files to `.gitignore` |
| GitHub rejects the push because of the `workflow` scope | Your `gh` login may not change workflow files | Run `gh auth refresh -s workflow` and push again |

## In the `agent-verify` check

| What you see | Why | What to do |
|---|---|---|
| `No verification commands configured` | The list of commands that check your code is empty | Fill in `verify` in `.agent-kit/config.toml` |
| A command is not found, only on GitHub | CI does not have that tool | Add it in [step 5.3](SETUP.md#5-adjust-your-files) |
| `osv-scanner: FINDINGS`, sometimes without any change of yours | A dependency has a known vulnerability, maybe published today | Update it. If it does not affect you, a person can add an exception with a reason and an end date: there is an example in `.agent-kit/config.toml` |
| `zizmor: FINDINGS` | One of your workflows, maybe an old one, has an insecure setting | Each line has the file and a link that explains the solution. The most common is `unpinned-uses`: use the full commit SHA, as in [step 5.3](SETUP.md#5-adjust-your-files) |
| `semgrep: FINDINGS (advisory)` | Advice about the code. In the installation PR it points at a file of the kit | It never makes the check red. Read it and decide |
| ``Pull requests to `main` must come from `develop` `` | The PR goes to the wrong branch | Change its base to `develop` |

## When the agent works

| What you see | Why | What to do |
|---|---|---|
| `/next-issue` without an ID finds nothing | The issue is not in the project, not in `Todo`, has no `agent-ready`, has `needs-human`, belongs to someone else or waits for another issue | Correct it in Linear |
| `/next-issue` does not exist, or the worktree has no kit | The kit is not in `develop`, or your copy is old | Finish [step 6](SETUP.md#6-merge-the-installation-into-develop), and run `git switch develop && git pull` |
| `[agent-kit] BLOCKED: ...` | The kit refused an action. The message says why | Usually the agent corrects itself. If the action is harmless, run it yourself in your terminal |
| `Limit reached: stop, comment on the issue` | The checks failed three times on that branch | Read the comment, help the agent or correct the issue |

## In the doctor

| What you see | Why | What to do |
|---|---|---|
| `your login can bypass it` | You are on the bypass list | Remove yourself from it |
| `could NOT check the protection` | GitHub did not answer. For example, your plan has no rulesets, or `gh` has no permission | Look at the ruleset on GitHub yourself |
| `Claude Code ... is too old` | Old versions can skip the kit's guard when it takes too long | Run `claude update` |
| `git hooks are not enabled`, but you call them from your own hooks | The doctor does not recognise that case | Check by hand that your hooks call the kit's, and ignore the line |

## When you update

| What you see | Why | What to do |
|---|---|---|
| `git status` shows `both modified` | You and the kit changed the same lines | Solve it like any Git conflict |
| `scripts/agent-update.sh` does not exist | Your copy of the kit is too old | Run `copier update --trust --vcs-ref main` |
| A file of the kit that you deleted is back | It is the PR template or `AGENTS.project.md`, which every update creates if they are missing | Leave it, or delete it again |
