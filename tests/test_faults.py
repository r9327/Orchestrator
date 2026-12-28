"""Planted failures. None may turn into a success, a second delivery or a call that was already paid."""
import contextlib
import io
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

import test_controller
from src import cli, controller as c, engine, process, store, validation


class Workflow(unittest.TestCase):
    setUp = test_controller.ControllerTests.setUp
    go = test_controller.ControllerTests.go

    def count(self, *revisions):
        return int(process.git(self.repo, "rev-list", "--count", *revisions))


class Crash(Workflow):
    """The program can die between any two writes of its state: launch, result, journal, tests, review, delivery."""

    def deliver_with_crash(self, number):
        """Die right after the given write of the state. Return False when the run ended before it."""
        written = 0
        original = store.progress

        def progress(task, *args, **changes):
            nonlocal written
            state = original(task, *args, **changes)
            written += bool(changes)
            if changes and written == number:
                raise KeyboardInterrupt
            return state
        with patch.object(store, "progress", side_effect=progress):
            try:
                self.go()
            except KeyboardInterrupt:
                return True
        return False

    def sweep(self, part, parts=4):
        number = part + 1
        while True:
            with self.subTest(write=number):
                self.doCleanups()
                self.setUp()
                self.answers = ["yes"] * 3
                crashed = self.deliver_with_crash(number)
                before = len(self.calls)
                with patch.object(c.settings, "MAX_SESSION_AGENT_CALLS", 8):
                    state = self.go()
                self.assertEqual((state["delivery"], self.count(self.base + "..HEAD")), ("COMMITTED", 1))
                self.assertTrue(validation.audit_passed(state))
                self.assertEqual(process.git(self.repo, "status", "--porcelain"), "")
                # At most the call whose result was lost is paid again.
                self.assertLessEqual(len(self.calls), 4, self.calls[:before])
                if not crashed:
                    self.assertGreater(number, 8)  # The sweep really went through the run.
                    return
            number += parts

    def test_first_quarter(self):
        self.sweep(0)

    def test_second_quarter(self):
        self.sweep(1)

    def test_third_quarter(self):
        self.sweep(2)

    def test_last_quarter(self):
        self.sweep(3)


class Reviewer(Workflow):
    def review_with(self, answer):
        """Run with a reviewer that behaves badly. answer changes the result of a correct review."""
        original = engine.execute.side_effect

        def execute(agent, prompt, mode, cwd, *args, **kwargs):
            result = original(agent, prompt, mode, cwd, *args, **kwargs)
            return answer(result, cwd) if "technical audit" in prompt else result
        with patch.object(engine, "execute", side_effect=execute), self.assertRaises(RuntimeError) as refused:
            self.go()
        self.assertEqual(self.count(self.base + "..HEAD"), 0)
        self.assertFalse(Path(self.repo, "answer").exists())
        self.assertEqual(self.calls.count("implement"), 1)  # A failed review never pays a new development.
        self.assertFalse(validation.audit_passed(store.progress("ticket")))
        return str(refused.exception)

    def test_a_pass_with_a_failed_process_is_refused(self):
        self.review_with(lambda result, cwd: (3, *result[1:]))

    def test_an_expired_or_stopped_review_is_refused(self):
        self.review_with(lambda result, cwd: (0, result[1], True, {}, False))

    def test_an_empty_or_cut_answer_is_refused(self):
        for cut in (lambda text: "", lambda text: text[:-1], lambda text: "PASS"):
            with self.subTest(cut("{...}")):
                self.doCleanups()
                self.setUp()
                self.assertIn("audit", self.review_with(lambda result, cwd: (0, cut(result[1]), *result[2:])))
                self.assertEqual(self.calls.count("research"), 3)  # The plan, the review and its only repair.

    def test_a_reviewer_that_writes_is_refused(self):
        def write(result, cwd):
            Path(cwd, "answer").write_text("yes ")
            return result
        self.assertIn("Audit modified checkout", self.review_with(write))


class CutPrompt(unittest.TestCase):
    def test_any_lost_content_also_loses_the_tree_to_copy(self):
        """The verdict must name the tree. It is written once, last: a reviewer that names it received everything."""
        tree = "ab12" * 10
        for evidence in (dict(tree=tree, criteria="x"), dict(tree=tree, diff="d", sources={"a.py": "text"})):
            prompt = c.audit_prompt(evidence)
            self.assertEqual(prompt.count(tree), 1)
            self.assertRegex(prompt, tree + r'"\}$')
            for lost in (3, 40, 200):
                self.assertNotIn(tree, prompt[:-lost])


class Observation(Workflow):
    def test_a_status_or_a_dry_run_never_starts_an_agent(self):
        """Even with a validated change that waits for its review."""
        with patch.object(c, "review", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        calls = list(self.calls)
        before = store.progress("ticket")
        for argv in (["--status", "ticket"], ["--dry-run", "--resume", "ticket", "--repo", self.repo, "--branch",
                                              "work/demo", "--prompt", "write answer"]):
            with self.subTest(argv[0]), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(cli.main(argv), 0)
                self.assertIn("ticket", out.getvalue())
        self.assertEqual((self.calls, store.progress("ticket")), (calls, before))


class Launch(unittest.TestCase):
    def test_a_cancellation_during_the_launch_leaves_no_process(self):
        cancel = threading.Event()
        original = process.launch
        started = []

        def launch(*args):
            proc = original(*args)
            started.append(proc)
            cancel.set()
            return proc
        with patch.object(process, "launch", side_effect=launch):
            code, _, _ = process.run_local([sys.executable, "-c", "import time; time.sleep(60)"], None, 50, None, cancel)
        self.assertEqual(code, 130)
        self.assertIsNotNone(started[0].wait(10))
        self.assertEqual(process.ACTIVE_CHILD_GROUPS, set())
