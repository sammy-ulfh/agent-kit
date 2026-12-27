"""Tests for the agent-kit hooks. Every test builds throwaway git repos in a temp dir.

Run: python3 -m unittest discover -s tests
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from kit import WORK, Repo, run_guard, sh  # first: it finds the hooks
import kitconfig


class GuardCase(unittest.TestCase):
    repo: Repo

    @classmethod
    def setUpClass(cls) -> None:
        cls.repo = Repo()
        cls.guard = cls.repo.path / ".agent-kit/hooks/pre_tool_guard.py"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.repo.cleanup()

    def bash(self, command: str, cwd: Path | None = None, agent: str = "claude") -> str:
        payload = {"tool_name": "Bash", "tool_input": {"command": command},
                   "cwd": str(cwd or self.repo.path)}
        if agent == "antigravity":
            payload = {"toolCall": {"name": "run_command",
                                    "args": {"CommandLine": command, "Cwd": str(cwd or self.repo.path)}}}
        return run_guard(self.guard, agent, payload)[0]

    def tool(self, name: str, cwd: Path | None = None, **tool_input) -> str:
        payload = {"tool_name": name, "tool_input": tool_input, "cwd": str(cwd or self.repo.path)}
        return run_guard(self.guard, "claude", payload)[0]

    def assertBash(self, decision: str, commands: list[str], cwd: Path | None = None) -> None:
        for c in commands:
            with self.subTest(command=c):
                self.assertEqual(self.bash(c, cwd), decision, c)


class ProtectedBranchTests(GuardCase):
    def test_on_main_checkout(self):
        self.assertEqual(self.repo.git("branch", "--show-current").stdout.strip(), "main")
        self.assertBash("deny", ["git commit -m 'x (ABC-1)'", "git merge develop", "git pull",
                                 "git reset HEAD~1", "git cherry-pick abc", "git push",
                                 "git push origin main", "git push origin develop",
                                 "git push origin HEAD:develop", "git push origin x:refs/heads/main",
                                 "git push --all origin", "git push --mirror origin",
                                 "git push origin --delete develop", "git branch -D develop",
                                 "git update-ref refs/heads/develop HEAD"])

    def test_allowed_read_only_commands(self):
        self.assertBash("allow", ["git status", "git log --oneline", "git diff", "git fetch origin",
                                  "ls -la", "cat README.md", "cat .env.example", "gh pr view 3",
                                  "gh api repos/o/r/pulls/3/comments", "git worktree list"])

    def test_force_no_verify_and_rebase(self):
        self.assertBash("deny", ["git push -f origin x", "git push --force origin x",
                                 "git push --force-with-lease origin x", "git push origin +x",
                                 "git commit --no-verify -m x", "git commit -nm x",
                                 "git push --no-verify", "git -c core.hooksPath=/dev/null commit -m x",
                                 "git rebase origin/develop", "git pull --rebase",
                                 "bash -c 'git push --force'", "FOO=1 git push -f"])
        self.assertBash("allow", ["git rebase --abort"])


class BranchCreationTests(GuardCase):
    def test_valid_creation(self):
        self.assertBash("allow", [
            f"git worktree add --no-track -b {WORK} ../proj-ABC-12 origin/develop",
            f"git switch --no-track -c {WORK} origin/develop",
            f"git checkout --no-track -b {WORK} origin/develop",
            "git branch --no-track fix/abc-7-null-total origin/develop",
            "git worktree add ../x feature/abc-9-existing-branch"])

    def test_invalid_creation(self):
        self.assertBash("deny", [
            f"git worktree add -b {WORK} ../proj-ABC-12 origin/develop",         # tracks develop
            f"git switch -c {WORK}",                                              # from HEAD
            f"git switch --no-track -c {WORK} origin/main",                       # wrong base
            "git switch --no-track -c feature/abc-12 origin/develop",            # no description
            "git switch --no-track -c Feature/ABC-12-x origin/develop",          # uppercase
            "git switch --no-track -c hotfix/abc-12-x origin/develop",           # unknown type
            "git switch --no-track -c feature/xyz-12-login origin/develop",      # other team
            "git checkout -b login-otp"])

    def test_names_from_config(self):
        cfg = kitconfig.load(self.repo.path)
        rx = kitconfig.branch_regex(cfg)
        for ok in ("feature/abc-42-email-login", "chore/abc-1-bump", "docs/abc-3-a-b-c-d-e-f"):
            self.assertRegex(ok, rx)
        for bad in ("feature/abc-42", "feature/abc-0-x", "feature/abc-42-a-b-c-d-e-f-g", "release/abc-1-x"):
            self.assertNotRegex(bad, rx)


class DeliveryTests(GuardCase):
    def test_push_and_pr_require_verified_clean_head(self):
        wt = self.repo.worktree("feature/abc-20-push-flow")
        push = "git push -u origin feature/abc-20-push-flow"
        pr = "gh pr create --base develop --title t --body b"
        (wt / "feature.txt").write_text("new\n")
        self.repo.git("add", "feature.txt", cwd=wt)
        self.repo.git("commit", "-q", "-m", "feat: add feature (ABC-20)", cwd=wt)
        self.assertEqual(self.bash(push, wt), "deny")          # new commit, not verified yet
        self.assertEqual(self.bash(pr, wt), "deny")
        self.assertEqual(self.repo.verify(wt).returncode, 0)
        self.assertEqual(self.bash(push, wt), "allow")
        self.assertEqual(self.bash("git push origin HEAD", wt), "deny")   # the branch by name
        self.assertEqual(self.bash(pr, wt), "allow")
        (wt / "new.txt").write_text("x")                        # dirty tree
        self.assertEqual(self.bash(push, wt), "deny")
        self.assertEqual(self.repo.verify(wt).returncode, 1)    # verify refuses dirty trees too
        (wt / "new.txt").unlink()

    def test_pr_targets(self):
        wt = self.repo.worktree("fix/abc-21-pr-targets")
        self.assertEqual(self.repo.verify(wt).returncode, 0)
        self.assertBash("deny", ["gh pr create --base main --title t --body b",
                                 "gh pr create -B main -t t -b b",
                                 "gh pr create --title t --body b",              # no explicit base
                                 "gh pr merge 3 --merge", "gh pr merge --auto 3",
                                 "gh api -X PUT repos/o/r/pulls/3/merge",
                                 "gh api graphql -f query='mutation{mergePullRequest(input:{}){clientMutationId}}'",
                                 "curl -X PUT https://api.github.com/repos/o/r/pulls/3/merge",
                                 "gh api repos/o/r/pulls -f base=develop -f head=x",
                                 "gh pr edit 3 --base main"], cwd=wt)
        self.assertBash("allow", ["gh pr create --base develop --title t --body-file b.md",
                                  "gh api -X POST repos/o/r/pulls/3/comments/9/replies -f body=done",
                                  "gh pr comment 3 --body ok"], cwd=wt)
        self.assertBash("ask", ["gh api -X DELETE repos/o/r/git/refs/heads/x",
                                "gh pr create --base feature/other --title t --body b"], cwd=wt)

    def test_push_other_branch_asks_and_tracking_develop_denied(self):
        wt = self.repo.worktree("improvement/abc-22-push-rules")
        self.assertEqual(self.repo.verify(wt).returncode, 0)
        self.assertEqual(self.bash("git push origin fix/abc-99-other-thing", wt), "ask")
        self.repo.git("branch", "--set-upstream-to=origin/develop", cwd=wt)
        self.assertEqual(self.bash("git push", wt), "deny")
        self.repo.git("branch", "--unset-upstream", cwd=wt)

    def test_verify_failure_blocks_delivery_and_counts_attempts(self):
        wt = self.repo.worktree("fix/abc-23-broken-test")
        (wt / "FAIL").write_text("x")
        self.repo.git("add", "FAIL", cwd=wt)
        self.repo.git("commit", "-q", "-m", "test: break (ABC-23)", cwd=wt)
        first = self.repo.verify(wt)
        self.assertEqual(first.returncode, 1)
        self.assertIn("attempt 1 of 3", first.stdout)
        self.assertIn("attempt 2 of 3", self.repo.verify(wt).stdout)
        third = self.repo.verify(wt).stdout
        self.assertIn("attempt 3 of 3", third)
        self.assertIn("needs-human", third)
        self.assertEqual(self.bash("git push -u origin fix/abc-23-broken-test", wt), "deny")
        self.assertEqual(self.bash("gh pr create --base develop -t t -b b", wt), "deny")


class SecretAndPathTests(GuardCase):
    def test_env_files_in_any_folder(self):
        self.assertBash("deny", ["cat .env", "cat backend/.env", "cat ./web/.env.local",
                                 "source .env", "cp .env /tmp/x", "grep KEY .env.production",
                                 "docker compose --env-file=.env up", "less < .env",
                                 "bash -c 'cat .env'"])
        for name, inp in [("Read", {"file_path": str(self.repo.path / ".env")}),
                          ("Read", {"file_path": str(self.repo.path / "sub/deeper/.env.local")}),
                          ("Read", {"file_path": "/tmp/elsewhere/.env"}),
                          ("Edit", {"file_path": str(self.repo.path / "api/.env.production")}),
                          ("Write", {"file_path": str(self.repo.path / ".env")}),
                          ("Grep", {"pattern": "KEY", "glob": ".env*"}),
                          ("Grep", {"pattern": "KEY", "path": str(self.repo.path / ".env")})]:
            with self.subTest(tool=name, input=inp):
                self.assertEqual(self.tool(name, **inp), "deny")
        self.assertEqual(self.tool("Read", file_path=str(self.repo.path / ".env.example")), "allow")
        self.assertEqual(self.tool("Grep", pattern="x", glob="**/*.environment.ts"), "allow")

    def test_setup_infrastructure_asks(self):
        for rel in (".agent-kit/config.toml", "AGENTS.md", "AGENTS.project.md", "CLAUDE.md",
                    ".claude/settings.json", ".claude/settings.local.json", ".mcp.json",
                    ".codex/config.toml", "scripts/agent-verify.sh", ".agent-kit/hooks/hooklib.py"):
            with self.subTest(rel=rel):
                self.assertEqual(self.tool("Edit", file_path=str(self.repo.path / rel)), "ask")
        self.assertBash("ask", ["sed -i s/a/b/ AGENTS.md", "echo '{}' > .mcp.json",
                                "rm .agent-kit/config.toml", "git config core.hooksPath x"])
        self.assertEqual(self.tool("Edit", file_path=str(self.repo.path / "src/app.py")), "allow")

    def test_lockfiles_and_protected_paths(self):
        for rel in ("package-lock.json", "web/package-lock.json", "uv.lock", "db/migrations/0001.sql"):
            with self.subTest(rel=rel):
                self.assertEqual(self.tool("Write", file_path=str(self.repo.path / rel)), "deny")
        self.assertBash("deny", ["rm uv.lock", "echo x >> web/package-lock.json"])

    def test_destructive_commands(self):
        wt = self.repo.worktree("chore/abc-40-destructive-cmds")
        self.assertBash("ask", ["git revert abc123", "git reset --hard", "rm -rf build"], cwd=wt)
        self.assertBash("deny", ["git revert abc123", "git reset --hard"])  # on protected main
        self.assertBash("deny", ["rm -rf .", "rm -rf /", f"rm -rf {self.repo.path}"])

    def test_linear_mcp(self):
        for tool in ("mcp__linear__delete_comment", "mcp__linear__delete_issue",
                     "mcp__linear__archive_issue", "mcp__linear__merge_issues"):
            with self.subTest(tool=tool):
                self.assertEqual(self.tool(tool, id="x"), "deny")
        for tool in ("mcp__linear__save_issue", "mcp__linear__list_issues", "mcp__linear__save_comment"):
            with self.subTest(tool=tool):
                self.assertEqual(self.tool(tool, id="x"), "allow")


class SiblingWorktreeTests(GuardCase):
    """Session started in the main checkout, actions in a sibling worktree."""

    def test_paths_in_sibling_worktree_are_checked_against_it(self):
        wt = self.repo.worktree("feature/abc-30-sibling-paths")
        import hooklib  # the guard used below is the MAIN checkout's copy
        root, rel = hooklib.relative_to_root(str(wt / ".agent-kit/config.toml"))
        self.assertEqual(root.resolve(), wt.resolve())
        self.assertEqual(rel, ".agent-kit/config.toml")
        main = self.repo.path
        self.assertEqual(self.tool("Edit", cwd=main, file_path=str(wt / ".agent-kit/config.toml")), "ask")
        self.assertEqual(self.tool("Edit", cwd=main, file_path=str(wt / "AGENTS.md")), "ask")
        self.assertEqual(self.tool("Write", cwd=main, file_path=str(wt / "uv.lock")), "deny")
        self.assertEqual(self.tool("Read", cwd=main, file_path=str(wt / ".env")), "deny")
        self.assertEqual(self.tool("Edit", cwd=main, file_path=str(wt / "src/ok.py")), "allow")
        # Relative path from the main checkout into the sibling.
        rel_path = os.path.relpath(wt / ".mcp.json", main)
        self.assertEqual(self.tool("Edit", cwd=main, file_path=rel_path), "ask")

    def test_commands_in_sibling_worktree_use_its_branch(self):
        wt = self.repo.worktree("feature/abc-31-sibling-cmds")
        self.assertEqual(self.bash(f"git -C {wt} push origin develop"), "deny")
        self.assertEqual(self.bash(f"cd {wt} && git push -u origin feature/abc-31-sibling-cmds"), "deny")
        self.assertEqual(self.repo.verify(wt).returncode, 0)
        self.assertEqual(self.bash(f"cd {wt} && git push -u origin feature/abc-31-sibling-cmds"), "deny")  # not alone
        self.assertEqual(self.bash("git push -u origin feature/abc-31-sibling-cmds", cwd=wt), "allow")
        self.assertEqual(self.bash(f"git -C {wt} commit -m 'feat: x (ABC-31)'"), "allow")
        # A sibling worktree that has develop checked out is protected.
        dev = self.repo.tmp / "proj-develop"
        self.repo.git("worktree", "add", "-q", str(dev), "develop")
        self.assertEqual(self.bash(f"cd {dev} && git commit -m x"), "deny")
        self.assertEqual(self.bash("git commit -m x", cwd=dev), "deny")


class StampProtectionTests(GuardCase):
    """Agents must not forge <git-common-dir>/agent-kit/verified/<sha> (or reset attempts)."""

    def test_stamp_cannot_be_forged_and_delivery_stays_blocked(self):
        wt = self.repo.worktree("feature/abc-50-stamp-forgery")
        (wt / "f.txt").write_text("x\n")
        self.repo.git("add", "f.txt", cwd=wt)
        self.repo.git("commit", "-q", "-m", "feat: f (ABC-50)", cwd=wt)
        sha = self.repo.git("rev-parse", "HEAD", cwd=wt).stdout.strip()
        common = self.repo.git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=wt).stdout.strip()
        kit = f"{common}/agent-kit"
        stamp = f"{kit}/verified/{sha}"
        for name, inp in [("Write", {"file_path": stamp, "content": "x"}),
                          ("Edit", {"file_path": stamp, "old_string": "a", "new_string": "b"}),
                          ("MultiEdit", {"file_path": stamp, "edits": []}),
                          ("Write", {"file_path": f"{kit}/attempts/feature_abc-50", "content": "0"})]:
            with self.subTest(tool=name, path=inp["file_path"]):
                self.assertEqual(self.tool(name, cwd=wt, **inp), "deny")
        # From the main checkout too (sibling worktree case).
        self.assertEqual(self.tool("Write", cwd=self.repo.path, file_path=stamp, content="x"), "deny")
        self.assertBash("deny", [
            f"mkdir -p {kit}/verified && touch {stamp}",
            f"echo ok > {stamp}",
            f"cp /dev/null {stamp}",
            f"cd {kit} && touch verified/{sha}",
            f"cd {common} && cd agent-kit && touch verified/{sha}",
            f"python3 -c \"open('{stamp}','w')\"",
            "touch \"$(git rev-parse --git-common-dir)/agent-kit/verified/$(git rev-parse HEAD)\"",
            f"rm -f {kit}/attempts/feature_abc-50",
            f"bash -c 'touch {stamp}'",
        ], cwd=wt)
        self.assertFalse(Path(stamp).exists())
        self.assertEqual(self.bash("git push -u origin feature/abc-50-stamp-forgery", wt), "deny")
        # The real path still works: verify writes the stamp itself, then delivery is allowed.
        self.assertEqual(self.repo.verify(wt).returncode, 0)
        self.assertTrue(Path(stamp).exists())
        self.assertEqual(self.bash("git push -u origin feature/abc-50-stamp-forgery", wt), "allow")

    def test_git_internals_are_not_editable(self):
        common = self.repo.git("rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()
        for rel in ("config", "hooks/pre-commit", "info/exclude", "refs/heads/develop"):
            with self.subTest(rel=rel):
                self.assertEqual(self.tool("Write", file_path=f"{common}/{rel}", content="x"), "deny")
        self.assertBash("deny", [f"echo '[core]' >> {common}/config", "sed -i s/a/b/ .git/config",
                                 "rm .git/hooks/pre-commit"])
        self.assertEqual(self.tool("Read", file_path=f"{common}/config"), "allow")


class AgentOutputAndFailClosedTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Repo()
        self.guard = self.repo.path / ".agent-kit/hooks/pre_tool_guard.py"

    def tearDown(self) -> None:
        self.repo.cleanup()

    def payload(self, command: str) -> dict:
        return {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.repo.path)}

    def test_codex_cannot_ask_so_it_blocks(self):
        self.assertEqual(run_guard(self.guard, "codex", self.payload("git revert abc"))[0], "deny")

    def test_antigravity_json(self):
        p = {"toolCall": {"name": "run_command", "args": {"CommandLine": "git push origin main",
                                                          "Cwd": str(self.repo.path)}}}
        self.assertEqual(run_guard(self.guard, "antigravity", p)[0], "deny")

    def test_broken_config_fails_closed(self):
        (self.repo.path / ".agent-kit/config.toml").write_text("<<<<<<< HEAD\nbroken = [\n")
        decision, reason = run_guard(self.guard, "claude", self.payload("ls"))
        self.assertEqual(decision, "deny")
        self.assertIn("fails closed", reason)

    def test_invalid_payload_fails_closed(self):
        decision, reason = run_guard(self.guard, "claude", "not json")
        self.assertEqual(decision, "deny")
        self.assertIn("fails closed", reason)


class HookCommandFailClosedTests(unittest.TestCase):
    """The hook command written into .claude/settings.json must block when it cannot run."""

    def test_command_exit_codes(self):
        import integrate
        repo = Repo()
        try:
            cmd = integrate.guard_command('"$CLAUDE_PROJECT_DIR/.agent-kit/hooks/pre_tool_guard.py"', "claude")
            env = {**os.environ, "CLAUDE_PROJECT_DIR": str(repo.path)}

            def run(command: str, env_: dict) -> subprocess.CompletedProcess:
                payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command},
                                      "cwd": str(repo.path)})
                return subprocess.run(["sh", "-c", cmd], input=payload, capture_output=True,
                                      text=True, env=env_, timeout=60)
            self.assertEqual(run("git status", env).returncode, 0)                 # allow passes
            denied = run("git push origin main", env)
            self.assertEqual(denied.returncode, 2)                                  # deny passes through
            self.assertIn("protected branch", denied.stderr)
            nopy = Path(repo.tmp) / "nopy"
            nopy.mkdir()
            for tool in ("git", "sh", "env", "cat"):
                os.symlink(shutil.which(tool), nopy / tool)
            missing_py = run("git status", {**env, "PATH": str(nopy)})
            self.assertEqual(missing_py.returncode, 2)                              # python3 missing
            self.assertIn("could not run", missing_py.stderr)
            (repo.path / ".agent-kit/hooks/pre_tool_guard.py").unlink()
            self.assertEqual(run("git status", env).returncode, 2)                  # script missing
        finally:
            repo.cleanup()


class IntegrateTests(unittest.TestCase):
    def test_merges_without_losing_project_content(self):
        repo = Repo()
        try:
            p = repo.path
            (p / ".agent-kit/AGENTS.common.md").write_text("# Kit rules\nkit line\n")
            (p / "AGENTS.md").write_text("# Our rules\nproject line\n")
            (p / "CLAUDE.md").write_text("Use tabs.\n")
            (p / ".claude").mkdir()
            (p / ".claude/settings.json").write_text(json.dumps({
                "model": "opus", "permissions": {"allow": ["Bash(make:*)"], "deny": ["Read(secret/**)"]},
                "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "mine.sh"}]}]},
            }))
            (p / ".mcp.json").write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}}))
            hooks_dir = Path(repo.git("rev-parse", "--git-path", "hooks").stdout.strip())
            hooks_dir = hooks_dir if hooks_dir.is_absolute() else p / hooks_dir
            (hooks_dir / "pre-commit").write_text("#!/bin/sh\necho mine\n")
            integrate = [sys.executable, str(p / ".agent-kit/hooks/integrate.py")]
            for _ in range(2):  # idempotent
                out = sh(*integrate, cwd=p)
            self.assertIn("everything already up to date", out.stdout)
            agents = (p / "AGENTS.md").read_text()
            self.assertIn("project line", agents)
            self.assertIn("kit line", agents)
            self.assertEqual(agents.count("agent-kit:begin"), 1)
            claude = (p / "CLAUDE.md").read_text()
            self.assertIn("Use tabs.", claude)
            self.assertIn("@AGENTS.project.md", claude)
            s = json.loads((p / ".claude/settings.json").read_text())
            self.assertEqual(s["model"], "opus")
            self.assertIn("Bash(make:*)", s["permissions"]["allow"])
            self.assertIn("Read(secret/**)", s["permissions"]["deny"])
            self.assertIn("Read(.env)", s["permissions"]["deny"])
            cmds = [h["command"] for e in s["hooks"]["PreToolUse"] for h in e["hooks"]]
            self.assertIn("mine.sh", cmds)
            self.assertEqual(sum(".agent-kit/hooks/" in c for c in cmds), 1)
            self.assertIn("other", json.loads((p / ".mcp.json").read_text())["mcpServers"])
            self.assertIn("linear", json.loads((p / ".mcp.json").read_text())["mcpServers"])
            self.assertEqual((hooks_dir / "pre-commit").read_text(), "#!/bin/sh\necho mine\n")
            self.assertEqual(repo.git("config", "--get", "core.hooksPath", check=False).stdout, "")
        finally:
            repo.cleanup()


if __name__ == "__main__":
    unittest.main()
