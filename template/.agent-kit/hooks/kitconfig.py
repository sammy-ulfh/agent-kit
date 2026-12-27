#!/usr/bin/env python3
"""agent-kit configuration: load, validate and query `.agent-kit/config.toml`.

This file is the only place that knows the config schema. Hooks, scripts, the
generated Claude settings and CI all go through it, so no rule is written twice.
The values live only in the project's config: a key that is missing or misspelled is an
error, never a silent default, because it could switch off a protection.

CLI (for shell scripts and agents):
    kitconfig.py check                 validate the config
    kitconfig.py show                  human summary (agents read this)
    kitconfig.py ruleset               the GitHub ruleset for the protected branches, as JSON. A person creates it:
        kitconfig.py ruleset | gh api --method POST 'repos/{owner}/{repo}/rulesets' --input -
Options: --root DIR (default: git top level of the current directory)
"""
from __future__ import annotations

import datetime
import json
import re
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

if sys.version_info < (3, 11):  # tomllib
    sys.exit("agent-kit needs Python 3.11 or newer (found %s)." % sys.version.split()[0])
import tomllib  # noqa: E402

CONFIG_REL = ".agent-kit/config.toml"
WORKFLOW_REL = ".github/workflows/agent-verify.yml"

SCHEMA: dict = {
    "project": {"name": str},
    "linear": {
        "team_key": str,
        "project": str,
        "states": {"todo": str, "in_progress": str, "in_review": str, "done": str},
        "labels": {"ready": str, "needs_human": str, "found": str},
    },
    "branches": {"remote": str, "base": str, "production": str, "protected": list, "types": list,
                 "worktree_path": str},
    "commits": {"types": list},
    "commands": {"install": list, "verify": list, "forbidden": list, "ask": list},
    "paths": {"setup": list, "protected": list, "lockfiles": list, "secrets": list, "secrets_allowed": list},
    "verify": {"max_attempts": int},
    "scanners": {"required": list, "advisory": list, "exceptions": list},
}
# Lists that only add rules or exceptions. Leaving one out means that there are none.
OPTIONAL = {"commands.forbidden", "scanners.exceptions"}
SCANNERS = ("gitleaks", "osv-scanner", "zizmor", "semgrep")


class ConfigError(Exception):
    """The config is missing or invalid. Hooks fail closed on this."""


# --------------------------------------------------------------------------- loading

def git_toplevel(start: str | Path) -> Path | None:
    try:
        out = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return Path(out.stdout.strip()) if out.returncode == 0 and out.stdout.strip() else None


def _check_keys(table: dict, schema: dict, prefix: str = "") -> None:
    """`table` must have exactly the keys of `schema`, with their types."""
    _known_keys(table, schema, prefix)
    for key, expected in schema.items():
        name = prefix + key
        if key not in table and name in OPTIONAL:
            table[key] = []
        elif key not in table:
            raise ConfigError(f"missing key `{name}`")
        elif isinstance(expected, dict):
            if not isinstance(table[key], dict):
                raise ConfigError(f"{name} must be a table")
            _check_keys(table[key], expected, f"{name}.")
        elif type(table[key]) is not expected:
            raise ConfigError(f"{name} must be a {'string' if expected is str else 'whole number' if expected is int else 'list'}")
        elif expected is str and not table[key].strip():
            raise ConfigError(f"{name} must not be empty")


def _known_keys(table: dict, known: Iterable[str], prefix: str) -> None:
    for key in table:
        if key not in known:
            raise ConfigError(f"unknown key `{prefix}{key}` (known: {', '.join(known)})")


def _commands(items, where: str) -> list[dict]:
    """Normalise a list of commands: "cmd" or {name, run} -> {name, run}."""
    out = []
    for i, item in enumerate(items):
        if isinstance(item, str) and item.strip():
            out.append({"name": item, "run": item})
        elif isinstance(item, dict) and isinstance(item.get("run"), str) and item["run"].strip():
            _known_keys(item, ("name", "run"), f"{where}[{i}].")
            out.append({"name": str(item.get("name") or item["run"]), "run": item["run"]})
        else:
            raise ConfigError(f"{where}[{i}] must be a non-empty string or a table with `run`")
    return out


def _patterns(items, where: str) -> list[dict]:
    """[{pattern, message}] with compiled regexes."""
    out = []
    for i, item in enumerate(items):
        if not isinstance(item, dict) or not isinstance(item.get("pattern"), str):
            raise ConfigError(f"{where}[{i}] needs a `pattern` string")
        _known_keys(item, ("pattern", "message"), f"{where}[{i}].")
        try:
            rx = re.compile(item["pattern"])
        except re.error as exc:
            raise ConfigError(f"{where}[{i}].pattern is not a valid regex: {exc}") from exc
        out.append({"pattern": item["pattern"], "regex": rx,
                    "message": str(item.get("message") or f"matches `{item['pattern']}`")})
    return out


