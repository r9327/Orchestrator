"""What a check says reaches the agents: every cause of a failure, and a success that proves nothing."""
import contextlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from src import controller as c, engine, process, store, validation, workspace
import test_audit_cost


class NoTest(unittest.TestCase):
    def test_a_success_without_any_test_is_marked(self):
        hollow = ("no tests ran in 0.01s\n", "ℹ tests 0\nℹ pass 0\n", "# tests 0\n# pass 0\n", "s\n---\nRan 2 tests in 0.0s\n\nOK (skipped=2)\n", "s [100%]\n1 skipped in 0.01s\n",
                  "==== 3 skipped, 1 warning in 0.20s ====\n", "?   \tshop\t[no test files]\n", "running 0 tests\n\ntest result: ok. 0 passed; 0 failed\n",
                  "No tests found, exiting with code 0\n", "No test files found, exiting with code 0\n", "  0 passing (1ms)\n", "3 tests found, 3 run, 3 skipped, 0 failed groups, 1 s\n")
        real = ("ℹ tests 4\nℹ pass 4\n", "Ran 12 tests in 0.0s\n\nOK (skipped=2)\n", "1 passed, 2 skipped in 0.01s\n", "ok  \tshop\t0.01s\n?   \tcmd\t[no test files]\n",
                "running 0 tests\nrunning 3 tests\ntest result: ok. 3 passed\n", "Tests: 3 passed, 3 total\n", "Build succeeded\n", "", "10 passed in 1s\n",
                "13 tests found, 13 run, 3 skipped, 0 failed groups, 1 s\n")
        for texts, expected in ((hollow, True), (real, None)):
            for text in texts:
                with self.subTest(text), patch.object(process, "run_local", return_value=(0, text, "")):
                    [record], passed, _ = process.run_acceptance_commands(".", [["x"]], 5)
                    self.assertEqual((record.get("no_test"), passed), (expected, True))

    def test_a_failure_is_only_a_failure(self):
        with patch.object(process, "run_local", return_value=(5, "Ran 0 tests in 0.0s\n", "")):
            [record], passed, _ = process.run_acceptance_commands(".", [["x"]], 5)
        self.assertEqual((record.get("no_test"), passed), (None, False))


class Workflow(test_audit_cost.Audit):
    def test_the_reviewer_learns_that_no_test_ran(self):
        self.sync(commands=[[sys.executable, "-c", "print('Ran 0 tests in 0.0s')"]])
        self.go()
        [(_, prompt, evidence)] = self.reviews()
        self.assertTrue(evidence["tests"][0]["no_test"])
        self.assertIn("it proves nothing", prompt)
        self.assertNotIn("no_test", c.audit_prompt(dict(tree="t", tests=[dict(argv=["x"], exit_code=0)])))

    def test_a_kept_audit_does_not_cover_a_command_that_no_longer_tests(self):
        """The same exit code and the same tree, but the renewed run proves nothing."""
        passing = dict(command="python", exit_code=0)
        self.assertEqual((c.untested([passing]), c.untested([passing, dict(passing, no_test=True)])), ([], [1]))
        flag = Path(self.repo).parent / "empty"
        code = "import os; print('Ran 0 tests in 0s' if os.path.exists(%r) else 'Ran 1 test in 0s')" % str(flag)
        self.sync(commands=[[sys.executable, "-c", code]])
        with patch.object(c, "deliver", side_effect=RuntimeError("cut")), contextlib.suppress(RuntimeError):
            self.go()
        self.assertEqual(store.progress("ticket")["audit"]["status"], "PASS")
        flag.touch()
        with patch.object(workspace, "require_proof", side_effect=workspace.StaleProof("old")), \
                self.assertRaisesRegex(c.Blocked, "another result since the review.*approved commands"):
            c.recheck(self.repo, "ticket", self.policy)

    def test_a_failed_check_gives_its_first_cause_and_its_name(self):
        code = "import sys; sys.exit('first cause\\n' + 'x' * 3000)"
        results = validation.run(self.repo, [dict(name="lint", stage="always", argv=[sys.executable, "-c", code])], [], "final")
        self.assertIn("first cause", results[0]["tail"])
        rows = [dict(name="types", status="FAIL", required=True, tail="short cause"), *results, dict(name="unit", status="PASS", required=True, tail="quiet")]
        with patch.object(validation, "run", return_value=rows):
            ok, text = engine.supplemental_checks(self.repo, "t", "t", "ticket", [], [], [], {}, False, None, None)
        self.assertEqual((ok, "quiet" in text, text.endswith("lint: FAIL")), (False, False, True))
        self.assertTrue(text.startswith("short cause\ntypes: FAIL\n"))
        self.assertLessEqual(len(text), process.MAX_FAILURE)  # Nothing is cut later.

    def test_the_developer_gets_every_cause_of_a_failure(self):
        write = "import sys; ok = open('answer').read().strip() == 'yes'; ok or sys.exit('first cause\\n' + 'frame\\n' * 500 + 'last cause')"
        self.sync(commands=[[sys.executable, "-c", write]])
        self.answers = ["no", "yes"]
        self.go()
        correction = [call.args[1] for call in engine.execute.call_args_list if call.args[2] == "implement"][1]
        self.assertIn("first cause", correction)
        self.assertIn("last cause", correction)


if __name__ == "__main__":
    unittest.main()
