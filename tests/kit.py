"""What the tests share: a throwaway project with the kit installed, and how to call the guard."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "template"
HOOKS = TEMPLATE / ".agent-kit/hooks"
sys.path.insert(0, str(HOOKS))

ANSWERS = {"project_name": '"Demo"', "linear_team_key": '"ABC"', "linear_project": '"Demo"',
           "install_commands": "[]", "verify_commands": '["test ! -e FAIL"]'}
WORK = "feature/abc-12-login-otp"
NO_SCANNERS = "/nonexistent"  # hide the scanners installed on this machine; test_scanners.py covers them


def render_config(**answers: str) -> str:
    """The config a project gets, from the real template (tests/e2e.sh renders it with Copier)."""
    text = (TEMPLATE / ".agent-kit/config.toml.jinja").read_text(encoding="utf-8")
    text = re.sub(r"(?s)\{#.*?#\}|\{%-? macro.*?endmacro %\}", "", text)
    for name, value in {**ANSWERS, **answers}.items():
        text = re.sub(r"\{\{[^{}]*\b" + name + r"\b[^{}]*\}\}", lambda _: value, text)
    return text.replace("protected = []", 'protected = ["db/migrations/**"]')


CONFIG = render_config()


def sh(*args: str, cwd: Path, check: bool = True, env: dict | None = None) -> subprocess.CompletedProcess:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
           "XDG_CACHE_HOME": NO_SCANNERS, **(env or {})}
    proc = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, env=env)
    if check and proc.returncode != 0:
        raise AssertionError(f"{args} failed: {proc.stdout}{proc.stderr}")
    return proc


class Repo:
    """A repo with the kit installed, a bare `origin`, branches main and develop."""

    def __init__(self, config: str = CONFIG) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="agent-kit-test-"))
        self.origin = self.tmp / "origin.git"
        self.path = self.tmp / "proj"
        sh("git", "init", "-q", "--bare", "-b", "main", str(self.origin), cwd=self.tmp)
        sh("git", "init", "-q", "-b", "main", str(self.path), cwd=self.tmp)
        kit = self.path / ".agent-kit"
        (kit / "hooks").mkdir(parents=True)
        for f in HOOKS.glob("*.py"):
            shutil.copy(f, kit / "hooks" / f.name)
        shutil.copytree(TEMPLATE / ".agent-kit/githooks", kit / "githooks")
        shutil.copytree(TEMPLATE / "scripts", self.path / "scripts")
        for script in [*(kit / "githooks").iterdir(), *(self.path / "scripts").iterdir()]:
            script.chmod(0o755)
        (kit / "config.toml").write_text(config)
        (self.path / ".gitignore").write_text("__pycache__/\n.agent-kit-*\n")
        (self.path / "README.md").write_text("demo\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "init")
        self.git("remote", "add", "origin", str(self.origin))
        self.git("push", "-q", "origin", "main")
        self.git("branch", "develop")
        self.git("push", "-q", "origin", "develop")
        self.git("fetch", "-q", "origin")

    def git(self, *args: str, cwd: Path | None = None, check: bool = True):
        return sh("git", *args, cwd=cwd or self.path, check=check)

    def enable_git_hooks(self) -> None:
        self.git("config", "core.hooksPath", ".agent-kit/githooks")

    def worktree(self, branch: str = WORK) -> Path:
        wt = self.tmp / f"proj-{branch.split('/')[1][:6].upper()}"
        self.git("worktree", "add", "-q", "--no-track", "-b", branch, str(wt), "origin/develop")
        return wt

    def commit(self, cwd: Path, name: str, content: str, message: str, check: bool = True):
        (cwd / name).parent.mkdir(parents=True, exist_ok=True)
        (cwd / name).write_text(content)
        self.git("add", "-f", "--", name, cwd=cwd)
        return self.git("commit", "-q", "-m", message, cwd=cwd, check=check)

    def verify(self, cwd: Path, *extra: str) -> subprocess.CompletedProcess:
        return sh(sys.executable, str(cwd / ".agent-kit/hooks/verify.py"), *extra, cwd=cwd, check=False)

    def cleanup(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)


class RepoCase(unittest.TestCase):
    """Every test gets its own repository."""
    config = CONFIG

    def setUp(self) -> None:
        self.repo = Repo(self.config)
        self.addCleanup(self.repo.cleanup)


def run_guard(guard: Path, agent: str, payload: dict | str) -> tuple[str, str]:
    proc = subprocess.run([sys.executable, str(guard), "--agent", agent],
                          input=payload if isinstance(payload, str) else json.dumps(payload),
                          capture_output=True, text=True, timeout=60)
    if agent == "antigravity":
        out = json.loads(proc.stdout) if proc.stdout.strip() else {}
        return out.get("decision", "allow"), out.get("reason", "")
    if proc.returncode == 2:
        return "deny", proc.stderr
    if proc.returncode != 0:
        return f"error({proc.returncode})", proc.stderr
    if proc.stdout.strip():
        return json.loads(proc.stdout)["hookSpecificOutput"]["permissionDecision"], proc.stdout
    return "allow", ""
