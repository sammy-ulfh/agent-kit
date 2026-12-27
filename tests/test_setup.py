"""Tests for scripts/agent-setup.sh and scripts/agent-worktree.sh."""
from __future__ import annotations

import json
import re
import shutil
import unittest

from kit import TEMPLATE, RepoCase, render_config, sh


class SetupTests(RepoCase):
    def setUp(self) -> None:
        super().setUp()
        self.path = self.repo.path
        shutil.copy(TEMPLATE / ".agent-kit/AGENTS.common.md", self.path / ".agent-kit/AGENTS.common.md")

    def run_setup(self, *args: str, check: bool = True):
        return sh("scripts/agent-setup.sh", *args, cwd=self.path, check=check)

    def deny_rules(self) -> list[str]:
        return json.loads((self.path / ".claude/settings.json").read_text())["permissions"]["deny"]

    def test_symlinked_instructions_keep_every_rule(self):
        for link, target, own in [("CLAUDE.md", "AGENTS.md", True), ("CLAUDE.md", "AGENTS.md", False),
                                  ("AGENTS.md", "CLAUDE.md", True)]:
            with self.subTest(link=link, own=own):
                for name in ("CLAUDE.md", "AGENTS.md"):
                    (self.path / name).unlink(missing_ok=True)
                if own:
                    (self.path / target).write_text("Our own rule.\n")
                (self.path / link).symlink_to(target)
                self.run_setup()
                text = (self.path / target).read_text()
                self.assertTrue((self.path / link).is_symlink())
                self.assertIn("Never use `--no-verify`", text)
                self.assertIn("@AGENTS.project.md", text)
                self.assertNotIn("@AGENTS.md", text)
                self.assertEqual("Our own rule." in text, own)
                self.assertEqual(text.count("agent-kit:begin"), 1)
                self.assertEqual(self.run_setup("--check", check=False).returncode, 0)

    def test_deny_rules_come_from_the_config(self):
        self.run_setup()
        rules = self.deny_rules()
        for tool in ("Read", "Edit"):
            self.assertIn(f"{tool}(.env)", rules)
            self.assertIn(f"{tool}(.env.*)", rules)
            # A `!` rule only reopens what the rules before it deny.
            self.assertGreater(rules.index(f"{tool}(!.env.example)"), rules.index(f"{tool}(.env.*)"))
        config = render_config().replace('secrets = [".env", ".env.*"]', 'secrets = [".env", ".env.*", "*.pem"]')
        (self.path / ".agent-kit/config.toml").write_text(config)
        self.run_setup()
        rules = self.deny_rules()
        self.assertGreater(rules.index("Read(!.env.example)"), rules.index("Read(*.pem)"))
        self.assertEqual(len(rules), len(set(rules)))
        self.assertEqual(self.run_setup("--check", check=False).returncode, 0)

    def test_the_guard_sees_every_tool_that_runs_commands(self):
        self.run_setup()
        hooks = json.loads((self.path / ".claude/settings.json").read_text())["hooks"]["PreToolUse"]
        self.assertLessEqual({"Bash", "Monitor"}, set(hooks[0]["matcher"].split("|")))

    def test_the_guard_sees_every_linear_server(self):
        """Claude Code tests the matcher as a JavaScript regular expression: case-sensitive and unanchored."""
        self.run_setup()
        hooks = json.loads((self.path / ".claude/settings.json").read_text())["hooks"]["PreToolUse"]
        codex = json.loads((TEMPLATE / ".codex/hooks.json").read_text())["hooks"]["PreToolUse"]
        for matcher in (hooks[0]["matcher"], codex[0]["matcher"]):
            for server in ("linear", "Linear", "claude_ai_Linear", "plugin_linear_linear", "LINEAR"):
                with self.subTest(matcher=matcher, server=server):
                    self.assertRegex(f"mcp__{server}__DeleteIssue", matcher)
            self.assertNotRegex("mcp__github__delete_issue", matcher)

    def test_linear_tools_allowed_without_asking(self):
        """Only what the skills need, in both naming styles. Old wildcards of the kit go away; yours stay."""
        settings = self.path / ".claude/settings.json"
        settings.parent.mkdir()
        settings.write_text(json.dumps({"permissions": {"allow": [
            "mcp__linear__list_*", "mcp__linear__get_*", "mcp__linear__search_*", "mcp__linear__create_comment",
            "mcp__linear__save_project"]}}))
        self.run_setup()
        allow = json.loads(settings.read_text())["permissions"]["allow"]
        linear = {rule.removeprefix("mcp__linear__") for rule in allow if "linear" in rule}
        self.assertLessEqual({"list_issues", "save_issue", "ListIssues", "RetrieveEntities", "CreateIssue", "UpdateIssue",
                              "PostComment", "save_project"}, linear)
        self.assertFalse([name for name in linear if re.search("[*]|diff|review|pull|delete|merge", name, re.I)])

    def test_working_files_are_ignored_by_git(self):
        (self.path / ".gitignore").write_text("__pycache__/\n")
        self.run_setup()
        for name in (".agent-kit-pr-body.md", ".agent-kit-verify-report.md", ".agent-kit-review.diff"):
            with self.subTest(name=name):
                self.repo.git("check-ignore", "-q", name)
        self.assertNotEqual(self.repo.git("check-ignore", "-q", ".agent-kit/config.toml", check=False).returncode, 0)

    def test_warns_only_about_hooks_of_the_project(self):
        """In an update, Copier sets `core.hooksPath` to the empty .git/hooks of its temporary copies."""
        own = self.path / ".git/hooks"
        shutil.rmtree(own)
        self.repo.git("config", "core.hooksPath", str(own))
        self.assertNotIn("core.hooksPath", self.run_setup().stdout)
        own.mkdir()
        (own / "pre-commit").write_text("#!/bin/sh\n")
        self.assertIn("the project's own hooks", self.run_setup().stdout)
        self.repo.git("config", "core.hooksPath", ".husky")
        self.assertIn("core.hooksPath is `.husky`", self.run_setup().stdout)
        self.assertEqual(self.repo.git("config", "core.hooksPath").stdout.strip(), ".husky")

    def test_project_rules_start_as_pending_and_are_never_replaced(self):
        template = (TEMPLATE / "AGENTS.project.md.jinja").read_text()
        rule = (TEMPLATE / ".agent-kit/AGENTS.common.md").read_text()
        rules = self.path / "AGENTS.project.md"
        self.run_setup()
        for text in (template, rule, rules.read_text()):  # the rule looks for the exact words of the status
            self.assertIn("Project setup: pending", text.replace("**", ""))
        rules.write_text("> **Project setup: done** — continue, 2026-01-31.\n")
        self.run_setup()
        self.assertEqual(rules.read_text(), "> **Project setup: done** — continue, 2026-01-31.\n")

    def test_nothing_for_other_agents(self):
        self.run_setup()
        self.assertFalse((self.path / ".agents").exists())
        self.assertFalse((self.path / ".codex").exists())


