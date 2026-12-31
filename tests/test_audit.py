"""The verdict of the reviewer: what it was given, what it must prove, and an answer that cannot be used."""
import json
import os
from pathlib import Path
import sys
import threading
import time
from unittest.mock import patch

from fixtures import REAL_EXECUTE, WorkflowCase
from src import controller as c, engine, process, routing, search, settings, store, validation


class Audit(WorkflowCase):
    """An approval needs seven concrete areas and the reviewer that was really called."""

    def read(self, status="PASS", findings="", drop=(), text="answer checked for ", references=("answer", "unit")):
        evidence = {area: ("Nothing to report on " if area in drop else text) + area for area in validation.AUDIT_AREAS}
        answer = dict(tree="t", status=status, findings=findings, evidence=evidence)
        return c.read_audit(json.dumps(answer), "t", set(references), {"answer"})

    def test_every_area_must_be_concrete(self):
        self.assertEqual(self.read()[0], "PASS")
        for arguments, reason in ((dict(drop=["performance"]), "not demonstrated: performance"),
                                  (dict(text="NOT_RUN answer was not read for "), "only 0 of 7"),
                                  (dict(text="unit is green for "), "no area names a changed file")):
            with self.subTest(reason), self.assertRaisesRegex(ValueError, reason):
                self.read(**arguments)
        self.assertEqual(self.read("FAIL", "answer:1 wrong", drop=["performance"])[0], "FAIL")

    def test_only_passed_checks_are_references(self):
        state = self.go()
        state.update(worktree=self.repo, checks=[dict(name="unit", status="PASS"), dict(name="lint", status="NOT_RUN")])
        references, changed = c.audit_references(state)
        self.assertEqual((references, changed), ({"answer", "AGENTS.md", "unit"}, {"answer"}))

    def test_receipt_is_bound_to_its_reviewer_and_tree(self):
        state = self.go()
        self.assertTrue(validation.audit_passed(state))
        for change in (dict(reviewer="claude"), dict(tree="other"), dict(status="FAIL"),
                       dict(evidence=dict(state["audit"]["evidence"], objective="answer looks good enough"))):
            with self.subTest(change):
                self.assertFalse(validation.audit_passed(dict(state, audit=dict(state["audit"], **change))))
        state["authors"] = ["claude", "codex"]
        state["audit"]["proof"] = validation.receipt_proof(state, state["audit"])
        self.assertFalse(validation.audit_passed(state))


class AuditRepair(WorkflowCase):
    """An answer without a usable proof never sends the validated work back to a developer."""

    def spoil(self, *answers):
        execute, self.prompts, answers = engine.execute.side_effect, [], list(answers)
        def fake(agent, prompt, mode, *args, **kwargs):
            result = execute(agent, prompt, mode, *args, **kwargs)
            if "technical audit" in prompt:
                self.prompts.append(prompt)
                if answers:
                    return 0, answers.pop(0), *result[2:]
            return result
        return patch.object(engine, "execute", side_effect=fake)

    def test_only_the_audit_runs_again(self):
        with self.spoil("Everything looks fine."):
            state = self.go()
        self.assertEqual(self.calls, ["research", "implement", "research", "research"])
        self.assertEqual((state["delivery"], state["audit_refused"], state["repeats"]), ("COMMITTED", None, 1))
        self.assertNotIn("refused_answer", self.prompts[0])
        repeated = json.loads(self.prompts[1].split("\n", 1)[1])["refused_answer"]
        self.assertEqual(repeated, dict(reason="no JSON object at the end of the answer", answer="Everything looks fine."))

    def test_second_refusal_stops_then_a_resume_only_audits(self):
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6):
            with self.spoil("bad", "worse"), self.assertRaisesRegex(c.Blocked, "Incomplete or inconsistent"):
                self.go()
            self.assertEqual((self.calls.count("implement"), len(self.prompts)), (1, 2))
            self.assertEqual(store.progress("ticket")["phase"], "validated")
            self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual(self.calls.count("implement"), 1)

    def test_no_budget_for_the_repair_names_both_causes(self):
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 3), self.spoil("bad"):
            with self.assertRaisesRegex(c.Blocked, "technical audit: no JSON.*Raise max_task_calls to 4"):
                self.go()
        self.assertEqual(self.calls, ["research", "implement", "research"])


