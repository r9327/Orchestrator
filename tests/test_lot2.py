"""Second hardening lot: budget, evidence outside Git, graphs, checks, capabilities, audit and scope."""
import json
import os
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

from src import controller as c
from src import routing
import test_controller

b = c.bridge
REAL_EXECUTE = b.execute


class Repository(unittest.TestCase):
    setUp = test_controller.ControllerTests.setUp
    go = test_controller.ControllerTests.go

    def sync(self, **changes):
        self.policy.update(changes)
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)

    def used(self, task="ticket"):
        return b.session_budget_line(task).split(": ")[1]


class LaunchBudget(Repository):
    """A06: only a launched process consumes a slot."""

    def setUp(self):
        super().setUp()
        self.gate = {"codex": "ready", "claude": "ready"}
        for name, value in (("cli_command", lambda agent, *a: [sys.executable, "-c", "print('ok')", "--", agent]),
                            ("available_agents", lambda: b.AGENTS)):
            self.enterContext(patch.object(b, name, side_effect=value))
        self.enterContext(patch.object(routing, "check", side_effect=lambda agent, *a, **k: (self.gate[agent], None)))
        self.enterContext(patch.object(b, "execute", REAL_EXECUTE))
        self.args = dict(task="look", cwd=self.repo, task_id="ticket", session_id="chat")

    def consult(self, **extra):
        return b.consult(dict(self.args, agents=["codex", "claude"]), **extra)["content"][0]["text"]

    def test_refused_research_and_implementation_cost_nothing(self):
        self.gate["codex"] = "quota"
        for mode in ("research", "implement"):
            args = dict(self.args, agent="codex", mode=mode)
            if mode == "implement":
                args["acceptance_commands"] = self.policy["commands"]
            for _ in range(5):
                text = b.call_tool("delegate_agent", args)["content"][0]["text"]
                self.assertIn("quota", text)
        self.assertIn("0/4", self.used())

    def test_group_reserves_only_ready_agents_and_stays_atomic(self):
        self.gate["codex"] = "auth"
        self.assertIn("codex — not started", self.consult())
        self.assertEqual(self.used(), "1/4 calls used; 1/3 distinct peer agents.")
        self.gate["codex"] = "ready"
        b.reserve_agent_calls("ticket", ["claude", "claude"])
        with patch.object(b, "run_local") as run, self.assertRaisesRegex(ValueError, "used 3/4"):
            self.consult()
        run.assert_not_called()
        self.assertIn("3/4", self.used())

    def test_cancelled_group_costs_nothing(self):
        event = threading.Event()
        event.set()
        self.assertIn("Cancelled", self.consult(cancel_event=event))
        self.assertIn("0/4", self.used())

    def test_failed_start_is_returned_but_a_started_call_is_not(self):
        with patch.object(b, "launch", side_effect=FileNotFoundError("codex")):
            with self.assertRaises(OSError):
                b.call_tool("delegate_agent", dict(self.args, agent="codex", mode="research"))
            self.consult()
        self.assertEqual(self.used(), "0/4 calls used; 0/3 distinct peer agents.")
        with patch.object(b, "cli_command", return_value=[sys.executable, "-c", "raise SystemExit(1)"]):
            b.call_tool("delegate_agent", dict(self.args, agent="codex", mode="research"))
        self.assertIn("1/4", self.used())

    def test_concurrent_calls_never_exceed_the_limit(self):
        refused = []
        def call():
            try:
                b.call_tool("delegate_agent", dict(self.args, agent="codex", mode="research"))
            except ValueError:
                refused.append(1)
        threads = [threading.Thread(target=call) for _ in range(7)]
        for step in ("start", "join"):
            for thread in threads:
                getattr(thread, step)()
        self.assertEqual((len(refused), self.used()[:3]), (3, "4/4"))

    def test_budget_of_an_older_record_is_kept(self):
        b.reserve_agent_calls("ticket", ["codex"])
        with b.open_db() as db, db:
            db.execute("UPDATE task_agent_budgets SET agents_json='[\"claude\", \"codex\"]', calls_reserved=2")
        b.reserve_agent_calls("ticket", ["codex"])
        self.assertEqual(self.used(), "3/4 calls used; 2/3 distinct peer agents.")


if __name__ == "__main__":
    unittest.main()
