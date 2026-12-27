#!/usr/bin/env python3
"""scripts/agent-doctor.sh — read-only health check of the agent setup.

Checks git and its version, the remote branches and their protection on GitHub, gh, the tools the
configured commands need, the scanners, the config, the git hooks, the Claude Code version
and whether scripts/agent-setup.sh has anything left to apply.
Changes nothing (it only reads; it contacts the git remote and the GitHub API).
What a later step of the setup solves is listed apart, and does not count as a problem.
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
# The rules that GitHub must have on both branches: type in the API, level when it is missing, name on the page.
RULES = (("pull_request", "fail", "Require a pull request before merging"),
         ("required_status_checks", "fail", "Require status checks to pass"),
         ("non_fast_forward", "warn", "Block force pushes"),
         ("deletion", "warn", "Restrict deletions"))
PACKAGE_MANAGERS = {
    "JavaScript": {"package-lock.json": "npm", "npm-shrinkwrap.json": "npm", "pnpm-lock.yaml": "pnpm",
                   "yarn.lock": "yarn", "bun.lock": "bun", "bun.lockb": "bun"},
    "Python": {"uv.lock": "uv", "poetry.lock": "poetry", "Pipfile.lock": "pipenv"},
}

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


def check_scanners(cfg: dict, installing: bool) -> None:
    for name in cfg["scanners"]["required"] + cfg["scanners"]["advisory"]:
        if scanners.executable(name).exists():
            report("ok", f"scanner {name} is installed")
        else:
            report("later" if installing else "warn", f"scanner {name} is not installed here, only CI will run it. "
                   f"To install it: `{scanners.INSTALL_COMMAND}`" + (" (step 7.2, optional)" if installing else ""))


def check_branch(cfg: dict, branch: str) -> None:
    """The team key is in the branch name: with another one, the guard refuses the push and the PR."""
    if kitconfig.is_protected_branch(cfg, branch) or kitconfig.branch_regex(cfg).match(branch):
        report("ok", f"current branch: {branch}")
        return
    key = cfg["linear"]["team_key"]
    renamed = re.sub(r"^([a-z0-9]+)/[a-z0-9]+-([1-9]\d*-)", rf"\1/{key.lower()}-\2", branch)
    if not kitconfig.branch_regex(cfg).match(renamed):
        renamed = f"<type>/{key.lower()}-<number>-<words>"
    report("warn", f"the current branch `{branch}` does not have the form of an issue of the team {key}. "
                   f"To rename it: `git branch -m {renamed}`")


def check_lockfiles(root: Path) -> None:
    """Two package managers in one folder: each one installs different versions."""
    files = run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], root).stdout.splitlines()
    for language, managers in PACKAGE_MANAGERS.items():
        found: dict[Path, dict[str, str]] = {}
        for file in map(Path, files):
            if file.name in managers and (root / file).exists():
                found.setdefault(file.parent, {})[managers[file.name]] = file.name
        for folder, locks in sorted(found.items()):
            if len(locks) > 1:
                place = "the root folder" if folder == Path(".") else f"`{folder}/`"
                report("warn", f"{place} has lockfiles of {len(locks)} {language} package managers "
                               f"({', '.join(sorted(locks.values()))}): decide which one the project uses. A person "
                               "deletes the others")


# --------------------------------------------------------------------------- GitHub

def github(root: Path, path: str) -> tuple[object, str]:
    """(answer, "") or (None, why there is none)"""
    answer = run(["gh", "api", f"repos/{{owner}}/{{repo}}/{path}"], root)
    if answer.returncode != 0:
        return None, (answer.stderr.strip() or answer.stdout.strip() or "no answer")[:200]
    return json.loads(answer.stdout), ""


def classic_rules(data: dict) -> dict[str, set[str]]:
    """The rules of a classic branch protection, with the same names as in a ruleset."""
    checks = data.get("required_status_checks") or {}
    present = {
        "pull_request": "required_pull_request_reviews" in data,
        "required_status_checks": bool(checks),  # it can be on without any check
        "non_fast_forward": not data.get("allow_force_pushes", {}).get("enabled"),
        "deletion": not data.get("allow_deletions", {}).get("enabled"),
    }
    contexts = {*checks.get("contexts", []), *(c["context"] for c in checks.get("checks", []))}
    return {rule: contexts for rule, is_there in present.items() if is_there}


def required_checks(rule: dict) -> set[str]:
    return {c["context"] for c in rule.get("parameters", {}).get("required_status_checks", [])}


def why_missing(label: str, active: list[dict], rulesets: list[dict]) -> str:
    """Somebody made a ruleset, but the branch does not have this rule."""
    here = {rule["ruleset_id"] for rule in active}
    names = {"here": [], "elsewhere": [], "off": []}
    for ruleset in rulesets:
        place = "here" if ruleset["id"] in here else "elsewhere" if ruleset["enforcement"] == "active" else "off"
        names[place].append(f"`{ruleset['name']}`" + (f" ({ruleset['enforcement']})" if place == "off" else ""))
    if names["here"]:
        return f"\"{label}\" is off in the ruleset {', '.join(names['here'])}: turn it on"
    if names["elsewhere"]:
        return (f"the ruleset {', '.join(names['elsewhere'])} is active but has no rule for this branch: add it in "
                "\"Target branches\"")
    return f"the ruleset {', '.join(names['off'])} is not enforced: set \"Enforcement status\" to Active"


def check_protection(root: Path, branch: str, check: str, installing: bool) -> None:
    """Does GitHub itself enforce each rule on this branch, also for the login that agents share with you?"""
    ref = quote(branch, safe="")
    unknown = f"could NOT check the protection of `{branch}` on GitHub, so do not assume it exists: "
    active, error = github(root, f"rules/branches/{ref}?per_page=100")
    rulesets, list_error = github(root, "rulesets?per_page=100&targets=branch")
    if active is None or rulesets is None:
        report("warn", unknown + (error or list_error))
        return
    data, error = github(root, f"branches/{ref}/protection")
    classic = classic_rules(data) if data else {}
    classic_unreadable = "" if data or "Branch not protected" in error else error
    strict = bool(data) and data.get("enforce_admins", {}).get("enabled", False)
    if not active and not classic:
        if classic_unreadable:
            report("warn", unknown + f"no ruleset covers it, and its classic protection is not readable ({error})")
        elif rulesets:
            report("fail", f"`{branch}` has no rules: {why_missing('', active, rulesets)}")
        else:
            report("later" if installing else "fail",
                   f"GitHub shows no ruleset for `{branch}`. Either it was not saved, or your plan does not include "
                   "rulesets for this repository: look at Settings → Rulesets"
                   + (" (step 8 of SETUP.md, after the first check has run)" if installing else ""))
        return

    details = {i: github(root, f"rulesets/{i}")[0] or {} for i in sorted({rule["ruleset_id"] for rule in active})}
    for kind, level, label in RULES:
        rules = [rule for rule in active if rule["type"] == kind]
        by_classic = kind in classic
        contexts = None  # of every source, only for the rule about the checks
        if kind == "required_status_checks" and (rules or by_classic):
            contexts = {c for rule in rules for c in required_checks(rule)} | classic.get(kind, set())
            # Only the sources that require our check count: another one can be easy to bypass.
            rules = [rule for rule in rules if check in required_checks(rule)]
            by_classic = check in classic.get(kind, set())
        bypass = {details[rule["ruleset_id"]].get("current_user_can_bypass") for rule in rules}
        if "never" in bypass or (by_classic and strict):
            report("ok", f"`{branch}`: \"{label}\" is on, also for you")
        elif None in bypass:
            report("warn", unknown + f"it does not say who can bypass \"{label}\"")
        elif bypass or by_classic:
            report("fail", f"`{branch}`: \"{label}\" is on, but your login can bypass it, and so can an agent that uses "
                           "it: " + ("empty the \"Bypass list\" of the ruleset" if bypass else
                                     "turn on \"Do not allow bypassing the above settings\" in classic protection"))
        elif contexts:
            report(level, f"`{branch}` requires {', '.join(f'`{c}`' for c in sorted(contexts))}, but the job is called "
                          f"`{check}`: GitHub would wait for a check that never comes. Require `{check}`")
        elif contexts is not None:
            report(level, f"`{branch}`: \"{label}\" is on, but no check is selected: add `{check}`")
        elif classic_unreadable:
            report("warn", unknown + f"no ruleset has \"{label}\", and its classic protection is not readable ({error})")
        elif classic and not active:
            report(level, f"`{branch}`: \"{label}\" is off in classic protection")
        else:
            report(level, f"`{branch}`: {why_missing(label, active, rulesets)}")
    for ruleset in details.values():
        if ruleset.get("bypass_actors") and ruleset.get("current_user_can_bypass") == "never":
            report("warn", f"`{branch}`: the \"Bypass list\" of the ruleset `{ruleset['name']}` is not empty, so somebody "
                           "else can skip its rules")
    if active and classic:
        report("warn", f"`{branch}` also has a classic protection rule. Both apply, and the strictest one wins: delete "
                       "the classic one (Settings → Branches), so that there is only one place to look")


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
    rules = root / "AGENTS.project.md"
    pending = rules.exists() and "Project setup: pending" in rules.read_text(encoding="utf-8").replace("**", "")
    # Until the kit is in the base branch, the steps of SETUP.md that come after the merge are not done yet.
    installing = run(["git", "cat-file", "-e", f"{br['remote']}/{br['base']}:{kitconfig.CONFIG_REL}"], root).returncode != 0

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
        report("later" if pending else "fail", "no [commands].verify configured: agents cannot deliver anything"
               + (". /start-project finds the commands (step 6 of SETUP.md)" if pending else ""))
    if pending:
        report("later", "AGENTS.project.md says that the project setup is pending: run /start-project (step 6 of SETUP.md)")
    check_lockfiles(root)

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
            check_protection(root, b, kitconfig.ci_check_name(root), installing)
    branch = run(["git", "symbolic-ref", "--short", "-q", "HEAD"], root).stdout.strip()
    if branch:
        check_branch(cfg, branch)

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
    check_scanners(cfg, installing)
    return finish()


def finish() -> int:
    icons = {"ok": "✓", "warn": "!", "fail": "✗"}
    for level, msg in results:
        if level != "later":
            print(f"{icons[level]} {msg}")
    expected = [msg for level, msg in results if level == "later"]
    if expected:
        print("\nExpected at this point of the setup, a later step solves it:")
        print("\n".join(f"… {msg}" for msg in expected))
    fails = sum(1 for level, _ in results if level == "fail")
    warnings = sum(1 for level, _ in results if level == "warn")
    print(f"\n{f'{fails} problem(s) to fix' if fails else 'OK'}, {warnings} warning(s)."
          " Linear itself is checked by the agent with /setup-check.")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
