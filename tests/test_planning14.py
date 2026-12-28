import json
import os
from pathlib import Path
import time
import unittest
from unittest.mock import patch

import test_controller as fixture
from src import controller as c, engine, settings, store, validation


class PlanningTests(unittest.TestCase):
    go = fixture.ControllerTests.go
    def setUp(self):
        fixture.ControllerTests.setUp(self)
        self.policy["criteria"] = ["answer must contain yes and pass the approved assertion"]
        self.sync()

    def sync(self):
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)

    def test_inline_uses_two_calls_and_independent_audit(self):
        state = self.go()
        self.assertEqual(self.calls, ["implement", "research"])
        self.assertEqual(state["planning"], "inline")
        self.assertEqual(state["audit"]["reviewer"], "codex")
        self.assertTrue(validation.audit_passed(state))
        self.assertEqual(self.go()["sha"], state["sha"])
        self.assertEqual(len(self.calls), 2)

    def test_full_override(self):
        self.policy["planning"] = "full"
        self.sync()
        state = self.go()
        self.assertEqual(state["planning"], "separate")
        self.assertEqual(self.calls, ["research", "implement", "research"])

    def test_rescue_keeps_planning(self):
        with patch.object(c.routing, "preflight", side_effect=lambda a: "ready" if a == "codex" else "cli"):
            self.assertEqual(self.go()["planning"], "separate")

    def test_multifile_keeps_planning(self):
        self.policy["paths"] += ["other", "third", "fourth"]
        self.sync()
        self.assertEqual(self.go()["planning"], "separate")

    def test_few_exact_files_need_no_separate_plan(self):
        for change, mode in ((dict(paths=["answer", "other"]), "inline"), (dict(paths=["answer", "src/"]), "separate"),
                             (dict(complex=True), "separate")):
            self.assertEqual(c.short_plan(dict(self.policy, **change)), mode == "inline")

    def test_correction_keeps_budget_and_rules(self):
        self.answers = ["no", "yes"]
        self.go()
        self.assertEqual(self.calls, ["implement", "implement", "research"])

    def test_invalid_criteria_no_calls(self):
        self.policy["criteria"] = "not a list"
        self.sync()
        with self.assertRaises(ValueError):
            self.go()
        self.assertEqual(self.calls, [])

    def test_audit_failure_requires_new_development_and_review(self):
        self.answers = ["yes", "yes\n"]
        self.defects = ["missing newline"]
        state = self.go()
        self.assertEqual(self.calls, ["implement", "research", "implement", "research"])
        self.assertTrue(validation.audit_passed(state))

    def test_correction_that_changes_nothing_is_not_audited_again(self):
        self.answers = ["yes", "yes", "yes\n"]
        self.defects = ["missing newline"]
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6):
            with self.assertRaisesRegex(c.Blocked, "changed nothing.*missing newline"):
                self.go()
            self.assertEqual(self.calls, ["implement", "research", "implement"])
            self.assertFalse(Path(self.repo, "answer").exists())
            # A resume corrects again and never audits the refused tree.
            state = self.go()
        self.assertEqual(self.calls[3:], ["implement", "research"])
        self.assertTrue(validation.audit_passed(state))

    def test_required_independence_still_blocks(self):
        self.policy["independent"] = True
        self.sync()
        with patch.object(c.routing, "preflight", side_effect=lambda a: "ready" if a == "codex" else "cli"):
            with self.assertRaises(c.Blocked):
                self.go()
        self.assertEqual(self.calls, [])

    def test_expired_session_restores_context(self):
        self.answers = ["no", "yes"]
        execute = engine.execute.side_effect
        prompts = []
        def observed(agent, prompt, mode, cwd, *args, **kwargs):
            if mode == "implement":
                prompts.append(prompt)
                store.progress("ticket", session=None)
            return execute(agent, prompt, mode, cwd, *args, **kwargs)
        with patch.object(engine, "execute", side_effect=observed):
            self.go()
        self.assertEqual(len(prompts), 2)
        self.assertTrue(all("exact test rule" in p for p in prompts))

    def test_inline_declared_criteria_are_in_developer_prompt(self):
        self.go()
        prompts = [call.args[1] for call in engine.execute.call_args_list]
        self.assertIn(self.policy["criteria"][0], prompts[0])
        self.assertNotIn("Plan read-only", prompts[0])
        evidence = json.loads(prompts[-1].split("\n", 1)[1])
        self.assertEqual(evidence["acceptance_criteria"], self.policy["criteria"])

    def test_inline_reviewer_quota_preserves_work_until_independent_resume(self):
        execute = engine.execute.side_effect
        def unavailable(agent, prompt, mode, cwd, *args, **kwargs):
            if mode == "research":
                fixture.record_launch(agent, args, kwargs)
                c.routing.observe(agent, 1, "quota exceeded", events=[
                    {"type": "error", "error": {"type": "usage_limit_reached"}}])
                return 1, "quota exceeded", False, {}, True
            return execute(agent, prompt, mode, cwd, *args, **kwargs)
        with patch.object(engine, "execute", side_effect=unavailable):
            with self.assertRaisesRegex(c.Blocked, "Independent review required"):
                self.go()
        self.assertEqual(self.calls, ["implement"])
        self.assertEqual(store.progress("ticket")["phase"], "validated")
        self.assertFalse(validation.audit_passed(store.progress("ticket")))
        self.assertFalse(Path(self.repo, "answer").exists())
        observations, verified = c.routing.quota_sources.codex_snapshot({"ordinaryUsageAllowed": True}, time.time())
        c.routing.quota_state.save("codex", observations, verified_groups=verified)
        state = self.go()
        self.assertTrue(validation.audit_passed(state))
        self.assertEqual(state["audit"]["reviewer"], "codex")
        self.assertEqual(self.calls, ["implement", "research"])
        with store.open_db() as db:
            calls = db.execute("SELECT calls_reserved FROM task_agent_budgets WHERE task_id=?", ("ticket",)).fetchone()
        self.assertEqual(calls[0], 3)
