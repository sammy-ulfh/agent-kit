#!/usr/bin/env bash
# End-to-end tests for agent-kit. Everything happens in a throwaway directory.
#   tests/e2e.sh                     run all scenarios, in parallel (they share nothing)
#   tests/e2e.sh update delivery     run only these
# Scenarios: hooks, install, answers, existing, update, delivery, workflow, scanners.
# Needs: git, python3 >= 3.11, Copier (default: `uvx --from copier copier`; override with COPIER=...)
# and, for `scanners`, network access.
set -uo pipefail

KIT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COPIER="${COPIER:-uvx --from copier copier}"
ROOT="$(mktemp -d "${TMPDIR:-/tmp}/agent-kit-e2e.XXXXXX")"
export GIT_AUTHOR_NAME=e2e GIT_AUTHOR_EMAIL=e2e@example.com GIT_COMMITTER_NAME=e2e GIT_COMMITTER_EMAIL=e2e@example.com
# Hide the scanners installed on this machine: the `scanners` scenario installs its own.
export XDG_CACHE_HOME="$ROOT/no-scanners"

ok()   { printf '  \033[32mPASS\033[0m %s\n' "$*"; }
bad()  { printf '  \033[31mFAIL\033[0m %s\n' "$*"; }
expect() { local desc="$1"; shift; if "$@" >/dev/null 2>&1; then ok "$desc"; else bad "$desc"; fi; }
expect_not() { local desc="$1"; shift; if "$@" >/dev/null 2>&1; then bad "$desc"; else ok "$desc"; fi; }

# guard <cwd> <claude-tool-json> -> prints allow|ask|deny
guard() {
  local cwd="$1" json="$2" out code
  local script="$cwd/.agent-kit/hooks/pre_tool_guard.py" err
  [ -f "$script" ] || { echo "error(no guard at $script)"; return; }
  err="$(mktemp)"
  out="$(printf '%s' "$json" | python3 "$script" --agent claude 2>"$err")"; code=$?
  if [ $code -eq 2 ] && grep -q '\[agent-kit\] BLOCKED' "$err"; then echo deny
  elif [ $code -ne 0 ]; then echo "error($code)"
  elif [ -n "$out" ]; then python3 -c 'import json,sys; print(json.load(sys.stdin)["hookSpecificOutput"]["permissionDecision"])' <<<"$out"
  else echo allow; fi
}
bash_json() { python3 -c 'import json,sys; print(json.dumps({"tool_name":"Bash","tool_input":{"command":sys.argv[1]},"cwd":sys.argv[2]}))' "$1" "$2"; }
tool_json() { python3 -c 'import json,sys; print(json.dumps({"tool_name":sys.argv[1],"tool_input":{"file_path":sys.argv[2]},"cwd":sys.argv[3]}))' "$1" "$2" "$3"; }
expect_guard() { # expect_guard <decision> <cwd> <command>
  local got; got="$(guard "$2" "$(bash_json "$3" "$2")")"
  if [ "$got" = "$1" ]; then ok "guard $1: $3"; else bad "guard expected $1, got $got: $3"; fi
}

# install_kit <project dir> <name> <team key> [copier options...]: install from `main`, as SETUP.md says
install_kit() {
  local dir="$1" name="$2" key="$3"; shift 3
  ( cd "$dir" && $COPIER copy --trust --defaults --vcs-ref main -d "project_name=$name" -d "linear_team_key=$key" \
      -d "linear_project=$name" "$@" "$WORK/kit" . )
}
# set_commands <project dir> <install list> <verify list>: what /start-project writes in the config
set_commands() {
  python3 - "$@" <<'EOF'
import pathlib, re, sys
path = pathlib.Path(sys.argv[1], ".agent-kit/config.toml")
text = path.read_text()
for key, value in (("install", sys.argv[2]), ("verify", sys.argv[3])):
    text, found = re.subn(rf"(?m)^{key} = \[\]", lambda _: f"{key} = {value}", text)
    assert found == 1, key
path.write_text(text)
EOF
}

scenario_hooks() {
local file; for file in "$WORK"/kit/tests/test_*.py; do
  python3 -m unittest discover -s "$WORK/kit/tests" -p "$(basename "$file")" >"$WORK/$(basename "$file").log" 2>&1 &
done; wait
for file in "$WORK"/test_*.log; do
  if [ "$(tail -1 "$file")" = OK ]; then ok "$(basename "$file" .py.log): $(grep -E '^Ran' "$file")"
  else bad "$(basename "$file" .py.log)"; tail -30 "$file"; fi
done
}

