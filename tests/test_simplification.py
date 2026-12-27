import json
import unittest
from unittest.mock import patch

from src import agent_orchestrator as bridge, capabilities


class SimplificationTests(unittest.TestCase):
    def test_one_decode_preserves_session_and_usage(self):
        raw = "\n".join(json.dumps(e) for e in (
            dict(type="thread.started", thread_id="observed"),
            dict(type="item.completed", item=dict(type="agent_message", text="Done")),
            dict(type="turn.completed", usage=dict(input_tokens=12, output_tokens=3))))
        with patch("src.routing.check", return_value=("ready", None)), patch("src.routing.measure", return_value=[]), \
                patch("src.routing.record"), patch.object(bridge, "cli_command", return_value=["fixture"]), \
                patch.object(bridge, "run_local", return_value=(0, raw, "")), \
                patch.object(bridge, "store_usage"), patch.object(bridge, "progress") as progress, \
                patch.object(bridge, "json_events", wraps=bridge.json_events) as decode:
            code, answer, timed_out, usage, saved = bridge.execute(
                "codex", "task", "research", ".", 10, task_id="test", checkpoint={})
        self.assertEqual((code, answer, timed_out, usage, saved),
                         (0, "Done", False, dict(input_tokens=12, output_tokens=3), True))
        decode.assert_called_once_with(raw)
        progress.assert_called_once_with("test", session="observed", provider_issue=None)

    def test_tool_inventory_does_not_read_profiles(self):
        with patch.object(capabilities, "read_config", side_effect=AssertionError), \
                patch.object(capabilities.shutil, "which", side_effect=lambda name: "/git" if name == "git" else None):
            self.assertEqual(capabilities.inventory(".", "codex", {"tool:git": {}, "tool:absent": {}}),
                             {"tool:git": "AVAILABLE", "tool:absent": "MISSING"})
