# Troubleshooting

Find the message that you see. The steps are in [SETUP.md](SETUP.md), and the limits of the kit in
[MAINTAINING.md](MAINTAINING.md#known-limits).

## When you prepare Linear and GitHub

| What you see | Why | What to do |
|---|---|---|
| You cannot see a setting of the team, or change it | Your role in Linear does not allow it | Ask an administrator of the workspace. To see who they are, press `Ctrl K` (`Cmd K` on a Mac) and choose **View workspace admins** |
| Linear says that a label already exists | It is in the whole workspace, and your team inherits it, or it has other capitals | If the name is exactly the same, do not create it again: you already have it. If the capitals are different, correct its name, but check first which teams use it. If another team does, use another name, such as `feat` ([2.4](SETUP.md#24-create-the-labels)) |
| You cannot install Linear in a GitHub organization | Only an owner of the organization can do it for all its repos | Ask an owner, or ask an administrator of the repo to install it only there |
| The GitHub integration gives an error | It is out of date, or that GitHub organization is already connected to another Linear workspace | Disconnect it on GitHub, open <https://linear.app/reset> and connect it again. An organization can only be connected to one workspace |
| The PR is open or merged, but the issue did not move | Linear cannot see the repo, or the automations are different | In the installation PR, stop there: do not merge until it works. Check [4.1](SETUP.md#41-give-linear-access-to-your-repo) and [4.3](SETUP.md#43-set-the-automations). The PR must have the issue ID in its title. Then close the PR and open it again. If the PR is already merged, move the issue by hand, or ask the agent: it checks first that the PR is merged |
| The issue moved to `In Review`, but not to `Done` after the merge | Linear sees the repo, so the problem is in the rule for the merge, or in how the PR names the issue | In [4.3](SETUP.md#43-set-the-automations), a merged PR must be set to `Done`, and there must be no other rule for `develop`. The PR must say `Closes <ID-IN-CAPITALS>`: words such as `Refs` do not finish the issue. If the issue has another PR, Linear waits until [all are merged](https://linear.app/docs/github). Then move this issue by hand, or ask the agent |
| The check `agent-verify` never starts | GitHub Actions is off in that repo | In the repo, open **Settings → Actions → General** and allow the actions |
| `agent-verify` is not in the list of status checks | It did not pass in this repo in the last seven days | Finish [step 7](SETUP.md#7-merge-the-installation-into-develop), and come back |
| `/mcp` does not show `linear` | Claude Code is open in another folder, you did not accept the server, or the kit is not in this branch | Go to the branch that has the kit: before the merge of step 7, the installation branch, and after it, `develop` (`git switch develop && git pull`). Open `claude` in the project folder and accept the server |
| `/setup-check` shows several Linear servers, or not the one of the project | Your Claude account (`claude.ai Linear`) or a plugin also has a connection to Linear, maybe with more teams or another account | In `/mcp`, choose each of the others and disable it: this is only for this project. Keep `linear` |
| `/start-project` or the agent says that the installation issue does not exist | It was not created, or the ID in the branch name is another one | Create it yourself ([2.6](SETUP.md#26-create-the-issue-for-the-installation)) and correct the branch, with the ID in lowercase: `git branch -m chore/<id-in-lowercase>-install-agent-kit` |
| Creating the ruleset with the command gives an error 403 | Your plan does not include rulesets for this repo, or you are not an administrator | See [step 8](SETUP.md#8-protect-main-and-develop-on-github) |
| The agent can read the issues but not change them | You chose read-only access, or did not include the team | In `/mcp`, choose `linear`, clear the authentication and log in again |

## When you install

| What you see | Why | What to do |
|---|---|---|
| `git diff` is empty after the installation | It does not show new files | Look at `git status` |
| `Interactive session required` | Copier found a file with the same name and cannot ask you | Run it in a normal terminal, or keep your file with `--skip <path>`. If it stopped half-way, delete the new files that `git status` shows, and start again |
| `The project already has git hooks` or `core.hooksPath is ...` | You use your own Git hooks (Husky, for example), and the kit does not replace them | Call `.agent-kit/githooks/pre-commit` from your `pre-commit` hook, and `.agent-kit/githooks/commit-msg "$1"` from your `commit-msg` hook |
| The setup ends with `UnicodeDecodeError` | `.gitignore`, `AGENTS.md` or `CLAUDE.md` is not saved as UTF-8 | Convert it to UTF-8 and run `scripts/agent-setup.sh` again |
| `config error: ... unknown key` or `missing key` | A key of `.agent-kit/config.toml` is misspelled or was deleted | Correct the key in the message |

## When you start the project or create issues

| What you see | Why | What to do |
|---|---|---|
| The agent proposes `/start-project`, or `/next-issue` stops because the setup is pending | `AGENTS.project.md` says `Project setup: pending` | Run `/start-project`. If you filled in the file by hand, change that line to `Project setup: done` |
| `/start-project` or `/plan-issues` does not exist | Your copy of the kit is older, or Claude Code was open during the installation | [Update the kit](SETUP.md#update-the-kit-later), or close Claude Code and open it again |
| `/start-project` saved no command that checks your code | None was found, or none passed | Correct the command and run it again, or write it in `verify`, in `.agent-kit/config.toml` |
| `/start-project` asks for an issue | The kit is already in `develop`, so its documents change with an issue, a branch and a PR | Give it the ID of an issue, or let it create one |
| `/plan-issues` stopped half-way | Linear did not answer | Run it again: it looks for what already exists before it creates the rest |
| An issue from `/plan-issues` has no `agent-ready` | You did not name it when the agent asked | Add the label in Linear |

## When you commit or push

| What you see | Why | What to do |
|---|---|---|
| `Commit subject does not follow ...` | The message needs a type and the issue ID | Write it like `fix: round the total (ABC-7)` |
| `Checks passed, but running them left files that git does not ignore` | Your tests or build create files | Add those files to `.gitignore` |
| GitHub rejects the push because of the `workflow` scope | Your `gh` login may not change workflow files | Run `gh auth refresh -s workflow` and push again |

## In the `agent-verify` check

| What you see | Why | What to do |
|---|---|---|
| `No verification commands configured` | The list of commands that check your code is empty | Run `/start-project`, or fill in `verify` in `.agent-kit/config.toml` |
| A command is not found, only on GitHub | CI does not have that tool | Add its setup step in `.github/workflows/agent-verify.yml`, between the two marks: there is an [example below](#the-tools-that-github-needs) |
| `osv-scanner: FINDINGS`, sometimes without any change of yours | A dependency has a known vulnerability, maybe published today | In this order: a compatible update without `--force` (`npm audit fix`), an upgrade, never a downgrade, an override with the condition to remove it and, if it does not affect you, an exception for that advisory with a reason and an end date: there is an example in `.agent-kit/config.toml`, and only a person adds it |
| `zizmor: FINDINGS` | One of your workflows, maybe an old one, has an insecure setting | Each line has the file and a link that explains the solution. The most common is `unpinned-uses`: use the [full commit SHA](#the-tools-that-github-needs) |
| `semgrep: FINDINGS (advisory)` | Advice about the code. In the installation PR it points at a file of the kit | It never makes the check red. Read it and decide |
| ``Pull requests to `main` must come from `develop` `` | The PR goes to the wrong branch | Change its base to `develop` |

### The tools that GitHub needs

`/start-project` proposes this change. To do it by hand, for a Node project, write this between the two marks
of `.github/workflows/agent-verify.yml`:

```yaml
      # ---- Project toolchains: add the setup steps your [commands] need below this line
      - uses: actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce # v7.2.0
        with:
          node-version: "24"
      # ---- End of project toolchains.
```

The long code is the exact version of the action (a *commit SHA*). It is required: the kit checks **all** your
workflows, also the old ones, and refuses an action marked only with a tag such as `@v7`. To find the code of a tag:
`git ls-remote https://github.com/actions/setup-node "v7.2.0*"`. If it prints two lines, use the one that ends in `^{}`.

### A check complains about the files of the kit

If a command checks the style of the whole repo, leave out `.agent-kit/`, because it does not follow your style. For
Ruff: `extend-exclude = [".agent-kit"]`.

## When the agent works

| What you see | Why | What to do |
|---|---|---|
| `/next-issue` without an ID finds nothing | The issue is not in the project, not in `Todo`, has no `agent-ready`, has `needs-human`, belongs to someone else or waits for another issue | Correct it in Linear |
| `/next-issue` does not exist, or the worktree has no kit | The kit is not in `develop`, or your copy is old | Finish [step 7](SETUP.md#7-merge-the-installation-into-develop), and run `git switch develop && git pull` |
| An issue has `needs-human` | The agent has a question, or cannot continue safely | Read its comment and answer there. Remove the label yourself and run the same command again, with the ID |
| `/next-issue` says that the issue is outdated | The code or the plan changed after the issue was written | Read its recommendation. If you agree, change the text of the issue, remove `needs-human` and run `/next-issue <ID>`. If the work is already done or not needed, close the issue |
| `[agent-kit] BLOCKED: ...` | The kit refused an action. The message says why | Usually the agent corrects itself. If the action is harmless, run it yourself in your terminal |
| `... is a lockfile. Only a person deletes, moves or replaces it` | Without the lockfile, every dependency can change version at once | Read why the agent wants it. If you agree, run the command of the message yourself |
| `Verification passed ... but these scanners were NOT RUN` | They are not installed on this computer | It is enough to push: GitHub runs them. To see their findings before, do [7.2](SETUP.md#72-optional-install-the-security-scanners) |
| `Limit reached: stop, comment on the issue` | The checks failed three times on that branch | Read the comment, help the agent or correct the issue |
| GitHub does not let you choose **Approve** or **Request changes** | The PR has your own login | Choose **Comment**, submit the review, and write `/address-review <ID>` |
| `git branch -d` says `not fully merged` | You merged the PR with squash, or it is not merged yet | Look at the PR. If it is merged, use `git branch -D <branch>`. Never with `develop` or `main` |
| `/address-review` finds no comments | You wrote them but did not submit the review | On the PR, submit the review with **Comment** |

## In the doctor

| What you see | Why | What to do |
|---|---|---|
| A line under `Expected at this point of the setup` | A later step solves it | Go on. The line says which step |
| `GitHub shows no ruleset` | It was not saved, or your plan does not include rulesets for this repo: GitHub gives the same empty answer | Look in **Settings → Rulesets**. If it is there, check its status and its branches. If GitHub says that it will not be enforced, it is your plan |
| `is not enforced: set "Enforcement status" to Active` | The ruleset is Disabled, which is how GitHub creates it | Open it and choose **Active** |
| `is active but has no rule for this branch` | The branch is not in its targets | Add `main` and `develop` in **Target branches** |
| `requires ..., but the job is called ...` | The required check has another name, so GitHub waits for it forever | In **Require status checks to pass**, delete that one and add the name of the message |
| `no check is selected` | The rule is on, but its list is empty | In **Require status checks to pass**, add `agent-verify` |
| `your login can bypass it`, or the `Bypass list` is not empty | Somebody is on the bypass list | Empty the list |
| `also has a classic protection rule` | The branch has a ruleset and also an old rule | Delete the old one in **Settings → Branches** |
| `does not have the form of an issue of the team` | The team key in the branch name is not the one of the config | Run the command of the message |
| `has lockfiles of ... package managers` | Two tools were used in that folder, and each one installs different versions | Decide which one you use, and delete the lockfiles of the others yourself |
| `could NOT check the protection` | GitHub did not answer. For example, your plan has no rulesets, or `gh` has no permission | Look at the ruleset on GitHub yourself |
| `Claude Code ... is too old` | Old versions can skip the kit's guard when it takes too long | Run `claude update` |
| `git hooks are not enabled`, but you call them from your own hooks | The doctor does not recognise that case | Check by hand that your hooks call the kit's, and ignore the line |

## When you update

| What you see | Why | What to do |
|---|---|---|
| `git status` shows `both modified` | You and the kit changed the same lines | Solve it like any Git conflict |
| `scripts/agent-update.sh` does not exist | Your copy of the kit is too old | Run `copier update --trust --vcs-ref main` |
| A file of the kit that you deleted is back | It is the PR template or `AGENTS.project.md`, which every update creates if they are missing | Leave it, or delete it again |