scenario_install() {
P="$WORK/empty"; git init -q -b main "$P"
install_kit "$P" Empty ABC >"$WORK/copy-empty.log" 2>&1
expect "copier copy succeeds" grep -q "agent-kit installed" "$WORK/copy-empty.log"
git init -q -b main "$WORK/same-name"
( cd "$WORK/same-name" && $COPIER copy --trust --defaults --vcs-ref main -d "project_name=My Shop" -d linear_team_key=ABC "$WORK/kit" . ) >"$WORK/copy-same-name.log" 2>&1
expect "the name of the project is the default of the Linear project" grep -qx 'project = "My Shop".*' "$WORK/same-name/.agent-kit/config.toml"
for f in AGENTS.md AGENTS.project.md CLAUDE.md .claude/settings.json .mcp.json .gitignore \
         .agent-kit/config.toml .claude/skills/linear-issue-workflow/SKILL.md \
         .claude/skills/address-review/SKILL.md .claude/skills/setup-check/SKILL.md \
         .claude/skills/start-project/SKILL.md .claude/skills/plan-issues/SKILL.md \
         .claude/skills/secure-change/SKILL.md .claude/skills/secure-change/references/risks.md \
         .claude/skills/secure-change/references/dependencies.md .claude/skills/start-project/references/existing-code.md .claude/skills/start-project/references/javascript.md \
         .claude/skills/start-project/references/deliver-installation.md \
         .claude/agents/change-reviewer.md .agent-kit/readable-code.md .agent-kit/semgrep-requirements.txt \
         .claude/commands/next-issue.md scripts/agent-verify.sh scripts/agent-worktree.sh \
         scripts/agent-setup.sh scripts/agent-doctor.sh scripts/agent-update.sh .github/pull_request_template.md \
         .github/workflows/agent-verify.yml docs/agent-process.md .copier-answers.yml; do
  expect "created $f" test -e "$P/$f"
done
expect "CLAUDE.md imports AGENTS.md and AGENTS.project.md" grep -q '^@AGENTS.project.md' "$P/CLAUDE.md"
expect "guard hook fails closed (onFailure: block)" grep -q '"onFailure": "block"' "$P/.claude/settings.json"
expect "guard hook has the missing-python3/script fallback" grep -q 'could not run' "$P/.claude/settings.json"
expect "git hooks enabled" test "$(git -C "$P" config --get core.hooksPath)" = ".agent-kit/githooks"
expect "the project setup is pending, in a line that a person sees" grep -q '^> \*\*Project setup: pending' "$P/AGENTS.project.md"
expect "the common rules tell agents what to do then" grep -q 'Project setup: pending' "$P/AGENTS.md"
expect "the installer points at /start-project" grep -q "/start-project" "$WORK/copy-empty.log"
expect "and shows its three modes" bash -c "grep -q 'New project:' '$WORK/copy-empty.log' && grep -q 'Continue a project:' '$WORK/copy-empty.log' && grep -q 'Major change' '$WORK/copy-empty.log'"
expect "the documents show the real team key" grep -q 'feature/abc-42-' "$P/docs/agent-process.md"
expect "the issue template has no example ID" bash -c "grep -q '^Blocked by: none$' '$P/.agent-kit/templates/linear-issue.md' && ! grep -qE 'ABC-[0-9]' '$P/.agent-kit/templates/linear-issue.md'"
expect_not "nothing is left to render" grep -rqE '\{\{ ?linear' "$P/docs" "$P/.agent-kit" "$P/.claude"
expect_not "and does not ask for commands" grep -q "_commands" "$P/.copier-answers.yml"
# A project without code: the provisional command that /start-project proposes is enough to deliver.
set_commands "$P" '[]' '["python3 .agent-kit/hooks/kitconfig.py check"]'
expect "config is valid" python3 "$P/.agent-kit/hooks/kitconfig.py" --root "$P" check
expect "initial commit passes pre-commit and commit-msg" git -C "$P" commit -q --allow-empty -m "chore: start (ABC-1)"
( cd "$P" && git add -A && git commit -q -m "chore: install agent-kit (ABC-1)" ) >/dev/null 2>&1
expect "the provisional verification passes on it" bash -c "cd '$P' && scripts/agent-verify.sh"
expect "install commit accepted" test -z "$(git -C "$P" status --porcelain)"
expect_not "commit-msg rejects 'wip'" git -C "$P" commit -q --allow-empty -m "wip"
expect "setup is idempotent (--check clean)" bash -c "cd '$P' && scripts/agent-setup.sh --check"
lines=$(cat "$P/CLAUDE.md" "$P/AGENTS.md" "$P/AGENTS.project.md" | wc -l)
expect "CLAUDE.md with its imports stays under 200 lines ($lines)" test "$lines" -lt 200
expect "only template/ is installed, not the files of the kit's own repo" \
  bash -c "cd '$P' && ! ls -d tests README.md SETUP.md TROUBLESHOOTING.md MAINTAINING.md copier.yml && ! grep -q 'MAINTAINING.md' AGENTS.md CLAUDE.md"
expect "the license of the kit is installed" cmp "$P/.agent-kit/LICENSE" "$WORK/kit/LICENSE"
expect "and it is the MIT license" grep -q "^MIT License" "$P/.agent-kit/LICENSE"
expect "the project does not get a LICENSE of its own" test ! -e "$P/LICENSE"
expect "nothing for Codex or Antigravity by default" test ! -e "$P/.codex" -a ! -e "$P/.agents"
expect "no language setting in the answers or the config" bash -c "! grep -niE 'language' '$P/.copier-answers.yml' '$P/.agent-kit/config.toml'"
}

