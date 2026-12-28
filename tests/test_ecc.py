import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from src import capabilities, validation, workspace


class ChecklistTests(unittest.TestCase):
    def test_exact_review_material_by_risk(self):
        for name, task, path in (("architecture", "Refactor components", "lib"),
                                 ("security", "fix", "src/auth/login.js"),
                                 ("queries", "pagination", "report.sql")):
            with self.subTest(name=name):
                receipt, data = capabilities.review_checks({"paths": [path], "ecc": "auto"}, task, ["claude", "codex"])
                self.assertEqual(receipt, dict(mode="ADVISORY", selected=[name]))
                source = Path(capabilities.__file__).with_name("ecc") / (name + ".md")
                self.assertEqual(source.read_text(encoding="utf-8"), data)

    def test_no_read_on_disabled_denied_or_unrelated(self):
        with patch.object(Path, "read_bytes", side_effect=AssertionError):
            for policy, prompt, expected in (
                ({"ecc": "off"}, "login", "DISABLED"),
                ({}, "login", "DISABLED"),
                ({"ecc": "auto", "capabilities": {"codex": {"plugin:ecc@ecc": {"allowed": False}}}}, "login", "DENIED"),
                ({"ecc": "auto"}, "Add patterns to documentation", "NOT_APPLICABLE"),
            ):
                receipt, data = capabilities.review_checks(policy, prompt, ["codex"])
                self.assertEqual((receipt["mode"], data), (expected, ""))

    def test_bad_digest_and_missing_or_refused_file(self):
        for fault in (None, FileNotFoundError(), PermissionError()):
            with patch.object(Path, "read_bytes", side_effect=fault, return_value=b"changed"):
                receipt, data = capabilities.review_checks({"ecc": "auto"}, "auth", ["claude"])
                self.assertEqual((receipt["mode"], data), ("UNAVAILABLE", ""))
                with self.assertRaises(RuntimeError):
                    capabilities.review_checks({"ecc": "required"}, "auth", ["claude"])

    def test_scoped_rules_protected_and_loaded_once(self):
        with tempfile.TemporaryDirectory() as repo:
            subprocess.run(["git", "init", "-q", repo], check=True)
            Path(repo, "rules.md").write_text("only once")
            policy = dict(paths=["test.foo"], rules=["rules.md"],
                          scoped_rules={"*.foo": "rules.md", "*.bar": "unused.md"})
            self.assertEqual(validation.context(repo, policy).count("only once"), 1)
            with self.assertRaises(RuntimeError):
                workspace.check_paths(["unused.md"], policy)
            policy["scoped_rules"]["*.foo"] = "../outside.md"
            with self.assertRaises(ValueError):
                validation.context(repo, policy)

    def test_bad_profile_blocked_before_worktree(self):
        for value in (None, [], {"*.py": 123}, {"*": "../outside"}):
            with self.assertRaises(ValueError):
                validation.freeze(json.dumps(dict(scoped_rules=value)))
