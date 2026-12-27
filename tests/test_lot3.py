"""Third lot: remaining corrections, fewer calls and reads, model policy and quota evidence."""
import json
import os
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

from src import controller as c
from src import validation
import test_controller
import test_lot2

b = c.bridge


def only_own_tests(case):
    """The inherited cases already run in test_lot2."""
    for name in dir(case):
        if name.startswith("test_") and name not in vars(case):
            setattr(case, name, None)
    return case


@only_own_tests
class Cancelled(test_lot2.LaunchBudget):
    """A06: a cancellation that arrives after the reservation, but before the process, costs nothing."""

    def setUp(self):
        super().setUp()
        self.event = threading.Event()
        reserve = b.reserve_agent_calls
        def late(*args, **kwargs):
            reserve(*args, **kwargs)
            self.event.set()
        self.enterContext(patch.object(b, "reserve_agent_calls", side_effect=late))

    def records(self):
        with b.open_db() as db:
            return db.execute("SELECT name FROM sqlite_master WHERE name='agent_calls'").fetchall()

    def test_single_call_and_group(self):
        args = dict(self.args, agent="codex", mode="research")
        self.assertIn("Cancelled", b.call_tool("delegate_agent", args, cancel_event=self.event)["content"][0]["text"])
        self.event.clear()
        self.assertIn("Cancelled", self.consult(cancel_event=self.event))
        self.assertEqual((self.used(), self.records()), ("0/4 calls used; 0/3 distinct peer agents.", []))

    def test_implementation_resumes_as_if_never_asked(self):
        def implement():
            return b.implement("codex", "write", self.repo, None, "ticket", "chat",
                               acceptance_commands=self.policy["commands"], cancel_event=self.event)
        for _ in range(4):  # Three identical failures would block the task.
            text, ok = implement()
            self.assertEqual((ok, "Cancelled before agent launch" in text), (False, True))
            self.event.clear()
        state = b.progress("ticket")
        self.assertEqual((state["phase"], state["authors"], self.records()), ("failed", [], []))
        self.assertIn("0/4", self.used())

    def test_a_started_process_stays_counted(self):
        def reserve(task, agents):
            b._agent_budget(task, agents, reserve=True)
        with patch.object(b, "cli_command", return_value=[sys.executable, "-c", "import time; time.sleep(30)"]), \
                patch.object(b, "reserve_agent_calls", reserve):
            threading.Timer(2, self.event.set).start()
            b.call_tool("delegate_agent", dict(self.args, agent="codex", mode="research"), cancel_event=self.event)
        self.assertIn("1/4", self.used())


class SharedProof(test_lot2.Repository):
    """A08: the bridge and the controller run the same local checks again, never a provider."""

    def setUp(self):
        super().setUp()
        self.count = Path(self.repo).parent / "count"
        self.data = Path(self.repo).parent / "data.txt"
        self.data.write_text("one")
        self.code = "import sys; open(%r, 'a').write('x'); assert open('answer').read() == 'yes'" % str(self.count)
        self.sync(commands=[[sys.executable, "-c", self.code, str(self.data)]])

    def implement(self):
        return b.implement("codex", "write answer", self.repo, None, "ticket", "chat",
                           acceptance_commands=self.policy["commands"])

    def runs(self):
        return len(self.count.read_text())

    def test_bridge_checks_again_before_integration(self):
        self.assertTrue(self.implement()[1])
        self.data.write_text("two")
        self.assertEqual(b.finish_task(self.repo, "ticket", "integrate")["phase"], "integrated")
        self.assertEqual((self.calls, self.runs()), (["implement"], 2))

    def test_unprovable_tool_is_checked_again_once(self):
        with patch.object(b, "python_packages", return_value=None):
            self.assertTrue(self.implement()[1])
            self.assertIsNone(b.progress("ticket")["outside"])
            b.finish_task(self.repo, "ticket", "integrate")
        self.assertEqual((self.calls, self.runs()), (["implement"], 2))

    def test_same_request_with_a_changed_input_does_not_call_the_agent(self):
        self.implement()
        self.data.write_text("two")
        self.assertTrue(self.implement()[1])
        self.assertEqual((self.calls, self.runs()), (["implement"], 2))

    def test_broken_input_blocks_integration(self):
        self.implement()
        with patch.object(b, "run_acceptance_commands", return_value=([dict(
                argv=["x"], exit_code=1, duration_seconds=0)], False, "red")), patch.dict(os.environ, LOT3="1"):
            with self.assertRaisesRegex(RuntimeError, "no longer pass"):
                b.finish_task(self.repo, "ticket", "integrate")
        self.assertEqual(b.progress("ticket")["phase"], "failed")
        self.assertFalse(Path(self.repo, "answer").exists())

    def test_change_during_the_audit_is_checked_before_delivery(self):
        execute = b.execute.side_effect
        def change(agent, prompt, mode, *args, **kwargs):
            if "technical audit" in prompt:
                self.data.write_text("two")
            return execute(agent, prompt, mode, *args, **kwargs)
        with patch.object(b, "execute", side_effect=change):
            self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual((self.calls, self.runs()), (["research", "implement", "research"], 2))

    def test_relative_and_option_paths_are_inputs(self):
        self.sync(commands=[[sys.executable, "tool", "--data=../data.txt"]])
        policy = os.environ["ORCHESTRATOR_POLICY"]
        before = b.outside_key(self.repo, policy)
        self.data.write_text("two")
        self.assertNotEqual(before, b.outside_key(self.repo, policy))


@only_own_tests
class NaturalScope(test_lot2.Scope):
    """A15: a request without a path works inside the approved perimeter, and nowhere else."""

    def test_request_without_a_path(self):
        code, out, err = self.cli("Corrige l'arrondi des prix")
        self.assertEqual((code, out[0]["paths"]), (0, ["setup.cfg", "src/"]), err)

    def test_nothing_is_widened(self):
        for target, reason in (("lib.py", "Scope changed"), ("src/.env.local", "Protected"),
                               ("srcs/a.py", "Scope changed")):
            with self.subTest(target):
                self.target = target
                (Path(self.repo).parent / "db").unlink(missing_ok=True)
                original = b.execute.side_effect
                def fake(agent, prompt, mode, cwd, *args, **kwargs):
                    Path(cwd, "srcs").mkdir(exist_ok=True)
                    return original(agent, prompt, mode, cwd, *args, **kwargs)
                with patch.object(b, "execute", side_effect=fake):
                    code, _, err = self.cli("Corrige l'arrondi des prix")
                self.assertEqual(code, 3)
                self.assertIn(reason, err["reason"])

    def test_rules_below_an_open_folder_are_sent(self):
        Path(self.repo, "src/deep").mkdir(parents=True)
        Path(self.repo, "src/deep/AGENTS.md").write_text("deep rule")
        Path(self.repo, "python.md").write_text("python rule")
        b.git(self.repo, "add", ".")
        policy = json.dumps(dict(paths=["src/"], scoped_rules={"src/*.py": "python.md", "docs/*": "missing.md"}))
        text = validation.context(self.repo, policy, "sha")
        self.assertIn("deep rule", text)
        self.assertIn("python rule", text)


if __name__ == "__main__":
    unittest.main()
