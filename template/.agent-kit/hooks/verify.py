#!/usr/bin/env python3
"""Run the project's verification: the security scanners and `[commands].verify`, both
configured in .agent-kit/config.toml.

One entry point for everyone: the pre-commit hook, the agent skills and CI.

    scripts/agent-verify.sh                  # agents: verify, require a clean tree, record success
    scripts/agent-verify.sh --report FILE    # also write a Markdown report for the PR body
    scripts/agent-verify.sh --pre-commit     # git hook: [commands].verify only (fast, no clean-tree check)
    scripts/agent-verify.sh --ci             # CI: scanners, [commands].install, [commands].verify

Exit code 0 = everything passed. On success (agent mode, clean tree) the current commit
is recorded as verified until a later run fails; the guard refuses `git push` and
`gh pr create` otherwise.
Failures are counted per branch so agents know when to stop (`verify.max_attempts`).
A required scanner that is not installed fails in CI; elsewhere it is reported as NOT RUN.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kitconfig  # noqa: E402
import scanners  # noqa: E402

TAIL = 40


def git(root: Path, *args: str) -> str:
    out = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else ""


def leave_git_hook() -> None:
    """Git tells its hooks which repository to use through variables such as GIT_DIR and
    GIT_INDEX_FILE. Nothing that runs from here may inherit them: a project test that calls
    `git init` or `git commit` in a temporary folder would change this repository instead."""
    names = subprocess.run(["git", "rev-parse", "--local-env-vars"], check=True, capture_output=True, text=True)
    for name in names.stdout.split():
        os.environ.pop(name, None)


def run_commands(root: Path, commands: list[dict], label: str) -> list[dict]:
    results = []
    for cmd in commands:
        print(f"→ {label}: {cmd['name']}", flush=True)
        start = time.monotonic()
        proc = subprocess.run(["bash", "-c", cmd["run"]], cwd=root, capture_output=True, text=True)
        elapsed = time.monotonic() - start
        output = (proc.stdout + proc.stderr).rstrip()
        ok = proc.returncode == 0
        print(f"  {'✓' if ok else '✗'} exit {proc.returncode} in {elapsed:.1f}s", flush=True)
        if not ok:
            for line in output.splitlines()[-TAIL:]:
                print(f"    {line}")
        results.append({**cmd, "ok": ok, "status": "pass" if ok else f"FAIL (exit {proc.returncode})",
                        "seconds": elapsed, "output": output})
        if not ok:
            break
    return results


def run_scanners(cfg: dict, root: Path, base: str, ci: bool) -> list[dict]:
    print("→ security scanners", flush=True)
    results = scanners.run_all(cfg, root, base, ci)
    for r in results:
        icon = "✗" if not r["ok"] else "✓" if r["status"].startswith("pass") else "!"
        print(f"  {icon} {r['name']}: {r['status']} in {r['seconds']:.1f}s")
        for line in r["output"].splitlines():
            print(f"    {line}")
    return results


def write_report(path: Path, root: Path, results: list[dict], verdict: str) -> None:
    head = git(root, "rev-parse", "--short", "HEAD") or "(no commit)"
    lines = [f"**Verification** (`scripts/agent-verify.sh` on `{head}`): {verdict}", "",
             "| Command | Result | Time |", "|---|---|---|"]
    for r in results:
        lines.append(f"| `{r['run']}` | {r['status']} | {r['seconds']:.1f}s |")
    for r in results:
        tail = "\n".join(r["output"].splitlines()[-(TAIL if not r["ok"] else 15):]) or "(no output)"
        lines += ["", f"<details><summary>Output of <code>{r['name']}</code> (last lines)</summary>",
                  "", "```", tail, "```", "</details>"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def not_run(results: list[dict]) -> str:
    """The end of the verdict: a pass must not hide that a scanner gave no result."""
    names = [r["name"] for r in results if r["status"].startswith(("NOT RUN", "BROKEN"))]
    return f", but these scanners were NOT RUN or gave no result: {', '.join(names)}" if names else ""


def attempts_file(root: Path) -> Path | None:
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    branch = git(root, "symbolic-ref", "--short", "-q", "HEAD")
    if not common or not branch:
        return None
    return Path(common) / "agent-kit" / "attempts" / re.sub(r"[^\w.-]", "_", branch)


def stamp_file(root: Path) -> Path | None:
    """Exists only while the last verification of the current commit passed (the guard reads it)."""
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    head = git(root, "rev-parse", "--verify", "--quiet", "HEAD")
    return Path(common) / "agent-kit" / "verified" / head if common and head else None


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the project's verification commands.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pre-commit", action="store_true")
    mode.add_argument("--ci", action="store_true")
    parser.add_argument("--report", type=Path, help="write a Markdown summary for the PR body")
    parser.add_argument("--pr-base", default=os.environ.get("GITHUB_BASE_REF", ""))
    parser.add_argument("--pr-head", default=os.environ.get("GITHUB_HEAD_REF", ""))
    args = parser.parse_args()

    leave_git_hook()
    root = kitconfig.git_toplevel(Path.cwd())
    if root is None:
        print("agent-verify: not inside a git repository.", file=sys.stderr)
        return 2
    try:
        cfg = kitconfig.load(root)
    except kitconfig.ConfigError as exc:
        print(f"agent-verify: config error: {exc}", file=sys.stderr)
        return 2

    # Every other base gets the full verification: a pull request can change its base later.
    br = cfg["branches"]
    if args.ci and args.pr_base == br["production"] and args.pr_head != br["base"]:
        print(f"✗ Pull requests to `{br['production']}` must come from `{br['base']}` (got `{args.pr_head}`).")
        return 1

    verify = cfg["commands"]["verify"]
    if not verify:
        msg = "No verification commands configured ([commands].verify in .agent-kit/config.toml)."
        if args.pre_commit:
            print(f"! {msg} Commit allowed; delivery stays blocked until you configure them.")
            return 0
        print(f"✗ {msg} Nothing can be delivered without them: run /start-project, or edit the config with human approval.")
        return 1

    agent_mode = not (args.pre_commit or args.ci)
    if agent_mode:
        dirty = git(root, "status", "--porcelain")
        if dirty:
            print("✗ The worktree has uncommitted or untracked changes; commit them first:")
            print("\n".join("    " + line for line in dirty.splitlines()[:20]))
            print("  Nothing was run. Delivery requires a verified, clean commit.")
            return 1

    stamp = stamp_file(root)
    if stamp and not args.pre_commit:  # only the latest result counts, also when this run is interrupted
        stamp.unlink(missing_ok=True)

    # The scanners go first: in CI, no code from the pull request has run before them.
    results: list[dict] = []
    if not args.pre_commit:
        base = f"{br['remote']}/{args.pr_base or br['base']}"
        results = run_scanners(cfg, root, base, args.ci)
    installed = run_commands(root, cfg["commands"]["install"], "install") if args.ci else []
    results += installed
    if all(r["ok"] for r in installed):
        results += run_commands(root, verify, "verify")
    passed = all(r["ok"] for r in results)

    if args.pre_commit or args.ci:
        scope = " for the project's commands (the scanners do not run before a commit)" if args.pre_commit else ""
        print(f"✓ Verification passed{scope}{not_run(results)}" if passed else "✗ Verification failed.")
        if args.report:
            write_report(args.report, root, results, f"PASSED{not_run(results)}" if passed else "FAILED")
        return 0 if passed else 1

    counter = attempts_file(root)
    if not passed:
        n = 1
        if counter:
            counter.parent.mkdir(parents=True, exist_ok=True)
            n = int(counter.read_text() or 0) + 1 if counter.exists() else 1
            counter.write_text(str(n))
        limit = cfg["verify"]["max_attempts"]
        print(f"✗ Verification failed (attempt {n} of {limit} on this branch).")
        if n >= limit:
            print(f"  Limit reached: stop, comment on the issue and add the "
                  f"`{cfg['linear']['labels']['needs_human']}` label.")
        if args.report:
            write_report(args.report, root, results, f"FAILED (attempt {n})")
        return 1
    if counter and counter.exists():
        counter.unlink()

    dirty = git(root, "status", "--porcelain")
    if dirty:
        print("✗ Checks passed, but running them left files that git does not ignore:")
        print("\n".join("    " + line for line in dirty.splitlines()[:20]))
        print("  Build/test artifacts belong in .gitignore (a human decides; ask with needs-human")
        print("  if you may not edit it). Delivery stays blocked until the tree stays clean.")
        return 1
    if stamp is None or stamp != stamp_file(root):
        print("✗ The current commit changed while the checks ran: run the verification again.")
        return 1
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.write_text(time.strftime("%Y-%m-%dT%H:%M:%S") + "\n")
    print(f"✓ Verification passed on {stamp.name[:12]} with a clean tree, ready to push and open the PR{not_run(results)}")
    if args.report:
        write_report(args.report, root, results, f"PASSED{not_run(results)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
