"""What a check says reaches the agents: every cause of a failure, and a success that proves nothing."""
import sys
import unittest
from unittest.mock import patch

from src import controller as c, engine, process
import test_audit_cost


class NoTest(unittest.TestCase):
    def test_a_success_without_any_test_is_marked(self):
        hollow = ("no tests ran in 0.01s\n", "ℹ tests 0\nℹ pass 0\n", "# tests 0\n# pass 0\n", "s\n---\nRan 2 tests in 0.0s\n\nOK (skipped=2)\n", "s [100%]\n1 skipped in 0.01s\n",
                  "==== 3 skipped, 1 warning in 0.20s ====\n", "?   \tshop\t[no test files]\n", "running 0 tests\n\ntest result: ok. 0 passed; 0 failed\n",
                  "No tests found, exiting with code 0\n", "No test files found, exiting with code 0\n", "  0 passing (1ms)\n")
        real = ("ℹ tests 4\nℹ pass 4\n", "Ran 12 tests in 0.0s\n\nOK (skipped=2)\n", "1 passed, 2 skipped in 0.01s\n", "ok  \tshop\t0.01s\n?   \tcmd\t[no test files]\n",
                "running 0 tests\nrunning 3 tests\ntest result: ok. 3 passed\n", "Tests: 3 passed, 3 total\n", "Build succeeded\n", "", "10 passed in 1s\n")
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
