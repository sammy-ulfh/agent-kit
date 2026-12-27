"""Shared plumbing for agent-kit hooks.

Claude Code, Codex and Antigravity send different JSON payloads and expect different
answers. This module turns a payload into a ``ToolEvent`` and a decision back into
what the calling agent understands, so the policy (``pre_tool_guard.py``) is written once.

Repository roots are resolved **per action**: from the directory of each file an action
touches, or from the working directory of each shell command. A session started in the
main checkout that edits files in a sibling worktree is therefore checked against that
worktree (and its config), never treated as "outside the repo".

Payload shapes:
  * Claude Code / Codex: {"tool_name", "tool_input": {...}, "cwd", ...}
      shell: Bash (tool_input.command) · edits: Edit/Write/MultiEdit/NotebookEdit
      (file_path / notebook_path), Codex apply_patch (patch text) · reads: Read
      (file_path), Grep (path, glob) · MCP: mcp__<server>__<tool>
  * Antigravity (unverified): {"toolCall": {"name", "args"}, "workspacePaths"}
      run_command (CommandLine, Cwd), write_to_file / replace_file_content /
      multi_replace_file_content (TargetFile), view_file (AbsolutePath)

Answers:
  * Claude Code / Codex: exit 2 + stderr = block (reason goes to the model);
    JSON {"hookSpecificOutput": {"permissionDecision": "ask"}} on stdout = ask.
  * Antigravity: JSON {"decision": "deny"|"ask", "reason"} on stdout.
  * Codex cannot show a prompt, so "ask" is a block that tells the human to run it.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import kitconfig

AGENTS = ("claude", "codex", "antigravity")
TAG = "[agent-kit]"

# The kit's own checkout (where this file lives). Used only as a fallback when an
# action's repository has no agent-kit config of its own.
KIT_ROOT = Path(__file__).resolve().parents[2]

SHELL_TOOLS = {"Bash", "Monitor", "run_command", "shell", "local_shell", "exec_command"}
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "apply_patch",
              "write_to_file", "replace_file_content", "multi_replace_file_content"}
READ_TOOLS = {"Read", "Grep", "NotebookRead", "view_file"}

_PATCH_FILE_RE = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.+?)\s*$", re.M)
_PATCH_MOVE_RE = re.compile(r"^\*\*\* Move to: (.+?)\s*$", re.M)


@dataclass
class ToolEvent:
    agent: str
    tool_name: str
    kind: str                      # shell | edit | read | mcp | other
    cwd: str
    command: str = ""
    paths: list[str] = field(default_factory=list)   # absolute paths touched or read
    patterns: list[str] = field(default_factory=list)  # Grep glob patterns


# --------------------------------------------------------------------------- input

def parse_args(description: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--agent", choices=AGENTS, required=True)
    return parser.parse_args()


def read_payload() -> dict:
    data = sys.stdin.read()
    payload = json.loads(data) if data.strip() else {}
    if not isinstance(payload, dict):
        raise ValueError("hook payload is not a JSON object")
    return payload


def absolute(path: str, cwd: str) -> str:
    p = Path(os.path.expanduser(str(path)))
    if not p.is_absolute():
        p = Path(cwd) / p
    return os.path.normpath(str(p))


def parse_event(agent: str, payload: dict) -> ToolEvent:
    if agent == "antigravity":
        call = payload.get("toolCall") or {}
        name = str(call.get("name", ""))
        args = call.get("args") or {}
        if isinstance(args, str):
            args = json.loads(args)
        workspaces = payload.get("workspacePaths") or [os.getcwd()]
        cwd = str(args.get("Cwd") or workspaces[0])
        event = ToolEvent(agent, name, "other", cwd)
        if name in SHELL_TOOLS:
            event.kind, event.command = "shell", str(args.get("CommandLine") or args.get("command") or "")
        elif name in EDIT_TOOLS | READ_TOOLS:
            event.kind = "edit" if name in EDIT_TOOLS else "read"
            target = args.get("TargetFile") or args.get("AbsolutePath") or args.get("file_path")
            if target:
                event.paths.append(absolute(target, cwd))
        elif name.startswith("mcp"):
            event.kind = "mcp"
        return event

    name = str(payload.get("tool_name", ""))
    tool_input = payload.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        tool_input = {"command": tool_input}
    cwd = str(payload.get("cwd") or os.getcwd())
    event = ToolEvent(agent, name, "other", cwd)

    if name == "apply_patch":
        event.kind = "edit"
        patch = tool_input.get("command") or tool_input.get("patch") or tool_input.get("input") or ""
        if isinstance(patch, list):
            patch = "\n".join(map(str, patch))
        found = [p for _, p in _PATCH_FILE_RE.findall(str(patch))] + _PATCH_MOVE_RE.findall(str(patch))
        event.paths = [absolute(p, cwd) for p in found]
    elif name in SHELL_TOOLS:
        cmd = tool_input.get("command", "")
        event.kind = "shell"
        event.command = " ".join(map(str, cmd)) if isinstance(cmd, list) else str(cmd)
    elif name in EDIT_TOOLS:
        event.kind = "edit"
        target = tool_input.get("file_path") or tool_input.get("notebook_path") or tool_input.get("path")
        if target:
            event.paths.append(absolute(target, cwd))
    elif name in READ_TOOLS:
        event.kind = "read"
        target = tool_input.get("file_path") or tool_input.get("notebook_path") or tool_input.get("path")
        if target:
            event.paths.append(absolute(target, cwd))
        if tool_input.get("glob"):
            event.patterns.append(str(tool_input["glob"]))
    elif name.startswith("mcp__") or name.startswith("mcp."):
        event.kind = "mcp"
    return event


# --------------------------------------------------------------------------- repositories

_ROOTS: dict[str, Path | None] = {}
_CONFIGS: dict[str, dict] = {}


def existing_dir(path: str) -> Path:
    """Nearest existing directory at or above ``path`` (files may not exist yet)."""
    p = Path(path)
    if os.path.isdir(p):  # unlike is_dir(), no error for a name that is too long
        return p
    for parent in p.parents:
        if os.path.isdir(parent):
            return parent
    return Path("/")


def repo_root(path: str) -> Path | None:
    """Top level of the git work tree containing ``path`` (file or directory)."""
    d = str(existing_dir(path))
    if d not in _ROOTS:
        _ROOTS[d] = kitconfig.git_toplevel(d)
    return _ROOTS[d]


def config_for(root: Path | None) -> dict:
    """Config of the repository ``root``; falls back to the kit's own checkout.
    Raises kitconfig.ConfigError when no valid config exists (callers fail closed)."""
    candidates = [root] if root and (root / kitconfig.CONFIG_REL).exists() else []
    candidates.append(KIT_ROOT)
    key = str(candidates[0])
    if key not in _CONFIGS:
        _CONFIGS[key] = kitconfig.load(candidates[0])
    return _CONFIGS[key]


def relative_to_root(path: str) -> tuple[Path | None, str]:
    root = repo_root(path)
    if root is None:
        return None, path
    try:
        resolved = Path(path).resolve()
        return root, resolved.relative_to(root.resolve()).as_posix()
    except ValueError:
        return None, path


def git(*args: str, cwd: str | Path) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=15)


def current_branch(cwd: str | Path) -> str:
    """Branch checked out in the work tree at ``cwd``; empty when detached or not a repo."""
    if not os.path.isdir(cwd):
        return ""
    out = git("symbolic-ref", "--short", "-q", "HEAD", cwd=cwd)
    return out.stdout.strip() if out.returncode == 0 else ""


def stamp_dir(cwd: str | Path) -> Path | None:
    out = git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=cwd)
    if out.returncode != 0:
        return None
    return Path(out.stdout.strip()) / "agent-kit" / "verified"


def is_clean(cwd: str | Path) -> bool:
    out = git("status", "--porcelain", cwd=cwd)
    return out.returncode == 0 and not out.stdout.strip()


def head_verified(cwd: str | Path) -> bool:
    """True when scripts/agent-verify.sh passed on the current HEAD with a clean tree."""
    head = git("rev-parse", "HEAD", cwd=cwd)
    sdir = stamp_dir(cwd)
    return head.returncode == 0 and sdir is not None and (sdir / head.stdout.strip()).is_file()


# --------------------------------------------------------------------------- output

def allow() -> None:
    sys.exit(0)


def deny(agent: str, reason: str) -> None:
    reason = f"{TAG} BLOCKED: {reason}"
    if agent == "antigravity":
        print(json.dumps({"decision": "deny", "reason": reason}))
        sys.exit(0)
    print(reason, file=sys.stderr)
    sys.exit(2)


def ask(agent: str, reason: str) -> None:
    reason = f"{TAG} needs human approval: {reason}"
    if agent == "claude":
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": reason,
        }}))
        sys.exit(0)
    if agent == "antigravity":
        print(json.dumps({"decision": "ask", "reason": reason}))
        sys.exit(0)
    print(f"{reason} Codex cannot ask: the human must run this command.", file=sys.stderr)
    sys.exit(2)