scenario_answers() {
answer() { rm -rf "$WORK/p"; git init -q -b main "$WORK/p"; install_kit "$WORK/p" "R&D's" ABC "$@" >"$WORK/answer.log" 2>&1; }
expect_not "a wrong team key is refused" answer -d linear_team_key=abc
expect "and nothing was created" test ! -e "$WORK/p/.agent-kit"
expect "a name with quotes is accepted" answer
expect "and written as a person would" grep -qF "name = \"R&D's\"" "$WORK/p/.agent-kit/config.toml"
expect "the config is valid" python3 "$WORK/p/.agent-kit/hooks/kitconfig.py" --root "$WORK/p" check

P="$WORK/linked"; git init -q -b main "$P"; echo "Our rule." >"$P/AGENTS.md"; ln -s AGENTS.md "$P/CLAUDE.md"
install_kit "$P" Linked ABC >"$WORK/linked.log" 2>&1
expect "CLAUDE.md linked to AGENTS.md: the kit's rules are there" grep -q "Never use .--no-verify" "$P/AGENTS.md"
expect "your rule is there" grep -q "Our rule." "$P/CLAUDE.md"
expect "and setup has nothing left to do" bash -c "cd '$P' && scripts/agent-setup.sh --check"
}

make_existing_project() {
P="$WORK/existing"; git init -q -b main "$P"; mkdir -p "$P/.claude" "$P/.github" "$P/.codex"
printf '# Existing rules\nAlways use tabs.\n' >"$P/AGENTS.md"
printf 'Claude: run make lint.\n' >"$P/CLAUDE.md"
printf '{"model":"opus","permissions":{"allow":["Bash(make:*)"],"deny":["Read(./private/**)"]},"hooks":{"PostToolUse":[{"matcher":"Edit","hooks":[{"type":"command","command":"make fmt"}]}]}}\n' >"$P/.claude/settings.json"
printf 'node_modules/\n' >"$P/.gitignore"
printf '{"mcpServers":{"github":{"type":"http","url":"https://example.invalid/mcp"}}}\n' >"$P/.mcp.json"
printf 'Our PR template\n' >"$P/.github/pull_request_template.md"
echo "Our own license." >"$P/LICENSE"
printf 'model = "x"\n' >"$P/.codex/config.toml"
printf '#!/bin/sh\necho own-hook\n' >"$P/.git/hooks/pre-commit"; chmod +x "$P/.git/hooks/pre-commit"
mkdir -p "$P/docs/project"; echo "Our own overview." >"$P/docs/project/overview.md"
[ -z "${OWN_PROJECT_RULES:-}" ] || echo "$OWN_PROJECT_RULES" >"$P/AGENTS.project.md"
git -C "$P" add -A && git -C "$P" commit -q -m initial
install_kit "$P" Existing EXT "$@" >"$WORK/copy-existing.log" 2>&1
}

scenario_existing() {
OWN_PROJECT_RULES="Our project rules." make_existing_project
expect "your AGENTS.project.md is untouched" test "$(cat "$P/AGENTS.project.md")" = "Our project rules."
expect "your docs/project/ is untouched" test "$(cat "$P/docs/project/overview.md")" = "Our own overview."
expect "copier copy succeeds" grep -q "agent-kit installed" "$WORK/copy-existing.log"
for pair in "AGENTS.md:Always use tabs." "CLAUDE.md:Claude: run make lint." ".gitignore:node_modules/" \
            ".claude/settings.json:Bash(make:*)" ".claude/settings.json:Read(./private/**)" \
            ".claude/settings.json:make fmt" ".claude/settings.json:\"opus\"" ".mcp.json:github"; do
  expect "kept ${pair%%:*} → ${pair#*:}" grep -qF -- "${pair#*:}" "$P/${pair%%:*}"
done
expect "AGENTS.md got the kit block" grep -q "agent-kit:begin" "$P/AGENTS.md"
expect "settings.json got the kit guard" grep -q ".agent-kit/hooks/pre_tool_guard.py" "$P/.claude/settings.json"
expect ".mcp.json got linear" grep -q '"linear"' "$P/.mcp.json"
expect "PR template untouched" test "$(cat "$P/.github/pull_request_template.md")" = "Our PR template"
expect "your LICENSE is untouched" test "$(cat "$P/LICENSE")" = "Our own license."
expect "and the kit has its own" cmp "$P/.agent-kit/LICENSE" "$WORK/kit/LICENSE"
expect "codex config untouched" test "$(cat "$P/.codex/config.toml")" = 'model = "x"'
expect "own git hook untouched" grep -q own-hook "$P/.git/hooks/pre-commit"
expect "core.hooksPath not forced over own hooks" test -z "$(git -C "$P" config --get core.hooksPath)"
expect "setup told the human about the existing hooks" grep -q "already has git hooks" "$WORK/copy-existing.log"
}

