#!/usr/bin/env python3
"""scripts/agent-doctor.sh — read-only health check of the agent setup.

Checks git and its version, the remote branches and their protection on GitHub, gh, the tools the
configured commands need, the scanners, the config, the git hooks, the Claude Code version
and whether scripts/agent-setup.sh has anything left to apply.
Changes nothing (it only reads; it contacts the git remote and the GitHub API).
Exit 1 when something must be fixed. What it cannot check is reported as a warning.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kitconfig  # noqa: E402
import scanners  # noqa: E402

# Older versions ignore `"onFailure": "block"`: a guard that times out would let the action through.
MIN_CLAUDE = (2, 1, 295)
MIN_GIT = (2, 36)  # `git log --remerge-diff`, which the Gitleaks scan needs
CI_CHECK = "agent-verify"  # the job name in .github/workflows/agent-verify.yml

results: list[tuple[str, str]] = []


def report(level: str, msg: str) -> None:
    results.append((level, msg))


def run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(cmd, 127, "", str(exc))


def check_git(root: Path) -> None:
    out = run(["git", "--version"], root).stdout.strip()
    version = re.search(r"(\d+)\.(\d+)", out)
    needed = ".".join(map(str, MIN_GIT))
    if not version:
        report("warn", f"could not read the Git version (`git --version` printed `{out[:60]}`); "
                       f"{needed} or later is required")
    elif tuple(map(int, version.groups())) < MIN_GIT:
        report("fail", f"Git {version[0]} is too old: {needed} or later is required, because the secret scan "
                       "fails with older versions")
    else:
        report("ok", f"Git {version[0]} (>= {needed})")


def check_claude(root: Path) -> None:
    if not shutil.which("claude"):
        report("warn", "claude CLI not found (Claude Code is the primary agent)")
        return
    out = run(["claude", "--version"], root).stdout.strip()
    version = re.match(r"(\d+)\.(\d+)\.(\d+)", out)
    needed = ".".join(map(str, MIN_CLAUDE))
    if not version:
        report("warn", f"could not read the Claude Code version (`claude --version` printed `{out[:60]}`); "
                       f"{needed} or later is required")
    elif tuple(map(int, version.groups())) < MIN_CLAUDE:
        report("fail", f"Claude Code {version[0]} is too old: {needed} or later is required, because older "
                       "versions let the action through when the guard hook times out. Run `claude update`")
    else:
        report("ok", f"Claude Code {version[0]} (>= {needed})")


def check_scanners(cfg: dict) -> None:
    for name in cfg["scanners"]["required"] + cfg["scanners"]["advisory"]:
        if scanners.executable(name).exists():
            report("ok", f"scanner {name} is installed")
        else:
            report("warn", f"scanner {name} is not installed here, only CI will run it. "
                           f"To install it: `{scanners.INSTALL_COMMAND}`")


def can_bypass(root: Path, ruleset_id: int) -> bool | None:
    """Can the login that agents share with you skip this ruleset? None: GitHub does not say."""
    answer = run(["gh", "api", f"repos/{{owner}}/{{repo}}/rulesets/{ruleset_id}"], root)
    bypass = json.loads(answer.stdout).get("current_user_can_bypass") if answer.returncode == 0 else None
    return None if bypass is None else bypass != "never"


def check_protection(root: Path, branch: str) -> None:
    """Does GitHub itself require a pull request and the CI check on this branch, also for you?"""
    ref = quote(branch, safe="")
    unknown = f"could NOT check the protection of `{branch}` on GitHub, so do not assume it exists: "
    rules = run(["gh", "api", f"repos/{{owner}}/{{repo}}/rules/branches/{ref}?per_page=100"], root)
    if rules.returncode != 0:
        report("warn", unknown + (rules.stderr.strip() or "no answer")[:200])
        return
    needs_pr, checks, bypassed = False, set(), False
    for rule in json.loads(rules.stdout):
        if rule["type"] not in ("pull_request", "required_status_checks"):
            continue
        bypass = can_bypass(root, rule["ruleset_id"])
        if bypass is None:
            report("warn", unknown + f"it does not say who can bypass the ruleset {rule['ruleset_id']}")
            return
        if bypass:
            bypassed = True
        elif rule["type"] == "pull_request":
            needs_pr = True
        else:
            checks |= {c["context"] for c in rule["parameters"]["required_status_checks"]}
    if not needs_pr or CI_CHECK not in checks:  # maybe it uses classic branch protection
        classic = run(["gh", "api", f"repos/{{owner}}/{{repo}}/branches/{ref}/protection"], root)
        if classic.returncode == 0:
            data = json.loads(classic.stdout)
            if data.get("enforce_admins", {}).get("enabled"):
                needs_pr = needs_pr or "required_pull_request_reviews" in data
                checks |= set(data.get("required_status_checks", {}).get("contexts", []))
            else:
                bypassed = True
        elif "Branch not protected" not in classic.stderr + classic.stdout:
            report("warn", unknown + "its rulesets are not enough and its classic protection is not readable "
                                     f"({classic.stderr.strip()[:120]})")
            return
    missing = [what for what, present in (("a pull request", needs_pr),
                                          (f"the `{CI_CHECK}` check", CI_CHECK in checks)) if not present]
    if missing and bypassed:
        report("fail", f"`{branch}` has protection on GitHub, but your login can bypass it, and so can an agent that "
                       "uses it: remove yourself from the bypass list, or turn on \"Do not allow bypassing the "
                       "above settings\" in classic protection")
    elif missing:
        report("fail", f"GitHub does not require {' or '.join(missing)} on `{branch}`: "
                       "without it nothing enforces the verification (docs/agent-process.md, GitHub setup)")
    else:
        report("ok", f"GitHub requires a pull request and the `{CI_CHECK}` check on `{branch}`, also from you")


def main() -> int:
    here = Path.cwd()
    root = kitconfig.git_toplevel(here)
    if root is None:
        print("✗ not inside a git repository")
        return 1
    report("ok", f"git repository: {root}")
    if sys.version_info >= (3, 11):
        report("ok", f"python {sys.version.split()[0]}")
    else:
        report("fail", "python 3.11+ is required")
    try:
        cfg = kitconfig.load(root)
        report("ok", "config .agent-kit/config.toml is valid")
    except kitconfig.ConfigError as exc:
        report("fail", f"config: {exc}")
        return finish()
    br = cfg["branches"]

    # Tools
    check_git(root)
    tools = {"git", "gh", "python3"}
    for cmd in cfg["commands"]["install"] + cfg["commands"]["verify"]:
        first = cmd["run"].split()[0] if cmd["run"].split() else ""
        if first and "/" not in first and "=" not in first and first not in {"cd", "bash", "sh"}:
            tools.add(first)
    for tool in sorted(tools):
        report("ok" if shutil.which(tool) else "fail", f"tool `{tool}` {'found' if shutil.which(tool) else 'NOT found'}")
    if shutil.which("gh"):
        auth = run(["gh", "auth", "status"], root)
        report("ok" if auth.returncode == 0 else "fail",
               "gh is authenticated" if auth.returncode == 0 else "gh is not authenticated: run `gh auth login`")
    if not cfg["commands"]["verify"]:
        report("fail", "no [commands].verify configured: agents cannot deliver anything")

    # Remote and branches
    remote = br["remote"]
    url = run(["git", "remote", "get-url", remote], root)
    if url.returncode != 0:
        report("fail", f"remote `{remote}` is not configured")
    else:
        heads = run(["git", "ls-remote", "--heads", remote], root)
        names = {line.split("refs/heads/", 1)[1] for line in heads.stdout.splitlines() if "refs/heads/" in line}
        if heads.returncode != 0:
            report("warn", f"could not list branches on `{remote}`: {heads.stderr.strip()[:120]}")
        for b in (br["base"], br["production"]):
            report("ok" if b in names else "fail",
                   f"branch `{b}` {'exists' if b in names else 'is missing'} on `{remote}`")
            check_protection(root, b)
    branch = run(["git", "symbolic-ref", "--short", "-q", "HEAD"], root).stdout.strip()
    if branch:
        report("ok", f"current branch: {branch}")

    # Git hooks
    hooks_path = run(["git", "config", "--get", "core.hooksPath"], root).stdout.strip()
    if hooks_path == ".agent-kit/githooks":
        report("ok", "git hooks enabled (core.hooksPath = .agent-kit/githooks)")
    elif hooks_path:
        report("warn", f"core.hooksPath = {hooks_path}: make sure it calls .agent-kit/githooks/pre-commit and commit-msg")
    else:
        report("fail", "git hooks are not enabled: run scripts/agent-setup.sh")
    for name in ("pre-commit", "commit-msg"):
        hook = root / ".agent-kit/githooks" / name
        ok = hook.exists() and hook.stat().st_mode & 0o100
        report("ok" if ok else "fail", f"git hook {name} {'is executable' if ok else 'is missing or not executable'}")

    # Agent wiring
    setup = run([sys.executable, str(Path(__file__).with_name("integrate.py")), "--check"], root)
    if setup.returncode == 0:
        report("ok", "AGENTS.md, CLAUDE.md, .claude/settings.json, .mcp.json and .gitignore are in sync")
    else:
        detail = "; ".join(line.strip() for line in setup.stdout.splitlines()[1:] if line.strip())
        report("fail", f"scripts/agent-setup.sh has pending changes: {detail[:400]}")
    check_claude(root)
    check_scanners(cfg)
    return finish()


def finish() -> int:
    icons = {"ok": "✓", "warn": "!", "fail": "✗"}
    for level, msg in results:
        print(f"{icons[level]} {msg}")
    fails = sum(1 for level, _ in results if level == "fail")
    warnings = sum(1 for level, _ in results if level == "warn")
    print(f"\n{f'{fails} problem(s) to fix' if fails else 'OK'}, {warnings} warning(s)."
          " Linear itself is checked by the agent with /setup-check.")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