class IndependentAudit(WorkflowCase):
    """Defects found by the final audit of PR #15, made by the other provider."""

    def test_unfinished_account_reading_authorizes_nothing(self):
        now = time.time()
        self.assertTrue(routing.quota_state.claim("codex", now, 300))
        with patch.object(routing, "PENDING_SECONDS", 0.5):
            self.assertEqual(routing.check("codex")[0], "unverified")
        routing.quota_sources.read_codex.assert_not_called()
        # A reading that never ended is made again after the short interval.
        with patch.object(routing.time, "time", return_value=now + routing.RESET_PROBE_SECONDS):
            self.assertEqual(routing.check("codex")[0], "ready")
        routing.quota_sources.read_codex.assert_called_once()

    def test_reading_of_another_process_is_awaited(self):
        now = time.time()
        routing.quota_state.claim("codex", now, 300)
        threading.Timer(1, routing.record, ("codex", "native_billing"), dict(now=now)).start()
        self.assertEqual(routing.check("codex")[0], "billing")

    def test_model_without_effort_keeps_its_phase(self):
        profile = {"phases": {"plan": {"codex": [["planner", ""]]}, "critical_audit": {"codex": [["auditor", ""]]}}}
        execute = REAL_EXECUTE
        with patch.dict(settings.PROFILES, mixed=profile), patch.object(engine, "cli_command", side_effect=ValueError("stop")) as command, \
                self.assertRaisesRegex(ValueError, "stop"):
            execute("codex", "x", "research", self.repo, 5, "mixed", "t", phase="critical_audit")
        self.assertEqual(tuple(command.call_args.args[4]), ("auditor", ""))

    def test_hook_that_rewrites_the_commit_is_undone(self):
        hook = Path(self.repo, ".git/hooks/pre-commit")
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho other > answer\ngit add answer\n", newline="\n")
        hook.chmod(0o755)
        with self.assertRaisesRegex(c.Blocked, "Git hook changed the approved content"):
            self.go()
        self.assertEqual(process.git(self.repo, "rev-parse", "HEAD").strip(), self.base)
        self.assertEqual(Path(self.repo, "answer").read_text().strip(), "other")

    def interrupted(self, phase):
        """Stop once the tree is integrated, before its commit."""
        self.count = Path(self.repo).parent / "count"
        self.data = Path(self.repo).parent / "data.txt"
        self.data.write_text("good")
        code = "import sys; open(%r, 'a').write('x'); assert open(sys.argv[1]).read() != 'bad'" % str(self.count)
        self.sync(commands=[[sys.executable, "-c", code, str(self.data)]])
        finish = engine.finish_task

        def stop(*args):
            finish(*args)
            store.progress("ticket", phase=phase)
            raise KeyboardInterrupt
        with patch.object(engine, "finish_task", side_effect=stop), self.assertRaises(KeyboardInterrupt):
            self.go()
        self.assertEqual(process.git(self.repo, "rev-parse", "HEAD").strip(), self.base)
        return list(self.calls)

    def test_changed_input_is_tested_before_a_resumed_commit(self):
        for phase in ("integrated", "integrating"):
            with self.subTest(phase):
                calls = self.interrupted(phase)
                self.data.write_text("bad")
                with self.assertRaisesRegex(c.Blocked, "no longer pass"):
                    self.go()
                self.assertEqual(process.git(self.repo, "rev-parse", "HEAD").strip(), self.base)
                self.data.write_text("new")
                with patch.dict(os.environ, ANOTHER_TERMINAL="1"):
                    self.assertEqual(self.go()["delivery"], "COMMITTED")
                self.assertEqual((self.calls, len(self.count.read_text())), (calls, 3))
            self.doCleanups()
            self.setUp()

    def test_check_made_before_the_work_is_not_a_proof(self):
        self.sync(checks=[dict(name="loads", stage="before", argv=[sys.executable, "-c", "pass"])])
        self.go()
        evidence = json.loads(engine.execute.call_args_list[-1].args[1].split("\n", 1)[1])
        self.assertEqual([check["name"] for check in evidence["checks_before_work"]], ["loads"])
        self.assertNotIn("checks", evidence)
        state = dict(store.progress("ticket"), worktree=self.repo)
        self.assertNotIn("loads", c.audit_references(state)[0])