class WorktreeTests(RepoCase):
    def open(self, branch: str) -> str:
        return sh("scripts/agent-worktree.sh", branch, cwd=self.repo.path).stdout.splitlines()[-1]

    def branch_in(self, path: str) -> str:
        return sh("git", "branch", "--show-current", cwd=path).stdout.strip()

    def test_similar_branch_names(self):
        self.assertEqual(self.branch_in(self.open("fix/abc-10-cart-total")), "fix/abc-10-cart-total")
        other = sh("scripts/agent-worktree.sh", "fix/abc-10-cart", cwd=self.repo.path, check=False)
        self.assertNotEqual(other.returncode, 0)  # its folder belongs to the first branch
        self.assertIn("is not the worktree of", other.stderr)

    def test_reuses_and_recreates(self):
        path = self.open("fix/abc-11-reuse")
        self.assertEqual(self.open("fix/abc-11-reuse"), path)
        shutil.rmtree(path)
        self.assertEqual(self.open("fix/abc-11-reuse"), path)
        self.assertEqual(self.branch_in(path), "fix/abc-11-reuse")

    def test_new_branch_does_not_track_the_base(self):
        path = self.open("fix/abc-13-new")
        self.assertNotEqual(sh("git", "rev-parse", "@{u}", cwd=path, check=False).returncode, 0)

    def test_reopened_branch_can_push(self):
        """With or without the local branch: `/address-review` runs a plain `git push`."""
        for number, keep_local in ((14, False), (15, True)):
            with self.subTest(keep_local=keep_local):
                branch = f"fix/abc-{number}-reopen"
                path = self.open(branch)
                self.repo.git("commit", "-q", "--allow-empty", "-m", "a", cwd=path)
                self.repo.git("push", "-q", "origin", branch, cwd=path)  # without -u
                self.repo.git("worktree", "remove", path)
                if not keep_local:
                    self.repo.git("branch", "-D", branch)
                path = self.open(branch)
                self.assertEqual(sh("git", "rev-parse", "--abbrev-ref", "@{u}", cwd=path).stdout.strip(), f"origin/{branch}")
                self.repo.git("commit", "-q", "--allow-empty", "-m", "b", cwd=path)
                self.repo.git("push", "-q", cwd=path)
                self.assertEqual(self.repo.git("rev-parse", branch).stdout,
                                 sh("git", "rev-parse", branch, cwd=self.repo.origin).stdout)

    def test_a_remote_branch_that_ends_with_the_same_name(self):
        self.repo.git("push", "-q", "origin", "main:refs/heads/old/fix/abc-16-same")
        self.assertEqual(self.branch_in(self.open("fix/abc-16-same")), "fix/abc-16-same")


if __name__ == "__main__":
    unittest.main()
