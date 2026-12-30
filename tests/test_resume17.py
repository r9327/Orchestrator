"""Interrupted corrections, recheck dates, call budget and exact error causes."""
import contextlib
import io
import json
import os
import unittest
from unittest.mock import patch

from src import cli, controller as c, engine, routing as r, settings, store
import test_controller
import test_routing
from test_routing import window


class Interrupted(unittest.TestCase):
    setUp = test_controller.ControllerTests.setUp
    go = test_controller.ControllerTests.go

    def test_findings_survive_an_interruption_without_a_second_audit(self):
        self.answers, self.defects = ["yes", "yes\n"], ["missing final newline"]
        execute, prompts = engine.execute.side_effect, []
        def cut(agent, prompt, mode, cwd, *args, **kwargs):
            if mode == "implement":
                prompts.append(prompt)
                if len(prompts) == 2:
                    raise KeyboardInterrupt
            return execute(agent, prompt, mode, cwd, *args, **kwargs)
        # Four calls cannot hold a full audit, its correction and an interruption.
        with patch.object(engine, "execute", side_effect=cut), patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6):
            with self.assertRaises(KeyboardInterrupt):
                self.go()
            self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual(len(prompts), 3)
        self.assertIn("missing final newline", prompts[2])
        self.assertEqual(self.calls, ["research", "implement", "research", "implement", "research"])
        self.assertIsNone(store.progress("ticket")["findings"])


class Recheck(unittest.TestCase):
    setUp = test_routing.RoutingTests.setUp
    choose = test_routing.RoutingTests.choose

    def test_recent_reading_schedules_the_next_one_after_reset(self):
        r.quota_state.save("codex", [window("week", status="rejected", reset=110)])
        self.assertEqual(self.choose(105)["retry_at"], 110)
        self.assertEqual(self.choose(111)["retry_at"], 135)
        self.assertEqual(self.read.call_count, 1)
        self.read.return_value = ("account", [window("week", used=0, reset=900, seen=135), test_routing.NO_CREDITS], ("subscription",))
        self.assertEqual(self.choose(135)["availability"]["codex"], "ready")

    def test_refusal_during_a_failed_reading_is_not_final(self):
        self.read.side_effect = r.quota_sources.NativeReadError("timeout")
        roles = self.choose(100)
        self.assertEqual((roles["availability"]["codex"], roles["retry_at"]), ("unverified", 130))


class Diagnostics(unittest.TestCase):
    setUp = test_controller.ControllerTests.setUp
    go = test_controller.ControllerTests.go

    def test_low_limit_is_announced_before_the_first_call(self):
        self.policy["batches"] = ["one", "two"]
        with patch.dict(os.environ, ORCHESTRATOR_POLICY=json.dumps(self.policy)), \
                patch.object(c.settings, "MAX_SESSION_AGENT_CALLS", 4):
            with self.assertRaisesRegex(c.Blocked, r'needs 6 agent calls, or 8 .*limit is 4.*"max_task_calls": 8'):
                self.go()
        self.assertEqual(self.calls, [])
        self.assertEqual(c.call_needs(dict(self.policy, batches=[""], criteria=["done"])), (2, 4))

    def test_command_reports_the_real_cause_without_secrets(self):
        def reason(policy):
            path = os.path.join(os.path.dirname(self.repo), "policy.json")
            with open(path, "w", encoding="utf-8") as output:
                output.write(policy)
            with contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["--policy", path, "--prompt", "x"]), 3)
            return json.loads(err.getvalue())["reason"]
        self.assertIn("Invalid JSON", reason("{"))
        self.assertIn("Missing field 'commands'", reason(json.dumps(dict(repo=self.repo))))
        self.assertIn("authorized working branch", reason(json.dumps(dict(self.policy, branch="main"))))
        text = cli.cause(ValueError("https://me:pw@host/x ghp_abcdefghijkl Bearer abc"))
        self.assertEqual(text, "https://***@host/x *** ***")
        self.assertEqual(cli.cause(ValueError("https://me:p@w@host/x")), "https://***@host/x")

    def test_scope_error_is_named(self):
        self.policy["paths"] = ["other"]
        with patch.dict(os.environ, ORCHESTRATOR_POLICY=json.dumps(self.policy)):
            with self.assertRaisesRegex(c.Blocked, "Scope changed"):
                self.go()
