# Set up agent-kit

Follow the steps in order. At the end, an agent will have finished one small issue in your repo.
To learn what the kit is and see the path in one diagram, read the [README](README.md#how-it-works).

## The whole path

| Step | How often |
|---|---|
| [1. Tools and accounts](#1-tools-and-accounts) | Once per person, on each computer |
| [2. Prepare Linear](#2-prepare-linear) | Statuses, labels and template: once per Linear team. Linear project: once per project |
| [3. Prepare your repo](#3-prepare-your-repo) | Once per project |
| [4. Connect Linear to GitHub](#4-connect-linear-to-github) | Once per project. The automations, once per Linear team. Your own account, once per person |
| [5. Install the kit](#5-install-the-kit) | Once per project |
| [6. Start the project](#6-start-the-project) | Once per project, and again before a big change. The login in Linear, once per person |
| [7. Merge the installation](#7-merge-the-installation-into-develop) | Once per project |
| [8. Protect the branches](#8-protect-main-and-develop-on-github) | Once per project |
| [9. Create your issues](#9-create-your-issues) | Once per stage of the project |
| [10. First issue](#10-first-issue) | Every day, once per issue |

**A second project in the same Linear team:** do 2.2 and 2.6, and then steps 3 to 10. In step 4, only add the new repo.

**A teammate who joins later:** do step 1, clone the repo, run `scripts/agent-setup.sh` on `develop`, and do 4.2 and 6.2.

**How to read a step.** *Why* says what it is for. *You should see* tells you that it worked: if you see something
else, stop there and look in [Troubleshooting](TROUBLESHOOTING.md). **Not verified** marks a name on the screen that
the official docs do not confirm: look for something similar.

### Words used here

- **Issue**: a task, written in Linear. Its ID looks like `ABC-42`. `ABC` is only an example: it is the key of your
  Linear **team**, not of the project, and 2.1 says where to find it.
- **Status**: where an issue is, such as `Todo` or `Done`.
- **Label**: a small tag on an issue.
- **PR** (pull request): a proposal to merge a branch, which you can review on GitHub.
- **CI**: the checks that GitHub runs on its own servers for each PR.
- **Worktree**: a second folder for the same repo, with another branch open in it.
- **Scanner**: a program that looks for known problems, such as passwords in the code.

### Replace these placeholders

Text between `<` and `>` is for you to replace, including the `<` and `>`.

| Placeholder | What to write | Example |
|---|---|---|
| `<your-user>` | Your GitHub user or organization | `ana-dev` |
| `<your-project>` | The name of your repo and its folder | `my-shop` |
| `<branch>` | The name of the branch, as the PR shows it | `feature/abc-2-email-login` |
| `<id-in-lowercase>` | The ID of the issue, in a **branch** name | `abc-1` |
| `<ID-IN-CAPITALS>` | The same ID, in a **commit** or a **PR** | `ABC-1` |

The examples use `ABC` as the key of the Linear team. **You do not have to replace it in any document**: you write your key
once, in a question of the installer (5.2). Only in what you type yourself, use the real ID of your issue.

## 1. Tools and accounts

*Once per person, on each computer.*

You need Linux or macOS. The kit was only run on Linux so far. On Windows, try WSL (Linux inside Windows); this was
not tested.

### 1.1. Accounts

**Why:** the agent works with your accounts.

1. **GitHub**: create an account at [github.com](https://github.com), with any plan. GitHub only *enforces* the rules of
   step 8 if your repo is public, or if you have a Pro, Team or Enterprise Cloud plan.
2. **Linear**: create an account at [linear.app](https://linear.app). If you use the workspace of your company, you need
   permission to change the settings of a team and to connect GitHub. On the Free plan, everybody has it.
3. **Claude**: you need a plan that includes Claude Code. The free plan does not.
4. If the page of agent-kit on GitHub is private, ask its owner for access.

**You should see:** you can log in to the three websites and open the page of agent-kit.

### 1.2. Programs

**Why:** each one does a part of the work, and older versions can fail.

1. Run each command in the column "Check it".
2. If the program is missing or older than the minimum, install it.

| Program | Minimum | Check it | How to get it |
|---|---|---|---|
| Git | 2.36 | `git --version` | [git-scm.com](https://git-scm.com/downloads) |
| Python | 3.11 | `python3 --version` | [python.org](https://www.python.org/downloads/) |
| GitHub CLI (`gh`): GitHub from the terminal | A recent one | `gh --version` | [cli.github.com](https://cli.github.com/) |
| Copier: copies the kit and updates it later | 9.4 | `copier --version` | `pipx install copier`. If you do not have `pipx`, [install it first](https://pipx.pypa.io/stable/). With `uv`: `uv tool install copier` |
| Claude Code: the agent | 2.1.295 | `claude --version` | [Installation](https://code.claude.com/docs/en/setup). To update: `claude update` |

You also need the tools of your own project, such as Node.

**You should see:** the five commands print a version that is not older than the minimum.

### 1.3. Your name in Git

**Why:** Git writes it in every commit, and refuses to commit without it.

1. Run `git config user.name` and then `git config user.email`.
2. If one prints nothing, set it:

   ```bash
   git config --global user.name "<your name>"
   git config --global user.email "<your email>"
   ```

**You should see:** the two commands of point 1 print your name and your email.

### 1.4. Log in to GitHub from the terminal

**Why:** the agent pushes branches and opens PRs with this login.

1. Run `gh auth login` and answer:

   | Question | Answer |
   |---|---|
   | Where do you use GitHub? | GitHub.com |
   | What is your preferred protocol for Git operations on this host? | **HTTPS** |
   | Authenticate Git with your GitHub credentials? | **Yes** |
   | How would you like to authenticate GitHub CLI? | Login with a web browser |

2. Copy the code that it shows, and follow the steps in the browser.
3. Run `gh auth setup-git`, so that Git uses the same login.
4. Run `gh auth status`.

**You should see:** the last command says that you are logged in.

### 1.5. Log in to Claude Code

**Why:** it needs your Claude account to work.

1. Run `claude` in any folder.
2. Follow the steps in the browser.
3. Write `/exit` to close it.

**You should see:** after the login, Claude Code shows a place to write a message.

## 2. Prepare Linear

The agent looks for exact names in Linear, so create them before you install the kit. If you cannot see one of these
settings, see [When you prepare Linear and GitHub](TROUBLESHOOTING.md#when-you-prepare-linear-and-github).

### 2.1. Choose the team and find its key

*Once per Linear team.* **Why:** every issue belongs to a team, and its key is the first part of every issue ID.

1. Open [Linear](https://linear.app). A new workspace already has one team with the same name, and you can use it.
2. If you want another team: open **Settings**, go down to **Your teams** in the sidebar, click **+** (*Join or create a
   team*), and create it.
3. Put the mouse over the team name in the sidebar, click `···` and choose **Team settings**. You use this page in many
   of the next steps.
4. Click **General** and look for the **team identifier**. That is the team key. All the projects of the team share it.
5. Write it down.

**You should see:** a short key with only capitals and digits, such as `ABC`. Its issues are called `ABC-1`, `ABC-2`...

### 2.2. Create the Linear project

*Once per project.* **Why:** the agent only takes issues from this project, and ignores the rest of the team.

1. In the sidebar, open the **Projects** page of your team.
2. Click **+**.
3. Write a name, for example `My Shop`, choose any project status, and create it.
4. Write down the name, with the same capitals and spaces.

If you already have a Linear project for this work, use it.

**You should see:** the project in the **Projects** page of your team.

### 2.3. Check the statuses

*Once per Linear team.* **Why:** the agent finds and moves issues by the exact name of their status.

1. In **Team settings**, open **Issues → Statuses**. Linear shows the statuses in groups that always have the same order.
2. Compare the list with this table. These four must exist:

   | Status, exactly like this | Group | What it means | Who moves the issue here |
   |---|---|---|---|
   | `Todo` | Unstarted | The issue is written, and nobody works on it yet | You, or `/plan-issues` when it creates the issue |
   | `In Progress` | Started | The agent works on it | The agent |
   | `In Review` | Started | The PR is open and waits for you | The connection of step 4 |
   | `Done` | Completed | You merged the PR | The connection of step 4. The agent, only if you ask it because the connection failed |

3. **If one is missing**, and it is often `In Review`: click the **+** button of its group (**Not verified**: the docs
   only say "the + button"), write the name and save it. Drag `In Review` below `In Progress`.
4. **If one has another name**, such as `To Do`: click `···` next to it, choose **Edit**, correct the name and save it.
5. Leave the others, such as `Backlog` and `Canceled`. The agent takes no issues from them.

**You should see:** the four names, written exactly like in the table.

If your team needs another name, see [If you use other names](#if-you-use-other-names).

### 2.4. Create the labels

*Once per Linear team.* **Why:** one group of labels says what type of work it is, and the other says if the agent may
work.

1. In **Team settings**, open **Issues → Labels**.
2. Look at the labels that you already have. The page can also say `N labels inherited from workspace`: open them, because
   your team already has those too.
3. If a label has the same meaning as one of the tables below, such as `Bug` or `Feature`, click on its name and change
   it: `Bug` to `fix`, and `Feature` to `feature`. **If it is inherited, it changes for all the teams**: check first which
   teams use it. If another one does, leave it and create yours.
   A new workspace can already have `Feature` or `Improvement`. If another team uses it and Linear refuses `feature` because
   the name exists, create a label with another lowercase name, such as `feat` or `improve`, and use it in place of the
   original one in `types`, as [this table](#if-you-use-other-names) says. Do not write `Feature` there: the config only
   accepts lowercase.
4. Create the labels that are missing from the two tables, **one at a time, in lowercase**: click **New label**, write the
   name, choose any color and save it. If Linear says that the name already exists in the workspace, your team already
   inherits it: do not create it again.
5. If you find one of these names in a shared workspace, look at two more things:
   - **It is inside a label group.** In a group, an issue can normally have only one of its labels. The type labels can
     share a group, because each issue needs only one. The control labels cannot be in the same group as the type labels,
     or together in one: move them out if only your team uses the group. If other teams use it, agree with them first.
     `/setup-check` tells you in step 6 if the agent finds the names.
   - **Its description talks about another team.** The agent goes by the name, so it works. Correct the description if only
     your team uses the label. If not, leave it.

**Type labels.** Every issue needs **exactly one**, and it decides the branch name:

| Label | Use it for | Branch the agent creates |
|---|---|---|
| `feature` | Something new | `feature/abc-42-email-login` |
| `fix` | Correcting an error | `fix/abc-43-duplicate-payment` |
| `improvement` | Making something existing better | `improvement/abc-44-faster-search` |
| `docs` | Documentation only | `docs/abc-45-setup-guide` |
| `chore` | Maintenance and configuration | `chore/abc-46-update-dependencies` |

**You only choose the label. The agent creates the branch by itself**, with a name like this:

```text
feature / abc-42 - email-login
   │        │          │
   │        │          └─ short description: 2 to 6 words in lowercase, with "-" between them
   │        └─ issue ID, in lowercase
   └─ type: the type label of the issue
```

The complete name is `feature/abc-42-email-login`. For the same issue, the commit and the PR have this title:

| Where | Example |
|---|---|
| Commit | `feat: add email login (ABC-42)` |
| PR title | `feat: add email login (ABC-42)` |

- The first word of a commit comes from another list, so a `feature` issue has `feat` commits. The agent chooses it. If
  you commit yourself, use one of these: `feat`, `fix`, `docs`, `refactor`, `test`, `perf`, `build`, `ci`, `chore`, `style`
  or `revert`.
- The kit does not let the agent create a branch or open a PR with another format. It also refuses a commit
  with another format, also from you.
- Linear suggests a branch name in each issue. **It is not used**: do not copy it.

**Control labels.** They say if the agent may work on an issue:

| Label | Who adds it | When | Who removes it |
|---|---|---|---|
| `agent-ready` | **You**, in Linear. Or `/plan-issues`, only on the issues that you name | When the issue is clear and an agent may take it | Nobody has to. Remove it if you change your mind before the agent starts |
| `needs-human` | The agent | When it stops because it needs your answer | **You**, after you answer. The agent never removes it |
| `agent-found` | The agent | When it finds a problem outside its task and creates a new issue for it | Nobody: it stays, to show where the issue came from. The agent does not work on that issue until you decide it |

**You should see:** eight labels, between the ones of the team and the inherited ones: `feature`, `fix`, `improvement`,
`docs`, `chore`, `agent-ready`, `needs-human` and `agent-found`, or the names that you chose in their place.

#### If you use other names

The names above work without changes. If your team must use others, write them in `.agent-kit/config.toml`. That file
arrives in step 5, and 5.2 reminds you.

| What you changed | Where to write it |
|---|---|
| A status | `[linear.states]`. The keys are `todo`, `in_progress`, `in_review` and `done`: change only the text between quotes. For example, `in_progress = "Doing"` |
| A type label | The list `types` in `[branches]`. Only lowercase letters and digits: no spaces, no `-` |
| A control label | `[linear.labels]`. The keys are `ready`, `needs_human` and `found`. Better keep the original names: the documents of the kit use them |

After you change the file, run `scripts/agent-setup.sh`. To see the names that the agent uses, run
`python3 .agent-kit/hooks/kitconfig.py show`.

### 2.5. Create the issue template

*Once per Linear team.* **Why:** the agent needs to know what to do and how to check it. The template reminds you.

1. In **Team settings**, open **Templates** and create a new template for **issues** (**Not verified**: the docs do not
   give the name of the button). Choose a standard one, not a form.
2. Name it `Agent issue`.
3. The page has two descriptions. The upper one describes the template and is optional. Paste this in the **lower box**,
   `Add description...`, under `Issue title`:

   ```markdown
   ## What
   The problem or feature, in one short paragraph.

   ## Acceptance criteria
   - [ ] Something that a test, a command or a person can check.
   - [ ] Another one.

   ## Abuse case
   Only if it touches permissions, data, files or money: what must nobody be able to do? If not, delete this part.

   ## Out of scope
   What not to touch.

   ## Notes
   Optional: files, links, screenshots.

   Blocked by: none
   ```

4. Under **Default properties**, the status starts as `Backlog`: **change it to `Todo`**, or the agent does not see the
   issues. Choose also the project of 2.2. If the team has more than one
   project, leave the project empty and choose it in each issue. **Do not add `agent-ready`**: you decide it for each issue.
5. Save it.

**`Blocked by`** says which other issue must be finished first: the number is the ID of that issue, not of this one. In the
template, leave `none`. An example ID that somebody forgets there can be a real issue of your team.

**You should see:** `Agent issue` in the list of templates. When you create an issue in this team, you can choose it with
**Template**, next to the team name.

**A filled example**, for a small shop:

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
> **Abuse case**
> Nobody can pay less than 0 with a discount above 100.
>
> **Out of scope**
> Discount codes.
>
> **Properties:** status `Todo`, project `My Shop`, labels `feature` and `agent-ready`, without an assignee.

**Two related issues.** `ABC-7` cannot start before `ABC-6` is done:

| Issue | Its last line |
|---|---|
| `ABC-6`: Add a discount to the total | `Blocked by: none` |
| `ABC-7`: Show the discount in the cart | `Blocked by: ABC-6` |

### 2.6. Create the issue for the installation

*Once per project.* **Why:** every change has an issue, also the installation of the kit. You need its ID in step 5.

1. In Linear, press `C` or click the icon to create an issue.
2. Choose your team, and write the title `Install agent-kit`. This one needs no description.
3. Choose the status `Todo`, the project of 2.2 and the label `chore`. Do not add `agent-ready`: you do this one yourself.
4. Create it, and write down its ID.

**You should see:** the issue in your project, with an ID. The examples below use `ABC-1`. **You** create this issue: the
agent stops if it does not exist.

## 3. Prepare your repo

*Once per project.* **Why:** the kit uses two permanent branches, and both must be on GitHub:
- `develop`: every work branch starts here, and every PR from an agent goes here.
- `main`: what you publish. Only a person opens and merges the PR from `develop` to `main`.

Choose **A** or **B**.

### A. New project

You only need an idea: `/start-project` helps you define it in step 6.

1. Decide if the repo is private or public. If you have a Free plan and want GitHub to enforce the rules of step 8, write
   `--public` in place of `--private` in the next commands. Everybody can read a public repo.
2. Go to the folder where you keep your projects, and run:

   ```bash
   mkdir <your-project> && cd <your-project>
   git init -b main
   echo "# <your-project>" > README.md
   git add -A && git commit -m "Start the project"
   gh repo create <your-user>/<your-project> --private --source=. --remote=origin --push
   git switch -c develop
   git push -u origin develop
   ```

**You should see:** `git branch -r` shows `origin/develop` and `origin/main`.

### B. Existing project

Also for a major change or migration.

1. Go to your repo and check that there is nothing pending:

   ```bash
   cd <your-project>
   git status
   ```

   **You should see:** `nothing to commit, working tree clean`. If not, commit or stash your changes.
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

   **You should see:** `git branch -r` shows `origin/develop` and `origin/main`.
4. Run the commands that check your code, such as `npm test`, if you have them. They should pass **before**
   you install the kit, because it runs them on every commit. If one fails, correct it first, or leave it out in step 6.

   **You should see:** they end without errors.

## 4. Connect Linear to GitHub

*Linear moves the issues by itself when it can see your PRs.*

### 4.1. Give Linear access to your repo

*Once per project.* **Why:** without it, Linear does not know that a PR was opened or merged. You must be an
administrator of the repo or, for all the repos of an organization, an owner of that organization on GitHub.

1. In Linear, open **Settings → Features → Integrations → GitHub**.
2. Click **Enable**. GitHub opens in your browser.
3. Choose your GitHub user or organization.
4. Choose **Only select repositories**, and select `<your-project>`.
5. Click **Install**, and log in to GitHub if it asks.

If GitHub was already connected, you only need to add this repo: on GitHub, open the settings of the installed Linear app
and select it there (**Not verified**: look in your GitHub settings, in **Applications**).

Linear can also offer access to the code, to show the changes inside Linear. The kit does not need it.

**You should see:** your GitHub user or organization in **Connected organizations**, on the GitHub page of Linear.

**If it fails:** see [When you prepare Linear and GitHub](TROUBLESHOOTING.md#when-you-prepare-linear-and-github).

### 4.2. Connect your own GitHub account

*Once per person.* **Why:** Linear then shows your PRs and comments under your name.

1. In Linear, open **Settings → Connected accounts**.
2. Connect GitHub, if it is not connected yet.

**You should see:** your GitHub user in that page.

### 4.3. Set the automations

*Once per Linear team.* **Why:** Linear moves the issue when something happens in its PR, so nobody has to.

1. Open **Team settings → Issues → Rules → Pull request and commit automations**.
2. Set each line as in this table. The names can be a little different on your screen **(Not verified)**:

   | When this happens | Set it to | What it does to the issue |
   |---|---|---|
   | A draft PR is opened | No action | Nothing. The agent does not open drafts |
   | A PR is opened | **`In Review`** | It moves to `In Review`. **Change this one:** Linear starts with `In Progress` |
   | A review is requested, or there is review activity | No action | Nothing: it stays in `In Review` while you review |
   | A PR is ready for merge | No action | Nothing: you decide when to merge |
   | A PR or commit is merged | **`Done`** | It moves to `Done`. Linear starts with this value |

3. Do not add rules for one branch only. If there is already one for `develop`, delete it: it is used in place of these
   values.
4. Leave the other GitHub settings of Linear as they are. The kit does not need **GitHub Issues** sync or the option to
   link commits.

**You should see:** `In Review` for an opened PR and `Done` for a merged one.

What happens to an issue, from beginning to end:

```mermaid
flowchart LR
  T["Todo"] -->|"Agent takes it"| P["In Progress"]
  P -->|"Agent opens the PR"| R["In Review"]
  R -->|"You merge"| D["Done"]
  T -.->|"Issue outdated or incomplete"| N["Label needs-human"]
  P -.->|"Agent has a question"| N
  N -.->|"You answer, remove the label and run /next-issue again"| P
```

If you ask for changes in the PR, the issue stays in `In Review`.

### 4.4. Check that Linear is ready

Do not continue until every line is true. If you decided to [use other names](#if-you-use-other-names), read yours in
place of these:

- [ ] I wrote down the team key (`ABC`), the exact name of the project (`My Shop`) and the ID of the installation issue
      (`ABC-1`).
- [ ] The team has the statuses `Todo`, `In Progress`, `In Review` and `Done`.
- [ ] The team has the five type labels and the three control labels, in lowercase.
- [ ] The template `Agent issue` exists, without `agent-ready`.
- [ ] Linear can see my repo on GitHub, and my own account is connected.
- [ ] An opened PR moves the issue to `In Review`, and a merged one to `Done`.

Step 7 tests the connection with a real PR, and `/start-project` compares the names with your config in step 6.

## 5. Install the kit

*Once per project.* **Why:** this copies the files of the kit into your repo, on a branch that you can review.

### 5.1. Create the branch

1. Go to the folder of your project.
2. Run `git switch develop`.
3. Create the branch, with the ID of your installation issue **in lowercase**, such as `chore/abc-1-install-agent-kit`:

   ```bash
   git switch -c chore/<id-in-lowercase>-install-agent-kit
   ```

**You should see:** `Switched to a new branch`. For normal issues the agent creates the branch. You only do it for the
installation and the updates of the kit.

### 5.2. Copy the kit

1. Run:

   ```bash
   copier copy --trust --vcs-ref main https://github.com/sammy-ulfh/agent-kit.git .
   ```

   - The `.` at the end is part of the command: it means "in this folder".
   - `--trust` lets the kit run its setup script after the copy. Only use it with a source you trust.
   - `--vcs-ref main` installs the latest version. The kit has no numbered versions.
   - Always use the GitHub address, not a folder on your computer. Copier saves it, and your teammates need it to
     update.
2. Answer the questions:

   | Question | What to answer | Example |
   |---|---|---|
   | Project name | Any name you like. It only appears in the kit's files | `My Shop` |
   | Linear team key | The key of 2.1, in capitals. This is the only place where you write it | `ABC` |
   | Linear project | The **exact** name of 2.2, because the agent searches with it: the title in the **Projects** page of your team. The installer proposes your first answer: press Enter if they are the same | `My Shop` |
   | Codex and Antigravity? | **`No`, if you work with Claude Code.** They are files for two other agents, not tested with either, and [you can add them later](#update-the-kit-later) | `No` |

3. If Copier asks to overwrite one of your files, say **no** to keep yours. In files such as `AGENTS.md` or
   `.gitignore`, the kit only adds its part and keeps the rest.
4. If it says that the project already has Git hooks, [connect them](TROUBLESHOOTING.md#when-you-install). The kit does
   not replace yours.
5. **Only if you used other names in Linear**, write them now in `.agent-kit/config.toml`, as
   [this table](#if-you-use-other-names) says, and run `scripts/agent-setup.sh`. Step 6 compares them with Linear.
6. **Do not commit yet.** Step 6 adds more files to the same commit.

**You should see:** a list of created files, and then `agent-kit installed. Next, ...`. Then:
- `git status` shows the new files, such as `.agent-kit/` and `AGENTS.md`. `git diff` does **not** show them, only the
  changes in files that you already had. In a new project it can be empty.
- If you run `scripts/agent-doctor.sh` now, it shows no `✗`. Under `Expected at this point of the setup`, these lines are
  normal:

  | The line says | Solved in |
  |---|---|
  | `no [commands].verify configured` | Step 6 |
  | `the project setup is pending` | Step 6 |
  | `GitHub shows no ruleset`, for `develop` and for `main` | Step 8 |
  | `scanner ... is not installed here`, four times | 7.2, optional |

  On a private repo with a Free plan, a `!` can say that it could not check the rules. It also warns with `!` if a folder
  has several lockfiles: step 6 helps you.

**If it fails:** see [When you install](TROUBLESHOOTING.md#when-you-install).

## 6. Start the project

*Once per project, and again before a big change.* **Why:** the agents need to know what your project is. In a
conversation, `/start-project` finds it out and writes it down. It never writes application code.

If you skip this step, the setup stays as *pending*: agents propose `/start-project` before other work, and
`/next-issue` does not start.

### 6.1. Open Claude Code

**Prepare this, if you have it.** Nothing is required:
- what the project does, for whom, and what comes next;
- what must never break, and which data is sensitive;
- how to install and test the project;
- a file with your notes or plan, without passwords or personal data. Give its path in the conversation. Keep it outside
  the repo if you do not want to commit it.

**Language:** the agent talks to you in the language that you write in, and stores everything in English: documents,
commits, PRs and issues. If it uses another one, write `Speak to me in <language>`. Tell it also which language the texts
of your application use: that is a different thing, and 6.4 asks for it.

1. In the folder of your project, on the same branch as step 5, run `claude`.
2. If it asks whether you **trust the folder**, say yes. Until you do, it ignores the permissions that the kit gives to
   the agent.
3. If it asks about the `linear` server of this project, say yes.

Do not close this session: 6.2 to 6.6 happen in it.

**You should see:** a place to write a message.

### 6.2. Connect it to Linear

*Once per person.* **Why:** the agent reads and changes the issues with your Linear account, and `/start-project` starts
by checking your team, your project and the installation issue. Claude Code talks to other services through *MCP*, and
the kit already added the address of Linear.

1. In the same session, write `/mcp`.
2. Choose `linear`, choose the option to authenticate, and log in with your browser.
3. On the page of Linear, **choose only the team of this project**, not all of them: the agent does not need the others.
   Do **not** choose read-only access, because the agent must change issues. This limits the agent by **team**, not by
   project: it can see the other projects of that team. It does not cover the data of the workspace either, such as the
   shared labels.
4. Go back to the terminal.
5. **Was `linear` already connected, with access to more teams?** In `/mcp`, choose it, clear the authentication, log in
   again and choose only the team of this project.
6. Does the list have another Linear, such as `claude.ai Linear`? That is the connector of your Claude account, and it can
   reach more teams than you chose here. Choose it in `/mcp` and disable it: this turns it off only in this project.
7. In every case, confirm it. Ask the agent: `List the Linear teams that you can see`.

**You should see:** `/mcp` shows `linear` as connected, and the agent lists only the team of this project.

**If it fails:** see [When you prepare Linear and GitHub](TROUBLESHOOTING.md#when-you-prepare-linear-and-github).

### 6.3. Choose how you start

1. In the same session, write `/start-project`.
2. Read the problems that it finds first, such as a missing label, an old rule that contradicts the kit or a dependency
   with a known vulnerability. It says who solves each one.

The agent recommends one of these, and you decide:

| Mode | When | Example | What happens |
|---|---|---|---|
| **New project** | You have an idea, and little or no code | An empty repo, and the idea of an app to book tables | You define it together: the problem, the first version, the data, the stack, the cost and the risks |
| **Continue a project** | You have code, and it goes on in the same direction | A shop that works, and now needs discounts | It reads the repo first, and asks only what the code cannot answer |
| **Major change or migration** | Something large will change: the stack, the data or what the product is | A free website that becomes a paid product with accounts | It reads the repo, and also your file with the plan, if you have one. It shows the contradictions with the code and prepares a plan in small stages |

**You should see:** questions about your project.

### 6.4. Answer the questions

1. Answer a few at a time. The agent recommends answers.
2. If you do not know something, say **"I don't know yet"**: it stays as an open question.
3. Say in which language your application shows its texts, and if the existing code and comments keep theirs. The
   documents, commits, PRs and issues are always in English.

It also checks what you say about PRs, branches and issues, and tells you if something is different.

If the repo is public, it asks you before it writes prices or strategy.

**You should see:** the questions stop when it knows enough, and it proposes commands.

### 6.5. Approve the commands

**Why:** the kit runs these commands to check every change.

1. Read the commands that it proposes to install and check your project.
2. Say yes to the ones that are correct. It only runs those, and saves the ones that work.

In JavaScript projects, it recommends a package manager for a new project, and keeps the one of an existing project.

Without code there is nothing to test, so it proposes a provisional check. The first issue that `/plan-issues` creates
replaces it with a real one. If GitHub
needs a tool to run the commands, such as Node, it also proposes that change.

**You should see:** the result of each command.

### 6.6. Confirm the summary

1. Read the summary of what it will write. It writes nothing before you confirm. If you had rules for agents or a process
   document, it says what happens to each rule: it stays, the kit replaces it, or you decide.
2. Correct what is wrong, and confirm.
3. Claude Code asks for permission to edit files of the setup. Say yes if they are the ones in the summary.

**You should see:** `git status -uall`, in another terminal, shows these files together with the ones of the kit:

| File | What it has |
|---|---|
| `AGENTS.project.md` | A short description that agents read in every session. Its first lines say `Project setup: done`, with the mode and the date |
| `docs/project/overview.md` | The product, the scope, the decisions with their reasons, and the open questions |
| `docs/project/change-plan.md` | Only for a major change: the plan and its stages |
| `.agent-kit/config.toml` | Your commands, in `install` and `verify` |

**If it fails:** see
[When you start the project or create issues](TROUBLESHOOTING.md#when-you-start-the-project-or-create-issues).

### 6.7. Read the files

**Why:** every agent will trust them.

1. Read the files of the table, and correct what is wrong.
2. If there are files that agents must never change, list them in `[paths]` of `.agent-kit/config.toml`, for example
   `protected = ["db/migrations/**"]`.

**You should see:** `python3 .agent-kit/hooks/kitconfig.py show` prints your team key, project, statuses, labels and
commands.

## 7. Merge the installation into `develop`

*Once per project.* **Why:** agents start from `develop` on GitHub, so the kit must be there before the first issue.

**Who does it?** Choose one:
- **The agent.** At the end of `/start-project`, say that it delivers the installation. It does 7.1, 7.3 and 7.4 for you,
  after another agent reviews the files, and stops before the merge. You check both automations and do 7.5.
- **You.** Write `/exit` to close Claude Code, and follow the steps.

### 7.1. Check the setup

1. Run `scripts/agent-setup.sh`. It connects the kit to your repo.
2. Run `scripts/agent-doctor.sh`. It only looks and reports: `✓` is fine, `!` is a warning and `✗` is something to fix.

**You should see:** no `✗`. At the end, under `Expected at this point of the setup`, are the lines that a later step
solves: the rules of `develop` and `main` (step 8) and the scanners (7.2, optional). On a private repo with a Free plan,
a `!` says that it could not check the rules.

**If it fails:** if it says that no `verify` command is configured, go back to 6.5. For any other line, see
[In the doctor](TROUBLESHOOTING.md#in-the-doctor).

### 7.2. Optional: install the security scanners

*Once per person, on each computer.* **Why:** GitHub always runs them. With them here too, you see their findings before
you push.

1. Run `python3 .agent-kit/hooks/scanners.py install`.

**You should see:** four lines with `✓`. The scanners go to `~/.cache/agent-kit/`, not to your repo.

### 7.3. Commit and push

**Why:** this commit has the kit and the documents of step 6 together, so both reach `develop` in the same PR.

1. Run these commands. The ID goes **in capitals in the commit** and **in lowercase in the branch**. The kit refuses a
   message in another form:

   ```bash
   git add -A
   git commit -m "chore: install agent-kit (<ID-IN-CAPITALS>)"
   git push -u origin chore/<id-in-lowercase>-install-agent-kit
   ```

**You should see:** the commit runs your checks and shows `✓ Verification passed for the project's commands`.

**If it fails:** see [When you commit or push](TROUBLESHOOTING.md#when-you-commit-or-push).

### 7.4. Open the PR

**Why:** GitHub runs the checks for the first time, and Linear shows if the connection of step 4 works.

1. Run this, with the ID **in capitals** in both places:

   ```bash
   gh pr create --base develop --title "chore: install agent-kit (<ID-IN-CAPITALS>)" --body "Closes <ID-IN-CAPITALS>"
   gh pr view --web
   ```

2. Wait on the page that opens until the check `agent-verify` ends.
3. If it is red, open its details, correct the problem on the same branch, and commit and push again. In an existing
   project this is normal the first time, because it also finds old problems: a dependency with a known vulnerability,
   or a workflow with insecure settings.

**You should see:** `agent-verify` in green.

**Test the first automation:** look at `ABC-1` in Linear. It must be in `In Review`, and nobody moved it by hand.
**If it did not move in a few minutes, stop here and do not merge.** Correct the
[connection](TROUBLESHOOTING.md#when-you-prepare-linear-and-github), close the PR and open it again.

**If the check fails:** see [In the `agent-verify` check](TROUBLESHOOTING.md#in-the-agent-verify-check).

### 7.5. Merge it

1. On the page of the PR, click **Merge pull request** and then **Confirm merge**.
2. Update your computer:

   ```bash
   git switch develop && git pull
   ```
3. GitHub now shows **Delete branch**. It is safe here, because `develop` already has the work. To delete the one on your
   computer too: `git branch -d chore/<id-in-lowercase>-install-agent-kit`. **Never delete `develop` or `main`.**

**You should see:** `ls scripts` shows the `agent-*.sh` files.

**Test the second automation:** `ABC-1` must move to `Done` by itself. **If it does not, stop here**: correct the
automations of [4.3](#43-set-the-automations) before the next issue, because every issue depends on them. Then move this
one by hand, or ask the agent to do it: it checks first that the PR is really merged.

`main` gets the kit later, with your first PR from `develop` to `main` ([10.6](#106-publish)).

## 8. Protect `main` and `develop` on GitHub

*Once per project.* **Why:** without these rules, GitHub lets anyone with access push directly or merge a red PR. A
**ruleset** is a list of rules that GitHub applies to a branch.

**Do you have a private repo with a Free plan?** Then GitHub does not offer this: the check still runs and shows its
result, but it stops nothing. You can make the repo public, pay for a plan that includes it, or go to step 9 without it.
If you do that, never push to `main` or `develop` directly, and never merge a PR with a red check: nothing else will stop
you.

**Do this step after step 7, not before:** GitHub only lets you require a check that passed in the repo in the last seven
days, so `agent-verify` must have run once.

Choose **A** or **B**. They create the same rules.

### A. With one command

It creates a ruleset from your config: your protected branches, and the real name of the check. **You** run it, not the
agent, and you must be an administrator of the repo.

1. Read what it will create:

   ```bash
   python3 .agent-kit/hooks/kitconfig.py ruleset
   ```

2. Create it, one time only:

   ```bash
   python3 .agent-kit/hooks/kitconfig.py ruleset | gh api --method POST 'repos/{owner}/{repo}/rulesets' --input -
   ```

   Write `{owner}/{repo}` as it is: `gh` replaces it.
3. With a team, open the ruleset on GitHub and set **Required approvals** to 1 or more. The command uses 0.

**If it fails:** an error 403 usually means that your plan does not include rulesets for this repo, or that you are not an
administrator.

### B. With the menus

1. Open your repo on GitHub and click **Settings**.
2. In the left sidebar, under "Code, planning, and automation", click **Rulesets**, and then **Rulesets** again.
3. Click **New ruleset → New branch ruleset**.
4. Fill in this:

   | Setting | Value |
   |---|---|
   | Ruleset name | `Protect main and develop` |
   | Enforcement status | **Active**. It starts as Disabled |
   | Bypass list | Empty. Anyone on it, and an agent with their login, could skip the rules |
   | Target branches | Click **Add a target**, choose to include by pattern **(Not verified)** and write `main`. Do it again with `develop` |
   | Restrict deletions | On |
   | Require a pull request before merging | On |
   | → Required approvals | **0 if you work alone**, because you cannot approve your own PR. With a team, 1 or more |
   | Require status checks to pass | On |
   | → Status checks | Write `agent-verify`, choose it and click **+** to add it |
   | → Require branches to be up to date before merging | Off is enough if you merge one PR at a time. With On, you must update a PR when another one is merged first |
   | Block force pushes | On |

5. Leave the rest as it is, and click **Create**.

### Check the rules

In your project, run `scripts/agent-doctor.sh`.

**You should see:** four `✓` for each branch, one per rule, and each one ends with `is on, also for you`. Without a plan
that allows it, you see that the doctor could not check the protection.

**If it fails:** see [In the doctor](TROUBLESHOOTING.md#in-the-doctor). If you cannot find `agent-verify`, see
[When you prepare Linear and GitHub](TROUBLESHOOTING.md#when-you-prepare-linear-and-github).

### Optional rules

None is necessary. Each one protects something more, and costs something:

| Rule | What you get | What it costs |
|---|---|---|
| Required approvals: 1 or more | Another person reads each PR. It also stops an agent with your login from merging alone | You cannot approve your own PR, so it blocks you if you work alone |
| Dismiss stale pull request approvals when new commits are pushed | Nobody merges changes that came after the approval | You approve again after each correction |
| Require approval of the most recent reviewable push | The last person who pushed cannot be the only one who approves | It needs two people |
| Require conversation resolution before merging | No comment is forgotten | You close each thread by hand: the agent answers them, but never resolves them |
| Require branches to be up to date before merging | The check runs on the final result | After each merge, the other PRs must be updated and checked again |
| Require signed commits | Each commit has a verified author | You must configure the signature first, also for the agent, or nothing can be merged |

**Do not turn on "Require linear history"**: it refuses merge commits, and the kit uses them to update branches and to
publish `develop` to `main`.

These rules do not stop an agent that uses your login from merging a green PR. See
[What really protects you](README.md#what-really-protects-you).

## 9. Create your issues

*Once per stage: a group of related issues, normally up to 10.* **Why:** the agent works on one issue at a time. A good
issue is one small change that fits in one PR, with criteria that somebody can check.

### 9.1. Write them

Choose one way. You can mix them:

| Way | What you do |
|---|---|
| **From the project's documents** | Write `/plan-issues`. It proposes the issues of the next stage, from what `/start-project` wrote. Use this one also if you gave your plan to `/start-project`: the documents have the corrected version |
| **From a file made elsewhere** | Write `/plan-issues <file>`, for example with a list from another AI. It compares each task with your code, and tells you what to split, merge, correct or drop, and why |
| **In conversation** | Write `/plan-issues` and a topic, such as `/plan-issues discount codes`. It asks what it needs to know |
| **Directly in Linear** | Write them yourself, as below |

**With `/plan-issues`:** write it in Claude Code, in a session on `develop`. Read the
complete list that it shows, correct it, and approve it. It must create nothing until you do.

**Directly in Linear**, for each issue:

1. Create an issue in your team and choose the template `Agent issue`. There is
   [a filled example](#25-create-the-issue-template) in 2.5.
2. Write the title, what you want and the acceptance criteria. Delete the parts that you do not use.
3. Check that it has the project of 2.2 and the status `Todo`. In `Backlog`, the agent does not see it.
4. Add **one** [type label](#24-create-the-labels). For a bug, it is `fix`.
5. Leave it without an assignee, or assign it to yourself: the agent skips the issues of other people.

**You should see:** the issues in your Linear project, in `Todo`, each one with one type label.

**If it fails:** see
[When you start the project or create issues](TROUBLESHOOTING.md#when-you-start-the-project-or-create-issues).

### 9.2. Say which ones are ready

**Why:** `agent-ready` is your permission. **Only you decide it**, when the issue is clear and has no open questions.

1. After `/plan-issues` creates the issues, it asks which ones are ready. Name them, and it adds the label only to those.
2. For any other issue, or later, add `agent-ready` yourself in Linear.

**You should see:** `agent-ready` only on the issues that you chose.

## 10. First issue

*Every day, once per issue.* In this example, the ID of the issue is `ABC-2`. Which one do you choose the first time?
- **New project without code:** the first one of `/plan-issues`, because it creates the minimum project with a real check.
- **Project with code:** a small one.

### 10.1. Start the agent

1. If Claude Code is still open, write `/exit`, so that the issue starts in a clean session.
2. In the folder of your project, on `develop`, run `claude`.
3. Write `/next-issue ABC-2`, with the ID in capitals.
4. If Claude Code asks for permission during the work, read the command, and say yes only if you understand it. To
   choose how often it asks, read "Permission modes" in `docs/agent-process.md`, in your project.

Without an ID, `/next-issue` takes the issue with `agent-ready` that has the highest priority. With an ID, it takes
that one, also without the label: naming it is your approval.

**You should see**, in this order:

| Moment | What you see |
|---|---|
| Start | The issue moves to `In Progress`, with a comment from the agent and its branch name |
| Work | Claude Code asks if it may enter `../<your-project>-ABC-2`, a worktree next to your folder. **Say yes** |
| Checks | The agent writes a test and the code, commits, runs `scripts/agent-verify.sh`, and another agent reviews the change |
| End | A PR to `develop`, a comment with its link, and the issue in `In Review` |

The comments and the PR appear under your name, because the agent uses your logins. It has finished
when you see the link to the PR.

### 10.2. If the agent stops

The issue has the label `needs-human` and a comment with the reason: the agent has a question, or the issue is outdated
or incomplete.

1. Answer in a comment, or correct the issue.
2. **Remove the label `needs-human` yourself.**
3. Run `/next-issue ABC-2` again, with the ID. You do not need to change the status of the issue.

**You should see:** the agent continues. For other problems, see
[When the agent works](TROUBLESHOOTING.md#when-the-agent-works).

### 10.3. Review the PR

**Why:** the agent and the scanners can miss problems. You decide what enters your code.

1. Open the link of the PR.
2. Check that `agent-verify` is green.
3. Compare the change with your acceptance criteria.
4. Look with extra care at changes in permissions, dependencies, `.github/`, `.agent-kit/`, `.claude/` and
   `scripts/agent-*.sh`: a PR can weaken its own check.

**You should see:** a table in the PR with each acceptance criterion and its evidence.

### 10.4. If something must change

1. In the PR on GitHub, click **Files changed**, put the mouse over a line, click **+**, write your comment and click
   **Start a review**.
2. When you have written all your comments, **submit the review**. Until you do, nobody else can see your comments, and
   neither can the agent. The PR has your login, and GitHub does not let you use **Approve** or **Request changes** on your
   own PR: choose **Comment** and submit it. With a comment, nothing starts by itself: point 3 calls the agent.
3. In the same session, or in a new one opened in your project folder, write `/address-review ABC-2`.

**You should see:** new commits in the same PR, and an answer to each comment. The agent only acts on
comments from the owner of the repo and people who can write in it.

### 10.5. Merge the PR

1. On GitHub, click **Merge pull request** and then **Confirm merge**. The agent must not do it.
2. Close the Claude Code session of that issue with `/exit`.
3. In your project folder, update `develop` and delete the worktree. Its folder ends with the ID **in capitals**:

   ```bash
   git switch develop && git pull
   git worktree remove ../<your-project>-ABC-2
   ```
4. On GitHub, you can click **Delete branch**: it is safe for the branch of an issue that is merged. Then delete the one on
   your computer, with the name that the PR shows: `git branch -d <branch>`. If you merged with squash, Git says that it is
   `not fully merged`: check that the PR is merged, and use `-D`. **Never delete `develop` or `main`.**

**You should see:** the issue in `Done`, and your folder without the worktree next to it.

### 10.6. Publish

*When you want to publish.* **Why:** `main` has what you publish, and only a person changes it. The check refuses a PR to
`main` from any other branch, so urgent fixes go through `develop` too.

1. Open the PR from `develop` to `main`:

   ```bash
   gh pr create --base main --head develop --title "Publish develop" --body "Changes ready to publish"
   gh pr view develop --web
   ```

2. Wait until `agent-verify` is green.
3. Open the menu next to the merge button, choose **Create a merge commit**, and then click **Merge pull request** and
   **Confirm merge**. **Never use squash or rebase for this PR**: later PRs from `develop` to `main` would have conflicts
   or repeat changes.
4. **Do not click "Delete branch"**: `develop` is permanent.

**You should see:** the PR as merged, and both `develop` and `main` in the list of branches on GitHub.

**If it fails:** see [In the `agent-verify` check](TROUBLESHOOTING.md#in-the-agent-verify-check).

### When to run the commands again

- **`/plan-issues`**: when the issues of a stage are finished, or when you have new ideas. It does not repeat the issues
  that already exist.
- **`/start-project`**: before a large change in the stack, the data or what the product is. This time the documents
  change with an issue, a branch and a PR: give it the ID of an issue, or let it create one. Merge that PR, and then
  run `/plan-issues`. For small changes you do not need it: the agent corrects the documents in the PR of each issue.

## Final checklist

- [ ] `scripts/agent-doctor.sh` ends with `OK`. On a private repo with a Free plan, it warns that it
      could not check the protection.
- [ ] `AGENTS.project.md` says `Project setup: done`.
- [ ] `/setup-check` shows `✓` in every line. Run it again now: it changes nothing.
- [ ] GitHub shows the ruleset as **Active** for `main` and `develop` (not possible on a private repo with a
      Free plan).
- [ ] The PR of your first issue had a green `agent-verify` check.
- [ ] The issue moved to `In Review` and to `Done` without your help.
- [ ] You, and not the agent, merged the PR.

## Update the kit later

### How an update works

[Copier](https://copier.readthedocs.io/en/stable/updating/) is the program that copies the kit into your project and
remembers where it came from. **Changes in the kit are not sent to your project.** Your project asks for them when
somebody runs the update, so publishing a new version of the kit changes nothing by itself.

```mermaid
flowchart LR
  O["The kit as it was when you installed or last updated it"] --> C["Copier compares"]
  N["The kit as it is now"] --> C
  Y["What your project changed"] --> C
  C -->|"Different lines"| K["Both changes stay"]
  C -->|"The same lines"| G["Git conflict: you decide"]
```

- **What it remembers.** `.copier-answers.yml` keeps the address of the kit, your answers and the exact commit that was
  installed. Copier writes it: nobody edits it, because the next update would compare with the wrong thing.
- **Your changes.** The diagram is for the files that Copier writes. A few files, such as `AGENTS.md`, have other rules:
  see [Which files are yours](#which-files-are-yours).
- **When to update.** When a change is useful for this project: you do not need every one. Security fixes are different:
  they should reach all your projects. The kit does not notify you, so look at
  [its latest commits](https://github.com/sammy-ulfh/agent-kit/commits/main).

### Run the update

**Create the issue before the branch**, with the label `chore`, as in 2.6:
its number goes in the branch, the commit and the PR. As in step 7, the ID goes in lowercase in the branch, and in capitals
in the commit and the PR. **Never use the ID of another issue**: the PR would close it.

Start with nothing pending in `git status`:

```bash
git fetch
git switch -c chore/<id-in-lowercase>-update-agent-kit --no-track origin/develop
scripts/agent-update.sh
git status
git diff
```

`git status` also shows the new files, which `git diff` leaves out.

If the branch has another number, rename it before you push: `git branch -m chore/<id-in-lowercase>-update-agent-kit`.

Copier asks the same questions again, with your old answers already filled in. Accept them, also
if you changed the config after the installation: your changes in the files that you may edit stay.

If `git status` shows `both modified`, see [When you update](TROUBLESHOOTING.md#when-you-update). Then
check, commit and open a PR, as in step 7:

```bash
scripts/agent-doctor.sh
git add -A
git commit -m "chore: update agent-kit (<ID-IN-CAPITALS>)"
git push -u origin chore/<id-in-lowercase>-update-agent-kit
gh pr create --base develop --title "chore: update agent-kit (<ID-IN-CAPITALS>)" --body "Closes <ID-IN-CAPITALS>"
```

After the update, close the Claude Code sessions that are open in this project with `/exit`, and open them again: they keep
the old instructions.

Good to know:
- An update never changes `AGENTS.project.md` or `docs/project/`. A project that you described before
  `/start-project` existed is not marked as pending.
- To change an old answer, edit `.agent-kit/config.toml` and run `scripts/agent-setup.sh`.
- To add the files for Codex and Antigravity later, run `scripts/agent-update.sh` as above and answer `Yes` to that
  question.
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
| The rest of `.agent-kit/` (with [its license](README.md#license)), `.claude/skills/`, `.claude/agents/change-reviewer.md`, `.claude/commands/next-issue.md`, `scripts/agent-*.sh`, `docs/agent-process.md` | The kit's. Do not edit them: your edits can conflict with updates |

## What was tested

**Confirmed with real services, on Linux:** the installation in an existing project, an update without conflicts, the four
scanners, the `agent-verify` check, limiting the Linear login to one team (6.2), and the issue moving to `In Review` and
`Done`. `/start-project` also ran for a major change in an existing project, in the version before the last changes to this
guide.

**Not verified:** `/next-issue`, `/plan-issues` and `/address-review` in full, the GitHub ruleset (8), macOS and other
agents. The menus of Linear and GitHub come from the official docs, read on 2026-12-27, and the reviews on
GitHub also from what a person saw in a first real installation. In the real Linear, only these names were seen: `New label`, `N labels inherited from workspace`, the two descriptions of the template and
`Default properties`. They can change. The details are in [Not verified](MAINTAINING.md#not-verified).
