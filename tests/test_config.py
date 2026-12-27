"""Tests for .agent-kit/config.toml: nothing may be missing or misspelled in silence."""
from __future__ import annotations

import re
import unittest

from kit import CONFIG, RepoCase, render_config  # first: it finds the hooks
import kitconfig


class ConfigTests(RepoCase):
    def load(self, text: str) -> dict:
        (self.repo.path / ".agent-kit/config.toml").write_text(text)
        return kitconfig.load(self.repo.path)

    def assertRejected(self, text: str, message: str) -> None:
        with self.assertRaisesRegex(kitconfig.ConfigError, message):
            self.load(text)

    def test_the_template_is_complete(self):
        cfg = self.load(CONFIG)
        self.assertIn(".agent-kit/**", cfg["paths"]["setup"])
        self.assertIn("package-lock.json", cfg["paths"]["lockfiles"])

    def test_the_documented_examples_work(self):
        """Uncomment every example of the template."""
        text = re.sub(r"(?m)^# (\[\[|pattern =|message =|scanner =|id =|path =|reason =|expires =)", r"\1", CONFIG)
        cfg = self.load(text)
        self.assertEqual(cfg["commands"]["forbidden"][0]["pattern"], r"^pip3? install\b")
        self.assertEqual(cfg["scanners"]["exceptions"][0]["scanner"], "osv-scanner")

    def test_unknown_keys_are_rejected(self):
        for old, new, message in [
                ('protected = ["db/migrations/**"]', 'protcted = ["db/migrations/**"]', "paths.protcted"),
                ("[verify]", "[verfy]", "verfy"),
                ("max_attempts", "max_atempts", "verify.max_atempts"),
                ('message = "Recursive delete."', 'mesage = "Recursive delete."', r"commands.ask\[0\].mesage")]:
            with self.subTest(new=new):
                self.assertIn(old, CONFIG)
                self.assertRejected(CONFIG.replace(old, new, 1), f"unknown key `{message}`")

    def test_missing_protections_are_rejected(self):
        self.assertRejected('[linear]\nteam_key = "ABC"\nproject = "Demo"\n', "missing")
        for key in ("setup", "lockfiles", "secrets", "secrets_allowed"):
            with self.subTest(key=key):
                self.assertRejected(re.sub(rf"(?ms)^{key} = \[.*?\]", "", CONFIG, count=1), f"missing key `paths.{key}`")
        no_ask = re.sub(r"(?m)^\[\[commands.ask\]\]\n.*\n.*\n", "", CONFIG)
        self.assertRejected(no_ask, "missing key `commands.ask`")
        self.assertEqual(self.load(no_ask.replace("[commands]\n", "[commands]\nask = []\n"))["commands"]["ask"], [])

    def test_wrong_types_are_rejected(self):
        for old, new in [('remote = "origin"', "remote = 1"), ("max_attempts = 3", "max_attempts = true"),
                         ("max_attempts = 3", "max_attempts = 0"), ('secrets = [".env", ".env.*"]', 'secrets = ".env"'),
                         ('secrets = [".env", ".env.*"]', "secrets = [1]"),
                         ('base = "develop"', 'base = "trunk"')]:  # not in branches.protected
            with self.subTest(new=new):
                self.assertIn(old, CONFIG)
                self.assertRejected(CONFIG.replace(old, new, 1), ".")
        self.assertRejected(render_config(verify_commands='["ok", ""]'), r"commands.verify\[1\]")


if __name__ == "__main__":
    unittest.main()
