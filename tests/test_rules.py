"""What the common instructions say to each agent."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from src import validation, workspace


class ScopedRules(unittest.TestCase):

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
