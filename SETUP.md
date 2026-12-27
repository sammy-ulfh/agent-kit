# Set up agent-kit

Follow the steps in order. At the end, an agent will have finished one small issue in your repo.
To learn what the kit is first, read the [README](README.md). If something fails, look in
[Troubleshooting](TROUBLESHOOTING.md).

## The whole path

```mermaid
flowchart TD
  A["1. Check your tools"] --> B["2. Create the Linear project"]
  B --> C["3. Prepare your repo"]
  C --> D["4. Install the kit on a branch"]
  D --> E["5. Start the project with /start-project"]
  E --> F["6. Merge the installation into develop"]
  F --> G["7. Finish Linear"]
  G --> H["8. Protect main and develop on GitHub"]
  H --> I["9. Connect Claude Code to Linear"]
  I --> J["10. Create your issues"]
  J --> K["11. First issue"]
```

| How often | Steps |
|---|---|
| **Once per person** (on each computer) | 1, and the Linear login in 9 |
| **Once per project** | 2 to 8, and the check in 9. In 7, the statuses and labels are once per Linear team |
| **Every day** | 10 and 11 |

A teammate who joins later does step 1, clones the repo, runs `scripts/agent-setup.sh` on
`develop`, and does step 9.

### Words used here

- **Issue**: a task, written in Linear. Its ID looks like `ABC-42`.
- **PR** (pull request): a proposal to merge a branch, which you can review on GitHub.
- **CI**: the checks that GitHub runs on its own servers for each PR.
- **Worktree**: a second folder for the same repo, with another branch open in it.
- **Scanner**: a program that looks for known problems, such as passwords in the code.

### Replace these placeholders

Text between `<` and `>` is for you to replace, including the `<` and `>`.

| Placeholder | What to write | Example |
|---|---|---|
| `<your-user>` | Your GitHub user or organization | `ana-dev` |
| `<kit-owner>` | The name before `/agent-kit` in the GitHub address of this page. If the kit is private, each person needs access to it | `kit-team` |
| `<your-project>` | The name of your repo and its folder | `my-shop` |

The examples also use `ABC` as the Linear team key. Write yours in its place: `ABC-1` in capitals,
and `abc-1` in branch names.

## 1. Check your tools

*Once per person.*

**Accounts:**
- **GitHub**, with any plan. GitHub only *enforces* the rules of step 8 if your repo is public, or if you have a
  Pro, Team or Enterprise Cloud plan.
- **Linear**, with permission to change the settings of a team and to connect GitHub. If you do not
  see those settings, ask an administrator of your Linear workspace.
- **Claude**, with a plan that includes Claude Code. The free plan does not.

**System:** Linux or macOS. The kit was only run on Linux so far. On Windows, try WSL (Linux inside
Windows); this was not tested.

**Programs:**

