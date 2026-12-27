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
