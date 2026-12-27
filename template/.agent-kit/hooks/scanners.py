#!/usr/bin/env python3
"""Security scanners used by scripts/agent-verify.sh: what is pinned, how it runs, what counts.

    python3 .agent-kit/hooks/scanners.py install    download the scanners the config lists

Every version is pinned and every download is checked against a SHA-256 kept here. The
scanners live in the user's cache directory, never in the project, and only that exact
version is used: a scanner found in PATH is ignored.

`[scanners]` in .agent-kit/config.toml says which are required and which only advise, and
holds the exceptions. The scanners' own ignore files and comments are switched off, so an
exception always has a reason, a scope and an expiry date, in a file a human must approve.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import platform
import subprocess
import sys
import tarfile
import tempfile
import textwrap
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kitconfig  # noqa: E402

# Official GitHub releases: repository, version, and per platform the file and its SHA-256.
BINARIES = {
    "gitleaks": {
        "repo": "gitleaks/gitleaks", "version": "8.30.1",
        "linux-x86_64": ("gitleaks_8.30.1_linux_x64.tar.gz",
                         "551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb"),
        "linux-arm64": ("gitleaks_8.30.1_linux_arm64.tar.gz",
                        "e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080"),
        "darwin-x86_64": ("gitleaks_8.30.1_darwin_x64.tar.gz",
                          "dfe101a4db2255fc85120ac7f3d25e4342c3c20cf749f2c20a18081af1952709"),
        "darwin-arm64": ("gitleaks_8.30.1_darwin_arm64.tar.gz",
                         "b40ab0ae55c505963e365f271a8d3846efbc170aa17f2607f13df610a9aeb6a5"),
    },
    "osv-scanner": {
        "repo": "google/osv-scanner", "version": "2.7.1",
        "linux-x86_64": ("osv-scanner_linux_amd64",
                         "fb7dab19a8bd9bbe5c3189f09d4b7ee1820c9553a23bac202648a56efd2f6ee8"),
        "linux-arm64": ("osv-scanner_linux_arm64",
                        "983d22fbad9724514e3fcc6acc83b5fa64c5ffa6b0d9f510028f22c1b223ff81"),
        "darwin-x86_64": ("osv-scanner_darwin_amd64",
                          "b8420d5485ba792626315f1bf9a5a2046e971d38eea75bf9090c38852dbc3b1b"),
        "darwin-arm64": ("osv-scanner_darwin_arm64",
                         "b22c02877a811c8f78956e8643efa554932b7378f590d13f8e97d4e9448a29f3"),
    },
    "zizmor": {
        "repo": "zizmorcore/zizmor", "version": "1.33.1",
        "linux-x86_64": ("zizmor-x86_64-unknown-linux-gnu.tar.gz",
                         "3e6a301c7a820a2501915f5a9de8c0486da82bdec7965f068477538a98743d43"),
        "linux-arm64": ("zizmor-aarch64-unknown-linux-gnu.tar.gz",
                        "aa487c792a7cbbe86e4f8dccd3b66de33b3b51813c090aaa0842d7ea08a3fc35"),
        "darwin-x86_64": ("zizmor-x86_64-apple-darwin.tar.gz",
                          "8b609d38243c6dd6ddd29bf93d02d886eb507383fe4735b1cde73e66e4de4f29"),
        "darwin-arm64": ("zizmor-aarch64-apple-darwin.tar.gz",
                         "68516d45723aac36e9c87c47d56e8418009fcb919c6ceb44514d85b9d0c1c011"),
    },
}
# Semgrep is a Python package: its hashes are in the requirements file.
SEMGREP_VERSION = "1.190.0"
SEMGREP_REQUIREMENTS = Path(__file__).resolve().parents[1] / "semgrep-requirements.txt"
INSTALL_COMMAND = "python3 .agent-kit/hooks/scanners.py install"
TIMEOUT = 600  # seconds, per scanner
TOKENS = {"GH_TOKEN", "GITHUB_TOKEN", "ZIZMOR_GITHUB_TOKEN"}  # no scanner needs them, so none gets them


class ScannerError(Exception):
    """The scanner did not give a result we can trust. It never counts as passed."""


class NothingToCheck(Exception):
    """The scanner found nothing to read. It does not fail, but it is not a pass either."""


@dataclass(frozen=True)
class Finding:
    ids: tuple[str, ...]  # the rule or advisory, then its aliases
    path: str
    line: int | None
    message: str

    def __str__(self) -> str:
        where = f"{self.path}:{self.line}" if self.line else self.path
        return f"{where} [{self.ids[0]}] {self.message}"


# --------------------------------------------------------------------------- install

def executable(name: str) -> Path:
    """Where the pinned version of a scanner lives, installed or not."""
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "agent-kit/scanners"
    if name == "semgrep":
        return cache / f"semgrep-{SEMGREP_VERSION}/bin/semgrep"
    return cache / f"{name}-{BINARIES[name]['version']}" / name


def install(name: str) -> None:
    if name == "semgrep":
        install_semgrep()
    else:
        install_binary(name)


def install_binary(name: str) -> None:
    pin = BINARIES[name]
    machine = platform.machine().lower()
    system = f"{platform.system().lower()}-{ {'amd64': 'x86_64', 'aarch64': 'arm64'}.get(machine, machine) }"
    if system not in pin:
        raise ScannerError(f"no pinned download for {system}")
    asset, sha256 = pin[system]
    url = f"https://github.com/{pin['repo']}/releases/download/v{pin['version']}/{asset}"
    target = executable(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        program = Path(tmp) / asset
        with urllib.request.urlopen(url, timeout=120) as response:
            program.write_bytes(response.read())
        actual = hashlib.sha256(program.read_bytes()).hexdigest()
        if actual != sha256:
            raise ScannerError(f"checksum mismatch for {url}: expected {sha256}, got {actual}")
        if asset.endswith(".tar.gz"):
            with tarfile.open(program) as archive:
                content = archive.extractfile(name).read()
            program = Path(tmp) / name
            program.write_bytes(content)
        program.chmod(0o755)
        program.replace(target)  # atomic: a failed download never looks installed


def install_semgrep() -> None:
    venv = executable("semgrep").parents[1]
    # -I: never import `pip` or `venv` from the directory this runs in.
    for cmd in ([sys.executable, "-I", "-m", "venv", "--clear", str(venv)],
                [str(venv / "bin/python"), "-I", "-m", "pip", "install", "--quiet", "--require-hashes",
                 "--only-binary", ":all:", "--no-deps", "-r", str(SEMGREP_REQUIREMENTS)]):
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise ScannerError((proc.stdout + proc.stderr).strip()[-500:])


# --------------------------------------------------------------------------- scan
# Each scan returns its findings and, when it is useful, what it read.

def run_json(root: Path, cmd: list[str], ok_codes: set[int], quiet: bool = True, env: dict | None = None):
    """Run a scanner and return its JSON output. Anything unexpected is a ScannerError.

    quiet: this scanner only writes to stderr when something failed, whatever its exit code."""
    clean_env = {k: v for k, v in os.environ.items() if k not in TOKENS}
    try:
        proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=TIMEOUT,
                              env={**clean_env, **(env or {})})
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ScannerError(f"could not run: {exc}") from exc
    if proc.returncode not in ok_codes or (quiet and proc.stderr.strip()):
        raise ScannerError(f"exit {proc.returncode}: {proc.stderr.strip()[-800:] or '(no message)'}")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise ScannerError(f"exit {proc.returncode}, but its output is not JSON: {exc}") from exc


def has_base(root: Path, base: str) -> bool:
    return subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}"],
                          cwd=root, capture_output=True).returncode == 0


def git_files(root: Path, command: str, *args: str) -> list[str]:
    proc = subprocess.run(["git", command, "-z", *args], cwd=root, capture_output=True, text=True)
    if proc.returncode != 0:
        raise ScannerError(f"git {command} failed: {proc.stderr.strip()}")
    return [f for f in proc.stdout.split("\0") if f]


def scan_gitleaks(root: Path, base: str) -> tuple[list[Finding], list[str]]:
    """The commits that are not in the base branch; all history when the base is unknown."""
    if (root / ".gitleaksignore").exists():  # gitleaks has no option to turn this file off
        raise ScannerError("`.gitleaksignore` is not allowed: use [[scanners.exceptions]] instead")
    commits = f"{base}..HEAD" if has_base(root, base) else "HEAD"
    if not git_files(root, "log", "-1", "--format=%H", commits):
        raise NothingToCheck(f"no commits in {commits}")
    # --remerge-diff also shows what was typed while resolving a merge conflict.
    leaks = run_json(root, [str(executable("gitleaks")), "git", "--no-banner", "--log-level", "error",
                            "--redact", "--ignore-gitleaks-allow", "--log-opts", f"--remerge-diff {commits}",
                            "--report-format", "json", "--report-path", "-", "."],
                     ok_codes={0, 1},
                     env={"GITLEAKS_CONFIG": "", "GITLEAKS_CONFIG_TOML": "[extend]\nuseDefault = true"})
    return [Finding((leak["RuleID"],), leak["File"], leak["StartLine"],
                    f"possible secret in commit {leak['Commit'][:12]}: a real one must be revoked, "
                    "deleting the line is not enough")
            for leak in leaks], []


def scan_osv(root: Path, base: str) -> tuple[list[Finding], list[str]]:
    """All dependencies in lockfiles and manifests. Sends their names and versions to osv.dev.

    Skips .agent-kit: its only dependencies are Semgrep's, which the kit's own tests check."""
    report = run_json(root, [str(executable("osv-scanner")), "scan", "source", "--recursive",
                             "--allow-no-lockfiles", "--all-packages", "--config", os.devnull, "--x-exclude", ".agent-kit",
                             "--verbosity", "error", "--format", "json", "."], ok_codes={0, 1})
    findings, packages = [], {}
    for result in report["results"]:
        path = os.path.relpath(result["source"]["path"], root.resolve())
        packages[path] = packages.get(path, 0) + len(result["packages"])
        findings += [Finding((*group["ids"], *group["aliases"]), path, None,
                             f"{entry['package']['name']} {entry['package']['version']} has a known vulnerability "
                             f"(severity {group['max_severity'] or 'unknown'}): https://osv.dev/{group['ids'][0]}")
                     for entry in result["packages"] for group in entry.get("groups", [])]
    if not packages:
        raise NothingToCheck("no lockfile or manifest with versions was found, so no dependency was checked")
    return findings, [f"read {path} ({count} packages)" for path, count in sorted(packages.items())]


def scan_zizmor(root: Path, base: str) -> tuple[list[Finding], list[str]]:
    """GitHub Actions workflows and actions. Offline, so it needs no GitHub token."""
    if not git_files(root, "ls-files", ".github/workflows/*.yml", ".github/workflows/*.yaml",
                     "action.yml", "action.yaml", "**/action.yml", "**/action.yaml"):
        raise NothingToCheck("no GitHub Actions workflow or action")
    report = run_json(root, [str(executable("zizmor")), "--offline", "--no-config", "--no-ignores",
                             "--strict-collection", "--min-severity", "medium", "--format", "json", "."],
                      ok_codes={0, 13, 14}, quiet=False)  # 13, 14: medium or high findings
    findings = []
    for item in report:
        place = next(loc for loc in item["locations"] if loc["symbolic"]["kind"] == "Primary")
        path = os.path.normpath(place["symbolic"]["key"]["Local"]["verbatim_path"])
        line = place["concrete"]["location"]["start_point"]["row"] + 1
        findings.append(Finding((item["ident"],), path, line, f"{item['desc']}: {item['url']}"))
    return findings, []


def scan_semgrep(root: Path, base: str) -> tuple[list[Finding], list[str]]:
    """Code patterns in the files this branch changed. Downloads the rules; telemetry is off."""
    files = git_files(root, "diff", "--name-only", "--diff-filter=d", f"{base}...HEAD") \
        if has_base(root, base) else git_files(root, "ls-files")
    if not files:
        raise NothingToCheck("no changed files")
    report = run_json(root, [str(executable("semgrep")), "scan", "--metrics", "off", "--disable-version-check",
                             "--disable-nosem", "--config", "p/default", "--quiet", "--json", "--", *files],
                      ok_codes={0}, quiet=False)
    return [Finding((hit["check_id"],), hit["path"], hit["start"]["line"],
                    textwrap.shorten(hit["extra"]["message"], 160))
            for hit in report["results"]], []


SCANS = {"gitleaks": scan_gitleaks, "osv-scanner": scan_osv, "zizmor": scan_zizmor, "semgrep": scan_semgrep}


# --------------------------------------------------------------------------- verdict

def apply_exceptions(cfg: dict, name: str, findings: list[Finding]) -> tuple[list[str], list[str]]:
    """Split findings into (reported, accepted) lines. An expired exception accepts nothing."""
    today = datetime.date.today()
    reported, accepted = [], []
    for finding in findings:
        rule = max((e for e in cfg["scanners"]["exceptions"] if e["scanner"] == name
                    and e["id"] in finding.ids and e["path"] == finding.path),
                   key=lambda e: e["expires"], default=None)
        if rule and rule["expires"] >= today:
            accepted.append(f"accepted until {rule['expires']} ({rule['reason']}): {finding}")
        elif rule:
            reported.append(f"{finding} (its exception expired on {rule['expires']})")
        else:
            reported.append(str(finding))
    return reported, accepted


def run_all(cfg: dict, root: Path, base: str, ci: bool) -> list[dict]:
    """Run the configured scanners. `ok` is False only when the verification must fail."""
    required = cfg["scanners"]["required"]
    results = []
    for name in required + cfg["scanners"]["advisory"]:
        start = time.monotonic()
        if not executable(name).exists():
            status, lines = "NOT RUN", [f"the pinned {name} is not installed. A human can install it with "
                                        f"`{INSTALL_COMMAND}`"]
            ok = not ci  # on a developer machine CI is still ahead; in CI nothing is
        else:
            try:
                findings, read = SCANS[name](root, base)
                reported, accepted = apply_exceptions(cfg, name, findings)
                status, lines, ok = ("FINDINGS" if reported else "pass"), reported + accepted + read, not reported
            except NothingToCheck as exc:
                status, lines, ok = "NOTHING TO CHECK", [str(exc)], True
            except ScannerError as exc:
                status, lines, ok = "BROKEN", [str(exc)], False
            except (KeyError, TypeError, StopIteration) as exc:
                status, lines, ok = "BROKEN", [f"unexpected report format ({exc!r})"], False
        if name not in required:
            status, ok = f"{status} (advisory)", True
        results.append({"name": name, "run": name, "ok": ok, "status": status,
                        "seconds": time.monotonic() - start, "output": "\n".join(lines)})
    return results


def main() -> int:
    if sys.argv[1:] != ["install"]:
        print(__doc__)
        return 2
    root = kitconfig.git_toplevel(Path.cwd()) or Path.cwd()
    try:
        cfg = kitconfig.load(root)
    except kitconfig.ConfigError as exc:
        print(f"✗ config error: {exc}")
        return 1
    failed = False
    for name in cfg["scanners"]["required"] + cfg["scanners"]["advisory"]:
        if executable(name).exists():
            print(f"✓ {name}: already installed")
            continue
        try:
            install(name)
            print(f"✓ {name}: installed in {executable(name).parent}")
        except (ScannerError, OSError, tarfile.TarError) as exc:
            print(f"✗ {name}: {exc}")
            failed = failed or name in cfg["scanners"]["required"]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
