# agent-kit

agent-kit is a setup that you add to a Git repo so that a coding agent (Claude Code) can take a task
from Linear (a web app to organize tasks) and turn it into a tested pull request. It is for developers and small teams who want
help from an agent, but want to decide what gets built and what gets merged.

**To install it, go to [SETUP.md](SETUP.md).**

## The problem

A coding agent can write code quickly. Without clear limits, it can also work on the wrong thing, push
to the wrong branch, say that something works without testing it, or write code that nobody
understands.

agent-kit gives the agent one fixed way of working, with checks on the way and a person at both ends.

## How it works

A *pull request* (PR) is a proposal to change the code, which you can review before you accept it. An
*issue* is a task in Linear.

```mermaid
flowchart TD
  I["Install the kit"] --> S["/start-project: describe the project"]
  S -->|"Merge the PR. The first time, also protect the branches on GitHub"| P["/plan-issues: create the issues of this stage"]
  P --> A["You say which issues are ready"]
  A --> N["/next-issue: the agent does one issue and opens a PR"]
  N --> R["You review the PR"]
  R -->|"It is fine"| M["You merge it"]
  R -.->|"Ask for changes"| C["/address-review: the agent corrects the PR"]
  C -.-> R
  M -->|"Next issue"| N
  M -.->|"Next stage"| P
  M -.->|"Before a big change"| S
```

You write the commands in Claude Code:

| Command | What it is for | When |
|---|---|---|
| `/start-project` | It looks at your repo, asks what is missing and writes down what the project is, for the agents | **Once**, and again before a big change |
| `/setup-check` | It checks your computer, GitHub and Linear, and says which Linear connection the agent uses. It changes nothing | **Once**, at the end of the setup. `/start-project` also uses it |
| `/plan-issues` | It turns those documents, your own list or a conversation into small issues, and compares them with your code | **Once per stage**: a group of related issues, normally up to 10 |
| `/next-issue` | It takes the next ready issue, or the one that you name, checks that it is still valid, and works on it until there is a PR | **Every day**, once per issue |
| `/address-review ABC-42` | It corrects or answers each comment of your review. `ABC-42` is the ID of the issue | **When you ask for changes** in a PR |

**Language.** The agent talks to you in the language that you write in, or in the one that you ask for (`Speak to me in
<language>`), and stores everything in English. The texts of your application can use another one: tell `/start-project`.

