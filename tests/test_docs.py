"""SETUP.md tells people which names to create in Linear: they must be the ones of the config. Links must work."""
from __future__ import annotations

import re
import tomllib
import unittest

from kit import CONFIG, TEMPLATE  # first: it finds the hooks
import kitconfig

SETUP = (TEMPLATE.parent / "SETUP.md").read_text(encoding="utf-8")


def table(header: str) -> list[list[str]]:
    """The cells of the rows below a table header, wherever the table is and however it is indented."""
    rows = re.search(rf"(?m)^ *{re.escape(header)}.*\n *\|[-|]+\n((?: *\|.*\n)+)", SETUP)
    assert rows, f"SETUP.md has no table `{header}`"
    return [[cell.strip(" `") for cell in row.strip(" |").split("|")] for row in rows[1].splitlines()]


class SetupGuideTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = kitconfig.validate(tomllib.loads(CONFIG))

    def test_type_labels_and_their_branches(self):
        rows = table("| Label | Use it for | Branch the agent creates |")
        self.assertEqual([label for label, _, _ in rows], self.cfg["branches"]["types"])
        for label, _, branch in rows:
            with self.subTest(branch=branch):
                self.assertRegex(branch, kitconfig.branch_regex(self.cfg))
                self.assertTrue(branch.startswith(f"{label}/"))

    def test_control_labels(self):
        labels = [row[0] for row in table("| Label | Who adds it |")]
        self.assertEqual(labels, list(self.cfg["linear"]["labels"].values()))

    def test_no_example_id_in_the_issue_template(self):
        """An example such as ABC-12 can be a real issue of the team."""
        self.assertIn("\n   Blocked by: none\n", re.search(r"(?s)```markdown\n(.*?)```", SETUP)[1])

    def test_statuses(self):
        statuses = [row[0] for row in table("| Status, exactly like this |")]
        self.assertEqual(statuses, list(self.cfg["linear"]["states"].values()))

    def test_commit_and_pr_title_examples(self):
        for where, example in table("| Where | Example |"):
            with self.subTest(where=where):
                self.assertRegex(example, kitconfig.commit_regex(self.cfg))

    def test_issue_template_has_the_same_parts(self):
        """The text to paste is the template of the kit without its comments."""
        template = (TEMPLATE / ".agent-kit/templates/linear-issue.md.jinja").read_text(encoding="utf-8")
        pasted = re.search(r"(?s)```markdown\n(.*?)```", SETUP)[1]
        self.assertEqual(re.findall(r"(?m)^ *## (.+)", pasted), re.findall(r"(?m)^## (.+)", template))


class LinkTests(unittest.TestCase):
    def test_links_between_documents(self):
        root = TEMPLATE.parent
        skills = (TEMPLATE / ".claude/skills").rglob("*.md")
        for doc in [*root.glob("*.md"), *skills]:
            for path, anchor in re.findall(r"\]\((?!https?:)([^)#\s]*)(?:#([^)\s]+))?\)", doc.read_text(encoding="utf-8")):
                with self.subTest(doc=doc.name, link=f"{path}#{anchor}"):
                    target = doc.parent / path if path else doc
                    self.assertTrue(target.exists())
                    if anchor:
                        headings = re.findall(r"(?m)^#+ (.+)", target.read_text(encoding="utf-8"))
                        slugs = [re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-") for heading in headings]
                        self.assertIn(anchor, slugs)


if __name__ == "__main__":
    unittest.main()
