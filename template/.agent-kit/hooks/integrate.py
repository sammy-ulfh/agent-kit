#!/usr/bin/env python3
"""scripts/agent-setup.sh — wire agent-kit into the project. Idempotent; Copier runs it
after every `copier copy` and `copier update`, and you can run it any time.

It never overwrites files the project owns. It only:
  * keeps a marked block in AGENTS.md, CLAUDE.md and .gitignore up to date
    (text outside the markers is never touched);
  * merges the kit's permissions and hooks into .claude/settings.json (other keys,
    rules and hooks stay; it only replaces hook entries that run .agent-kit/hooks/);
  * adds the `linear` server to .mcp.json if it is missing;
  * points git at .agent-kit/githooks unless the project already uses other hooks.

    scripts/agent-setup.sh            apply
    scripts/agent-setup.sh --check    report what would change; exit 1 if anything would
"""
from __future__ import annotations

import json
import stat
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kitconfig  # noqa: E402

BEGIN = "<!-- agent-kit:begin (managed by scripts/agent-setup.sh; edits inside are overwritten) -->"
END = "<!-- agent-kit:end -->"
GI_BEGIN = "# >>> agent-kit (managed by scripts/agent-setup.sh)"
GI_END = "# <<< agent-kit"
CLAUDE_BLOCK = "@AGENTS.md\n@AGENTS.project.md"
GITIGNORE_BLOCK = ".claude/settings.local.json\n.agent-kit/**/__pycache__/\n.agent-kit-*"
LINEAR_MCP = {"type": "http", "url": "https://mcp.linear.app/mcp"}
HOOK_MARK = ".agent-kit/hooks/"
# Any server with "linear" in its name, such as `claude_ai_Linear`. The matcher is a JavaScript regular
# expression, which has no portable option to ignore the case.
LINEAR_MATCHER = "mcp__.*[Ll][Ii][Nn][Ee][Aa][Rr].*__.*"
# What the skills need from Linear, by the two naming styles of its server. Everything else asks.
LINEAR_TOOLS = (
    "list_issues", "get_issue", "list_comments", "list_issue_statuses", "list_issue_labels", "list_teams", "get_team",
    "list_projects", "get_project", "list_users", "get_user", "extract_images", "save_issue", "save_comment",
    "ListIssues", "RetrieveEntities", "SearchEntities", "DescribeEntityTypes", "ListIssueLabels", "ListTeams",
    "ListProjects", "ListUsers", "GetCurrentUser", "ExtractImages", "ViewImage", "CreateIssue", "UpdateIssue",
    "PostComment",
)
# Rules that older versions of the kit added and that allow more than that.
OLD_ALLOW = {f"mcp__linear__{tool}" for tool in ("list_*", "get_*", "search_*", "create_comment")}


