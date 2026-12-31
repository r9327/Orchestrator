"""What the engine always refuses is said before a call is paid: to the developer, and by the dry run."""
import sys
import unittest
from unittest.mock import patch

from fixtures import PerimeterCase, ReviewCase
from src import controller as c, engine, process, validation, workspace


class Told(ReviewCase):
    def setUp(self):
        super().setUp()
        self.add(src__a_py="x = 1\n", docs__rules_md="rule\n", CLAUDE_md="@docs/rules.md\n", src__run_py="x = 1\n")
        self.asked, fake = [], engine.execute.side_effect

        def execute(agent, prompt, mode, cwd, *args, **kwargs):
            if mode == "implement":
                self.asked.append(prompt)
            return fake(agent, prompt, mode, cwd, *args, **kwargs)
        self.enterContext(patch.object(engine, "execute", side_effect=execute))

    def test_the_developer_knows_each_protected_name_and_the_locked_files_of_its_scope(self):
        self.sync(paths=["answer", "docs/", "src/", "pyproject.toml"], commands=[[sys.executable, "src/run.py"]])
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        for name in (*workspace.PROTECTED_FOLDERS, *workspace.PROTECTED_STARTS, *workspace.PROTECTED_ENDS, *workspace.PROTECTED_NAMES):
            self.assertIn(name, self.asked[0])
        self.assertIn("outside the scope is refused", self.asked[0])
        self.assertIn('Locked in this scope: ["docs/rules.md", "pyproject.toml", "src/run.py"]', self.asked[0])

    def test_a_scope_that_can_only_be_refused_costs_no_call(self):
        for paths in (["pyproject.toml"], ["docs/rules.md"], ["src/run.py"], ["src/build/"], ["tests/conftest.py", ".env"]):
            with self.subTest(paths):
                self.sync(paths=paths, commands=[[sys.executable, "src/run.py"]])
                with self.assertRaisesRegex(c.Blocked, "Every approved path is protected.*" + paths[0]):
                    self.go()
        self.sync(paths=["answer", "pyproject.toml"], batches=["one", "two"], batch_paths=[["answer"], ["pyproject.toml"]])
        with self.assertRaisesRegex(c.Blocked, "Every approved path is protected.*pyproject.toml"):
            self.go()
        self.assertEqual(self.calls, [])

    def test_a_folder_named_by_a_command_is_still_open(self):
        """The command protects a file with this exact name, never what the folder holds."""
        self.sync(paths=["src/"], commands=[[sys.executable, "-B", "-m", "unittest", "discover", "-s", "src/"]])
        self.assertEqual(validation.locked_paths(self.repo, self.policy), [])
        c.check_outcome(self.repo, self.policy)

    def test_a_publication_that_can_only_be_refused_costs_no_call(self):
        process.git(self.repo, "remote", "add", "origin", "https://example.invalid/project")
        good = dict(url="https://example.invalid/project", checks=["test"], base_sha=self.base)
        for change in (dict(url="https://example.invalid/other"), dict(checks=[]), dict(base_sha="")):
            with self.subTest(change):
                self.sync(publish=dict(good, **change))
                with self.assertRaisesRegex(c.Blocked, "Unapproved remote or missing checks"):
                    self.go()
        self.assertEqual(self.calls, [])


class Shown(PerimeterCase):
    def test_the_dry_run_names_the_locked_paths_and_refuses_a_hopeless_policy(self):
        self.policy.pop("perimeter")
        code, out, err = self.cli("work", "--dry-run", paths=["src/a.py", "pyproject.toml"])
        self.assertEqual((code, out[0]["locked_paths"]), (0, ["pyproject.toml"]), err)
        code, _, err = self.cli("work", "--dry-run", paths=["pyproject.toml"])
        self.assertIn("Every approved path is protected", err["reason"])
        process.git(self.repo, "remote", "add", "origin", "x")
        code, _, err = self.cli("work", "--dry-run", paths=["src/a.py"], publish=dict(url="x"))
        self.assertIn("Unapproved remote or missing checks", err["reason"])


if __name__ == "__main__":
    unittest.main()