def _str_list(value: list, where: str) -> list[str]:
    if not all(isinstance(v, str) and v for v in value):
        raise ConfigError(f"{where} must be a list of non-empty strings")
    return value


def _scanners(section: dict) -> None:
    for group in ("required", "advisory"):
        for name in _str_list(section[group], f"scanners.{group}"):
            if name not in SCANNERS:
                raise ConfigError(f"scanners.{group}: unknown scanner `{name}` (known: {', '.join(SCANNERS)})")
    for i, item in enumerate(section["exceptions"]):
        where = f"scanners.exceptions[{i}]"
        if not isinstance(item, dict) or item.get("scanner") not in SCANNERS:
            raise ConfigError(f"{where}.scanner must be one of: {', '.join(SCANNERS)}")
        _known_keys(item, ("scanner", "id", "path", "reason", "expires"), f"{where}.")
        for key in ("id", "path", "reason"):
            if not isinstance(item.get(key), str) or not item[key].strip():
                raise ConfigError(f"{where}.{key} must be a non-empty string")
        if type(item.get("expires")) is not datetime.date:
            raise ConfigError(f"{where}.expires must be a date without quotes, e.g. 2027-03-31")


def validate(cfg: dict) -> dict:
    _check_keys(cfg, SCHEMA)
    br = cfg["branches"]
    if not re.fullmatch(r"[A-Z][A-Z0-9]{0,9}", cfg["linear"]["team_key"]):
        raise ConfigError("linear.team_key must be the Linear team key in capitals, e.g. ABC")
    _str_list(br["protected"], "branches.protected")
    for k in ("base", "production"):
        if br[k] not in br["protected"]:
            raise ConfigError(f"branches.{k} (`{br[k]}`) must also be in branches.protected")
    for section in ("branches", "commits"):
        for t in _str_list(cfg[section]["types"], f"{section}.types"):
            if not re.fullmatch(r"[a-z][a-z0-9]*", t):
                raise ConfigError(f"{section}.types: `{t}` must be lowercase letters/digits")
    cmds = cfg["commands"]
    for k in ("install", "verify"):
        cmds[k] = _commands(cmds[k], f"commands.{k}")
    for k in ("forbidden", "ask"):
        cmds[k] = _patterns(cmds[k], f"commands.{k}")
    for k in cfg["paths"]:
        _str_list(cfg["paths"][k], f"paths.{k}")
    if cfg["verify"]["max_attempts"] < 1:
        raise ConfigError("verify.max_attempts must be at least 1")
    _scanners(cfg["scanners"])
    return cfg


def load(root: str | Path) -> dict:
    path = Path(root) / CONFIG_REL
    try:
        with open(path, "rb") as fh:
            raw = tomllib.load(fh)
    except FileNotFoundError as exc:
        raise ConfigError(f"{path} not found. Install agent-kit or run scripts/agent-setup.sh.") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path} is not valid TOML ({exc}). Look for merge-conflict markers.") from exc
    try:
        return validate(raw)
    except ConfigError as exc:
        raise ConfigError(f"{path}: {exc}") from exc


# --------------------------------------------------------------------------- derived rules

def branch_regex(cfg: dict) -> re.Pattern:
    types = "|".join(map(re.escape, cfg["branches"]["types"]))
    key = re.escape(cfg["linear"]["team_key"].lower())
    return re.compile(rf"^({types})/{key}-[1-9][0-9]*(-[a-z0-9]+){{1,6}}$")


def commit_regex(cfg: dict) -> re.Pattern:
    types = "|".join(map(re.escape, cfg["commits"]["types"]))
    key = re.escape(cfg["linear"]["team_key"])
    return re.compile(rf"^({types})(\([a-z0-9][a-z0-9._/-]*\))?!?: \S.* \({key}-[1-9][0-9]*\)$")


def issue_id_from_branch(cfg: dict, branch: str) -> str | None:
    m = re.match(rf"^[a-z0-9]+/({re.escape(cfg['linear']['team_key'].lower())}-[0-9]+)", branch)
    return m.group(1).upper() if m else None


def is_protected_branch(cfg: dict, name: str) -> bool:
    name = name.removeprefix("refs/heads/")
    return name in cfg["branches"]["protected"]


def _glob_to_regex(pattern: str) -> re.Pattern:
    """gitignore-like: `**` crosses directories, `*`/`?` stay in one segment.
    A pattern without `/` matches the file name at any depth."""
    pat = pattern.strip().lstrip("/")
    anchored = "/" in pattern.strip().rstrip("/")
    out, i = "", 0
    while i < len(pat):
        if pat.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif pat.startswith("**", i):
            out += ".*"
            i += 2
        elif pat[i] == "*":
            out += "[^/]*"
            i += 1
        elif pat[i] == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(pat[i])
            i += 1
    if pat.endswith("/"):
        out += ".*"
    return re.compile(("^" if anchored else "^(?:.*/)?") + out + "$")