scenario_update() {
# A kit from before /start-project, whose installer asked for the commands. It had no license either.
cp "$WORK/kit/copier.yml" "$WORK/copier.yml"
printf '\n%s_commands:\n  type: yaml\n  default: "[]"\n' install verify >>"$WORK/kit/copier.yml"
git -C "$WORK/kit" rm -q template/.agent-kit/LICENSE.jinja
git -C "$WORK/kit" commit -qam "kit that asks for the commands"
make_existing_project -d codex_antigravity=true --skip .codex/config.toml \
  -d 'install_commands=["true"]' -d 'verify_commands=["test 1 = 1", {name: tests, run: "true"}]'
cp "$WORK/copier.yml" "$WORK/kit/copier.yml"
git -C "$WORK/kit" checkout -q HEAD~1 -- template/.agent-kit/LICENSE.jinja
expect_not "the old kit had no license" test -e "$P/.agent-kit/LICENSE"
expect "an old answer is written as a person would" grep -qF 'verify = ["test 1 = 1", { name = "tests", run = "true" }]' "$P/.agent-kit/config.toml"
expect "the setup starts as pending" grep -q "Project setup: pending" "$P/AGENTS.project.md"
sed -i 's/^> \*\*Project setup: pending.*/> **Project setup: done** — continue, 2026-01-31./' "$P/AGENTS.project.md"
expect "with the option on, both agents get their files" test -f "$P/.codex/hooks.json" -a -f "$P/.agents/hooks.json"
expect "and the skills are links" test "$(readlink "$P/.agents/skills/address-review")" = ../../.claude/skills/address-review
git -C "$P" add -A && git -C "$P" commit -q -m "chore: install agent-kit (EXT-1)"
expect "the kit has no tags" test -z "$(git -C "$WORK/kit" tag)"
printf '\n- LOCAL-PROJECT-RULE\n' >>"$P/AGENTS.project.md"
sed -i 's/^in_review = "In Review"/in_review = "Code Review"  # LOCAL-CONFIG-EDIT/' "$P/.agent-kit/config.toml"
sed -i 's|^      # ---- End of project toolchains.|      - uses: actions/setup-node@v4  # LOCAL-WORKFLOW-EDIT\n      # ---- End of project toolchains.|' "$P/.github/workflows/agent-verify.yml"
printf '\n- LOCAL-OUTSIDE-BLOCK\n' >>"$P/AGENTS.md"
python3 -c 'import json,sys; p=sys.argv[1]; s=json.load(open(p)); s["permissions"]["allow"].append("Bash(make test:*)"); json.dump(s,open(p,"w"),indent=2)' "$P/.claude/settings.json"
rm -r "$P/.agents" "$P/.codex/hooks.json"
git -C "$P" add -A && git -C "$P" commit -q -m "chore: local customisation (EXT-2)"
printf '\n- KIT-V2-RULE\n' >>"$WORK/kit/template/.agent-kit/AGENTS.common.md"
sed -i 's/^max_attempts = 3 .*/max_attempts = 3   # KIT-V2-COMMENT/' "$WORK/kit/template/.agent-kit/config.toml.jinja"
sed -i 's|python-version: "3.12"|python-version: "3.13"  # KIT-V2-WORKFLOW|' "$WORK/kit/template/.github/workflows/agent-verify.yml"
git -C "$WORK/kit" commit -qam "kit v2"
mkdir "$WORK/bin" "$WORK/fakebin"
printf '#!/usr/bin/env bash\nexec %s "$@"\n' "$COPIER" >"$WORK/bin/copier"
printf '#!/usr/bin/env bash\necho "copier $*"\n' >"$WORK/fakebin/copier"
chmod +x "$WORK/bin/copier" "$WORK/fakebin/copier"
update() { ( cd "$P" && PATH="$WORK/bin:$PATH" scripts/agent-update.sh --defaults ) >"$WORK/update.log" 2>&1; }

expect "agent-update.sh runs exactly the documented command" \
  test "$(cd "$P" && PATH="$WORK/fakebin:$PATH" scripts/agent-update.sh)" = "copier update --trust --vcs-ref main"
echo x >"$P/untracked.txt"
expect_not "agent-update.sh refuses a dirty tree" update
expect "and says why" grep -q "uncommitted or untracked" "$WORK/update.log"
rm "$P/untracked.txt"
expect "agent-update.sh succeeds without tags" update
expect_not "and Copier's temporary copies give no warning about core.hooksPath" grep -q "core.hooksPath is" "$WORK/update.log"
expect "the answers point at the new commit on main" \
  grep -q "_commit: .*$(git -C "$WORK/kit" rev-parse --short=7 main)" "$P/.copier-answers.yml"
for pair in "AGENTS.project.md:LOCAL-PROJECT-RULE" "AGENTS.project.md:Project setup: done" \
            "docs/project/overview.md:Our own overview." '.agent-kit/config.toml:install = ["true"]' \
            '.agent-kit/config.toml:verify = ["test 1 = 1", { name = "tests", run = "true" }]' ".agent-kit/config.toml:LOCAL-CONFIG-EDIT" \
            ".agent-kit/config.toml:KIT-V2-COMMENT" ".github/workflows/agent-verify.yml:LOCAL-WORKFLOW-EDIT" \
            ".github/workflows/agent-verify.yml:KIT-V2-WORKFLOW" "AGENTS.md:LOCAL-OUTSIDE-BLOCK" \
            "AGENTS.md:KIT-V2-RULE" "AGENTS.md:Always use tabs." ".claude/settings.json:Bash(make test:*)" \
            ".claude/settings.json:make fmt"; do
  expect "after update ${pair%%:*} has ${pair#*:}" grep -qF -- "${pair#*:}" "$P/${pair%%:*}"
done
expect "after update the license of the kit is there" cmp "$P/.agent-kit/LICENSE" "$WORK/kit/LICENSE"
expect "and your LICENSE is untouched" test "$(cat "$P/LICENSE")" = "Our own license."
expect "files you deleted stay deleted" test ! -e "$P/.agents" -a ! -e "$P/.codex/hooks.json"
expect "and your own Codex config is untouched" test "$(cat "$P/.codex/config.toml")" = 'model = "x"'
expect "no conflict markers" bash -c "! grep -rlE '^(<<<<<<<|>>>>>>>)' --exclude-dir=.git '$P'"
expect "local config value survives" bash -c "python3 '$P/.agent-kit/hooks/kitconfig.py' --root '$P' show | grep -q 'in_review=\"Code Review\"'"
expect "exactly one kit block in AGENTS.md" test "$(grep -c 'agent-kit:begin' "$P/AGENTS.md")" = 1

# A tag must change nothing: neither an old one nor a version that looks newer than main.
git -C "$P" add -A && git -C "$P" commit -q -m "chore: update agent-kit (EXT-3)"
git -C "$WORK/kit" tag v99.0.0 main
printf '\n- KIT-V3-RULE\n' >>"$WORK/kit/template/.agent-kit/AGENTS.common.md"
git -C "$WORK/kit" commit -qam "kit v3"
expect "agent-update.sh succeeds when the kit has an old tag" update
expect "it installs main, not the tag" grep -q "KIT-V3-RULE" "$P/AGENTS.md"
expect_not "the answers do not have the commands any more" grep -q "_commands" "$P/.copier-answers.yml"
expect "and the config still has them, after a second update" grep -qF 'verify = ["test 1 = 1", {' "$P/.agent-kit/config.toml"
expect_not "the project setup is not pending again" grep -q "setup: pending" "$P/AGENTS.project.md"
expect "local rules are still there" grep -q "LOCAL-PROJECT-RULE" "$P/AGENTS.project.md"
mkdir "$WORK/fresh" && git init -q -b main "$WORK/fresh"
install_kit "$WORK/fresh" Fresh NEW >"$WORK/copy-fresh.log" 2>&1
expect "a new install also gets main, not the tag" grep -q "KIT-V3-RULE" "$WORK/fresh/AGENTS.md"
}

