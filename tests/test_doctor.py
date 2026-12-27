"""Tests for scripts/agent-doctor.sh, with fake answers from Git, Claude Code and GitHub."""
from __future__ import annotations

import json
import subprocess
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from kit import CONFIG, TEMPLATE, RepoCase, render_config, sh  # first: it finds the hooks
import doctor
import kitconfig

CHECK = "agent-verify"
NOT_FOUND = (1, "", "gh: Branch not protected (HTTP 404)")
RULES = [{"type": "pull_request", "parameters": {}, "ruleset_id": 1},
         {"type": "required_status_checks", "ruleset_id": 1,
          "parameters": {"required_status_checks": [{"context": CHECK}]}},
         {"type": "non_fast_forward", "ruleset_id": 1}, {"type": "deletion", "ruleset_id": 1}]
CLASSIC = {"required_pull_request_reviews": {}, "required_status_checks": {"contexts": [CHECK]},
           "enforce_admins": {"enabled": True}, "allow_force_pushes": {"enabled": False},
           "allow_deletions": {"enabled": False}}


class FakeRunTests(unittest.TestCase):
    def ask(self, check, answers: dict[str, tuple[int, str, str]], *args) -> list[tuple[str, str]]:
        def run(cmd, cwd):
            code, out, err = next(v for k, v in answers.items() if k in " ".join(cmd))
            return subprocess.CompletedProcess(cmd, code, out, err)
        with mock.patch.object(doctor, "run", run), mock.patch.object(doctor, "results", []) as results, \
                mock.patch("shutil.which", return_value="/usr/bin/x"):
            check(Path("."), *args)
        return results


class VersionTests(FakeRunTests):
    def test_claude_version(self):
        for version, level in [("2.1.294 (Claude Code)", "fail"), ("2.1.295 (Claude Code)", "ok"),
                               ("2.2.0 (Claude Code)", "ok"), ("1.9.999", "fail"), ("garbage", "warn")]:
            with self.subTest(version=version):
                self.assertEqual(self.ask(doctor.check_claude, {"--version": (0, version, "")})[0][0], level)

    def test_git_version(self):
        for version, level in [("git version 2.35.8", "fail"), ("git version 2.36.0", "ok"), ("git version 1.40.0", "fail"),
                               ("git version 2.39.5 (Apple Git-154)", "ok"), ("git version 3.0.1", "ok"), ("garbage", "warn")]:
            with self.subTest(version=version):
                self.assertEqual(self.ask(doctor.check_git, {"--version": (0, version, "")})[0][0], level)