class Setup:
    def __init__(self, root: Path, check: bool) -> None:
        self.root, self.check = root, check
        self.changed: list[str] = []
        self.notes: list[str] = []

    # ------------------------------------------------------------------ helpers
    def write(self, rel: str, content: str, what: str) -> None:
        path = self.root / rel
        old = path.read_text(encoding="utf-8") if path.exists() else None
        if old == content:
            return
        self.changed.append(f"{rel}: {what}")
        if not self.check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

    def block(self, rel: str, body: str, begin: str, end: str, top: bool) -> None:
        path = self.root / rel
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        managed = f"{begin}\n{body.strip()}\n{end}\n"
        if begin in text and end in text:
            pre, rest = text.split(begin, 1)
            _, post = rest.split(end, 1)
            new = pre + managed.rstrip("\n") + post
            what = "updated the agent-kit block"
        elif not text.strip():
            new, what = managed, "created"
        elif top:
            new, what = managed + "\n" + text, "added the agent-kit block at the top (existing content kept below)"
        else:
            new, what = text.rstrip("\n") + "\n\n" + managed, "appended the agent-kit block (existing content kept)"
        if not new.endswith("\n"):
            new += "\n"
        self.write(rel, new, what)

    # ------------------------------------------------------------------ steps
    def instructions(self) -> None:
        rules = (self.root / ".agent-kit/AGENTS.common.md").read_text(encoding="utf-8")
        agents, claude = self.root / "AGENTS.md", self.root / "CLAUDE.md"
        if agents.resolve() == claude.resolve():  # one is a link to the other: one block with everything
            self.block("AGENTS.md", f"{rules}\n@AGENTS.project.md", BEGIN, END, top=True)
        else:
            self.block("AGENTS.md", rules, BEGIN, END, top=True)
            self.block("CLAUDE.md", CLAUDE_BLOCK, BEGIN, END, top=True)
        if not (self.root / "AGENTS.project.md").exists():
            self.write("AGENTS.project.md", "# Project rules\n\n> **Project setup: pending.** Run `/start-project` in "
                       "Claude Code to fill in this file.\n\nagent-kit updates never touch this file.\n", "created")

    def claude_settings(self, cfg: dict) -> None:
        rel = ".claude/settings.json"
        path = self.root / rel
        try:
            current = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        except json.JSONDecodeError as exc:
            self.notes.append(f"✗ {rel} is not valid JSON ({exc}); not touched. Fix it and re-run.")
            return
        kit = desired_claude_settings(cfg)
        merged = json.loads(json.dumps(current))
        perms = merged.setdefault("permissions", {})
        allow = perms["allow"] = [r for r in perms.get("allow", []) if r not in OLD_ALLOW]
        allow += [r for r in kit["permissions"]["allow"] if r not in allow]
        # Always last and in order: a `!` rule only reopens what the rules before it deny.
        kit_deny = kit["permissions"]["deny"]
        perms["deny"] = [r for r in perms.get("deny", []) if r not in kit_deny] + kit_deny
        servers = merged.setdefault("enabledMcpjsonServers", [])
        servers += [s for s in kit["enabledMcpjsonServers"] if s not in servers]
        hooks = merged.setdefault("hooks", {})
        for event, entries in kit["hooks"].items():
            kept = [e for e in hooks.get(event, [])
                    if not any(HOOK_MARK in h.get("command", "") for h in e.get("hooks", []))]
            hooks[event] = kept + entries
        self.write(rel, json.dumps(merged, indent=2) + "\n",
                   "merged agent-kit permissions and hooks" if path.exists() else "created")

    def mcp(self) -> None:
        rel = ".mcp.json"
        path = self.root / rel
        try:
            data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        except json.JSONDecodeError as exc:
            self.notes.append(f"✗ {rel} is not valid JSON ({exc}); not touched.")
            return
        servers = data.setdefault("mcpServers", {})
        if "linear" in servers:
            return
        servers["linear"] = LINEAR_MCP
        self.write(rel, json.dumps(data, indent=2) + "\n", "added the linear MCP server")

    def gitignore(self) -> None:
        self.block(".gitignore", GITIGNORE_BLOCK, GI_BEGIN, GI_END, top=False)

    def executables(self) -> None:
        files = list((self.root / "scripts").glob("agent-*.sh")) + \
            list((self.root / ".agent-kit/githooks").glob("*"))
        for f in files:
            mode = f.stat().st_mode
            if not mode & stat.S_IXUSR:
                self.changed.append(f"{f.relative_to(self.root)}: made executable")
                if not self.check:
                    f.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    def git_hooks(self) -> None:
        def git(*args: str) -> subprocess.CompletedProcess:
            return subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True)
        if git("rev-parse", "--is-inside-work-tree").stdout.strip() != "true":
            self.notes.append("! Not a git repository yet: git hooks not enabled. Re-run after `git init`.")
            return
        current = git("config", "--get", "core.hooksPath").stdout.strip()
        wanted = ".agent-kit/githooks"
        if current == wanted:
            return
        default = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip(), "hooks")
        if current and (self.root / current).resolve() == default.resolve() and not any(default.glob("*")):
            return  # git's own folder, and empty: a temporary copy that Copier makes during an update
        if current:
            self.notes.append(f"! core.hooksPath is `{current}` (the project's own hooks): not changed. "
                              f"Call `{wanted}/pre-commit` and `{wanted}/commit-msg \"$1\"` from those hooks.")
            return
        hooks_dir = Path(git("rev-parse", "--path-format=absolute", "--git-path", "hooks").stdout.strip())
        own = [p.name for p in hooks_dir.glob("*") if not p.name.endswith(".sample")] if hooks_dir.is_dir() else []
        if own:
            self.notes.append(f"! The project already has git hooks in {hooks_dir} ({', '.join(own)}): "
                              f"not replaced. Either move them and run `git config core.hooksPath {wanted}`, "
                              f"or call `{wanted}/pre-commit` and `{wanted}/commit-msg` from them.")
            return
        self.changed.append(f"git config core.hooksPath {wanted}")
        if not self.check:
            git("config", "core.hooksPath", wanted)


