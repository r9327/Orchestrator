"""What a check says reaches the agents: every cause of a failure, and a success that proves nothing."""
import contextlib
import json
from pathlib import Path
import os
import sys
import time
import unittest
from unittest.mock import patch

from src import controller as c, engine, process, quota_state, search, settings, store, tools, validation, workspace
import test_audit_cost

REAL_EXECUTE = engine.execute


class NoTest(unittest.TestCase):
    def test_a_success_without_any_test_is_marked(self):
        report = '  "stats": {\r\n    "duration": 63.2,\r\n    "expected": %d,\r\n    "skipped": 2,\r\n    "unexpected": 0,\r\n    "flaky": 0\r\n  }\r\n}\r\n'  # Playwright.
        hollow = (report % 0, "\nRunning 1 test using 1 worker\n\n[1/1] ui.spec.js:1:55 › pass 1\n  1 skipped\n", "﹣ pass 1: import validation (0.4ms) # SKIP\nℹ tests 1\nℹ pass 0\n", "# tests 0\r\n# pass 0\r\n# fail 0\r\n", "\x1b[34mℹ tests 0\x1b[39m\n\x1b[34mℹ pass 0\x1b[39m\n", "\t<!-- tests 0 -->\n\t<!-- pass 0 -->\n</testsuites>\n",
                  "no tests ran in 0.01s\n", "ok 1 (later) # SKIP\n1..1\n# pass 0\n", "ok 1 - requires 2 passing checks # SKIP\n# pass 0\n", "﹣ 3 passed (0.1ms) # SKIP\nℹ pass 0\n", "ℹ tests 0\nℹ pass 0\n", "# tests 0\n# pass 0\n", "s\n---\nRan 2 tests in 0.0s\n\nOK (skipped=2)\n", "s [100%]\n1 skipped in 0.01s\n", "=== 1 skipped, 1 deselected, 1 warning in 0.01s ===\n",
                  "==== 3 skipped, 1 warning in 0.20s ====\n", "?   \tshop\t[no test files]\n", "running 0 tests\n\ntest result: ok. 0 passed; 0 failed\n",
                  "ℹ tests 2\nℹ suites 0\nℹ pass 0\nℹ fail 0\nℹ skipped 1\nℹ todo 1\n", "running 1 test\ntest a ... ignored\n\ntest result: ok. 0 passed; 0 failed; 1 ignored\n",
                  "Tests:       1 skipped, 1 total\n", "      Tests  2 skipped (2)\n", "No tests found, exiting with code 0\n", "No test files found, exiting with code 0\n", "  0 passing (1ms)\n", "3 tests found, 3 run, 3 skipped, 0 failed groups, 1 s\n",
                  "ok  \tshop\t0.01s [no tests to run]\n", "No tests found\nRan 2 tests in 0.0s\n\nOK (skipped=2)\n")
        real = (report % 1, "  1 skipped\n  2 passed (1.2s)\n", "  1 flaky\n    ui.spec.js:1:1 › shot\n  1 skipped\n", "\x1b[34mℹ pass 4\x1b[39m\r\n", "\t<!-- pass 3 -->\n", "ℹ tests 4\nℹ pass 4\n", "Ran 12 tests in 0.0s\n\nOK (skipped=2)\n", "1 passed, 2 skipped in 0.01s\n", "ok  \tshop\t0.01s\n?   \tcmd\t[no test files]\n",
                "running 0 tests\nrunning 3 tests\ntest result: ok. 3 passed\n", "Tests: 3 passed, 3 total\n", "Tests:       1 skipped, 2 passed, 3 total\n", "  0 passing (1ms)\n  4 passing (1ms)\n", "Build succeeded\n", "", "10 passed in 1s\n", "No tests ran\n==== 1 failed, 2 passed in 1s ====\n", " Tests  1 skipped | 2 passed (3)\n",
                "13 tests found, 13 run, 3 skipped, 0 failed groups, 1 s\n",
                "No tests found\nRan 12 tests in 0.0s\n\nOK\n", "Ran 0 tests in 0.0s\n\nOK\nRan 5 tests in 0.1s\n\nOK (skipped=1)\n", "ok  \tshop\t(cached)\nok  \tcmd\t0.01s [no tests to run]\n",
                "No tests found\n5 tests found, 5 run, 1 skipped, 0 failed groups, 1 s\n")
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
        code = "import sys; sys.exit('first cause\\n' + 'x' * 9000 + '\\nlast words')"
        results = validation.run(self.repo, [dict(name="lint", stage="always", argv=[sys.executable, "-c", code])], [], "final")
        self.assertIn("first cause", results[0]["output"])
        self.assertIn("last words", results[0]["output"])
        rows = [dict(name="types", status="FAIL", required=True, output="short cause\n" + "y" * 2800), *results, dict(name="unit", status="PASS", required=True, output="quiet")]
        with patch.object(validation, "run", return_value=rows):
            ok, text = engine.supplemental_checks(self.repo, "t", "t", "ticket", [], [], [], {}, False, None, None)
        self.assertFalse(ok)
        self.assertNotIn("quiet", text)
        for expected in ("types (FAIL):\n", "lint (FAIL, exit code 1):\n", "short cause", "first cause", "last words"):
            self.assertIn(expected, text)
        self.assertLessEqual(len(text), process.MAX_FAILURE)  # Nothing is cut later.

    def test_the_developer_reads_the_name_and_the_cause_of_many_failed_checks(self):
        names = ["component-%02d-%s" % (number, "platform-" * 6) for number in range(24)]
        code = "import sys, os; sys.exit(os.path.exists('answer') and open('answer').read() == 'no' and 'cause of ' + sys.argv[1] + '\\n' + 'x' * 2800)"
        self.sync(checks=[dict(name=name, stage="final", argv=[sys.executable, "-c", code, name]) for name in names],
                  commands=[[sys.executable, "-c", "pass"]])
        self.answers = ["no", "yes"]
        self.go()
        [_, corrected] = [call.args[1] for call in engine.execute.call_args_list if call.args[2] == "implement"]
        for name in names:
            self.assertIn(name + " (FAIL", corrected)
            self.assertIn("cause of " + name[:12], corrected)

    def test_a_failure_says_how_it_ended_and_keeps_its_first_cause_after_a_long_command(self):
        long = "import sys\n" + "# padding\n" * 200 + "sys.exit('first cause\\n' + 'frame\\n' * 5000 + 'last cause')"
        for code, expected in ((long, ("exit code 1", "first cause", "last cause")), ("raise SystemExit(3)", ("exit code 3",))):
            records, passed, output = process.run_acceptance_commands(self.repo, [[sys.executable, "-c", code]], 60)
            self.assertFalse(passed)
            for text in expected:
                self.assertIn(text, process.excerpt(output, process.MAX_FAILURE))
        sleep = "import time; print('waiting for the port', flush=True); time.sleep(60)"
        _, _, output = process.run_acceptance_commands(self.repo, [[sys.executable, "-c", sleep]], 3)
        self.assertIn("(timeout)\nwaiting for the port", output)
        [row] = validation.run(self.repo, [dict(name="server", stage="always", timeout=3, argv=[sys.executable, "-c", sleep])], [], "final")
        self.assertEqual((row["status"], row["output"].strip()), ("TIMEOUT", "waiting for the port"))

    def test_the_whole_output_of_a_failure_stays_readable_without_running_it_again(self):
        code = "import sys; sys.exit(open('answer').read() == 'no' and 'a' * 9000 + 'hidden' + ' cause' + 'z' * 9000)"
        self.answers = ["no"] * 2
        for place in ("commands", "checks"):
            with self.subTest(place):
                call = [sys.executable, "-c", code, place]
                self.sync(commands=[call] if place == "commands" else [[sys.executable, "-c", "pass"]],
                          checks=[dict(name="lint", stage="final", argv=call)] if place == "checks" else [])
                text = engine.implement("claude", "write answer", self.repo, task_id=place, session_id="s", acceptance_commands=self.policy["commands"])[0]
                self.assertNotIn("hidden cause", text)
                path = Path(text.split("Full output: ")[1].splitlines()[0])
                self.assertIn("hidden cause", path.read_text(encoding="utf-8"))
                state = store.progress(place)
                self.assertNotIn("hidden cause", json.dumps(state))
                self.assertNotIn("failed-checks", process.git(state["worktree"], "status", "--short", "--ignored"))

    def test_a_check_without_any_test_supports_no_approval(self):
        state = dict(worktree=self.repo, base="HEAD", tree="HEAD^{tree}")
        for extra, cited in (({}, True), (dict(no_test=True), False)):
            names, _ = c.audit_references(dict(state, checks=[dict(name="unit", status="PASS", **extra)]))
            self.assertEqual("unit" in names, cited)

    def test_a_stop_before_the_correction_keeps_the_cause(self):
        """The next run only has the saved state, which names the checks and holds none of their output."""
        real = store.progress

        def killed(task, *args, **changes):
            state = real(task, *args, **changes)
            if changes.get(self.stop, "").startswith(("failed", c.FAILED)):
                raise KeyboardInterrupt
            return state

        def found(root, *args):
            return ["answer:1 github-pat"] if self.leaks and Path(root, "answer").read_text() == "no" else []
        for self.leaks, cause, self.stop in ((False, "the real cause", "feedback"), (True, "answer:1 github-pat", "phase")):
            with self.subTest(cause):
                self.sync(commands=[[sys.executable, "-c", "import sys; sys.exit(open('answer').read() == 'no' and 'the real cause')"]])
                self.answers = ["no", "yes"]
                with patch.object(tools, "secrets", side_effect=found):
                    with patch.object(store, "progress", side_effect=killed), self.assertRaises(KeyboardInterrupt):
                        self.go()
                    self.assertNotIn(cause, json.dumps(store.progress("ticket")))
                    self.assertEqual(self.go()["delivery"], "COMMITTED")
                self.assertIn(cause, [call.args[1] for call in engine.execute.call_args_list if call.args[2] == "implement"][-1])
            self.doCleanups()
            self.setUp()

    def test_fewer_hints_do_not_lose_a_paid_verdict(self):
        evidence = c.change_evidence
        self.enterContext(patch.object(workspace, "tool_version", side_effect=("1.%d" % number for number in range(99))))
        for changed, again in ((dict(uses={"a.py": ["1: x"]}, incomplete_search=True), 0), (dict(rules=["other"]), 1)):
            with self.subTest(changed):
                answer = engine.execute.side_effect

                def stopped(agent, prompt, mode, *args, **kwargs):
                    result = answer(agent, prompt, mode, *args, **kwargs)
                    if mode == "research" and not prompt.startswith("Plan"):
                        kwargs["keep"](result[1])
                        raise KeyboardInterrupt
                    return result
                engine.execute.side_effect = stopped
                self.assertRaises(KeyboardInterrupt, self.go)
                engine.execute.side_effect = answer
                with patch.object(c, "change_evidence", side_effect=lambda *a, **k: dict(evidence(*a, **k), **changed)):
                    self.assertEqual(self.go()["delivery"], "COMMITTED")
                self.assertEqual(len(self.reviews()), 1 + again)
            self.doCleanups()
            self.setUp()

    def test_a_saved_verdict_is_not_the_one_of_another_program(self):
        """The version can be unreadable for a moment. The question is another one as soon as the tests run again."""
        script = Path(self.repo).parent / ".agent-orchestrator" / "worktrees" / "qa.py"
        script.parent.mkdir(parents=True)
        script.write_text("pass")
        self.sync(commands=[[sys.executable, "-c", "import sys; exec(open(sys.argv[1]).read())", "../qa.py"], ["git", "diff", "--check"]])
        answer = engine.execute.side_effect

        def stopped(agent, prompt, mode, *args, **kwargs):
            result = answer(agent, prompt, mode, *args, **kwargs)
            if mode == "research" and not prompt.startswith("Plan"):
                kwargs["keep"](result[1])
                raise KeyboardInterrupt
            return result
        engine.execute.side_effect = stopped
        self.assertRaises(KeyboardInterrupt, self.go)
        engine.execute.side_effect = answer
        script.write_text("print('another test')")
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual(len(self.reviews()), 2)

    def test_an_approval_does_not_cover_another_finding(self):
        """An optional check that stays red can find something else, once its own inputs changed."""
        for later, again in (("p95 = 120 ms", 0), ("p95 = 900 ms", 1)):
            with self.subTest(later):
                advisories = Path(self.repo).parent / "advisories"
                code = "import sys; sys.exit(open(%r).read())" % str(advisories)
                self.sync(checks=[dict(name="scan", stage="final", required=False, argv=[sys.executable, "-c", code])])
                advisories.write_text("p95 = 120 ms")
                with patch.object(c, "deliver", side_effect=RuntimeError("cut")), contextlib.suppress(RuntimeError):
                    self.go()
                advisories.write_text(later)
                self.assertEqual(store.progress("ticket")["audit"]["status"], "PASS")
                real, stale = workspace.require_proof, [workspace.StaleProof("old")]

                def proof(*args, **kwargs):
                    if stale:
                        raise stale.pop()
                    return real(*args, **kwargs)
                with patch.object(workspace, "require_proof", side_effect=proof):
                    self.assertEqual(self.go()["delivery"], "COMMITTED")
                self.assertEqual(len(self.reviews()), 1 + again)
            self.doCleanups()
            self.setUp()

    def test_a_cut_output_equals_no_other(self):
        for report in (False, True):  # A cut JSON report is refused even after a success.
            code = "import sys; print('ADV'); print('x' * 3_000_000); sys.exit(%d)" % (not report)
            checks = [dict(name="scan", stage="final", required=False, json=report, argv=[sys.executable, "-c", code])]
            first, second = (validation.run(self.repo, checks, [], "final")[0] for _ in range(2))
            self.assertEqual((first["status"], first["output"]), ("FAIL", second["output"]))
            self.assertNotEqual(first["found"], second["found"], report)

    def test_a_batch_integrated_by_an_older_version_keeps_the_rule_of_its_approval(self):
        """It saved the status of a red check, not its finding: another failure is accepted, a check that is gone is not."""
        for later, accepted in (("sys.exit('ADV-1')", True), ("time.sleep(9)", False)):
            with self.subTest(later):
                script = Path(self.repo).parent / "scan.py"
                script.write_text("import sys, time; sys.exit('ADV-1')")
                self.sync(checks=[dict(name="scan", stage="final", required=False, timeout=3, argv=[sys.executable, str(script)])])
                with patch.object(c, "commit_lot", side_effect=RuntimeError("cut")), contextlib.suppress(RuntimeError):
                    self.go()
                script.write_text("import sys, time; " + later)
                checks = [{name: value for name, value in row.items() if name != "found"} for row in store.progress("ticket")["checks"]]
                state = store.progress("ticket", checks=checks, outside=None)
                store.progress("ticket", audit=dict(state["audit"], proof=validation.receipt_proof(state, state["audit"])))
                with contextlib.nullcontext() if accepted else self.assertRaisesRegex(c.Blocked, "another result since the review.*scan"):
                    self.assertEqual(self.go()["delivery"], "COMMITTED")
                self.assertEqual(len(self.reviews()), 1)
            self.doCleanups()
            self.setUp()

    def test_an_approval_says_what_a_red_check_is_worth(self):
        good = {area: "answer read for " + area for area in validation.AUDIT_AREAS}
        for text, accepted in (("the answer was read", False), ("answer read, scan finds an older defect", True)):
            with self.subTest(text), contextlib.nullcontext() if accepted else self.assertRaisesRegex(ValueError, "red checks.*scan"):
                c.read_audit(json.dumps(dict(tree="t", status="PASS", findings="", evidence=dict(good, objective=text))), "t", {"answer"}, {"answer"}, ["scan"])

    def test_a_stop_during_the_quota_reading_keeps_the_details_of_the_call(self):
        with patch.object(engine, "run_cli", return_value=(0, '{"type": "result", "subtype": "success", "is_error": false, "result": "done"}', False, None)), patch.object(engine, "launch_refusal", return_value=None), \
                patch.object(settings, "agent_binary", return_value="claude"), \
                patch.object(engine.routing, "measure", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            REAL_EXECUTE("claude", "work", "implement", self.repo, 5, task_id="cut", phase="correction", checkpoint={})
        saved = store.progress("cut")
        self.assertTrue(saved["attempt_metrics"])
        self.assertEqual((saved["call_details"]["phase"], saved["call_details"]["quota"]), ("correction", []))

    def test_an_early_check_never_keeps_the_secret_that_a_correction_removes(self):
        show = [sys.executable, "-c", "import sys; text = open('answer').read(); sys.exit(text == 'no' and 'value of the secret')"]
        self.sync(commands=[[sys.executable, "-c", "import sys; sys.exit(open('answer').read() == 'no')"]], checks=[
            dict(name="early", stage="before", required=False, argv=show),
            dict(name="scan", stage="final", required=False, argv=[sys.executable, "-c", "import sys; sys.exit('unsafe call')"])])
        self.answers = ["no", "yes"]
        with patch.object(tools, "secrets", side_effect=lambda root, *a: ["answer:1 rule"] if Path(root, "answer").read_text() == "no" else []):
            self.assertEqual(self.go()["delivery"], "COMMITTED")
        text = json.dumps([call.args[1] for call in engine.execute.call_args_list]) + "".join(
            path.read_text(encoding="utf-8") for path in Path(self.repo, ".git").rglob("failed-checks.log"))
        self.assertNotIn("value of the secret", text)
        self.assertIn("unsafe call", text)

    def test_a_recovered_call_has_the_same_duration(self):
        def slow(agent):
            time.sleep(.5)
            return []
        answer = '{"type": "result", "subtype": "success", "is_error": false, "result": "done"}'
        with patch.object(engine, "run_cli", return_value=(0, answer, False, None)), patch.object(engine, "launch_refusal", return_value=None), \
                patch.object(settings, "agent_binary", return_value="claude"), \
                patch.object(engine.routing, "measure", side_effect=slow), patch.object(engine, "execute", REAL_EXECUTE):
            began = time.monotonic()
            _, call = engine.run_developer("claude", "work", self.repo, None, "ticket", {}, "implement", None, None)
        self.assertEqual(call["duration"], store.progress("ticket")["attempt_metrics"]["duration"])
        self.assertLess(call["duration"], time.monotonic() - began - .4)
        with patch.object(engine, "run_cli", return_value=(1, "broken", False, None)), patch.object(engine, "launch_refusal", return_value=None), \
                patch.object(settings, "agent_binary", return_value="claude"), \
                patch.object(engine.routing, "measure", side_effect=slow), patch.object(engine, "execute", REAL_EXECUTE):
            began = time.monotonic()
            _, failed = engine.run_developer("claude", "work", self.repo, None, "ticket", {}, "implement", None, None)
        self.assertEqual(failed["code"], 1)
        self.assertLess(failed["duration"], time.monotonic() - began - .4)

    def test_a_check_never_shows_the_secrets_of_its_environment(self):
        os.environ.update(SHOP_TOKEN="value-of-the-token", SHOP_URL="https://me:pass-of-the-url@shop.example/")
        code = "import os, sys; e = os.environ; sys.exit(' '.join(['visible', 'Bearer ' + e['SHOP_TOKEN'], e['SHOP_URL'], e['SHOP_URL'][11:26]]))"
        self.sync(checks=[dict(name="scan", stage="final", required=False, argv=[sys.executable, "-c", code])])
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        text = json.dumps([call.args[1] for call in engine.execute.call_args_list]) + "".join(
            path.read_text(encoding="utf-8") for path in Path(self.repo, ".git").rglob("failed-checks.log"))
        self.assertIn("visible Bearer [SHOP_TOKEN] [SHOP_URL] [SHOP_URL]", text)
        self.assertNotRegex(text, "value-of-the-token|pass-of-the-url")
        _, _, output = process.run_acceptance_commands(self.repo, [[sys.executable, "-c", code]], 30)
        self.assertNotRegex(output, "value-of-the-token|pass-of-the-url")
        os.environ.update(HTTPS_PROXY="http://me:pass-of-the-proxy:42@proxy.example")
        self.assertEqual(settings.masked("by http://me:pass-of-the-proxy:42@proxy.example, pass-of-the-proxy:42"), "by [HTTPS_PROXY], [HTTPS_PROXY]")
        with patch.object(settings, "masked", side_effect=lambda text: text):  # The log of an older version.
            engine.keep_output(self.repo, [dict(name="scan", status="FAIL", output="value-of-the-token")])
        self.assertIn("[SHOP_TOKEN]", engine.kept_output(self.repo))

    def test_a_graph_of_another_form_leaves_the_text_search(self):
        for graph in (b'{"nodes":[1]}', b'[]', b'{"nodes":[{"id":1}],"links":[2]}'):
            self.assertEqual(search.related(self.repo, ["answer"], [], graph=graph)[1], True, graph)
        self.assertEqual(search.related(self.repo, ["answer"], [], graph=None)[1], False)

    def test_a_check_never_shows_the_secrets_of_its_environment(self):
        os.environ.update(SHOP_TOKEN="value-of-the-token", SHOP_URL="https://me:pass-of-the-url@shop.example/")
        code = "import os, sys; e = os.environ; sys.exit(' '.join(['visible', 'Bearer ' + e['SHOP_TOKEN'], e['SHOP_URL'], e['SHOP_URL'][11:26]]))"
        self.sync(checks=[dict(name="scan", stage="final", required=False, argv=[sys.executable, "-c", code])])
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        text = json.dumps([call.args[1] for call in engine.execute.call_args_list]) + "".join(
            path.read_text(encoding="utf-8") for path in Path(self.repo, ".git").rglob("failed-checks.log"))
        self.assertIn("visible Bearer [SHOP_TOKEN] [SHOP_URL] [SHOP_URL]", text)
        self.assertNotRegex(text, "value-of-the-token|pass-of-the-url")
        _, _, output = process.run_acceptance_commands(self.repo, [[sys.executable, "-c", code]], 30)
        self.assertNotRegex(output, "value-of-the-token|pass-of-the-url")
        os.environ.update(HTTPS_PROXY="http://me:pass-of-the-proxy:42@proxy.example")
        self.assertEqual(settings.masked("by http://me:pass-of-the-proxy:42@proxy.example, pass-of-the-proxy:42"), "by [HTTPS_PROXY], [HTTPS_PROXY]")
        with patch.object(settings, "masked", side_effect=lambda text: text):  # The log of an older version.
            engine.keep_output(self.repo, [dict(name="scan", status="FAIL", output="value-of-the-token")])
        kept = engine.kept_output(self.repo)
        self.assertIn("[SHOP_TOKEN]", kept)
        self.assertNotIn("value-of-the-token", Path(kept.splitlines()[0].removeprefix("Full output: ")).read_text(encoding="utf-8"))
        os.environ.update(PIP_EXTRA_INDEX_URL="https://me:pass-of-the-first@a.example/ https://me:pass-of-the-second@b.example/")
        self.assertEqual(settings.masked("https://me:pass-of-the-second@b.example/"), "https://me:[PIP_EXTRA_INDEX_URL]@b.example/")

    def test_a_graph_of_another_form_leaves_the_text_search(self):
        for graph in (b'{"nodes":[1]}', b'[]', b'{"nodes":[{"id":1}],"links":[2]}'):
            self.assertEqual(validation.related(self.repo, ["answer"], [], graph=graph)[1], True, graph)
        self.assertEqual(validation.related(self.repo, ["answer"], [], graph=None)[1], False)

    def test_a_finished_call_that_was_paid_gives_no_answer(self):
        """The provider can end with a success just before it is stopped."""
        events = [dict(type="system", subtype="init", apiKeySource="ANTHROPIC_API_KEY"), dict(type="result", subtype="success", is_error=False, result="done")]
        kept = []
        with patch.object(engine, "run_cli", return_value=(0, "\n".join(map(json.dumps, events)), False, None)), patch.object(engine, "launch_refusal", return_value=None), \
                patch.object(settings, "agent_binary", return_value="claude"), patch.object(engine.routing, "measure", return_value=[]):
            code, output, *_ = REAL_EXECUTE("claude", "work", "research", self.repo, 5, task_id="paid", keep=kept.append)
        self.assertEqual((code, output, kept), (1, "Stopped: Claude reported paid usage", []))
        self.assertIn("billing", [reason for reason, _ in quota_state.health("claude")])

    def test_the_reviewer_reads_what_an_optional_check_found(self):
        self.sync(checks=[dict(name="scan", stage="final", required=False, argv=[sys.executable, "-c", "import sys; sys.exit('unsafe call')"])])
        self.go()
        [(_, prompt, evidence)] = self.reviews()
        self.assertIn("unsafe call", evidence["failed_output"])
        self.assertIn("name each of these checks in evidence", prompt)

    def test_a_valid_graph_is_not_built_again(self):
        graph = dict(name="Graphify", stage="before", needs=["env"], argv=["graphify"])
        with patch.object(validation, "graph_key", return_value="key"), patch.object(validation, "build_graph") as built:
            rows, key = validation.preflight(self.repo, [graph], "tree", "key", prior=[dict(name="env", status="PASS")])
        self.assertEqual((rows[0].get("reused"), key), (True, "key"))
        built.assert_not_called()
        with patch.object(c, "commit_lot", side_effect=RuntimeError("cut")), contextlib.suppress(RuntimeError):
            self.go()
        store.progress("ticket", graph_key="saved")
        with patch.object(workspace, "require_proof", side_effect=workspace.StaleProof("old")), \
                patch.object(validation, "preflight", side_effect=RuntimeError("asked")) as asked, self.assertRaisesRegex(RuntimeError, "asked"):
            c.recheck(self.repo, "ticket", self.policy)
        self.assertEqual(asked.call_args.args[3], "saved")  # A resumed delivery too.

    def test_an_optional_failure_does_not_hide_what_passed(self):
        rows = [dict(name="unit", status="PASS", required=True), dict(name="lint", status="FAIL", required=False, output="cause")]
        with patch.object(validation, "run", return_value=rows):
            ok, text = engine.supplemental_checks(self.repo, "t", "t", "ticket", [], [], [], {}, False, None, None)
        self.assertTrue(ok)
        self.assertIn("unit: PASS", text)
        self.assertIn("cause", text)

    def test_the_developer_is_asked_for_the_smallest_complete_change(self):
        self.go()
        [prompt] = [call.args[1] for call in engine.execute.call_args_list if call.args[2] == "implement"]
        self.assertEqual(prompt.count("\n" + engine.SIMPLE), 1)

    def test_another_rule_starts_another_session(self):
        hashes = []
        for name, rule in (("a", engine.SIMPLE), ("b", engine.SIMPLE), ("c", "Another rule.")):
            with patch.object(engine, "SIMPLE", rule):
                engine.implement("claude", "write answer", self.repo, task_id=name, session_id="s", acceptance_commands=self.policy["commands"])
            hashes.append(store.progress(name)["context_hash"])
        self.assertEqual([value == hashes[0] for value in hashes], [True, True, False])

    def test_a_name_never_loses_its_cause_and_the_rest_is_counted(self):
        for size in (1, 24, 30, 200):
            failed = [dict(name="component-%03d-%s" % (number, "x" * 53), status="FAIL", output="cause %03d\n%s" % (number, "y" * 3000)) for number in range(size)]
            text = engine.failure_report(failed)
            self.assertLessEqual(len(text), process.MAX_FAILURE)
            shown = text.count("(FAIL):\ncause ")
            self.assertEqual("%d more failed checks" % (size - shown) in text, shown < size)
            self.assertGreaterEqual(shown, min(size, 24))

    def test_a_check_without_test_is_told_and_compared(self):
        check = [dict(name="unit", stage="always", argv=[sys.executable, "-c", "print('Ran 0 tests in 0s')"])]
        results = validation.run(self.repo, check, [], "final")
        self.assertEqual(c.check_statuses(dict(checks=results)), [["unit", "PASS without test"]])
        self.assertIn("it proves nothing", c.audit_prompt(dict(tree="t", checks=results)))

    def test_the_host_never_reads_a_found_secret(self):
        self.sync(commands=[[sys.executable, "-c", "import sys; text = open('answer').read(); print('value', text); sys.exit(text == 'no')"]])

        def report(found, answer, name):
            self.answers = [answer]
            with patch.object(tools, "secrets", return_value=found):
                return engine.implement("claude", "write answer", self.repo, task_id=name, session_id="s",
                                        acceptance_commands=self.policy["commands"])[0]
        self.assertIn("+no", report([], "no", "clean"))
        for answer in ("yes", "no"):
            text = report(["answer:1 github-pat"], answer, "host-" + answer)
            self.assertNotIn("+" + answer, text)
            self.assertNotIn("value", text)
            self.assertIn("answer:1 github-pat", text)
        with self.assertRaisesRegex(workspace.Unprovable, "Gitleaks failed"):
            report(None, "no", "host-failed")
        logs = [path.read_text(encoding="utf-8") for path in Path(self.repo, ".git").rglob("failed-checks.log")]
        self.assertEqual(sum("value" in log for log in logs), 1)  # Only the one of the clean change.

    def test_a_change_too_large_to_show_stays_validated(self):
        real = process.git

        def git(path, *args, **kwargs):
            if "--full-index" in args:
                raise process.TooLong("git diff exceeded the output limit")
            return real(path, *args, **kwargs)
        with patch.object(process, "git", side_effect=git):
            text, ok = engine.implement("claude", "write answer", self.repo, task_id="large", session_id="s", acceptance_commands=self.policy["commands"])
        self.assertTrue(ok)
        self.assertIn("[too large to show", text)

    def test_a_check_before_the_work_fails_shortly_and_shows_no_secret(self):
        code = "import os, sys; sys.exit('first cause' + 'x' * 90000)"
        rows = validation.run(self.repo, [dict(name="env", stage="before", argv=[sys.executable, "-c", code])], [], "before")
        lot = type("Lot", (), dict(worktree=self.repo, checks=[], base="HEAD", previous={}, results=[]))()
        request = type("Request", (), dict(task_id="ticket", request_id=None, cancel_event=None))()
        head = process.git(self.repo, "rev-parse", "HEAD^{tree}").strip()
        for tree, found, shown in ((head, None, True), ("other", [], True), ("other", ["answer:1 github-pat"], False), ("other", None, False)):
            lot.start_tree = tree
            with patch.object(validation, "preflight", return_value=(rows, None)), patch.object(tools, "secrets", return_value=found), \
                    patch.object(store, "progress"), self.assertRaisesRegex(RuntimeError, "Preflight failed") as caught:
                engine.preflight(request, lot)
            self.assertEqual("first cause" in str(caught.exception), shown)
            self.assertLess(len(str(caught.exception)), process.MAX_FAILURE + 50)

    def test_a_failed_test_never_prints_a_secret_to_the_developer(self):
        self.answers = ["no", "yes"]
        self.sync(commands=[[sys.executable, "-c", "text = open('answer').read(); assert text == 'yes', 'printed ' + text"]])
        with patch.object(tools, "secrets", side_effect=[["answer:1 github-pat"], []]):
            self.go()
        corrected = [call.args[1] for call in engine.execute.call_args_list if call.args[2] == "implement"][1]
        self.assertIn("answer:1 github-pat", corrected)
        self.assertNotIn("printed", corrected)

    def test_a_broken_search_stops_the_lot_without_another_call(self):
        with patch.object(tools, "secrets", return_value=None), self.assertRaisesRegex(workspace.Unprovable, "Gitleaks failed"):
            self.go()
        self.assertEqual([call.args[2] for call in engine.execute.call_args_list], ["research", "implement"])
        self.go()  # Repaired: the same work is checked, reviewed and delivered.
        self.assertEqual([call.args[2] for call in engine.execute.call_args_list], ["research", "implement", "research"])

    def test_a_required_search_that_is_absent_stops_before_the_developer(self):
        with patch.object(tools, "program", return_value=None), patch.dict(tools.settings.TOOLS, gitleaks=True), \
                self.assertRaisesRegex(workspace.Unprovable, "is absent"):
            self.go()
        self.assertNotIn("implement", [call.args[2] for call in engine.execute.call_args_list])
        self.go()
        self.assertEqual([call.args[2] for call in engine.execute.call_args_list], ["research", "implement", "research"])

    def test_a_checkout_that_changed_after_the_review_is_not_delivered(self):
        self.sync(commit=True)
        with patch.object(c, "commit_lot", side_effect=RuntimeError("cut")), contextlib.suppress(RuntimeError):
            self.go()
        state, head = store.progress("ticket"), process.git(self.repo, "rev-parse", "HEAD")
        Path(self.repo, "answer").write_text("other\n")
        with self.assertRaisesRegex(c.Blocked, "Checkout changed before delivery"):
            c.commit_lot(self.repo, "ticket", self.policy, state)
        self.assertEqual(process.git(self.repo, "rev-parse", "HEAD"), head)

    def test_a_failure_that_comes_back_stops_the_work(self):
        self.answers = ["no"] * 9
        self.sync(commands=[[sys.executable, "-c", "raise SystemExit('always' + ' red')"]])
        with patch.object(engine.settings, "MAX_SESSION_AGENT_CALLS", 9), self.assertRaisesRegex(c.Blocked, "(?s)same failure happened three times.*Full output: .*always red"):
            self.go()
        self.assertEqual([call.args[2] for call in engine.execute.call_args_list].count("implement"), 3)

    def test_the_reviewer_learns_that_a_search_was_incomplete(self):
        with patch.object(search, "uses", side_effect=search.Incomplete):
            self.go()
        [(_, _, evidence)] = self.reviews()
        self.assertTrue(evidence["incomplete_search"])

    def test_the_report_shows_the_tree_that_was_searched_once(self):
        with patch.object(tools, "program", side_effect=lambda name: os.path.abspath("gitleaks.exe") if name == "gitleaks" else None), \
                patch.object(tools, "run", return_value="[]") as searched:
            text = engine.implement("claude", "write answer", self.repo, task_id="once", session_id="s", acceptance_commands=self.policy["commands"])[0]
        self.assertIn("+yes", text)
        self.assertEqual(searched.call_count, 1)

    def test_what_blocks_comes_first(self):
        failed = [dict(name="component-%03d-%s" % (number, "x" * 53), status="FAIL", required=number == 29, output="y" * 3000) for number in range(30)]
        self.assertTrue(engine.failure_report(failed).startswith("component-029"))

    def test_a_secret_goes_back_to_the_developer_before_any_review(self):
        self.answers = ["no", "yes"]
        self.sync(commands=[[sys.executable, "-c", "pass"]])
        with patch.object(tools, "secrets", side_effect=[["answer:1 github-pat"], []]):
            self.go()
        order = [call.args[2] for call in engine.execute.call_args_list if "audit" in str(call.kwargs.get("phase")) or call.args[2] == "implement"]
        self.assertEqual(order, ["implement", "implement", "research"])
        corrected = [call.args[1] for call in engine.execute.call_args_list if call.args[2] == "implement"][1]
        self.assertIn("answer:1 github-pat", corrected)

    def test_a_long_failure_keeps_its_first_cause_and_its_end(self):
        code = "import sys; sys.exit(open('answer').read() == 'no' and 'first cause\\n' + 'x' * 20000 + '\\nlast words')"
        self.answers = ["no", "yes"]
        self.sync(commands=[[sys.executable, "-c", "print('passed before' * 900)"], [sys.executable, "-c", code]])
        self.go()
        corrected = [call.args[1] for call in engine.execute.call_args_list if call.args[2] == "implement"][1]
        self.assertIn("first cause", corrected)
        self.assertIn("last words", corrected)
        self.assertNotIn("passed beforepassed before", corrected)

    def test_the_reviewer_never_reads_the_words_of_the_developer(self):
        """A fresh context: the request, the change and its proofs, without the plan nor the report of the author."""
        real = engine.execute.side_effect

        def said(agent, prompt, mode, *args, **kwargs):
            answer = real(agent, prompt, mode, *args, **kwargs)
            words = "AUTHOR REPORT" if mode == "implement" else "AUTHOR PLAN" if prompt.startswith("Plan read-only") else answer[1]
            return (answer[0], words, *answer[2:])
        engine.execute.side_effect = said
        self.go()
        [(_, prompt, _)] = self.reviews()
        review = engine.execute.call_args_list[-1]
        self.assertEqual((review.args[2], review.kwargs.get("checkpoint")), ("research", None))  # No former conversation either.
        self.assertEqual(store.progress("ticket")["plan"], "AUTHOR PLAN")
        self.assertNotIn("AUTHOR", prompt)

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