class ProtectionTests(FakeRunTests):
    """One line per rule and branch, and a different message for each reason."""

    def protection(self, rules=RULES, enforcement: str = "active", bypass: str | None = "never", actors=(),
                   classic=NOT_FOUND, answers=None, installing: bool = False) -> list[tuple[str, str]]:
        rulesets = [{"id": 1, "name": "Protect", "enforcement": enforcement}] if enforcement else []
        detail = {"id": 1, "name": "Protect", "bypass_actors": list(actors)}
        if bypass:
            detail["current_user_can_bypass"] = bypass
        return self.ask(doctor.check_protection, {
            "/rules/": (0, json.dumps(rules), ""), "/rulesets?": (0, json.dumps(rulesets), ""),
            "/rulesets/1": (0, json.dumps(detail), ""), "/protection": classic, **(answers or {})}, "develop", CHECK, installing)

    def assertOnly(self, results: list[tuple[str, str]], level: str, *texts: str) -> None:
        self.assertEqual([got for got, _ in results], [level], results)
        for text in ("`develop`", *texts):
            self.assertIn(text, results[0][1])

    def problems(self, results: list[tuple[str, str]]) -> list[tuple[str, str]]:
        return [result for result in results if result[0] != "ok"]

    def test_all_the_rules(self):
        self.assertEqual([level for level, _ in self.protection()], ["ok"] * 4)
        classic = self.protection(rules=[], enforcement="", classic=(0, json.dumps(CLASSIC), ""))
        self.assertEqual([level for level, _ in classic], ["ok"] * 4)

    def test_no_ruleset_can_mean_two_things(self):
        self.assertOnly(self.protection(rules=[], enforcement=""), "fail", "no ruleset", "not saved", "plan")
        self.assertOnly(self.protection(rules=[], enforcement="", installing=True), "later", "step 8")

    def test_disabled_and_wrong_branch(self):
        self.assertOnly(self.protection(rules=[], enforcement="disabled"), "fail", "`Protect`", "disabled", "Active")
        self.assertOnly(self.protection(rules=[], enforcement="evaluate"), "fail", "evaluate")
        self.assertOnly(self.protection(rules=[]), "fail", "`Protect`", "Target branches")

    def test_each_missing_rule_has_its_line(self):
        names = ["Require a pull request", "Require status checks", "Block force pushes", "Restrict deletions"]
        for i, (name, level) in enumerate(zip(names, ("fail", "fail", "warn", "warn"))):
            with self.subTest(name):
                results = self.protection(rules=RULES[:i] + RULES[i + 1:])
                self.assertEqual(len(results), 4)
                self.assertOnly(self.problems(results), level, name, "`Protect`")

    def test_the_check_must_have_the_name_of_the_job(self):
        other = {**RULES[1], "parameters": {"required_status_checks": [{"context": "verify"}]}}
        self.assertOnly(self.problems(self.protection(rules=[RULES[0], other, *RULES[2:]])),
                        "fail", "`verify`", f"`{CHECK}`")

    def test_only_a_check_that_you_cannot_bypass_counts(self):
        def checks(*contexts: str, ruleset: int = 1) -> dict:
            return {"type": "required_status_checks", "ruleset_id": ruleset,
                    "parameters": {"required_status_checks": [{"context": c} for c in contexts]}}
        rest = [RULES[0], *RULES[2:]]
        self.assertOnly(self.problems(self.protection(rules=[*rest, checks()])), "fail", "no check is selected")
        empty = {**CLASSIC, "required_status_checks": {"strict": True, "contexts": [], "checks": []}}
        self.assertOnly(self.problems(self.protection(rules=[], enforcement="", classic=(0, json.dumps(empty), ""))),
                        "fail", "no check is selected")
        two = self.protection(rules=[*rest, checks("lint"), checks(CHECK, ruleset=2)], answers={
            "/rulesets/2": (0, json.dumps({"id": 2, "name": "Loose", "current_user_can_bypass": "always"}), "")})
        self.assertOnly(self.problems(two), "fail", "your login can bypass")
        loose = (0, json.dumps({**CLASSIC, "enforce_admins": {"enabled": False}}), "")
        self.assertIn("fail", [level for level, _ in self.protection(rules=[*rest, checks("lint")], classic=loose)])

    def test_a_missing_rule_with_classic_protection(self):
        partial = (0, json.dumps({**CLASSIC, "allow_deletions": {"enabled": True}}), "")
        self.assertOnly(self.problems(self.protection(rules=[], enforcement="disabled", classic=partial)),
                        "warn", "off in classic protection")
        hidden = self.problems(self.protection(rules=RULES[:1], classic=(1, "", "gh: Not Found (HTTP 404)")))
        self.assertEqual([level for level, _ in hidden], ["warn"] * 3)
        self.assertIn("could NOT", hidden[0][1])

    def test_bypass(self):
        for bypass in ("always", "pull_requests_only", "exempt"):
            with self.subTest(bypass=bypass):
                results = self.protection(bypass=bypass)
                self.assertEqual([level for level, _ in results], ["fail"] * 4)
                self.assertIn("your login can bypass", results[0][1])
        self.assertIn("could NOT", self.protection(bypass=None)[0][1])
        others = self.problems(self.protection(actors=[{"actor_type": "Team", "bypass_mode": "always"}]))
        self.assertOnly(others, "warn", "Bypass list", "`Protect`")
        loose = (0, json.dumps({**CLASSIC, "enforce_admins": {"enabled": False}}), "")
        self.assertIn("Do not allow bypassing", self.protection(rules=[], enforcement="", classic=loose)[0][1])

    def test_duplicated_classic_rule(self):
        results = self.protection(classic=(0, json.dumps(CLASSIC), ""))
        self.assertOnly(self.problems(results), "warn", "classic", "strictest")

    def test_could_not_check(self):
        for path in ("/rules/", "/rulesets?"):
            with self.subTest(path):
                self.assertOnly(self.protection(answers={path: (1, "", "gh: Upgrade to GitHub Pro (HTTP 403)")}),
                                "warn", "could NOT", "Upgrade to GitHub Pro")
        self.assertOnly(self.protection(rules=[], enforcement="", classic=(1, "", "gh: Not Found (HTTP 404)")),
                        "warn", "could NOT", "classic")