def guard_command(script: str, agent: str) -> str:
    """Hook command that fails closed: exit 0 (allow/ask JSON) and 2 (deny) pass through;
    anything else (python3 missing = 127, crash) becomes a block. Timeouts are covered by
    `"onFailure": "block"` (Claude Code 2.1.295+)."""
    return (f'python3 {script} --agent {agent}; rc=$?; '
            'if [ "$rc" -ne 0 ] && [ "$rc" -ne 2 ]; then '
            'echo "[agent-kit] BLOCKED: the guard hook could not run (exit $rc: python3 or the '
            'script is missing?). Run scripts/agent-doctor.sh." >&2; rc=2; fi; exit $rc')


def desired_claude_settings(cfg: dict) -> dict:
    """The kit's part of .claude/settings.json, derived from the config."""
    br = cfg["branches"]
    allow = [
        "Bash(scripts/agent-verify.sh:*)", "Bash(./scripts/agent-verify.sh:*)",
        "Bash(scripts/agent-worktree.sh:*)", "Bash(./scripts/agent-worktree.sh:*)",
        "Bash(scripts/agent-doctor.sh:*)", "Bash(./scripts/agent-doctor.sh:*)",
        "Bash(python3 .agent-kit/hooks/kitconfig.py:*)",
        "Bash(git status:*)", "Bash(git diff:*)", "Bash(git log:*)", "Bash(git show:*)",
        "Bash(git fetch:*)", "Bash(git add:*)", "Bash(git commit:*)", "Bash(git worktree list:*)",
        f"Bash(git merge {br['remote']}/{br['base']}:*)",
        "Bash(git push:*)",
        # The guard narrows these: base must be the base branch, no merges, writes ask.
        "Bash(gh pr create:*)", "Bash(gh api:*)",
        "Bash(gh pr view:*)", "Bash(gh pr diff:*)", "Bash(gh pr checks:*)", "Bash(gh pr comment:*)",
        *(f"mcp__linear__{tool}" for tool in LINEAR_TOOLS),
    ]
    secrets = cfg["paths"]["secrets"] + [f"!{name}" for name in cfg["paths"]["secrets_allowed"]]
    deny = ["Bash(gh pr merge:*)"] + [f"{tool}({pattern})" for tool in ("Read", "Edit") for pattern in secrets]
    guard = guard_command('"$CLAUDE_PROJECT_DIR/.agent-kit/hooks/pre_tool_guard.py"', "claude")
    return {
        "enabledMcpjsonServers": ["linear"],
        "permissions": {"allow": allow, "deny": deny},
        "hooks": {"PreToolUse": [{
            "matcher": f"Bash|Monitor|Read|Grep|Edit|Write|MultiEdit|NotebookEdit|{LINEAR_MATCHER}",
            "hooks": [{"type": "command", "command": guard, "timeout": 30, "onFailure": "block"}],
        }]},
    }


def main() -> int:
    check = "--check" in sys.argv[1:]
    root = kitconfig.git_toplevel(Path.cwd()) or Path.cwd()
    if not (root / kitconfig.CONFIG_REL).exists():
        root = Path.cwd()
    try:
        cfg = kitconfig.load(root)
    except kitconfig.ConfigError as exc:
        print(f"✗ agent-kit config error: {exc}")
        return 1
    s = Setup(root, check)
    s.instructions()
    s.claude_settings(cfg)
    s.mcp()
    s.gitignore()
    s.executables()
    s.git_hooks()
    verb = "Would change" if check else "Changed"
    print(f"agent-kit setup in {root}")
    for line in s.changed:
        print(f"  {'~' if check else '✓'} {verb.lower()}: {line}")
    if not s.changed:
        print("  ✓ everything already up to date")
    for note in s.notes:
        print(f"  {note}")
    if not check and s.changed:
        print("Before you commit, review the changes with `git status` (`git diff` does not show new files) and run scripts/agent-doctor.sh.")
    failed = any(n.startswith("✗") for n in s.notes)
    return 1 if failed or (check and s.changed) else 0


if __name__ == "__main__":
    sys.exit(main())
