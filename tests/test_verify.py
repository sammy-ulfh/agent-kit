"""Tests for scripts/agent-verify.sh: the stamp, the attempts and the CI mode."""
from __future__ import annotations

import unittest

from kit import RepoCase, render_config


class StampTests(RepoCase):
    """<git-common-dir>/agent-kit/verified/<sha> says that the last verification of <sha> passed."""

    def setUp(self) -> None:
        super().setUp()
        self.wt = self.repo.worktree()

    def verified(self) -> bool:
        head = self.repo.git("rev-parse", "HEAD", cwd=self.wt).stdout.strip()
        return (self.repo.path / ".git/agent-kit/verified" / head).is_file()

    def test_only_the_last_result_counts(self):
        """The same commit can fail later: a flaky test, a new advisory, an expired exception."""
        self.assertEqual(self.repo.verify(self.wt).returncode, 0)
        self.assertTrue(self.verified())
        for mode in ((), ("--ci",)):
            with self.subTest(mode=mode):
                exclude = self.repo.path / ".git/info/exclude"
                exclude.write_text("FAIL\n")
                (self.wt / "FAIL").write_text("")  # ignored by git, so the tree stays clean
                self.assertEqual(self.repo.verify(self.wt, *mode).returncode, 1)
                self.assertFalse(self.verified())
                (self.wt / "FAIL").unlink()
                self.assertEqual(self.repo.verify(self.wt).returncode, 0)
                self.assertTrue(self.verified())

    def test_untracked_files_left_by_the_verification_prevent_the_stamp(self):
        config = render_config(verify_commands='["touch artifact.txt"]')
        self.repo.commit(self.wt, ".agent-kit/config.toml", config, "chore: verify (ABC-12)")
        out = self.repo.verify(self.wt)
        self.assertEqual(out.returncode, 1)
        self.assertIn("artifact.txt", out.stdout)
        self.assertFalse(self.verified())

    def test_a_commit_made_by_the_verification_is_not_verified(self):
        config = render_config(verify_commands='["git commit -q --allow-empty -m sneaky"]')
        self.repo.commit(self.wt, ".agent-kit/config.toml", config, "chore: verify (ABC-12)")
        self.assertEqual(self.repo.verify(self.wt).returncode, 1)
        self.assertFalse(self.verified())

    def test_failures_are_counted_per_branch(self):
        self.repo.commit(self.wt, "FAIL", "x", "test: break (ABC-12)")
        for n in (1, 2, 3):
            out = self.repo.verify(self.wt).stdout
            self.assertIn(f"attempt {n} of 3", out)
        self.assertIn("needs-human", out)

    def test_a_pass_says_which_scanners_did_not_run(self):
        """No scanner is installed in the tests."""
        out = self.repo.verify(self.wt, "--report", str(self.repo.tmp / "report.md")).stdout.splitlines()[-1]
        report = (self.repo.tmp / "report.md").read_text().splitlines()[0]
        for text in (out, report):
            self.assertRegex(text, r"NOT RUN.*gitleaks, osv-scanner, zizmor, semgrep")
            self.assertNotRegex(text, r"(?i)passed\W*$")
        self.assertIn("scanners do not run", self.repo.verify(self.wt, "--pre-commit").stdout.splitlines()[-1])

    def test_dirty_tree_is_refused(self):
        (self.wt / "new.txt").write_text("x")
        out = self.repo.verify(self.wt)
        self.assertEqual(out.returncode, 1)
        self.assertIn("Nothing was run", out.stdout)

    def test_no_verify_commands_never_passes(self):
        config = render_config(verify_commands="[]")
        self.repo.commit(self.wt, ".agent-kit/config.toml", config, "chore: verify (ABC-12)")
        self.assertEqual(self.repo.verify(self.wt).returncode, 1)
        self.assertFalse(self.verified())


class CiTests(RepoCase):
    """The scanners have their own tests; here none is required."""
    config = render_config().replace('required = ["gitleaks", "osv-scanner", "zizmor"]', "required = []")

    def ci(self, base: str, head: str = "fix/abc-1-x"):
        return self.repo.verify(self.repo.path, "--ci", "--pr-base", base, "--pr-head", head)

    def configure(self, **answers: str) -> None:
        config = render_config(**answers).replace('required = ["gitleaks", "osv-scanner", "zizmor"]', "required = []")
        (self.repo.path / ".agent-kit/config.toml").write_text(config)

    def test_every_base_gets_the_full_verification(self):
        for base in ("develop", "feature/abc-2-parent", "main"):
            with self.subTest(base=base):
                self.configure()
                self.assertEqual(self.ci(base, head="develop").returncode, 0)
                self.configure(verify_commands='["false"]')
                self.assertEqual(self.ci(base, head="develop").returncode, 1)

    def test_production_only_accepts_the_base_branch(self):
        out = self.ci("main", head="feature/abc-1-x")
        self.assertEqual(out.returncode, 1)
        self.assertIn("must come from `develop`", out.stdout)

    def test_failed_install_fails_the_check(self):
        self.configure(install_commands='["false"]')
        out = self.ci("develop")
        self.assertEqual(out.returncode, 1)
        self.assertNotIn("verify: test", out.stdout)

    def test_workflow_runs_again_when_the_base_changes(self):
        from kit import TEMPLATE
        workflow = (TEMPLATE / ".github/workflows/agent-verify.yml").read_text()
        self.assertRegex(workflow, r"pull_request:\n    types: \[opened, synchronize, reopened, edited\]")


if __name__ == "__main__":
    unittest.main()
