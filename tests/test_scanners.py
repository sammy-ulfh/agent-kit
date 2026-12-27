"""Tests for the security scanners, with fake scanner programs (no network).

Run: python3 -m unittest discover -s tests
"""
from __future__ import annotations

import datetime
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kit import CONFIG, Repo  # first: it finds the hooks
import doctor
import kitconfig
import scanners

CLEAN = {"gitleaks": "[]", "osv-scanner": '{"results": []}', "zizmor": "[]", "semgrep": '{"results": []}'}
LEAK = json.dumps([{"RuleID": "aws-access-token", "File": "app/keys.py", "StartLine": 3, "Commit": "a" * 40}])
VULNERABLE = json.dumps({"results": [{"source": {"path": "web/package-lock.json"}, "packages": [{
    "package": {"name": "left", "version": "1.0"},
    "groups": [{"ids": ["GHSA-1"], "aliases": ["CVE-1", "GHSA-1"], "max_severity": "9.8"}]}]}]})
READ_ONE = json.dumps({"results": [{"source": {"path": "web/package-lock.json"},
                                    "packages": [{"package": {"name": "left", "version": "1.0"}}]}]})
SEMGREP_HIT = json.dumps({"results": [{"check_id": "sql", "path": "README.md", "start": {"line": 1},
                                       "extra": {"message": "SQL injection"}}]})


class VerifyWithScannersTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Repo()
        self.addCleanup(self.repo.cleanup)
        self.cache = self.repo.tmp / "cache"
        self.wt = self.repo.worktree("feature/abc-60-scanners")
        (self.wt / ".github/workflows").mkdir(parents=True)
        (self.wt / ".github/workflows/ci.yml").write_text("name: ci\n")
        self.repo.git("add", "-A", cwd=self.wt)
        self.repo.git("commit", "-q", "-m", "ci: add workflow (ABC-60)", cwd=self.wt)
        for name, output in CLEAN.items():
            self.fake(name, output)

    def fake(self, name: str, stdout: str, code: int = 0, stderr: str = "") -> None:
        """Install a fake scanner that ignores its arguments and gives this answer."""
        with mock.patch.dict(os.environ, XDG_CACHE_HOME=str(self.cache)):
            program = scanners.executable(name)
        program.parent.mkdir(parents=True, exist_ok=True)
        program.write_text(f"#!/bin/sh\ncat <<'EOF'\n{stdout}\nEOF\n"
                           + (f"echo '{stderr}' >&2\n" if stderr else "") + f"exit {code}\n")
        program.chmod(0o755)

    def uninstall(self, name: str) -> None:
        with mock.patch.dict(os.environ, XDG_CACHE_HOME=str(self.cache)):
            scanners.executable(name).unlink()

    def verify(self, *args: str) -> tuple[int, str]:
        proc = subprocess.run([sys.executable, str(self.wt / ".agent-kit/hooks/verify.py"), *args], cwd=self.wt,
                              env={**os.environ, "XDG_CACHE_HOME": str(self.cache)}, capture_output=True, text=True)
        return proc.returncode, proc.stdout + proc.stderr

    def assertVerify(self, code: int, text: str, *args: str) -> None:
        actual, output = self.verify(*args)
        self.assertEqual(actual, code, output)
        self.assertIn(text, output)

    def configure(self, extra: str) -> None:
        (self.wt / ".agent-kit/config.toml").write_text(CONFIG + extra)
        self.repo.git("commit", "-q", "-am", "chore: config (ABC-60)", cwd=self.wt)

    def test_clean_project_passes(self):
        self.assertVerify(0, "✓ gitleaks: pass")
        self.assertVerify(0, "✓ zizmor: pass", "--ci")

    def test_missing_required_scanner_fails_only_in_ci_and_is_never_a_pass(self):
        for name in ("gitleaks", "osv-scanner", "zizmor"):
            with self.subTest(scanner=name):
                self.uninstall(name)
                self.assertVerify(1, f"✗ {name}: NOT RUN", "--ci")
                self.assertVerify(0, f"! {name}: NOT RUN")
                self.fake(name, CLEAN[name])

    def test_broken_required_scanner_fails_everywhere(self):
        for name, answer in [("gitleaks", {"stdout": "[]", "stderr": "git: bad revision"}),  # it exits 0 here
                             ("gitleaks", {"stdout": "", "code": 126}),
                             ("osv-scanner", {"stdout": '{"results": []}', "code": 127, "stderr": "no network"}),
                             ("osv-scanner", {"stdout": '{"unexpected": 1}'}),
                             ("zizmor", {"stdout": "not json"}),
                             ("zizmor", {"stdout": "[]", "code": 1})]:
            with self.subTest(scanner=name, answer=answer):
                self.fake(name, **answer)
                self.assertVerify(1, f"✗ {name}: BROKEN", "--ci")
                self.assertVerify(1, f"✗ {name}: BROKEN")
                self.fake(name, CLEAN[name])

    def test_finding_fails_and_is_reported(self):
        self.fake("gitleaks", LEAK, code=1)
        self.assertVerify(1, "app/keys.py:3 [aws-access-token]", "--ci")
        report = self.repo.tmp / "report.md"
        self.assertVerify(1, "attempt 1 of 3", "--report", str(report))
        self.assertIn("| `gitleaks` | FINDINGS |", report.read_text())

    def test_scanners_never_receive_github_tokens(self):
        self.fake("zizmor", "[]")
        with mock.patch.dict(os.environ, XDG_CACHE_HOME=str(self.cache)):
            program = scanners.executable("zizmor")
        program.write_text("#!/bin/sh\necho '[]'\nexit ${GH_TOKEN+1}\n")  # fails if it is set, even if empty
        with mock.patch.dict(os.environ, GH_TOKEN=""):
            self.assertVerify(0, "✓ zizmor: pass", "--ci")

    def test_pre_commit_does_not_run_scanners(self):
        self.fake("gitleaks", LEAK, code=1)
        self.assertVerify(0, "Verification passed", "--pre-commit")

    def test_advisory_scanner_never_fails_the_check(self):
        self.fake("semgrep", SEMGREP_HIT)
        self.assertVerify(0, "! semgrep: FINDINGS (advisory)", "--ci")
        self.fake("semgrep", "", code=2)
        self.assertVerify(0, "! semgrep: BROKEN (advisory)", "--ci")
        self.uninstall("semgrep")
        self.assertVerify(0, "! semgrep: NOT RUN (advisory)", "--ci")

    def test_exceptions_are_specific_and_expire(self):
        self.fake("osv-scanner", VULNERABLE, code=1)
        today = datetime.date.today()

        def exception(id_: str, path: str, expires: datetime.date) -> str:
            return (f'[[scanners.exceptions]]\nscanner = "osv-scanner"\nid = "{id_}"\npath = "{path}"\n'
                    f'reason = "not reachable"\nexpires = {expires}\n')
        self.configure(exception("CVE-1", "web/package-lock.json", today))  # an alias also works
        self.assertVerify(0, "accepted until", "--ci")
        self.configure(exception("GHSA-1", "web/package-lock.json", today - datetime.timedelta(days=1)))
        self.assertVerify(1, "its exception expired", "--ci")
        self.configure(exception("GHSA-1", "web/package-lock.json", today - datetime.timedelta(days=1))
                       + exception("GHSA-1", "web/package-lock.json", today))  # renewed
        self.assertVerify(0, "accepted until", "--ci")
        self.configure(exception("GHSA-1", "other/package-lock.json", today))
        self.assertVerify(1, "✗ osv-scanner: FINDINGS", "--ci")

    def test_incomplete_exceptions_are_rejected(self):
        complete = {"scanner": '"zizmor"', "id": '"x"', "path": '"a.yml"', "reason": '"r"', "expires": "2099-01-01"}
        for change in ({"reason": '""'}, {"scanner": '"trivy"'}, {"path": '" "'}, {"expires": '"2099-01-01"'}):
            with self.subTest(change=change):
                fields = "\n".join(f"{k} = {v}" for k, v in {**complete, **change}.items())
                (self.wt / ".agent-kit/config.toml").write_text(f"{CONFIG}[[scanners.exceptions]]\n{fields}\n")
                with self.assertRaises(kitconfig.ConfigError):
                    kitconfig.load(self.wt)

    def test_scanner_with_nothing_to_read_says_so(self):
        self.assertVerify(0, "! osv-scanner: NOTHING TO CHECK", "--ci")
        self.fake("osv-scanner", READ_ONE)
        report = self.repo.tmp / "report.md"
        self.assertVerify(0, "✓ osv-scanner: pass", "--ci", "--report", str(report))
        self.assertIn("read web/package-lock.json (1 packages)", report.read_text())
        self.repo.git("rm", "-q", "-r", ".github", cwd=self.wt)
        self.repo.git("commit", "-q", "-m", "ci: remove (ABC-60)", cwd=self.wt)
        self.assertVerify(0, "! zizmor: NOTHING TO CHECK", "--ci")

    def test_gitleaksignore_cannot_hide_a_secret(self):
        (self.wt / ".gitleaksignore").write_text("x\n")
        self.repo.git("add", "-A", cwd=self.wt)
        self.repo.git("commit", "-q", "-m", "chore: ignore (ABC-60)", cwd=self.wt)
        self.assertVerify(1, "`.gitleaksignore` is not allowed", "--ci")