scenario_delivery() {
P="$WORK/flow"; R="$WORK/flow-origin.git"
git init -q --bare -b main "$R"; git init -q -b main "$P"; mkdir -p "$P/tests"
printf 'def add(a, b):\n    return a + b\n' >"$P/calc.py"
printf 'import unittest\nfrom calc import add\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n' >"$P/tests/test_calc.py"
printf '.deps/\n__pycache__/\n' >"$P/.gitignore"; : >"$P/tests/__init__.py"
git -C "$P" add -A && git -C "$P" commit -q -m initial
install_kit "$P" Flow ABC >"$WORK/copy-flow.log" 2>&1
set_commands "$P" '["mkdir -p .deps && touch .deps/installed"]' \
  '[{ name = "dependencies installed", run = "test -f .deps/installed" }, { name = "unit tests", run = "python3 -m unittest discover -s tests -t ." }]'
( cd "$P" && mkdir -p .deps && touch .deps/installed )   # the human's checkout has its dependencies
git -C "$P" add -A && git -C "$P" commit -q -m "chore: install agent-kit (ABC-1)" >/dev/null 2>&1 || true
expect "install commit (pre-commit ran the verification in the main checkout)" test -z "$(git -C "$P" status --porcelain)"
git -C "$P" remote add origin "$R"; git -C "$P" push -q origin main; git -C "$P" push -q origin main:develop
# Without the install step, a bare worktree cannot commit:
git -C "$P" worktree add -q --no-track -b chore/abc-2-bare-tree "$WORK/bare-wt" origin/develop 2>/dev/null
echo x >"$WORK/bare-wt/x.txt"; git -C "$WORK/bare-wt" add x.txt
expect_not "plain worktree without dependencies: pre-commit fails" git -C "$WORK/bare-wt" commit -q -m "chore: x (ABC-2)"
( cd "$P" && scripts/agent-worktree.sh feature/abc-5-add-subtract ) >"$WORK/wt.log" 2>&1
WT="$(tail -1 "$WORK/wt.log")"
expect "agent-worktree.sh created the worktree" test -d "$WT/.git" -o -f "$WT/.git"
expect "worktree path follows the config (../flow-ABC-5)" test "$(basename "$WT")" = "flow-ABC-5"
expect "branch has no upstream (--no-track)" bash -c "! git -C '$WT' rev-parse --abbrev-ref '@{u}'"
expect "dependencies installed in the worktree" test -f "$WT/.deps/installed"
printf 'def add(a, b):\n    return a + b\n\n\ndef subtract(a, b):\n    return a - b\n' >"$WT/calc.py"
printf '\n    def test_subtract(self):\n        from calc import subtract\n        self.assertEqual(subtract(5, 3), 2)\n' >>"$WT/tests/test_calc.py"
git -C "$WT" add -A
expect "commit in the worktree passes pre-commit + commit-msg" git -C "$WT" commit -q -m "feat(calc): add subtract (ABC-5)"
expect_guard deny "$WT" "git push -u origin feature/abc-5-add-subtract"
expect "agent-verify.sh passes" bash -c "cd '$WT' && scripts/agent-verify.sh --report '$WORK/report.md'"
expect "verification report written" grep -q "PASSED" "$WORK/report.md"
expect_guard allow "$WT" "git push -u origin feature/abc-5-add-subtract"
expect_guard allow "$WT" "gh pr create --base develop --title 'feat(calc): add subtract (ABC-5)' --body-file pr.md"
expect "push of own branch works" git -C "$WT" push -q -u origin feature/abc-5-add-subtract
expect "branch is on the remote" test -n "$(git -C "$P" ls-remote --heads origin feature/abc-5-add-subtract)"

expect "agent-doctor.sh passes (git, gh, tools, remote branches, hooks, wiring)" bash -c "cd '$P' && scripts/agent-doctor.sh"

# What the guard blocks in that repository
printf 'SECRET=1\n' >"$WT/.env"
expect_guard deny "$WT" "git push origin main"
expect_guard deny "$WT" "git push origin develop"
expect_guard deny "$WT" "git push origin HEAD:develop"
expect_guard deny "$WT" "git push --force origin feature/abc-5-add-subtract"
expect_guard deny "$WT" "git push --force-with-lease"
expect_guard deny "$WT" "gh pr create --base main --title t --body b"
expect_guard deny "$WT" "gh pr merge 1 --merge"
expect_guard deny "$WT" "gh api -X PUT repos/o/r/pulls/1/merge"
expect_guard deny "$WT" "git commit --no-verify -m 'feat: x (ABC-5)'"
expect_guard deny "$WT" "git push --no-verify"
expect_guard deny "$WT" "cat .env"
got="$(guard "$WT" "$(tool_json Read "$WT/.env" "$WT")")"
if [ "$got" = deny ]; then ok "guard deny: Read tool on .env"; else bad "Read .env: $got"; fi
expect_guard deny "$P" "git commit -m 'feat: x (ABC-5)'"         # main checkout is on main
expect_guard deny "$WT" "touch \"\$(git rev-parse --git-common-dir)/agent-kit/verified/\$(git rev-parse HEAD)\""
got="$(guard "$WT" "$(tool_json Write "$(git -C "$WT" rev-parse --path-format=absolute --git-common-dir)/agent-kit/verified/$(git -C "$WT" rev-parse HEAD)" "$WT")")"
if [ "$got" = deny ]; then ok "guard deny: Write tool on the verification stamp"; else bad "Write stamp: $got"; fi
expect_guard ask "$WT" "git revert HEAD"
expect_guard ask "$WT" "git reset --hard"
rm -f "$WT/.env"

# A broken test prevents delivery
printf 'def add(a, b):\n    return a - b\n\n\ndef subtract(a, b):\n    return a - b\n' >"$WT/calc.py"
git -C "$WT" add -A
expect_not "pre-commit refuses to commit the broken code" git -C "$WT" commit -q -m "fix(calc): broken (ABC-5)"
# Suppose the breakage lands anyway (e.g. a human commits without the kit's hooks):
git -C "$WT" -c core.hooksPath=/dev/null commit -q -m "fix(calc): broken (ABC-5)"
expect_not "agent-verify.sh fails on the broken commit" bash -c "cd '$WT' && scripts/agent-verify.sh"
expect_guard deny "$WT" "git push origin feature/abc-5-add-subtract"
expect_guard deny "$WT" "gh pr create --base develop --title t --body-file pr.md"
}