| Program | Minimum | Check it | How to get it |
|---|---|---|---|
| Git | 2.36 | `git --version` | [git-scm.com](https://git-scm.com/downloads) |
| Python | 3.11 | `python3 --version` | [python.org](https://www.python.org/downloads/) |
| GitHub CLI (`gh`): GitHub from the terminal | A recent one | `gh --version` | [cli.github.com](https://cli.github.com/) |
| Copier: copies the kit and updates it later | 9.4 | `copier --version` | `pipx install copier`. If you do not have `pipx`, [install it first](https://pipx.pypa.io/stable/). With `uv`: `uv tool install copier` |
| Claude Code: the agent | 2.1.295 | `claude --version` | [Installation](https://code.claude.com/docs/en/setup). To update: `claude update` |

You also need the tools of your own project, such as Node.

**Log in to Claude Code:** run `claude` in any folder, follow the steps in the browser, and close it with
`/exit`.

**Log in to GitHub from the terminal:**

```bash
gh auth login
gh auth setup-git
gh auth status
```

In `gh auth login`, choose **HTTPS**, and say yes to use GitHub credentials for Git.
**Expected:** the last command says that you are logged in.

Git also needs your name and email. If `git config user.name` or `git config user.email` prints
nothing, set them with `git config --global user.name "<your name>"` and
`git config --global user.email "<your email>"`.

## 2. Create the Linear project

*Once per project.* The installer asks for these names, so create them first.

1. Choose or create a **team**. Its **key** is the text before the number in its issue IDs. To see
   it, put the mouse over the team name in the sidebar, choose `···` and then **Team settings →
   General**, and look at the team identifier.
2. Create a **project** in that team, with the **+** button of the team's project view. Agents only
   take issues from this project. Example: `My Shop`.
3. Create an **issue** in it called `Install agent-kit`. You need its ID for the commit.

**Expected:** you have a team key (`ABC`), a project name (`My Shop`) and an issue ID. The examples
below use `ABC-1` for this issue.

## 3. Prepare your repo

*Once per project.* The kit uses two permanent branches:
- `develop`: every work branch starts here, and every PR from an agent goes here.
- `main`: what you publish. Only a person opens and merges the PR from `develop` to `main`.

Choose **A** or **B**.

### A. New project

You only need an idea: `/start-project` helps you define it in step 5. Create an empty repo with both branches. If you
have a Free plan and want GitHub to enforce the rules, write `--public` in place of `--private`.

```bash
mkdir <your-project> && cd <your-project>
git init -b main
echo "# <your-project>" > README.md
git add -A && git commit -m "Start the project"
gh repo create <your-user>/<your-project> --private --source=. --remote=origin --push
git switch -c develop
git push -u origin develop
```

**Expected:** `git branch -r` shows `origin/develop` and `origin/main`.

### B. Existing project

1. Go to your repo and check that there is nothing pending:

   ```bash
   cd <your-project>
   git status
   ```

   **Expected:** `nothing to commit, working tree clean`. If not, commit or stash your changes.
2. If your main branch has another name, such as `master`,
   [rename it to `main` on GitHub](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-branches-in-your-repository/renaming-a-branch),
   and then on your computer:

   ```bash
   git branch -m master main
   git fetch origin
   git branch -u origin/main main
   ```
3. If you have no `develop` branch, create it from `main`:

   ```bash
   git switch main && git pull
   git switch -c develop
   git push -u origin develop
   ```

   If you already have it: `git switch develop && git pull`.

   **Expected:** `git branch -r` shows `origin/develop` and `origin/main`.
4. Run the commands that check your code, such as `npm test`, if you have them. They should pass **before**
   you install the kit, because it runs them on every commit.

## 4. Install the kit

*Once per project.* From your repo, on `develop`:

```bash
git switch -c chore/abc-1-install-agent-kit
copier copy --trust --vcs-ref main https://github.com/<kit-owner>/agent-kit.git .
```

- `--trust` lets the kit run its setup script after the copy. Only use it with a source you trust.
- `--vcs-ref main` installs the latest version. The kit has no numbered versions.
- Always use the GitHub address, not a folder on your computer. Copier saves it, and your
  teammates need it to update.

**The questions:**

| Question | What it means | Example answer |
|---|---|---|
| Project name | A name for people. It appears in the kit's files | `My Shop` |
| Linear team key | From step 2, in capitals | `ABC` |
| Linear project | From step 2, exactly as in Linear | `My Shop` |
| Codex and Antigravity? | Adds files for two other agents. **Not tested with either** | `No` |

The commands of your project, such as its tests, are not asked here: `/start-project` finds them in step 5.

**Expected:** a list of created files, and then `agent-kit installed. Next, ...`. **Do not commit yet:** continue here.

**Your own files are not lost.** The kit adds its part to files such as `AGENTS.md` or `.gitignore`, and
keeps the rest. For another file with the same name, Copier asks before it overwrites: say no to keep
yours. If you already have Git hooks, the kit does not replace them: you must
[connect them](TROUBLESHOOTING.md#when-you-install).

**Problems?** See [When you install](TROUBLESHOOTING.md#when-you-install).

## 5. Start the project

*Once per project, and again before a big change.* Agents work better when they know what the project is. In a
conversation, `/start-project` finds that out and writes it down. It never writes application code.

On the same branch as step 4, without committing:

```bash
claude
```

1. **Trust the folder** when Claude Code asks. Until you do, it ignores the permissions that the kit gives to
   the agent. If it asks about the `linear` server of this project, say yes; you log in to it in step 9.
2. Write `/start-project`.

**5.1. Choose how you start.** The agent looks at your repo, recommends one of these, and you decide:

| Mode | When | What happens |
|---|---|---|
| **New project** | You have an idea, and little or no code | You define it together: the problem, the first version, the data, the stack, the cost and the risks |
| **Continue a project** | You have code, and it goes on in the same direction | It reads the repo first, and asks only what the code cannot answer |
| **Major change or migration** | Something large will change, such as the stack or the data | It reads the repo, and also your file with the plan, if you have one. It shows the contradictions with the code and prepares a plan in small stages |

**5.2. Answer.** It asks a few questions at a time and recommends answers. "I don't know yet" is a good answer: it
stays as an open question. If the repo is public, it asks you before it writes prices or strategy.

**5.3. Approve the commands.** It proposes the commands that install and check your project, and runs them only
after you say yes. It saves the ones that work. Without code there is nothing to test, so it proposes a provisional
check, and your first issue replaces it. If GitHub needs a tool to run them, such as Node, it also proposes that change.

**5.4. Confirm the summary.** It shows what it will write, and writes nothing before you confirm. Claude Code then
asks for permission to edit files of the setup: say yes if they are the ones in the summary.

**Expected:** `git status` shows these files, together with the ones of the kit:

| File | What it has |
|---|---|
| `AGENTS.project.md` | A short description that agents read in every session. Its first lines say `Project setup: done`, with the mode and the date |
| `docs/project/overview.md` | The product, the scope, the decisions with their reasons, and the open questions |
| `docs/project/change-plan.md` | Only for a major change: the plan and its stages |
| `.agent-kit/config.toml` | Your commands, in `install` and `verify` |

Read them and correct what is wrong. **Two things to look at yourself** in `.agent-kit/config.toml`:
- The names in `[linear.states]` must be the ones that you use in Linear. If one does not exist there yet, do not
  change it here: you create it in step 7.
- If there are files that agents must never change, list them in `[paths]`, for example
  `protected = ["db/migrations/**"]`.

If you skip this step, the setup stays as *pending*: agents propose `/start-project` before other work, and
`/next-issue` does not start.

## 6. Merge the installation into `develop`

*Once per project.* Agents start from `origin/develop`, so the kit must be there before the first
issue.

**6.1. Close Claude Code with `/exit`, and check the setup:**

```bash
scripts/agent-setup.sh
scripts/agent-doctor.sh
```

`agent-setup.sh` connects the kit to your repo. `agent-doctor.sh` only looks and reports: `✓` is
fine, `!` is a warning and `✗` is something to fix.

**Expected now:** the only `✗` or `!` left are about:
- the protection of `develop` and `main` on GitHub: you do that in step 8;
- scanners that are not installed here: optional, see 6.2.

If it says that no `verify` command is configured, go back to step 5.

For any other line, see [In the doctor](TROUBLESHOOTING.md#in-the-doctor).

**6.2. Optional: install the security scanners on your computer.** CI always runs
them. With them here too, you see their findings before you push.

```bash
python3 .agent-kit/hooks/scanners.py install
```

**Expected:** four lines with `✓`. They go to `~/.cache/agent-kit/`, not to your repo.

**6.3. Commit and push.** The message must have this form, with the issue ID at the end:

```bash
git add -A
git commit -m "chore: install agent-kit (ABC-1)"
git push -u origin chore/abc-1-install-agent-kit
```

This commit has the kit and the documents of step 5 together, so both reach `develop` in the same PR.

**Expected:** the commit runs your checks and shows `✓ Verification passed.` If not, see
[When you commit or push](TROUBLESHOOTING.md#when-you-commit-or-push).

**6.4. Open the PR to `develop`:**

```bash
gh pr create --base develop --title "chore: install agent-kit (ABC-1)" --body "Closes ABC-1"
gh pr view --web
```

**Expected:** the PR opens in your browser, and after a moment the check `agent-verify` appears and
turns green. In an existing project it is often red the first time, because it also finds old
problems: a dependency with a known vulnerability, or a workflow with insecure settings. Open its
details and correct them on the same branch before you continue. See
[In the `agent-verify` check](TROUBLESHOOTING.md#in-the-agent-verify-check).

**6.5. Merge it** with the button on that page. Then update your computer:

```bash
git switch develop && git pull
```

**Expected:** `ls scripts` shows the `agent-*.sh` files. Move `ABC-1` to Done by hand in Linear, as
the connection does not exist yet.

`main` gets the kit later, with your first PR from `develop` to `main`.

## 7. Finish Linear

*Once per team. The connection to GitHub, once per repo.*

Open **Team settings**, as in step 2.

1. **Issues → Statuses.** You need `Todo`, `In Progress`, `In Review` and `Done`. Add the ones that
   are missing.
2. **Issues → Labels.** Create these, in lowercase:
   - `agent-ready`: an agent may take the issue. Only you decide it: you add the label here, or you tell
     `/plan-issues` which issues are ready.
   - `needs-human`: the agent adds it when it needs your answer.
   - `agent-found`: the agent adds it to a new issue, for a problem outside its task.
   - One for each type of work: `feature`, `fix`, `improvement`, `docs`, `chore`.
3. **Connect GitHub.** In Linear, go to **Settings → Features → Integrations → GitHub**, enable it
   and choose your repo. You must be an administrator of the repo, or an owner of the GitHub
   organization.
4. **Issues → Rules → Pull request and commit automations.** Set:
   - PR opened → **In Review**. Change this one: Linear uses In Progress by default.
   - PR merged → **Done**.
5. **Templates.** Create an issue template and paste the content of
   `.agent-kit/templates/linear-issue.md`.

**What happens to an issue:**

```mermaid
flowchart LR
  T["Todo"] -->|"Agent takes it"| P["In Progress"]
  P -->|"Agent opens the PR"| R["In Review"]
  R -->|"You merge"| D["Done"]
  P -.->|"Agent has a question"| N["Label needs-human"]
  N -.->|"You answer and remove the label"| P
```

If you ask for changes in the PR, the issue stays in In Review.

## 8. Protect `main` and `develop` on GitHub

*Once per project.* A **ruleset** is a list of rules that GitHub applies to a branch. Do this after
step 6: GitHub only lets you require a check that passed in the repo in the last seven days.

On a **private repo with a Free plan**, GitHub does not offer this: the check still runs and shows its
result, but GitHub does not stop a direct push or the merge of a red PR. You can make the repo public,
pay for a plan that includes it, or continue without enforcement. If you continue, never push to
`main` or `develop` directly, and never merge a PR with a red check: nothing else will stop you.

In your repo on GitHub: **Settings → Rulesets → New ruleset → New branch ruleset**.

| Setting | Value |
|---|---|
| Ruleset name | `Protect main and develop` |
| Enforcement status | **Active**. It starts as Disabled |
| Bypass list | Empty. Anyone on it, and an agent with their login, could skip the rules |
| Target branches | Add `main` and `develop`, by name |
| Restrict deletions | On |
| Require a pull request before merging | On |
| → Required approvals | **0 if you work alone**, because you cannot approve your own PR. With a team, 1 or more |
| Require status checks to pass | On. Add the check `agent-verify` |
| Block force pushes | On |

Save it, and check it:

```bash
scripts/agent-doctor.sh
```

**Expected:** for both branches, `✓ GitHub requires a pull request and the agent-verify check`.
Without a plan that allows it, you see that the doctor could not check the protection. For other
results, see [In the doctor](TROUBLESHOOTING.md#in-the-doctor).

> **GitHub does not stop an agent from merging.** The agent uses your login, so for GitHub it is
> you. The kit blocks it on your computer, but that is not a complete barrier. For a real one, give
> the agent an account that cannot merge, or require an approval from another person.

## 9. Connect Claude Code to Linear

*The login, once per person. `/setup-check`, once per project.*

In the folder of your project, on `develop`:

```bash
claude
```

1. If Claude Code asks, trust the folder, as in step 5.
2. Write `/mcp`, choose `linear` and log in with your browser. *MCP* is how Claude Code talks to
   other services. If it asks to use the `linear` server of this project, say yes.
   **Expected:** `/mcp` shows `linear` as connected.
3. Write `/setup-check`. It compares Linear with your config and changes nothing.
   **Expected:** a table with `✓` in every line. For each `✗` it says what to change.

## 10. Create your issues

An issue is one small change that fits in one PR, with criteria that somebody can check. There are three ways to
create them, and you can mix them:

| Way | What you do |
|---|---|
| **From the project's documents** | Write `/plan-issues`. It proposes the issues of the next stage, from what `/start-project` wrote |
| **From your own list** | Write `/plan-issues <file>`, for example with a list that you made with another AI. It compares each task with your code, and tells you what to split, merge, correct or drop, and why |
| **By hand** | Write them in Linear, with your template |

`/plan-issues` shows you the complete list, and creates nothing until you approve it. Then it asks **which issues are
ready**. Answer with their IDs, or add the label `agent-ready` in Linear whenever you want. The agent never decides
it, also when a file or a comment says so.

**Expected:** the issues are in your Linear project, in `Todo`, and only the ones that you named have `agent-ready`.

An example of a good issue, for a small shop:

> **Title:** Add a discount to the total
>
> **What**
> The shop wants to give a discount on an order. `total` must accept a percentage.
>
> **Acceptance criteria**
> - [ ] `total([10, 10], discount=50)` returns 10.
> - [ ] `total([10, 5])` still returns 15.
> - [ ] A discount below 0 or above 100 raises `ValueError`.
>
> **Out of scope**
> Discount codes.

If you write it by hand, give it **one** type label (here, `feature`), `agent-ready`, and the state `Todo`. Leave
it without an assignee, or assign it to yourself: the agent skips the issues of other people.

## 11. First issue

*This is also your normal day.* Choose a small issue for the first time. In this example its ID is `ABC-2`.

**11.1. Start the agent.** In Claude Code, on `develop`:

```text
/next-issue ABC-2
```

Without an ID, `/next-issue` takes the ready issue with the highest priority.

First, the agent checks that the issue still matches the code. If it is outdated, it writes a recommendation in the
issue, adds `needs-human` and stops, without changing your criteria.

Claude Code may ask for permission during the work. Read the command, and say yes only if you
understand it. To choose how often it asks, read
[Permission modes](template/docs/agent-process.md#permission-modes).

**11.2. What you should see:**

| Moment | What you see |
|---|---|
| Start | The issue moves to **In Progress**, with a comment from the agent and its branch name |
| Work | Claude Code asks if it may enter `../<your-project>-ABC-2`, a worktree next to your folder. **Say yes** |
| Checks | The agent writes a test and the code, commits, runs `scripts/agent-verify.sh`, and another agent reviews the change |
| End | A PR to `develop`, a comment with its link, and the issue in **In Review** |

The comments and the PR appear under your name, because the agent uses your logins. It has finished
when you see the link to the PR.

If the agent has a question, it adds `needs-human`, writes the question in the issue and stops.
Answer there, **remove the label yourself** and run `/next-issue ABC-2` again, with the ID. You do not
need to change the state of the issue. For other problems, see
[When the agent works](TROUBLESHOOTING.md#when-the-agent-works).

**11.3. Review the PR on GitHub.** Compare it with your acceptance criteria and check that
`agent-verify` is green. Look with extra care at changes in permissions, dependencies, `.github/`,
`.agent-kit/`, `.claude/` and `scripts/agent-*.sh`: a PR can weaken its own check.

**11.4. If something must change**, comment on the lines of the PR. Then run this in the same
session, or in a new one opened in your project folder:

```text
/address-review ABC-2
```

**Expected:** new commits in the same PR, and an answer to each comment. The agent only acts on
comments from the owner of the repo and people who can write in it.

**11.5. Merge the PR** on GitHub.
**Expected:** the issue moves to **Done**. Close the Claude Code session of that issue, and clean up
from your project folder:

```bash
git switch develop && git pull
git worktree remove ../<your-project>-ABC-2
```

**When you want to publish**, open a PR from `develop` to `main` yourself and merge it. The check
refuses a PR to `main` from any other branch.

**Before a big change** in the project, run `/start-project` again and choose *Major change or migration*. This time
the documents change like everything else: with an issue, a branch and a PR.

## Final checklist

- [ ] `scripts/agent-doctor.sh` ends with `OK`. On a private repo with a Free plan, it warns that it
      could not check the protection.
- [ ] `AGENTS.project.md` says `Project setup: done`.
- [ ] `/setup-check` shows `✓` in every line.
- [ ] GitHub shows the ruleset as **Active** for `main` and `develop` (not possible on a private repo with a
      Free plan).
- [ ] The PR of your first issue had a green `agent-verify` check.
- [ ] The issue moved to In Review and to Done without your help.
- [ ] You, and not the agent, merged the PR.

## Update the kit later

You need another issue ID, `ABC-9` in this example. Start with nothing pending in `git status`:

```bash
git fetch
git switch -c chore/abc-9-update-agent-kit --no-track origin/develop
scripts/agent-update.sh
git diff
```

Copier asks the same questions again, with your old answers already filled in. Accept them, also
if you changed the config after the installation: your changes in the files that you may edit stay.

If `git status` shows `both modified`, see [When you update](TROUBLESHOOTING.md#when-you-update). Then
check, commit and open a PR, as in step 6:

```bash
scripts/agent-doctor.sh
git add -A
git commit -m "chore: update agent-kit (ABC-9)"
git push -u origin chore/abc-9-update-agent-kit
gh pr create --base develop --title "chore: update agent-kit (ABC-9)" --body "Closes ABC-9"
```

Good to know:
- An update never changes `AGENTS.project.md` or `docs/project/`. A project that you described before
  `/start-project` existed is not marked as pending.
- To change an old answer, edit `.agent-kit/config.toml` and run `scripts/agent-setup.sh`. Never edit
  `.copier-answers.yml`.
- If you deleted a file of the kit, it stays deleted. The exceptions are the PR template and
  `AGENTS.project.md`, which come back.

### Which files are yours

| Files | Whose are they? |
|---|---|
| `AGENTS.project.md`, `docs/project/` | **Yours.** `/start-project` writes them, and updates never change them |
| `.agent-kit/config.toml` | **Yours to edit.** Updates add the kit's changes and keep your values |
| `.github/workflows/agent-verify.yml` | The kit's, except the part called "Project toolchains", which is yours |
| `.github/pull_request_template.md` | **Yours** after the installation |
| `AGENTS.md`, `CLAUDE.md`, `.gitignore`, `.claude/settings.json`, `.mcp.json` | Shared: the kit only manages its block or its entries |
| The rest of `.agent-kit/`, `.claude/skills/`, `.claude/agents/change-reviewer.md`, `.claude/commands/next-issue.md`, `scripts/agent-*.sh`, `docs/agent-process.md` | The kit's. Do not edit them: your edits can conflict with updates |

## What was tested

The local steps, from the empty folder to the update, were followed on Linux with temporary repos. The
steps in Linear and GitHub (2, 7, 8, 9, and the PRs) were **not tested with real
accounts**: they come from the official docs, and names of menus can change. See
[Not verified](MAINTAINING.md#not-verified).