class AuditContext(WorkflowCase):
    """The reviewer receives the change and a short reading list instead of searching for them."""

    def evidence(self):
        prompt = engine.execute.call_args_list[-1].args[1]
        return prompt, json.loads(prompt.split("\n", 1)[1])

    def test_small_change_is_supplied(self):
        Path(self.repo, "caller.py").write_text("open('answer')")
        Path(self.repo, "other.py").write_text("nothing")
        process.git(self.repo, "add", ".")
        process.git(self.repo, "commit", "-m", "callers")
        self.go()
        prompt, evidence = self.evidence()
        self.assertEqual(evidence["sources"], {"caller.py": "open('answer')"})
        self.assertIn("+yes", evidence["diff"])
        self.assertIn("Inspect the supplied diff", prompt)

    def test_reviewer_knows_the_command_behind_each_result(self):
        self.go()
        prompt, evidence = self.evidence()
        policy = json.loads(os.environ["ORCHESTRATOR_POLICY"])
        self.assertEqual([test["argv"] for test in evidence["tests"]], policy["commands"])
        self.assertEqual({test["exit_code"] for test in evidence["tests"]}, {0})
        self.assertIn("Being unable to run them again is not a defect", prompt)

    def test_theoretical_limits_are_reported_without_blocking(self):
        self.go()
        prompt, _ = self.evidence()
        self.assertIn("FAIL only when the change breaks an approved criterion, a project rule, a test, a caller of this "
                      "repo or a public interface others can rely on", prompt)
        self.assertIn("a concrete security, data loss or delivery risk", prompt)
        # Real reviews refused a sound rounding for decimal settings of the caller that the request never mentioned.
        self.assertIn("Each finding names which one and shows a supported use that breaks it", prompt)
        self.assertIn("unusual settings of the caller or of a library", prompt)
        self.assertIn("values built to reach a technical limit", prompt)
        self.assertIn("are not findings: state them in evidence", prompt)

    def test_a_finding_stays_on_what_was_asked_and_the_web_serves_only_the_verdict(self):
        self.go()
        prompt, _ = self.evidence()
        # A real change was refused twice, the second time only for Linux, FreeBSD and files moved by another program.
        self.assertIn("Another operating system, or another program that changes the files at the same time, counts only when "
                      "the request, an approved criterion or the repo provides for it", prompt)
        # The four reviews that searched the web were the four most expensive ones, up to six times the usual cost.
        self.assertIn("Use the web only for a fact that a finding or the verdict depends on and that the repo and the checks cannot show", prompt)

    def test_long_change_is_left_to_the_reviewer(self):
        with patch.object(c, "MAX_AUDIT_DIFF", 10):
            self.go()
        prompt, evidence = self.evidence()
        self.assertNotIn("diff", evidence)
        self.assertRegex(prompt, "Inspect git diff HEAD TREE -- PATH for the paths in files, where TREE is the last field below,")

    def test_fresh_graph_completes_the_text_search(self):
        graph = json.dumps(dict(
            nodes=[dict(id="a", source_file="src\\a.py"), dict(id="b", source_file="src/b.py"), dict(id="c", source_file="c.py")],
            links=[dict(source="a", target="b"), dict(source="b", target="c")]))
        self.assertEqual(search.related(self.repo, ["src/a.py"], ["src/a.py"], graph=graph), (["src/b.py"], False))
        Path(self.repo, "a_user.py").write_text("import prices")
        process.git(self.repo, "add", "a_user.py")
        self.assertEqual(search.related(self.repo, ["src/a.py", "prices.py"], ["src/a.py"], graph=graph), (["src/b.py", "a_user.py"], False))
        with patch.object(search, "mentions", return_value={"x.py", "y.py"}):
            self.assertEqual(search.related(self.repo, ["src/b.py"], ["src/b.py"], graph=graph)[0][:2], ["c.py", "x.py"])
        with patch.object(search, "mentions", side_effect=search.Incomplete):
            self.assertEqual(search.related(self.repo, ["src/a.py"], ["src/a.py"], graph=graph), (["src/b.py"], True))