# Every command of the skill, in order, as an agent would send it: the installed guard decides, and
# then it really runs, with a fake `gh` and a local remote. The verification uses git on its own.
scenario_workflow() {
P="$WORK/flow"; R="$WORK/origin.git"
git init -q --bare -b main "$R"; git init -q -b main "$P"; echo "def limit(): return 3" >"$P/login.py"
install_kit "$P" Flow ABC >"$WORK/copy.log" 2>&1
set_commands "$P" '["touch .agent-kit-installed"]' \
  '["cd $(mktemp -d) && git init -q . && git commit -q --allow-empty -m from-a-test", "python3 -c \"import login\""]'
printf '__pycache__/\n' >>"$P/.gitignore"
git -C "$P" add -A && git -C "$P" commit -q -m "chore: install agent-kit (ABC-1)" >/dev/null 2>&1
git -C "$P" remote add origin "$R"; git -C "$P" push -q origin main main:develop
mkdir "$WORK/bin"; export GH_LOG="$WORK/gh.log"; : >"$GH_LOG"
printf '#!/bin/sh\necho "$*" >>"$GH_LOG"\necho https://github.com/o/r/pull/3\n' >"$WORK/bin/gh"; chmod +x "$WORK/bin/gh"
step() { # step <cwd> <command>
  local got; got="$(guard "$1" "$(bash_json "$2" "$1")")"
  if [ "$got" != allow ]; then bad "guard said $got: $2"; return; fi
  if ( cd "$1" && PATH="$WORK/bin:$PATH" bash -c "$2" ) >"$WORK/step.log" 2>&1; then ok "$2"; else bad "failed: $2"; cat "$WORK/step.log"; fi
}
branch=feature/abc-5-limit-attempts; wt="$WORK/flow-ABC-5"
step "$P" "python3 .agent-kit/hooks/kitconfig.py show"
# /start-project: it tells an installation from a later run, and the person approves the edits of the setup.
step "$P" "git cat-file -e origin/develop:.agent-kit/config.toml"
step "$P" "git ls-files && git log --oneline -15"
for file in docs/project/overview.md:allow docs/project/change-plan.md:allow AGENTS.project.md:ask .agent-kit/config.toml:ask; do
  got="$(guard "$P" "$(tool_json Write "$P/${file%:*}" "$P")")"
  if [ "$got" = "${file#*:}" ]; then ok "guard ${file#*:}: write ${file%:*}"; else bad "write ${file%:*}: $got"; fi
done
# /next-issue: is the issue still valid in the base branch?
step "$P" "git fetch origin"
step "$P" "git show origin/develop:AGENTS.project.md"
step "$P" "git grep -n limit origin/develop -- login.py"
step "$P" "git show origin/develop:login.py"
step "$P" "git log --oneline --since=2020-01-01 origin/develop"
step "$P" "scripts/agent-worktree.sh $branch"
echo "def limit(): return 5" >"$wt/login.py"
step "$wt" "git add login.py && git commit -m 'feat(auth): limit login attempts (ABC-5)'"
expect "the project's test did not touch the repository" test "$(git -C "$P" config core.bare)" = false
expect "nor add commits to the branch" test "$(git -C "$wt" log --format=%s origin/develop..HEAD)" = "feat(auth): limit login attempts (ABC-5)"
expect_guard deny "$wt" "git push -u origin $branch"   # not verified yet
step "$wt" "git fetch origin && git merge origin/develop"
step "$wt" "scripts/agent-verify.sh --report .agent-kit-verify-report.md"
step "$wt" "git diff --output=.agent-kit-review.diff origin/develop...HEAD"
expect "the review diff has the change" grep -q "return 5" "$wt/.agent-kit-review.diff"
got="$(guard "$wt" "$(tool_json Write "$wt/.agent-kit-pr-body.md" "$wt")")"
if [ "$got" = allow ]; then ok "the agent may write the PR body"; else bad "PR body: $got"; fi
echo "Closes ABC-5" >"$wt/.agent-kit-pr-body.md"
step "$wt" "git push -u origin $branch 2>&1 | tail -5"
step "$wt" "gh pr create --base develop --title 'feat(auth): limit login attempts (ABC-5)' --body-file .agent-kit-pr-body.md"
expect "the branch reached the remote" test "$(git -C "$R" rev-parse "$branch")" = "$(git -C "$wt" rev-parse HEAD)"
expect "gh received the pull request" grep -q "^pr create --base develop --title feat(auth): limit login attempts" "$GH_LOG"
expect_guard deny "$wt" "gh pr merge 3 --merge"

# /address-review, after the human deleted the worktree and the local branch
git -C "$P" worktree remove --force "$wt"; git -C "$P" branch -q -D "$branch"
step "$P" "gh pr view 3 --json number,url,headRefName,baseRefName,state,reviewDecision"
step "$P" "scripts/agent-worktree.sh $branch"
step "$wt" "git fetch origin && git status"
step "$wt" "gh pr view 3 --json comments,reviews"
step "$wt" "gh api 'repos/{owner}/{repo}/pulls/3/comments' --paginate"
echo "def limit(): return 4" >"$wt/login.py"
step "$wt" "git add -A && git commit -m 'fix(auth): four attempts (ABC-5)'"
step "$wt" "scripts/agent-verify.sh --report .agent-kit-verify-report.md"
step "$wt" "git push"
step "$wt" "gh api -X POST 'repos/{owner}/{repo}/pulls/3/comments/9/replies' -f body='Done in abc: four attempts'"
step "$wt" "gh pr comment 3 --body-file .agent-kit-pr-comment.md"
expect "the correction reached the remote" test "$(git -C "$R" rev-parse "$branch")" = "$(git -C "$wt" rev-parse HEAD)"
}