def path_matches(relpath: str, patterns: list[str]) -> bool:
    rel = relpath[2:] if relpath.startswith("./") else relpath
    return any(_glob_to_regex(p).match(rel) for p in patterns if p.strip())


def is_secret_name(cfg: dict, name: str) -> bool:
    base = PurePosixPath(name).name
    paths = cfg["paths"]
    return path_matches(base, paths["secrets"]) and not path_matches(base, paths["secrets_allowed"])


def ci_check_name(root: Path) -> str:
    """The name GitHub gives to the check: the `name` of the job that runs the verification, or its key."""
    try:
        jobs = (root / WORKFLOW_REL).read_text(encoding="utf-8").partition("\njobs:")[2]
    except OSError:
        jobs = ""
    for key, body in re.findall(r"(?ms)^  ([\w-]+):(.*?)(?=^  [\w-]+:|\Z)", jobs):
        if "agent-verify.sh" in body:
            name = re.search(r"""(?m)^    name: *(?:"(.+?)"|'(.+?)'|(.+?)) *(?:#.*)?$""", body)
            return next(filter(None, name.groups())) if name else key
    return "agent-verify"


# --------------------------------------------------------------------------- CLI

def _summary(cfg: dict) -> str:
    lin, br, cmds = cfg["linear"], cfg["branches"], cfg["commands"]
    key = lin["team_key"]
    lines = [
        f"Project:        {cfg['project']['name']}",
        f"Linear:         team {key} (issues like {key}-42), project \"{lin['project']}\"",
        "States:         " + ", ".join(f"{k}=\"{v}\"" for k, v in lin["states"].items()),
        "Labels:         " + ", ".join(f"{k}=\"{v}\"" for k, v in lin["labels"].items()),
        f"Issue types:    {', '.join(br['types'])} (Linear labels = branch types)",
        f"Base branch:    {br['base']} (all work branches start from {br['remote']}/{br['base']})",
        f"Production:     {br['production']} (humans only)",
        f"Protected:      {', '.join(br['protected'])}",
        f"Branch name:    <type>/{key.lower()}-<n>-<words>, e.g. {br['types'][0]}/{key.lower()}-42-email-login",
        f"Commit subject: type(scope): description ({key}-42); types: {', '.join(cfg['commits']['types'])}",
        f"Worktree path:  {br['worktree_path']}",
        "Install:        " + ("; ".join(c["run"] for c in cmds["install"]) or "(none)"),
        "Verify:         " + ("; ".join(c["run"] for c in cmds["verify"]) or "(none configured!)"),
        f"Max verify attempts before needs-human: {cfg['verify']['max_attempts']}",
        f"Scanners:       required: {', '.join(cfg['scanners']['required']) or '(none)'}; "
        f"advisory: {', '.join(cfg['scanners']['advisory']) or '(none)'}",
    ]
    return "\n".join(lines)


def _ruleset(cfg: dict, root: Path) -> dict:
    """The body of https://docs.github.com/en/rest/repos/rules#create-a-repository-ruleset"""
    return {
        "name": "Protect " + " and ".join(cfg["branches"]["protected"]),
        "target": "branch",
        "enforcement": "active",
        "conditions": {"ref_name": {"include": [f"refs/heads/{b}" for b in cfg["branches"]["protected"]], "exclude": []}},
        "rules": [
            {"type": "deletion"},
            {"type": "non_fast_forward"},
            {"type": "pull_request", "parameters": {
                "required_approving_review_count": 0, "dismiss_stale_reviews_on_push": False,
                "require_code_owner_review": False, "require_last_push_approval": False,
                "required_review_thread_resolution": False}},
            {"type": "required_status_checks", "parameters": {
                "required_status_checks": [{"context": ci_check_name(root)}],
                "strict_required_status_checks_policy": False}},
        ],
    }


def main(argv: list[str]) -> int:
    root = None
    if "--root" in argv:
        i = argv.index("--root")
        root = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    root = Path(root) if root else git_toplevel(Path.cwd())
    if root is None:
        print("Not inside a git repository (use --root).", file=sys.stderr)
        return 2
    if not argv:
        print(__doc__)
        return 2
    try:
        cfg = load(root)
    except ConfigError as exc:
        print(f"agent-kit config error: {exc}", file=sys.stderr)
        return 1
    cmd = argv[0]
    if cmd == "check":
        print(f"OK: {root / CONFIG_REL}")
    elif cmd == "show":
        print(_summary(cfg))
    elif cmd == "ruleset":
        print(json.dumps(_ruleset(cfg, root), indent=2))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