class ProjectTests(RepoCase):
    def results(self, check, *args) -> list[tuple[str, str]]:
        with mock.patch.object(doctor, "results", []) as results:
            check(*args)
        return results

    def test_the_real_name_of_the_job(self):
        workflow = self.repo.path / ".github/workflows/agent-verify.yml"
        workflow.parent.mkdir(parents=True)
        text = (TEMPLATE / ".github/workflows/agent-verify.yml").read_text()
        for content, name in [(text, CHECK), (text.replace("  agent-verify: #", "  checks: #"), "checks"),
                              (text.replace("    runs-on:", "    name: 'All checks' # x\n    runs-on:"), "All checks"),
                              (text.replace("jobs:\n", "jobs:\n  lint:\n    name: Lint\n    runs-on: x\n"), CHECK)]:
            with self.subTest(name):
                workflow.write_text(content)
                self.assertEqual(kitconfig.ci_check_name(self.repo.path), name)

    def test_ruleset_for_github(self):
        """The fields that https://docs.github.com/en/rest/repos/rules requires, with the values of the config."""
        ruleset = json.loads(sh("python3", ".agent-kit/hooks/kitconfig.py", "ruleset", cwd=self.repo.path).stdout)
        self.assertEqual((ruleset["target"], ruleset["enforcement"]), ("branch", "active"))
        self.assertNotIn("bypass_actors", ruleset)
        self.assertEqual(ruleset["conditions"], {"ref_name": {"include": ["refs/heads/main", "refs/heads/develop"], "exclude": []}})
        rules = {rule["type"]: rule.get("parameters") for rule in ruleset["rules"]}
        self.assertEqual(set(rules), {kind for kind, _, _ in doctor.RULES})  # what the doctor asks for
        self.assertEqual(rules["required_status_checks"], {
            "required_status_checks": [{"context": CHECK}], "strict_required_status_checks_policy": False})
        self.assertEqual(rules["pull_request"], {
            "required_approving_review_count": 0, "dismiss_stale_reviews_on_push": False,
            "require_code_owner_review": False, "require_last_push_approval": False,
            "required_review_thread_resolution": False})

    def test_branch_with_another_team_key(self):
        cfg = kitconfig.validate(tomllib.loads(CONFIG))
        for branch, command in [("chore/xyz-1-install-agent-kit", "git branch -m chore/abc-1-install-agent-kit"),
                                ("my-work", "git branch -m <type>/abc-<number>-<words>")]:
            with self.subTest(branch):
                (level, text), = self.results(doctor.check_branch, cfg, branch)
                self.assertEqual(level, "warn")
                self.assertIn(f"`{command}`", text)
        for branch in ("develop", "main", "chore/abc-1-install-agent-kit"):
            self.assertEqual(self.results(doctor.check_branch, cfg, branch)[0][0], "ok")

    def test_lockfiles_of_several_package_managers(self):
        root = self.repo.path
        for name in ("package-lock.json", "uv.lock", "web/yarn.lock", "web/bun.lock", "web/bun.lockb"):
            (root / name).parent.mkdir(exist_ok=True)
            (root / name).write_text("")
        (level, text), = self.results(doctor.check_lockfiles, root)
        self.assertEqual(level, "warn")
        for part in ("`web/`", "yarn.lock", "bun.lock"):
            self.assertIn(part, text)
        (root / "web/yarn.lock").unlink()
        self.assertEqual(self.results(doctor.check_lockfiles, root), [])

    def test_what_is_expected_during_the_setup_is_not_a_problem(self):
        root = self.repo.path
        (root / "AGENTS.project.md").write_text("> **Project setup: pending.** Run it.\n")
        (root / ".agent-kit/config.toml").write_text(render_config(verify_commands="[]"))
        out = sh("scripts/agent-doctor.sh", cwd=root, check=False).stdout
        problems, _, expected = out.partition("Expected at this point")
        self.assertIn("no [commands].verify", expected)
        self.assertIn("step 6", expected)
        self.assertNotIn("[commands].verify", problems)
        (root / "AGENTS.project.md").write_text("> **Project setup: done** — continue, 2026-01-31.\n")
        out = sh("scripts/agent-doctor.sh", cwd=root, check=False).stdout
        self.assertIn("✗ no [commands].verify", out)


if __name__ == "__main__":
    unittest.main()