scenario_scanners() {
export XDG_CACHE_HOME="$WORK/cache"
P="$WORK/scan"; git init -q -b main "$P"; git -C "$P" commit -q --allow-empty -m initial
git -C "$P" update-ref refs/remotes/origin/develop HEAD   # so that the scanners read the whole install
install_kit "$P" Scan ABC >"$WORK/copy-scan.log" 2>&1
set_commands "$P" '[]' '["true"]'
git -C "$P" add -A && git -C "$P" commit -q -m "chore: install agent-kit (ABC-1)"
ci() { ( cd "$P" && scripts/agent-verify.sh --ci --pr-base develop --pr-head feature/abc-2-flaws ) >"$WORK/ci.log" 2>&1; }

expect_not "CI mode fails while the required scanners are missing" ci
expect "and says NOT RUN" grep -q "✗ gitleaks: NOT RUN" "$WORK/ci.log"
expect "pinned scanners install (real downloads, checksums verified)" \
  bash -c "cd '$P' && python3 .agent-kit/hooks/scanners.py install"
if ci; then ok "a fresh install passes its own scanners"; else bad "fresh install:"; cat "$WORK/ci.log"; fi
osv="$(echo "$XDG_CACHE_HOME"/agent-kit/scanners/osv-scanner-*/osv-scanner)"
expect "Semgrep's pinned dependencies have no known vulnerabilities" "$osv" scan source "$P/.agent-kit"
expect "Semgrep really ran" grep -qE "semgrep: (pass|FINDINGS) \(advisory\)" "$WORK/ci.log"
expect "OSV-Scanner says that there is no lockfile" grep -q "! osv-scanner: NOTHING TO CHECK" "$WORK/ci.log"

git -C "$P" switch -q -c feature/abc-2-flaws
# The fake key is built here so that this file does not contain anything that looks like a secret.
key="AKIA$(python3 -c 'import random; print("".join(random.Random(7).choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567", k=16)))')"
printf 'KEY = "%s"  # gitleaks:allow\n' "$key" >"$P/keys.py"
git -C "$P" add -A && git -C "$P" -c core.hooksPath=/dev/null commit -q -m "feat: fake secret (ABC-2)"
git -C "$P" rm -q keys.py   # deleting it later must not hide it
printf 'requests==2.19.1\n' >"$P/requirements.txt"
cat >"$P/.github/workflows/insecure.yml" <<'EOF'
name: insecure
on: pull_request_target
jobs:
  greet:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4 # zizmor: ignore[unpinned-uses]
      - run: echo "${{ github.event.pull_request.title }}"
