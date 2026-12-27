#!/usr/bin/env python3
"""Create (or reopen) the worktree for one issue branch and install its dependencies.

    scripts/agent-worktree.sh <branch>        e.g. feature/abc-42-email-login

New branch: `git worktree add --no-track -b <branch> <path> <remote>/<base>` after a fetch,
so the branch never tracks the base branch. Existing branch, here or on the remote: its
worktree is reused or re-created, and a plain `git push` works. Then `[commands].install` runs inside the worktree, so the git hooks
(which run the verification) work from the first commit. Prints the worktree path.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kitconfig  # noqa: E402


def git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and proc.returncode != 0:
        sys.exit(f"✗ git {' '.join(args)} failed:\n{proc.stderr.strip()}")
    return proc


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        print(__doc__)
        return 2
    branch = sys.argv[1]
    root = kitconfig.git_toplevel(Path.cwd())
    if root is None:
        sys.exit("✗ Not inside a git repository.")
    try:
        cfg = kitconfig.load(root)
    except kitconfig.ConfigError as exc:
        sys.exit(f"✗ config error: {exc}")
    br = cfg["branches"]
    if not kitconfig.branch_regex(cfg).match(branch):
        key = cfg["linear"]["team_key"].lower()
        sys.exit(f"✗ `{branch}` is not a valid branch name: use <type>/{key}-<n>-<words> "
                 f"with type in {', '.join(br['types'])}.")
    issue = kitconfig.issue_id_from_branch(cfg, branch)
    common = Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip())
    main_root = common.parent if common.name == ".git" else root
    path = (main_root / br["worktree_path"].format(repo=main_root.name, issue=issue)).resolve()

    git(root, "worktree", "prune")  # forget the worktrees whose folder is gone
    listing = git(root, "worktree", "list", "--porcelain").stdout
    for block in listing.split("\n\n"):
        lines = block.splitlines()
        if f"branch refs/heads/{branch}" in lines:
            existing = lines[0].removeprefix("worktree ")
            print(f"✓ Worktree for {branch} already exists: {existing}")
            print(existing)
            return 0

    remote, base = br["remote"], br["base"]
    git(root, "fetch", remote, base)
    if path.exists():
        sys.exit(f"✗ {path} already exists and is not the worktree of {branch}.")
    on_remote = git(root, "ls-remote", "--heads", remote, f"refs/heads/{branch}").stdout.strip()
    if on_remote:
        git(root, "fetch", remote, branch)
    local = git(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False)
    if local.returncode == 0:
        git(root, "worktree", "add", str(path), branch)
        print(f"✓ Reopened existing branch {branch} in {path}")
    else:
        start = f"{remote}/{branch}" if on_remote else f"{remote}/{base}"
        git(root, "worktree", "add", "--no-track", "-b", branch, str(path), start)
        print(f"✓ Created {branch} from {start} in {path}")
    if on_remote:
        git(path, "branch", f"--set-upstream-to={remote}/{branch}")

    for cmd in cfg["commands"]["install"]:
        print(f"→ install: {cmd['name']}", flush=True)
        proc = subprocess.run(["bash", "-c", cmd["run"]], cwd=path)
        if proc.returncode != 0:
            sys.exit(f"✗ Install command failed (exit {proc.returncode}): {cmd['run']}\n"
                     f"  The worktree exists at {path}; fix the cause and re-run the command there.")
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