**Not everything is a skill.** These commands are *skills*: texts that tell the agent how to work. An agent can misread a
text, so other parts enforce the rules: the guard, the Git hooks and the check on GitHub. See
[What really protects you](#what-really-protects-you).

- **The type label of the issue** decides the name of the branch: see [the table of labels](SETUP.md#24-create-the-labels).
- **You** decide: you confirm what is written about the project, approve the issues, say which ones are ready (the
  label `agent-ready`), review the PR and merge it.
- **The agent** does the work in between: one issue, one branch, one PR. It writes tests and code, runs the checks and
  asks another agent for a review. It works in its own folder, so it does not touch your open files.
- **If the agent is not sure**, it does not guess. It writes a question in the issue, adds the
  label `needs-human` and stops until you answer.
- **The agent must not merge** or publish to `main`. It may only propose changes to `develop`,
  the branch where work is collected.

The kit works for a new project, for one that you want to continue, and for a major change or migration. SETUP has
[an example of each](SETUP.md#63-choose-how-you-start).

## What you get

- **A guided way of working**, from the idea to the merge, with the commands above.
- **Limits for the agent**: a guard checks its actions before they run. It blocks some, and asks you
  about others.
- **The same checks everywhere**: your tests and the security scanners run with one command, on your
  computer and on GitHub.
- **PRs that are easy to review**: each one lists the acceptance criteria with their evidence, and the
  real results of the checks.
- **One place for the settings**: names, branches, commands and protected files are in one file.
- **Easy installation and updates**: it keeps the content of the files you already have, and an update
  keeps your changes. A new version of the kit reaches your project only when you run the update: see
  [how an update works](SETUP.md#how-an-update-works).
- **A health check**: one command tells you what is missing in your setup.

### The instruction files in your project

`AGENTS.md` has the rules for every agent: the kit manages one marked block in it, and what you write outside that
block stays. `AGENTS.project.md` is yours: it describes your project in a few lines, `/start-project` writes it with you, and
updates never change it. The details are in `docs/project/`. `CLAUDE.md` is
the file that Claude Code reads: it only imports the other two, so normally nobody edits it.

## How it keeps code safe and easy to understand

No single check is enough, so there are several:

```mermaid
flowchart LR
  R["Rules for the agent"] --> T["Tests and scanners"]
  T --> V["Independent review"]
  V --> G["Check on GitHub"]
  G --> P["Your approval"]
```

- **Rules.** The agent reads short rules about security and simple code before it writes. For
  sensitive changes, such as permissions or file uploads, it also follows a list of risks and writes tests
  that try to abuse the new code.
- **Tests and scanners.** A *scanner* is a program that looks for known problems. Three can stop a
  change: they look for passwords in the code, dependencies with known vulnerabilities, and insecure
  GitHub workflows (the files that tell GitHub what to run). A fourth only gives advice about the code.
- **Independent review.** Another agent, which did not write the code and cannot edit it, looks for
  bugs, security problems and code that is hard to follow.
- **Check on GitHub.** All the checks run again on GitHub. You can make them required before a merge.
- **Your approval.** You read the PR and decide.

### What really protects you

| Protection | Examples | Its limit |
|---|---|---|
| **Blocked on your computer**, by the guard and the Git hooks (checks that Git runs before each commit) | The agent cannot push to `main` or `develop`, merge a PR, push or open a PR before the checks pass, read `.env` files, delete a lockfile by its name, or delete in Linear | The guard reads the text of a command, so it cannot see what a script does inside. It also blocks some harmless commands |
| **Asked first**, by the guard | Changes to the setup files, deleting folders, or approving a PR through Linear | You decide: read before you say yes |
| **Only an instruction** to the agent | Create no issue without your approval, add `agent-ready` only to the issues you name, get the independent review, stop when in doubt | Nothing prevents a mistake: look at the result |
| **Depends on GitHub** | No merge without a PR and a green check | Only if you [create the rules](SETUP.md#8-protect-main-and-develop-on-github). A private repo with a Free plan cannot have them |
| **Depends on you** | Your review, and the merge | The agent uses your login, so GitHub does not stop it from merging. For a real barrier, give it an account that cannot merge, or require the approval of another person |

The complete list is in [How we work with agents](template/docs/agent-process.md.jinja), in "What the kit enforces on your machine".

## Which agents it supports

**Only Claude Code is tested.** Your tests, the scanners, the Git hooks and the check on GitHub do not depend on the agent:
they work the same with any of them, and also when you write the code.

| Agent | What it can use | What it loses |
|---|---|---|
| **Claude Code** | Everything | — |
| **Codex** (optional files, not tested) | `AGENTS.md`, the skills, the Linear connection and the guard | The independent reviewer and the list of allowed commands. The guard cannot ask you: what it would ask, it blocks |
| **Antigravity** (optional files, not tested) | `AGENTS.md`, the skills, the Linear connection, and the guard for commands and files | The same reviewer and list. The guard does not check what it does in Linear |
| **GitHub Copilot in VS Code, or its CLI** (not tested) | `AGENTS.md` and the skills. Both can read the Linear connection of `.mcp.json` | The independent reviewer and the list of allowed commands. They can read hooks in the format of Claude Code, but **the guard was not tested there**: do not count on it |
| **GitHub Copilot cloud agent** (not tested) | `AGENTS.md` and the skills. It works on GitHub's servers, on a PR | The same, and the guard: it only runs hooks from `.github/hooks/`, which the kit does not have. Also Linear: it does not accept this type of login |
| **Another agent** | `AGENTS.md`, if it reads that file. It can also read the skills as normal text | The guard, the reviewer, the commands and the Linear connection: nothing stops an action before it runs |

For Copilot, this comes from its official docs, read on 2026-12-27:
[instructions](https://docs.github.com/en/copilot/reference/custom-instructions-support),
[skills](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills),
[hooks](https://docs.github.com/en/copilot/reference/hooks-reference), Linear connection in
[VS Code](https://code.visualstudio.com/docs/agents/reference/mcp-configuration), the
[CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers) and the
[cloud agent](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/cloud-agent/extend-cloud-agent-with-mcp).

## What it does not do

- **It does not replace your review.** The scanners and the reviewer can miss problems. For example, no
  scanner knows which user owns each record, so none can tell that a user sees the data of another.
- **It does not make code completely secure.**
- **A PR can change its own checks.** Review changes to the setup files with special care.
- **Some data leaves your computer.** The dependency scanner sends names and versions to osv.dev.
- **It does not decide your product.** It recommends and points out contradictions, but you decide.

**Not verified yet:**
- `/next-issue`, `/plan-issues` and `/address-review` have not run in full with the real Linear and GitHub. The
  installation, an update without conflicts, the scanners, the check on GitHub and the connection with Linear have, and
  `/start-project` ran in the version before the last changes to the guide.
- The rules that protect the branches on GitHub (the ruleset) were not created on the real GitHub.
- It was only run on Linux. macOS is prepared but not tested.
- The optional files for Codex and Antigravity were not tested with either, and the kit was not tested with GitHub Copilot.

The details are in [MAINTAINING.md](MAINTAINING.md#not-verified).

## Start here

**[SETUP.md](SETUP.md)** takes you from nothing to your first finished issue.

| In this repo | What it is |
|---|---|
| [SETUP.md](SETUP.md) | How to install it, use it for the first time and update it |
| [TROUBLESHOOTING.md](TROUBLESHOOTING.md) | What to do when something fails |
| [template/](template/) | What gets copied to your project |
| [copier.yml](copier.yml) | The questions that the installer asks |
| [tests/](tests/) | The tests of the kit. They are not copied to your project |
| [MAINTAINING.md](MAINTAINING.md) | For people who change the kit: how it is built, how to test it and its known limits |
| [LICENSE](LICENSE) | The license of the kit |
| [AGENTS.md](AGENTS.md), [CLAUDE.md](CLAUDE.md) | Rules for agents that change the kit. They are not copied to your project |

## License

agent-kit has the [MIT license](LICENSE). You are free to use it, change it and share it, also commercially, as long as
the copyright and license notice stays in the copies of the kit. When you install the kit, the notice goes with it, in
`.agent-kit/LICENSE`.

The license covers the files of the kit, not your own code. The installer never creates or changes the `LICENSE` of your
project.

**If agent-kit helps you, please give it a visible credit**, for example in your README. You can copy this line:

```markdown
Built with the help of [agent-kit](https://github.com/sammy-ulfh/agent-kit), by [sammy-ulfh](https://github.com/sammy-ulfh) and [InakiGonzalez](https://github.com/InakiGonzalez)
```

This is a kind request, not a condition of the license.

## Acknowledgements

This project started from the work of a friend, [InakiGonzalez](https://github.com/InakiGonzalez), who created the
original base of the agent setup. Thank you for building it and for giving me such a good place to start.

From that base, I expanded and improved it: I organized the workflow, worked on the security, the
reviews and the tests, and turned it into one repo that can be reused in any project.
