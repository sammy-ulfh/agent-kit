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
  subgraph You1["You"]
    P["Describe the project, once"] --> A["Approve the issues and say which are ready"]
  end
  subgraph Agent["The agent"]
    B["Takes the issue and makes its own branch"] --> C["Writes the tests and the code"]
    C --> D["Runs the checks"]
    D --> E["Asks another agent to review it"]
    E --> F["Opens the PR to develop"]
  end
  subgraph You2["You"]
    G["Review the PR"] --> H["Merge"]
  end
  A --> B
  F --> G
  G -.->|"Ask for changes"| C
```

- **You** explain the project, approve the issues and say which ones are ready, review the PR and merge it.
- **The agent helps you before the work too**: it interviews you about the project and proposes the issues, but it
  creates nothing without your approval.
- **The agent** does the work in between: one issue, one branch, one PR. It works in its own folder, so
  it does not touch your open files.
- **If the agent is not sure**, it does not guess. It writes a question in the issue and stops until you
  answer.
- **The agent never merges** and never publishes to `main`. It may only propose changes to `develop`,
  the branch where work is collected.

## What you get

- **A guided start**: `/start-project` prepares a new project, an existing one or a big change. It looks at the code,
  asks only what is missing and writes it down for the agents.
- **Help to plan**: `/plan-issues` turns those documents, your own list or a conversation into small issues, and
  checks them against your code.
- **One command to work**: `/next-issue` takes a task from the beginning to a PR.
- **One command to answer your review**: `/address-review` corrects each point and replies to it.
- **Limits for the agent**: a guard checks its actions before they run. It blocks some, and asks you
  about others.
- **The same checks everywhere**: your tests and the security scanners run with one command, on your
  computer and on GitHub.
- **PRs that are easy to review**: each one lists the acceptance criteria with their evidence, and the
  real results of the checks.
- **One place for the settings**: names, branches, commands and protected files are in one file.
- **Easy installation and updates**: it keeps the content of the files you already have, and an update
  keeps your changes.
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

## A normal day

1. **Create the issues**: run `/plan-issues`, or write them in Linear with what you want and how to know that it
   is done. Say which ones are ready: that is the label `agent-ready`.
2. **Run `/next-issue`** in Claude Code. The agent checks that the issue is still valid and works on it, and the issue moves to *In Review* when the PR is
   ready.
3. **Review the PR** on GitHub.
4. **If something must change**, comment on the PR and run `/address-review ABC-42`, with the ID of your
   issue.
5. **Merge the PR.** The issue moves to *Done*.

## What it does not do

- **It does not replace your review.** The scanners and the reviewer can miss problems. For example, no
  scanner knows which user owns each record, so none can tell that a user sees the data of another.
- **It does not make code completely secure.**
- **Its guard is not a complete barrier.** It reads the text of a command, so it cannot see what a script
  does inside. Some harmless commands are blocked too.
- **GitHub does not stop the agent from merging.** The agent uses your login, so for GitHub it is you.
  Only the kit, on your computer, prevents it. For a real barrier, give the agent an account that
  cannot merge, or require the approval of another person.
- **On a private repo with a Free GitHub plan, GitHub does not enforce the rules.** The checks run, but
  they do not stop a merge.
- **A PR can change its own checks.** Review changes to the setup files with special care.
- **Some data leaves your computer.** The dependency scanner sends names and versions to osv.dev.
- **It does not decide your product.** It recommends, points out contradictions and proposes issues, but you
  confirm what is written, approve the issues and say which ones are ready.
- **"Ready" is an instruction, not a lock.** The agent is told to add that label only when you name the issue. Nothing
  in Linear or in the guard prevents it.

**Not verified yet:**
- The current version was tested with a real agent in small temporary projects, but with a simulated Linear,
  GitHub and user. It has not run with the real services from start to finish.
- It was only run on Linux. macOS is prepared but not tested.
- There are optional files for Codex and Antigravity, two other agents. They were not tested with
  either.

The details are in [MAINTAINING.md](MAINTAINING.md#not-verified) and in
[How we work with agents](template/docs/agent-process.md).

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
| [AGENTS.md](AGENTS.md), [CLAUDE.md](CLAUDE.md) | Rules for agents that change the kit. They are not copied to your project |

## Acknowledgements

This project started from the work of a friend, @InakiGonzalez, who created the original base of
the agent setup. Thank you for building it and for giving me such a good place to start.

From that base, I expanded and improved it: I organized the workflow, worked on the security, the
reviews and the tests, and turned it into one repo that can be reused in any project.
