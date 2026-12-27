"""Tests for pre-commit and commit-msg, run by real `git commit` commands."""
from __future__ import annotations

import unittest

from kit import RepoCase, render_config  # first: it finds the hooks
import kitconfig

# What a project's own test might do: create a repository and commit in it.
GIT_IN_TEMP = ('["d=$(mktemp -d) && cd $d && git init -q . && echo x > own.txt && git add own.txt'
               ' && git commit -q -m made-by-a-test && cd / && rm -rf $d"]')


class GitEnvironmentTests(RepoCase):
    """Git tells its hooks which repository to use through variables such as GIT_DIR. If the
    verification inherited them, a test that runs git would change the real repository."""
    config = render_config(verify_commands=GIT_IN_TEMP)

    def assertRepositoryIntact(self, wt, message: str) -> None:
        self.assertEqual(self.repo.git("config", "core.bare").stdout.strip(), "false")
        self.repo.git("status")  # fails when the shared config is damaged
        log = self.repo.git("log", "--format=%s", "origin/develop..HEAD", cwd=wt).stdout.split("\n")
        self.assertEqual(log, [message, ""])
        self.assertEqual(self.repo.git("ls-files", "own.txt", cwd=wt).stdout, "")

    def test_commit_in_a_worktree(self):
        self.repo.enable_git_hooks()
        wt = self.repo.worktree("fix/abc-3-init")
        self.repo.commit(wt, "a.txt", "a\n", "fix: a (ABC-3)")
        self.assertRepositoryIntact(wt, "fix: a (ABC-3)")

    def test_project_hooks_that_call_the_kit(self):
        own = self.repo.path / ".git/hooks"
        wt = self.repo.worktree("fix/abc-4-own-hooks")
        for call in (".agent-kit/githooks/pre-commit", "scripts/agent-verify.sh --pre-commit",
                     "python3 .agent-kit/hooks/verify.py --pre-commit"):
            with self.subTest(call=call):
                (own / "pre-commit").write_text(f"#!/bin/sh\nset -e\n{call}\n")
                (own / "pre-commit").chmod(0o755)
                self.repo.commit(wt, "a.txt", call, "fix: a (ABC-4)")
                self.assertRepositoryIntact(wt, "fix: a (ABC-4)")
                self.repo.git("reset", "-q", "--hard", "origin/develop", cwd=wt)

    def test_full_verification_from_a_pre_push_hook(self):
        wt = self.repo.worktree("fix/abc-5-pre-push")
        self.repo.commit(wt, "a.txt", "a\n", "fix: a (ABC-5)")
        hook = self.repo.path / ".git/hooks/pre-push"
        hook.write_text("#!/bin/sh\nexec scripts/agent-verify.sh\n")
        hook.chmod(0o755)
        self.repo.git("push", "-q", "origin", "fix/abc-5-pre-push", cwd=wt)
        self.assertRepositoryIntact(wt, "fix: a (ABC-5)")


class StagedFilesTests(RepoCase):
    def setUp(self) -> None:
        super().setUp()
        self.repo.enable_git_hooks()
        self.wt = self.repo.worktree()

    def refused(self, name: str, content: str) -> str:
        proc = self.repo.commit(self.wt, name, content, "feat: x (ABC-12)", check=False)
        self.assertNotEqual(proc.returncode, 0, f"{name} was committed")
        self.repo.git("reset", "-q", "--hard", cwd=self.wt)
        return proc.stdout + proc.stderr

    def test_secret_files_are_refused(self):
        for name in (".env", "plain/.env.local", "configuración/.env", 'we"ird\tname/.env'):
            with self.subTest(name=name):
                self.assertIn("must not be committed", self.refused(name, "K=1\n"))
        self.repo.commit(self.wt, ".env.example", "K=\n", "docs: example (ABC-12)")

    def test_partial_commits_check_the_right_index(self):
        """`git commit <file>` uses a temporary index that only git's own variables point to."""
        self.repo.commit(self.wt, ".env.example", "K=\n", "docs: example (ABC-12)")
        self.repo.commit(self.wt, "keys.py", "K = 1\n", "feat: keys (ABC-12)")
        (self.wt / "keys.py").write_text(f'K = "{fake_key("AKIA")}"\n')  # not staged
        proc = self.repo.git("commit", "-m", "feat: keys (ABC-12)", "keys.py", cwd=self.wt, check=False)
        self.assertIn("keys.py:1", proc.stdout + proc.stderr)
        self.assertNotEqual(proc.returncode, 0)

    def test_secrets_are_found_and_never_printed(self):
        for kind in ("AKIA", "sk-", "sk-proj-", "ghp_", "github_pat_", "lin_api_", "xoxb-"):
            with self.subTest(kind=kind):
                key = fake_key(kind)
                out = self.refused("configuración/keys.py", f'# keys\n\nK="{key}"\n')
                self.assertIn("configuración/keys.py:3", out)
                self.assertNotIn(key[len(kind):len(kind) + 8], out)
        self.assertIn("id_rsa:1", self.refused("id_rsa", "-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n"))

    def test_secret_after_text_that_looks_like_a_diff(self):
        out = self.refused("notes.txt", f'++ b/other.txt\n++ {fake_key("AKIA")}\n@@ -1 +1 @@\n')
        self.assertIn("notes.txt:2", out)

    def test_color_and_prefix_settings_do_not_hide_secrets(self):
        self.repo.git("config", "color.ui", "always")
        self.repo.git("config", "diff.noprefix", "true")
        self.assertIn("a.txt:1", self.refused("a.txt", fake_key("AKIA") + "\n"))

    def test_ordinary_names_are_not_secrets(self):
        self.repo.commit(self.wt, "a.css", "\n".join([
            ".task-management-dashboard-view { color: red }", ".sk-folding-cube-animation-2-large-dark {}",
            "risk-assessment-2024-report-final-version-3", "disk-usage-monitoring-dashboard-v2", "disk-partition20261226backup",
            "integrity: sha512-AbKIsk-1234567890"]) + "\n", "feat: css (ABC-12)")

    def test_commit_message(self):
        self.assertNotEqual(self.repo.commit(self.wt, "a", "1", "wip", check=False).returncode, 0)
        self.repo.commit(self.wt, "a", "1", "feat(ui): add a (ABC-12)")

    def test_failing_verification_stops_the_commit(self):
        self.refused("FAIL", "x")


def fake_key(prefix: str) -> str:
    """Built here so that this file holds nothing that looks like a secret."""
    if prefix == "AKIA":
        return prefix + "Z7Q2" * 4
    return prefix + "aB3dE5gH7jK9mN1pQ3sT5vW7xY9zA2cD4fG6"


class CommitRegexTests(RepoCase):
    def test_commit_regex(self):
        rx = kitconfig.commit_regex(kitconfig.load(self.repo.path))
        for ok in ("feat(auth): add email login (ABC-42)", "fix: handle empty cart (ABC-7)",
                   "chore(deps)!: bump runtime (ABC-1)"):
            self.assertRegex(ok, rx)
        for bad in ("feat: add login", "feat(auth) add login (ABC-42)", "feature: x (ABC-1)",
                    "feat: x (XYZ-1)", "Feat: x (ABC-1)"):
            self.assertNotRegex(bad, rx)


if __name__ == "__main__":
    unittest.main()