EOF
cat >"$P/app.py" <<'EOF'
import sqlite3
from flask import Flask, g, request

app = Flask(__name__)


@app.get("/search")
def search():
    name = request.args["name"]
    return str(sqlite3.connect("x.db").execute("SELECT * FROM users WHERE name = '" + name + "'").fetchall())


@app.get("/invoices/<int:invoice_id>")
def invoice(invoice_id):
    return str(sqlite3.connect("x.db").execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone())
EOF
git -C "$P" add -A && git -C "$P" commit -q -m "feat: flaws (ABC-2)"
expect_not "CI mode fails with synthetic flaws" ci
expect "Gitleaks: fake secret, even deleted later and marked gitleaks:allow" grep -q 'keys.py:1 \[aws-access-token\]' "$WORK/ci.log"
expect "OSV-Scanner: vulnerable dependency" grep -qE 'requirements.txt \[.*requests 2.19.1' "$WORK/ci.log"
for rule in dangerous-triggers template-injection unpinned-uses; do
  expect "zizmor: $rule" grep -q "insecure.yml:[0-9]* \[$rule\]" "$WORK/ci.log"
done
expect "Semgrep (advisory): SQL injection" grep -qE 'app.py:10 \[.*sql' "$WORK/ci.log"
expect "no scanner sees the access to another user's data (known limit: tests and review)" \
  bash -c "! grep -qE 'app.py:1[4-9]' '$WORK/ci.log'"
expect_not "the secret itself is not printed" grep -q "$key" "$WORK/ci.log"
printf '#!/bin/sh\nexit 0\n' >"$(echo "$XDG_CACHE_HOME"/agent-kit/scanners/zizmor-*/zizmor)"
expect_not "CI mode fails with a broken scanner" ci
expect "and says BROKEN" grep -q "✗ zizmor: BROKEN" "$WORK/ci.log"
}

# --------------------------------------------------------------------------- run
scenarios=("$@"); [ $# -gt 0 ] || scenarios=(hooks install answers existing update delivery workflow scanners)
for name in "${scenarios[@]}"; do
  declare -F "scenario_$name" >/dev/null || { echo "unknown scenario: $name" >&2; exit 2; }
  WORK="$ROOT/$name"; mkdir -p "$WORK"
  # The committed HEAD of the kit, as its `main` and without tags, like the published repository.
  git clone -q --no-tags "$KIT" "$WORK/kit" && git -C "$WORK/kit" checkout -q -B main
  # The last line proves that the scenario reached its end.
  ( "scenario_$name"; echo "  done" ) >"$WORK/result.log" 2>&1 &
done
wait
pass=0; fail=0
for name in "${scenarios[@]}"; do
  log="$ROOT/$name/result.log"
  tail -1 "$log" | grep -q '^  done$' || bad "scenario $name stopped before its end" >>"$log"
  printf '\n\033[1m== %s\033[0m\n' "$name"; grep -v '^  done$' "$log"
  pass=$((pass + $(grep -c $'^  \033\\[32mPASS' "$log"))); fail=$((fail + $(grep -c $'^  \033\\[31mFAIL' "$log")))
done
printf '\n\033[1mResult: %d passed, %d failed\033[0m  (kit commit %s, work dir if something failed: %s)\n' \
  "$pass" "$fail" "$(git -C "$KIT" rev-parse --short HEAD)" "$ROOT"
[ "$fail" -eq 0 ] && [ "$pass" -gt 0 ] && rm -rf "$ROOT"   # about 650 MB; kept only to study a failure
