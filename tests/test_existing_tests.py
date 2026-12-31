"""The tests that exist before a task: which ones a developer can edit, and what the others say and cost."""
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

from fixtures import PerimeterCase, record_launch, ReviewCase, seed_repository
from src import engine, process, store, workspace

NAMED, OTHER = "tests/test_named.py", "tests/test_other.py"


class Capture(unittest.TestCase):
    """What the engine accepts from a worktree, whatever the developer was told."""
    def capture(self, paths, change):
        with tempfile.TemporaryDirectory() as folder:
            repo = seed_repository(folder, "work/demo", {NAMED: "old\n", OTHER: "old\n"})
            base = process.git(repo, "rev-parse", "HEAD").strip()
            change(Path(repo))
            with patch.dict(os.environ, ORCHESTRATOR_POLICY='{"commands": []}'):
                return workspace.snapshot(process.git, repo, base, "work/demo", paths)

    def test_a_named_test_can_be_edited_and_a_new_one_added(self):
        self.assertTrue(self.capture([NAMED], lambda repo: (repo / NAMED).write_text("new\n")))
        self.assertTrue(self.capture([], lambda repo: (repo / "tests/test_new.py").write_text("new\n")))

    def test_every_other_change_is_refused_with_its_file(self):
        def edited(repo):
            (repo / OTHER).write_text("new\n")

        def deleted(repo):
            (repo / NAMED).unlink()

        def renamed(repo):
            (repo / NAMED).rename(repo / "tests/test_moved.py")
        both = [NAMED, "tests/test_moved.py"]
        for name, paths, change, file in (
                ("edited, not named", [NAMED], edited, OTHER), ("edited, folder", ["tests/"], edited, OTHER),
                ("edited, no path", [], edited, OTHER), ("deleted", [NAMED], deleted, NAMED), ("renamed", both, renamed, NAMED)):
            with self.subTest(name), self.assertRaisesRegex(RuntimeError, "Existing validation changed: " + file):
                self.capture(paths, change)


class Announced(PerimeterCase):
    def test_the_dry_run_names_the_tests_that_can_change(self):
        for name in (NAMED, OTHER, "tests/conftest.py"):
            Path(self.repo, name).parent.mkdir(exist_ok=True)
            Path(self.repo, name).write_text("old\n")
        process.git(self.repo, "add", ".")
        process.git(self.repo, "commit", "-qm", "tests")
        self.policy.pop("perimeter")
        named = [sys.executable, NAMED]
        for paths, commands, editable in (
                (["src/a.py", NAMED, "tests/test_new.py"], [["python", "-V"]], [NAMED]), (["src/", "tests/"], [["python", "-V"]], []),
                (["src/a.py", "tests/conftest.py"], [["python", "-V"]], []),
                (["src/a.py", NAMED], [named], [])):  # A command names it: it stays protected.
            with self.subTest(paths=paths, commands=commands):
                code, out, err = self.cli("work", "--dry-run", paths=paths, commands=commands)
                self.assertEqual((code, out[0]["existing_tests"]), (0, dict(editable=editable, others="LOCKED")), err)
        for paths, second, editable in (  # The part of each batch decides, for the engine too.
                (["src/a.py", "tests/"], [NAMED], [NAMED]), (["src/a.py", "tests/", NAMED], ["tests/"], [])):
            with self.subTest(paths=paths, second=second):
                code, out, err = self.cli("work", "--dry-run", paths=paths, batches=["one", "two"], batch_paths=[["src/a.py"], second])
                self.assertEqual((code, out[0]["existing_tests"]["editable"]), (0, editable), err)
        code, out, err = self.cli("work", "--dry-run", paths=["src/a.py", NAMED], checks=[  # Named from the folder where the check starts.
            dict(name="own", stage="always", cwd="tests", argv=["python", "test_named.py"])])
        self.assertEqual((code, out[0]["existing_tests"]["editable"]), (0, []), err)


class Task(ReviewCase):
    def setUp(self):
        super().setUp()
        self.add(tests__test_named_py="old\n", tests__test_other_py="old\n")
        self.sync(paths=["answer", NAMED])
        self.asked, fake = [], engine.execute.side_effect

        def execute(agent, prompt, mode, cwd, *args, **kwargs):
            if mode != "implement":
                return fake(agent, prompt, mode, cwd, *args, **kwargs)
            record_launch(agent, args, kwargs)
            self.calls.append(mode)
            self.asked.append(prompt)
            Path(cwd, "answer").write_text("yes")
            Path(cwd, self.touched).write_text("new\n")
            usage = dict(input_tokens=7, output_tokens=5)
            store.progress("ticket", attempt_metrics=dict(usage=usage, duration=1.0))  # As the real one: the answer is complete.
            return 0, "done", False, usage, True
        self.enterContext(patch.object(engine, "execute", side_effect=execute))

    def costs(self):
        database = sqlite3.connect(store.USAGE_DB)
        self.addCleanup(database.close)
        return database.execute("SELECT input_tokens, output_tokens, acceptance_status FROM agent_calls WHERE mode='implement'").fetchall()

    def test_the_developer_and_the_reviewer_know_the_edited_test(self):
        self.touched = NAMED
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertIn('weakening a check: ["%s"]. Every other existing test is locked. Never delete or rename' % NAMED, self.asked[0])
        _, prompt, evidence = self.reviews()[0]
        self.assertEqual(evidence["changed_tests"], [NAMED])
        self.assertIn("whether a check was removed or weakened", prompt)

    def test_a_new_test_asks_nothing_more_of_the_reviewer(self):
        self.touched = "tests/test_new.py"
        self.sync(paths=["answer", "tests/"])
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertIn("Every existing test is locked. Never delete or rename", self.asked[0])
        _, prompt, evidence = self.reviews()[0]
        self.assertNotIn("changed_tests", evidence)
        self.assertNotIn("weakened", prompt)

    def test_a_refusal_is_counted_and_a_resume_buys_no_second_development(self):
        self.touched = OTHER
        for _ in range(2):  # The second one is a resume before the test is restored.
            with self.assertRaisesRegex(RuntimeError, "Existing validation changed: " + OTHER):
                self.go()
        worktree = store.progress("ticket")["worktree"]
        self.assertEqual(self.costs(), [(7, 5, "not_run")])
        spent = list(self.calls)
        self.assertEqual(spent.count("implement"), 1)
        process.git(worktree, "checkout", "HEAD", "--", OTHER)
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual(self.calls, [*spent, "research"])
        self.assertEqual(self.costs(), [(7, 5, "passed")])
        self.assertEqual(process.git(self.repo, "show", "HEAD:" + OTHER), "old\n")


if __name__ == "__main__":
    unittest.main()
