"""Interrupted corrections, recheck dates, call budget and exact error causes."""
import contextlib
import io
import json
import os
import unittest
from unittest.mock import patch

from src import cli, controller as c, routing as r
import test_controller
import test_routing
from test_routing import window

b = c.bridge


class Interrupted(unittest.TestCase):
    setUp = test_controller.ControllerTests.setUp
    go = test_controller.ControllerTests.go

    def test_findings_survive_an_interruption_without_a_second_audit(self):
        self.answers, self.defects = ["yes", "yes\n"], ["missing final newline"]
        execute, prompts = b.execute.side_effect, []
        def cut(agent, prompt, mode, cwd, *args, **kwargs):
            if mode == "implement":
                prompts.append(prompt)
                if len(prompts) == 2:
                    raise KeyboardInterrupt
            return execute(agent, prompt, mode, cwd, *args, **kwargs)
        # Four calls cannot hold a full audit, its correction and an interruption.
        with patch.object(b, "execute", side_effect=cut), patch.object(b, "MAX_SESSION_AGENT_CALLS", 6):
            with self.assertRaises(KeyboardInterrupt):
                self.go()
            self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual(len(prompts), 3)
        self.assertIn("missing final newline", prompts[2])
        self.assertEqual(self.calls, ["research", "implement", "research", "implement", "research"])
        self.assertIsNone(b.progress("ticket")["findings"])


class Recheck(unittest.TestCase):
    setUp = test_routing.RoutingTests.setUp
    choose = test_routing.RoutingTests.choose

    def test_recent_reading_schedules_the_next_one_after_reset(self):
        r.quota_state.save("claude", [window("billing", status="rejected")])
        r.quota_state.save("codex", [window("week", status="rejected", reset=110)])
        self.assertEqual(self.choose(105)["retry_at"], 110)
        self.assertEqual(self.choose(111)["retry_at"], 135)
        self.assertEqual(self.read.call_count, 1)
        self.read.return_value = (None, [window("week", used=0, reset=900, seen=135)], ("subscription",))
        self.assertEqual(self.choose(135)["availability"]["codex"], "ready")

    def test_refusal_during_a_failed_reading_is_not_final(self):
        r.quota_state.save("claude", [window("billing", status="rejected")])
        self.read.side_effect = r.quota_sources.NativeReadError("timeout")
        roles = self.choose(100)
        self.assertEqual((roles["availability"]["codex"], roles["retry_at"]), ("unverified", 130))
