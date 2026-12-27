# A project that already has code

Read this in step 1 of `start-project`, before the interview. Everything here only looks: show what you
found first, and change nothing until step 5.

## Look for
| What | How |
|---|---|
| Rules for agents and people | `AGENTS.md` and `CLAUDE.md` outside the agent-kit block, `.cursor/rules`, `.github/copilot-instructions.md`, `CONTRIBUTING.md`, and any document about branches, commits, reviews or releases |
| PR and issue templates | `.github/`. If the project's PR template was kept, compare it with what `linear-issue-workflow` step 8 writes: criteria with evidence, verification, review, security |
| Environment | Only the examples (`.env.example`): the names a new worktree needs. Never the real file |
| Lockfiles | The doctor warns when a folder has several |
| Known vulnerabilities | The audit of the package manager, such as `npm audit`: it only reads, and sends the names of the packages to its registry. Report how many, in which packages, and which have a compatible fix. How to solve them: `secure-change`, `references/dependencies.md` |

## Old rules
Classify **each rule** of those files. Never leave two rules active that contradict each other.

| Class | When | What to propose |
|---|---|---|
| **Keep and move** | It is about this project: architecture, style, tests, data | Move it to `AGENTS.project.md`, or link its document |
| **Replaced by the kit** | The kit already says it, or does it in another way: branches, commits, review, merge, verification | Delete it, and name the rule that replaces it |
| **Conflict** | It contradicts the kit, and the person may want it: another language, squash merges, no PRs | Ask. The rules in "What a project can change" of `AGENTS.md` decide if it can win |

Put the table in the summary of step 5: rule, file, class, proposal. After the confirmation, edit the old
files outside the agent-kit block, so that each rule is in one place.

## JavaScript: one package manager
1. Find the one that the project really uses: `packageManager` in `package.json`, the commands in CI and the README, and
   the lockfile that changed last (`git log -1 --format=%cs -- <lockfile>`). If they disagree, ask.
2. You never delete a lockfile. Give the person the exact command for the others, with its folder, such as
   `cd <folder> && git rm yarn.lock`, and wait.
3. `install` uses the lockfile and never changes it: `npm ci`, `pnpm install --frozen-lockfile`,
   `yarn install --immutable` (Yarn 1: `--frozen-lockfile`) or `bun install --frozen-lockfile`.
4. CI needs the same manager and version. GitHub's runners and `actions/setup-node` bring npm; for another one, propose
   its setup step too.
5. If a folder has its own lockfile, `install` needs a command for that folder.
