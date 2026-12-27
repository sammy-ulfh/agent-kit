#!/usr/bin/env python3
"""Checks run by the git hooks in .agent-kit/githooks/.

    git_hooks.py pre-commit            block staged secret files and obvious secrets
    git_hooks.py commit-msg <file>     enforce `type(scope): description (KEY-42)`
"""
from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kitconfig  # noqa: E402

# Obvious secrets only: Gitleaks searches for the rest in scripts/agent-verify.sh. None may start
# in the middle of a word, and `sk-` needs a long part with a digit (`task-management-…` is a name).
SECRETS = {kind: re.compile(rf"(?<![A-Za-z0-9])(?:{pattern})") for kind, pattern in {
    "private key": r"-----BEGIN ([A-Z]+ )*PRIVATE KEY-----",
    "Linear key": r"lin_(api|oauth)_[A-Za-z0-9]{20,}",
    "API key (sk-)": r"sk-([A-Za-z0-9_]+-)*(?=[A-Za-z_]*[0-9])[A-Za-z0-9_]{16,}",
    "GitHub token": r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}",
    "AWS access key": r"AKIA[0-9A-Z]{16}",
    "Slack token": r"xox[baprs]-[A-Za-z0-9-]{10,}",
}.items()}
# Messages git or humans generate that are not issue commits.
EXEMPT_RE = re.compile(r"^(Merge |Revert \"|fixup! |squash! |amend! )")


def git(*args: str) -> str:
    return subprocess.run(["git", "-c", "core.quotePath=false", *args], check=True, capture_output=True,
                          encoding="utf-8", errors="replace").stdout


def added_lines() -> Iterator[tuple[str, int, str]]:
    """(file, line number, text) of every line added in the index."""
    diff = git("diff", "--cached", "-U0", "--diff-filter=ACMR", "--no-color", "--no-ext-diff",
               "--src-prefix=a/", "--dst-prefix=b/")
    file, number, left = "", 0, 0
    for line in diff.split("\n"):
        if left and line.startswith("+"):  # inside a hunk, whatever the text looks like
            yield file, number, line[1:]
            number, left = number + 1, left - 1
        elif line.startswith("+++ "):
            file = line.removeprefix("+++ ").removeprefix("b/").rstrip("\t")
        elif hunk := re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", line):
            number, left = int(hunk[1]), int(hunk[2] or 1)


def pre_commit(cfg: dict) -> int:
    staged = git("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR").split("\0")
    files = [f for f in staged if f and kitconfig.is_secret_name(cfg, f)]
    if files:
        print("✗ These files hold local secrets and must not be committed:")
        print("\n".join(f"    {f}" for f in files))
    # Only where and what kind: the output of this hook ends in transcripts and logs.
    found = [f"{file}:{number} {kind}" for file, number, text in added_lines()
             for kind, pattern in SECRETS.items() if pattern.search(text)]
    if found:
        print("✗ Possible secrets in the staged changes:")
        print("\n".join(f"    {f}" for f in found))
    return 1 if files or found else 0


def commit_msg(cfg: dict, path: str) -> int:
    lines = [line for line in Path(path).read_text(encoding="utf-8").splitlines()
             if not line.startswith("#")]
    subject = next((line for line in lines if line.strip()), "")
    if EXEMPT_RE.match(subject) or kitconfig.commit_regex(cfg).match(subject):
        return 0
    key = cfg["linear"]["team_key"]
    print(f"✗ Commit subject does not follow `type(scope): description ({key}-42)`:\n    {subject}")
    print(f"  Types: {', '.join(cfg['commits']['types'])}. Scope is optional; the issue ID is required.")
    return 1


def main() -> int:
    root = kitconfig.git_toplevel(Path.cwd())
    try:
        cfg = kitconfig.load(root or Path.cwd())
    except kitconfig.ConfigError as exc:
        print(f"✗ agent-kit config error: {exc}")
        return 1
    if sys.argv[1:2] == ["pre-commit"]:
        return pre_commit(cfg)
    if sys.argv[1:2] == ["commit-msg"] and len(sys.argv) == 3:
        return commit_msg(cfg, sys.argv[2])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
