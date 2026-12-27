# Working on agent-kit

agent-kit is a [Copier](https://copier.readthedocs.io) template that sets up a Git repo for coding agents. These are
the rules for changing the kit itself. They are not installed in projects.

- **`template/` is what gets installed.** Its files run in other people's repos. `copier.yml` has the questions of the
  installer. The rest of this repo stays here.
- Before you change something, read [MAINTAINING.md](MAINTAINING.md): how it is built, the technical decisions and the
  known limits. If your change makes a document wrong, correct it in the same commit.

## Rules
- **English only**, in everything that is stored: code, comments, tests, docs and commits.
- **Secure and simple code.** Follow [readable-code.md](template/.agent-kit/readable-code.md) and the section "Secure
  and readable code" of [AGENTS.common.md](template/.agent-kit/AGENTS.common.md). For a sensitive change, use the
  [secure-change](template/.claude/skills/secure-change/SKILL.md) skill. The other rules of `AGENTS.common.md`, such as
  Linear issues and worktrees, are for installed projects.
- **The guard grows only because of a real failure**, never for an imagined case. See
  [Change it and test it](MAINTAINING.md#change-it-and-test-it).
- Never weaken a check to make a test pass, and say what you could not verify.

## Tests
```bash
python3 -m unittest discover -s tests   # unit tests
tests/e2e.sh                            # end to end: uses the committed HEAD, so commit first
tests/e2e.sh update                     # only one scenario
```
Each fix needs a test that fails without it.

## Branches
- There are two permanent branches: `develop` and `main`. Start your branch from `develop`, and never work on either of
  them directly.
- `develop` is tested in a real project with `--vcs-ref develop` before it goes to `main`. See
  [Change it and test it](MAINTAINING.md#change-it-and-test-it).
- **Merging into `main` publishes the kit**: every install and every update takes its latest commit. Do not merge, push,
  tag or rewrite history unless a person asks you to.
