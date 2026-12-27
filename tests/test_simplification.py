import contextlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from src import agent_orchestrator as bridge, capabilities, validation
import test_controller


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


class SharedState(unittest.TestCase):
    """S1.2: reading never waits for a writer and never writes. Updates stay atomic."""

    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = os.path.join(folder, "data", "usage.db")
        self.enterContext(patch.object(bridge, "USAGE_DB", self.path))

    def readings(self):
        return (bridge.progress("t"), bridge.used_slots("t")[0], "exit 0" in bridge.usage_report({"task_id": "t"}))

    def test_first_reading_creates_nothing(self):
        self.assertEqual(self.readings(), ({}, 0, False))
        self.assertFalse(os.path.exists(os.path.dirname(self.path)))

    def test_reading_during_a_write_gives_the_last_committed_state(self):
        bridge.progress("t", phase="running")
        bridge.reserve_agent_calls("t", ["codex"])
        bridge.store_usage("t", "codex", "m", "research", 0, False, 1, {})
        def connect(path=None):
            return contextlib.closing(sqlite3.connect(path or self.path, timeout=0))
        with bridge.open_db() as writer, patch.object(bridge, "open_db", side_effect=connect):
            writer.execute("BEGIN IMMEDIATE")
            writer.execute("UPDATE progress SET state='{}'")
            self.assertEqual(self.readings(), (dict(phase="running"), 1, True))
            with self.assertRaises(sqlite3.OperationalError):
                bridge.progress("t", phase="lost")
            writer.rollback()
        self.assertEqual(self.readings()[0], dict(phase="running"))

    def test_concurrent_processes_lose_no_update(self):
        code = ("import sys; from src import agent_orchestrator as b; b.USAGE_DB = sys.argv[1]\n"
                "for n in range(10): b.progress('t', **{sys.argv[2] + str(n): n}); b.reserve_agent_calls(sys.argv[2] + str(n), ['codex'])")
        writers = [subprocess.Popen([sys.executable, "-c", code, self.path, name]) for name in "abc"]
        self.assertEqual([writer.wait(60) for writer in writers], [0, 0, 0])
        self.assertEqual(len(bridge.progress("t")), 30)
        self.assertEqual(bridge.used_slots("c9")[0], 1)

    def test_interrupted_update_leaves_the_previous_state(self):
        bridge.progress("t", phase="running")
        with self.assertRaises(KeyboardInterrupt), bridge.transaction() as database:
            database.execute("DELETE FROM progress")
            raise KeyboardInterrupt
        self.assertEqual(bridge.progress("t"), dict(phase="running"))


class OneObservation(unittest.TestCase):
    """S1.5 and S1.6: one collection for each observation, and no AI context for a local check."""
    setUp = test_controller.ControllerTests.setUp
    go = test_controller.ControllerTests.go

    def test_packages_are_listed_once_for_each_executable(self):
        self.policy["commands"] *= 3
        policy = json.dumps(self.policy)
        with patch.object(bridge, "python_packages", return_value=[]) as listed:
            first = bridge.proof_inputs(self.repo, policy)
            self.assertEqual(listed.call_count, 1)
            listed.return_value = ["new package"]
            self.assertNotEqual(first, bridge.proof_inputs(self.repo, policy))  # Never kept for the next boundary.

    def test_local_validation_builds_no_context_and_calls_no_provider(self):
        with patch.object(bridge, "run_acceptance_commands", side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            self.go()
        calls = list(self.calls)
        with patch.object(validation, "context", side_effect=AssertionError):
            self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual(self.calls, calls + ["research"])

    def test_changed_rule_is_still_seen_after_an_interruption(self):
        with patch.object(bridge, "run_acceptance_commands", side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            self.go()
        worktree = Path(bridge.progress("ticket")["worktree"])
        (worktree / "AGENTS.md").write_text("changed rule")
        with self.assertRaisesRegex(RuntimeError, "Protected|tree changed"):
            self.go()


class ParentDeath(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows job objects")
    def test_command_dies_with_a_killed_orchestrator(self):
        with tempfile.TemporaryDirectory() as folder:
            child = "from pathlib import Path; import time; Path('ready').touch(); time.sleep(3); Path('leaked').touch()"
            code = ("import sys; from src import agent_orchestrator as b\n"
                    "b.run_local([sys.executable, '-c', sys.argv[1]], sys.argv[2], 30, None, None)")
            parent = subprocess.Popen([sys.executable, "-c", code, child, folder])
            deadline = time.monotonic() + 20
            while not Path(folder, "ready").exists() and time.monotonic() < deadline:
                time.sleep(.02)
            parent.kill()
            parent.wait()
            self.assertTrue(Path(folder, "ready").exists())
            time.sleep(3.5)
            self.assertFalse(Path(folder, "leaked").exists())

    def test_unknown_program_leaves_nothing_registered(self):
        with self.assertRaises(bridge.NotLaunched):
            bridge.run_local(["missing-program-123"], None, 5, None, None)
        self.assertEqual((bridge.ACTIVE_CHILD_GROUPS, bridge.WINDOWS_JOBS), (set(), {}))


if __name__ == "__main__":
    unittest.main()
