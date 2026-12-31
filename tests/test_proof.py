"""A changed input outside Git runs the local checks again, never a provider."""
import os
from pathlib import Path
import sys
from unittest.mock import patch

from fixtures import WorkflowCase
from src import controller as c, engine, process, settings, store, validation, workspace


class OutsideProof(WorkflowCase):
    """A changed input outside Git reruns the tests, never a provider."""

    def setUp(self):
        super().setUp()
        home = Path(self.repo).parent
        self.count, self.script, self.folder = home / "count", home / "check.py", home / "data"
        self.script.write_text("open(%r, 'a').write('x'); assert open('answer').read().strip() == 'yes'" % str(self.count))
        self.folder.mkdir()
        (self.folder / "input").write_text("one")
        self.sync(commands=[[sys.executable, "-B", str(self.script), str(self.folder)]])
        Path(self.repo, ".gitignore").write_text("cache/\n")
        process.git(self.repo, "add", ".")
        process.git(self.repo, "commit", "-m", "ignore")

    def stop(self, where):
        """Interrupt the run just before the review or just before the integration."""
        with patch.object(c, where, side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()

    def runs(self):
        return len(self.count.read_text())

    def test_unchanged_inputs_reuse_everything(self):
        self.stop("deliver")
        calls = list(self.calls)
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual((self.calls, self.runs()), (calls, 1))

    def test_changed_input_reruns_tests_and_keeps_the_audit(self):
        self.stop("deliver")
        worktree = Path(store.progress("ticket")["worktree"])
        def ignored():
            (worktree / "cache").mkdir()
            (worktree / "cache/lib").write_text("new")
        changes = (lambda: self.script.write_text(self.script.read_text() + "\n"),
                   lambda: (self.folder / "input").write_text("two"), ignored,
                   lambda: os.environ.update(LOT2_CHANGED="1"))
        calls = list(self.calls)
        with patch.dict(os.environ):
            for number, change in enumerate(changes, 2):
                change()
                self.stop("deliver")
                self.assertEqual((self.calls, self.runs()), (calls, number))
            self.assertTrue(validation.audit_passed(store.progress("ticket")))
            self.assertEqual(self.go()["audit"]["status"], "PASS")
        self.assertEqual(self.calls, calls)

    def test_reusable_receipt_depends_on_outside_folders(self):
        def key():
            policy = os.environ["ORCHESTRATOR_POLICY"]
            return workspace.validation_key(self.repo, self.repo, self.base, "tree", policy, "x", None, 1,
                                    workspace.environment_key(self.repo, policy), workspace.outside_key(self.repo, policy))
        before = key()
        self.assertEqual(before, key())
        (self.folder / "input").write_text("two")
        self.assertNotEqual(before, key())
        with patch.object(workspace, "MAX_OUTSIDE_FILES", 0):
            self.assertIsNone(key())

    def test_an_input_changed_during_the_checks_is_not_proven(self):
        """The tests read one version, and the proof would name the other."""
        target = self.folder / "input"
        self.script.write_text(self.script.read_text() + "; open(%r, 'a').write('x')" % str(target))
        self.stop("deliver")
        calls = list(self.calls)
        self.assertIsNone(store.progress("ticket")["outside"])
        self.assertEqual(self.go()["delivery"], "COMMITTED")  # A report that the tests write there forbids nothing.
        self.assertEqual((self.calls, self.runs()), (calls, 2))

    def test_an_input_changed_by_an_early_check_is_not_proven(self):
        touch = "import sys; open(sys.argv[1] + '/input', 'a').write('x')"
        self.sync(checks=[dict(name="env", stage="before", argv=[sys.executable, "-c", touch, str(self.folder)])])
        self.stop("deliver")
        self.assertIsNone(store.progress("ticket")["outside"])

    def test_an_early_check_is_not_compared_with_the_finished_work(self):
        absent = "import os, sys; sys.exit(os.path.exists('answer'))"
        self.sync(checks=[dict(name="env", stage="before", required=False, argv=[sys.executable, "-c", absent])])
        with patch.object(c, "commit_lot", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        (self.folder / "input").write_text("two")
        self.assertEqual(self.go()["delivery"], "COMMITTED")

    def test_an_optional_check_that_fails_after_the_review_stops_the_delivery(self):
        optional = "import sys; sys.exit(open(sys.argv[1] + '/input').read() != 'one')"
        self.sync(checks=[dict(name="extra", stage="final", required=False, argv=[sys.executable, "-c", optional, str(self.folder)])])
        with patch.object(c, "commit_lot", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        calls, head = list(self.calls), process.git(self.repo, "rev-parse", "HEAD")
        (self.folder / "input").write_text("two")
        for _ in range(2):
            with self.assertRaisesRegex(c.Blocked, "since the review.*extra"):
                self.go()
        self.assertEqual((self.calls, process.git(self.repo, "rev-parse", "HEAD")), (calls, head))
        (self.folder / "input").write_text("one")
        self.assertEqual((self.go()["delivery"], self.calls), ("COMMITTED", calls))

    def test_restored_input_is_accepted_again(self):
        self.stop("deliver")
        target = self.folder / "input"
        target.write_text("two")
        with self.assertRaises(workspace.StaleProof):
            workspace.require_proof(store.progress("ticket"), os.environ["ORCHESTRATOR_POLICY"])
        target.write_text("one")
        self.go()
        self.assertEqual(self.runs(), 1)

    def test_broken_dependency_voids_the_audit(self):
        self.stop("deliver")
        self.script.write_text("raise SystemExit(1)")
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 3), self.assertRaises(c.Blocked):
            self.go()
        self.assertFalse(validation.audit_passed(store.progress("ticket")))
        self.assertEqual(process.git(self.repo, "log", "-1", "--format=%s").strip(), "ignore")

    def test_unprovable_volume_is_tested_once_per_run(self):
        with patch.object(workspace, "MAX_OUTSIDE_FILES", 0):
            self.stop("deliver")
            self.assertIsNone(store.progress("ticket")["outside"])
            self.go()
        self.assertEqual(self.runs(), 2)

    def test_installed_package_changes_the_proof(self):
        packages = Path(self.repo).parent / "venv/Lib/site-packages/tool-1.dist-info"
        packages.mkdir(parents=True)
        binary = Path(self.repo).parent / "venv/Scripts/python"
        binary.parent.mkdir()
        binary.write_text("x")
        (packages / "RECORD").write_text("a")
        before = workspace.python_packages(binary)
        (packages / "RECORD").write_text("ab")
        self.assertNotEqual(before, workspace.python_packages(binary))


class SharedProof(WorkflowCase):
    """A changed input runs the local checks again, never a provider."""

    def setUp(self):
        super().setUp()
        self.count = Path(self.repo).parent / "count"
        self.data = Path(self.repo).parent / "data.txt"
        self.data.write_text("one")
        self.code = "import sys; open(%r, 'a').write('x'); assert open('answer').read() == 'yes'" % str(self.count)
        self.sync(commands=[[sys.executable, "-c", self.code, str(self.data)]])

    def implement(self):
        return engine.implement("codex", "write answer", self.repo, None, "ticket", "chat",
                           acceptance_commands=self.policy["commands"])

    def runs(self):
        return len(self.count.read_text())

    def test_same_request_with_a_changed_input_does_not_call_the_agent(self):
        self.implement()
        self.data.write_text("two")
        self.assertTrue(self.implement()[1])
        self.assertEqual((self.calls, self.runs()), (["implement"], 2))

    def test_change_during_the_audit_is_checked_before_delivery(self):
        execute = engine.execute.side_effect
        def change(agent, prompt, mode, *args, **kwargs):
            if "technical audit" in prompt:
                self.data.write_text("two")
            return execute(agent, prompt, mode, *args, **kwargs)
        with patch.object(engine, "execute", side_effect=change):
            self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual((self.calls, self.runs()), (["research", "implement", "research"], 2))

    def test_relative_and_option_paths_are_inputs(self):
        self.sync(commands=[[sys.executable, "tool", "--data=../data.txt"]])
        policy = os.environ["ORCHESTRATOR_POLICY"]
        before = workspace.outside_key(self.repo, policy)
        self.data.write_text("two")
        self.assertNotEqual(before, workspace.outside_key(self.repo, policy))