class InstallTests(unittest.TestCase):
    def test_wrong_checksum_installs_nothing(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, XDG_CACHE_HOME=tmp), \
                mock.patch("urllib.request.urlopen", return_value=io.BytesIO(b"tampered")):
            with self.assertRaisesRegex(scanners.ScannerError, "checksum mismatch"):
                scanners.install("osv-scanner")
            self.assertFalse(scanners.executable("osv-scanner").exists())


class DoctorTests(unittest.TestCase):
    """The checks that ask Git, Claude Code and GitHub, with a fake `run`."""

    def ask(self, check, answers: dict[str, tuple[int, str, str]], *args) -> tuple[str, str]:
        def run(cmd, cwd):
            code, out, err = next(v for k, v in answers.items() if k in " ".join(cmd))
            return subprocess.CompletedProcess(cmd, code, out, err)
        with mock.patch.object(doctor, "run", run), mock.patch.object(doctor, "results", []) as results, \
                mock.patch("shutil.which", return_value="/usr/bin/x"):
            check(Path("."), *args)
        self.assertEqual(len(results), 1)
        return results[0]

    def test_claude_version(self):
        for version, level in [("2.1.294 (Claude Code)", "fail"), ("2.1.295 (Claude Code)", "ok"),
                               ("2.2.0 (Claude Code)", "ok"), ("1.9.999", "fail"), ("garbage", "warn")]:
            with self.subTest(version=version):
                self.assertEqual(self.ask(doctor.check_claude, {"--version": (0, version, "")})[0], level)

    def test_git_version(self):
        for version, level in [("git version 2.35.8", "fail"), ("git version 2.36.0", "ok"), ("git version 1.40.0", "fail"),
                               ("git version 2.39.5 (Apple Git-154)", "ok"), ("git version 3.0.1", "ok"), ("garbage", "warn")]:
            with self.subTest(version=version):
                self.assertEqual(self.ask(doctor.check_git, {"--version": (0, version, "")})[0], level)

    def test_protection(self):
        pr = {"type": "pull_request", "parameters": {}, "ruleset_id": 1}
        ci = {"type": "required_status_checks", "ruleset_id": 1,
              "parameters": {"required_status_checks": [{"context": "agent-verify"}]}}
        other = {"type": "required_status_checks", "ruleset_id": 1, "parameters": {"required_status_checks": [{"context": "lint"}]}}
        unprotected = (1, "", "gh: Branch not protected (HTTP 404)")
        strict = {"required_pull_request_reviews": {}, "required_status_checks": {"contexts": ["agent-verify"]},
                  "enforce_admins": {"enabled": True}}
        classic = (0, json.dumps(strict), "")
        loose = (0, json.dumps({**strict, "enforce_admins": {"enabled": False}}), "")

        def ruleset(bypass: str | None) -> tuple[int, str, str]:
            return 0, json.dumps({"id": 1, "current_user_can_bypass": bypass} if bypass else {"id": 1}), ""
        for name, rules, protection, level, text in [
                ("rulesets", (0, json.dumps([pr, ci]), ""), unprotected, "ok", "requires a pull request and"),
                ("classic", (0, "[]", ""), classic, "ok", "requires a pull request and"),
                ("classic that admins can bypass", (0, "[]", ""), loose, "fail", "can bypass"),
                ("nothing", (0, "[]", ""), unprotected, "fail", "a pull request or the `agent-verify` check"),
                ("wrong check", (0, json.dumps([pr, other]), ""), unprotected, "fail", "the `agent-verify` check"),
                ("rules unreadable", (1, "", "gh: Upgrade to GitHub Pro (HTTP 403)"), unprotected, "warn", "could NOT"),
                ("classic unreadable", (0, "[]", ""), (1, "", "gh: Not Found (HTTP 404)"), "warn", "could NOT")]:
            with self.subTest(name):
                got = self.ask(doctor.check_protection, {"/rules/": rules, "/protection": protection,
                                                         "/rulesets/1": ruleset("never")}, "develop")
                self.assertEqual(got[0], level)
                self.assertIn(text, got[1])
        for bypass, level, text in [("always", "fail", "can bypass"), ("pull_requests_only", "fail", "can bypass"),
                                    ("exempt", "fail", "can bypass"), (None, "warn", "could NOT")]:
            with self.subTest(bypass=bypass):
                got = self.ask(doctor.check_protection, {
                    "/rules/": (0, json.dumps([pr, ci]), ""), "/protection": unprotected,
                    "/rulesets/1": ruleset(bypass)}, "develop")
                self.assertEqual(got[0], level)
                self.assertIn(text, got[1])


if __name__ == "__main__":
    unittest.main()
