"""Only a call that really started takes a place in the budget of the task."""
import sys
import threading
from unittest.mock import patch

from fixtures import LaunchCase, WorkflowCase
from src import controller as c, engine, process, routing, settings, store, workspace


class LaunchBudget(LaunchCase):
    """Only a launched process consumes a slot."""

    def test_a_call_starts_the_model_that_was_checked(self):
        offers = iter([("first", ""), ("other", "")])
        with patch.object(settings, "model_options", return_value=[("first", ""), ("other", "")]), patch.object(routing, "usable", side_effect=lambda *a: next(offers)), \
                patch.object(engine, "cli_command", side_effect=lambda agent, *a: [sys.executable, "-c", "print()"]) as command:
            self.ask()
        self.assertEqual([call.args[4] for call in command.call_args_list], [("first", "")])
        self.assertEqual(self.used(), 1)

    def test_refused_research_and_implementation_cost_nothing(self):
        self.gate["codex"] = "quota"
        for _ in range(5):
            self.assertIn("quota", self.ask()[1])
            self.assertIn("quota", self.write()[0])
        self.gate["codex"] = "ready"
        self.sync(capabilities={"codex": {"tool:absent-tool": {"required": True}}})
        self.assertIn("tool:absent-tool", self.write("other")[0])
        with store.open_db() as db:
            self.assertEqual(db.execute("SELECT name FROM sqlite_master WHERE name='agent_calls'").fetchall(), [])
        self.assertEqual(store.progress("other")["phase"], "quota_wait")
        self.assertEqual(self.used(), 0)

    def test_required_capability_is_checked_at_every_launch(self):
        self.sync(capabilities={"codex": {"tool:absent-tool": {"required": True}}})
        self.assertIn("tool:absent-tool", self.ask()[1])
        self.assertEqual(self.used(), 0)
        self.ask("claude")
        self.assertEqual(self.used(), 1)

    def test_a_cancelled_call_costs_nothing(self):
        event = threading.Event()
        event.set()
        self.assertIn("Cancelled", self.ask(cancel_event=event)[1])
        self.assertEqual(self.used(), 0)

    def test_failed_start_is_returned_but_a_started_call_is_not(self):
        with patch.object(process, "launch", side_effect=FileNotFoundError("codex")), self.assertRaises(OSError):
            self.ask()
        self.assertEqual(self.used(), 0)
        with patch.object(engine, "cli_command", return_value=[sys.executable, "-c", "raise SystemExit(1)"]):
            self.ask()
        self.assertEqual(self.used(), 1)

    def test_concurrent_calls_never_exceed_the_limit(self):
        refused = []
        def call():
            try:
                self.ask()
            except ValueError:
                refused.append(1)
        threads = [threading.Thread(target=call) for _ in range(7)]
        for step in ("start", "join"):
            for thread in threads:
                getattr(thread, step)()
        self.assertEqual((len(refused), self.used()), (3, 4))

    def test_budget_of_an_older_record_is_kept(self):
        store.reserve_agent_calls("ticket", ["codex"])
        with store.open_db() as db, db:
            db.execute("UPDATE task_agent_budgets SET agents_json='[\"claude\", \"codex\"]', calls_reserved=2")
        store.reserve_agent_calls("ticket", ["codex"])
        self.assertEqual((self.used(), len(store.used_slots("ticket")[1])), (3, 2))


class Cancelled(LaunchCase):
    """A cancellation that arrives after the reservation, but before the process, costs nothing."""

    def setUp(self):
        super().setUp()
        self.event = threading.Event()
        reserve = store.reserve_agent_calls
        def late(*args, **kwargs):
            reserve(*args, **kwargs)
            self.event.set()
        self.enterContext(patch.object(store, "reserve_agent_calls", side_effect=late))

    def records(self):
        with store.open_db() as db:
            return db.execute("SELECT name FROM sqlite_master WHERE name='agent_calls'").fetchall()

    def test_a_single_call(self):
        self.assertIn("Cancelled", self.ask(cancel_event=self.event)[1])
        self.assertEqual((self.used(), self.records()), (0, []))

    def test_implementation_resumes_as_if_never_asked(self):
        def implement():
            with workspace.developer_lock(self.repo):
                return engine.implement_locked(engine.Request(
                    self.repo, "codex", "write", self.repo, "ticket", "chat", self.policy["commands"], 60, cancel_event=self.event))
        for _ in range(4):  # Three identical failures would block the task.
            text, ok = implement()
            self.assertEqual((ok, "Cancelled before agent launch" in text), (False, True))
            self.event.clear()
        state = store.progress("ticket")
        self.assertEqual((state["phase"], state["authors"], self.records()), ("failed", [], []))
        self.assertEqual(self.used(), 0)

    def test_a_started_process_stays_counted(self):
        def reserve(task, agents):
            store._agent_budget(task, agents, reserve=True)
        with patch.object(engine, "cli_command", return_value=[sys.executable, "-c", "import time; time.sleep(30)"]), \
                patch.object(store, "reserve_agent_calls", reserve):
            def stop():
                self.event.set()
                process.stop_active_children()
            stopper = threading.Timer(2, stop)
            stopper.start()
            self.assertEqual(self.ask(cancel_event=self.event)[0], 130)
            stopper.join()
        self.assertEqual(self.used(), 1)


class BatchBudget(WorkflowCase):
    """A lot is not committed when the following ones can no longer be finished."""

    def test_audit_keeps_the_calls_of_the_next_batch(self):
        self.sync(batches=["one", "two"])
        self.answers = ["yes", "yes\n"]
        real = c.review
        def spend(task, *args):
            if store.progress(task).get("index", 0) == 0 and not getattr(self, "spent", False):
                self.spent = True
                store.reserve_agent_calls(task, ["claude"])
            return real(task, *args)
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6), patch.object(c, "review", side_effect=spend):
            with self.assertRaisesRegex(c.Blocked, "Raise max_task_calls to 7"):
                self.go()
        state = store.progress("ticket")
        self.assertEqual((state["phase"], self.calls), ("validated", ["research", "implement"]))
        self.assertEqual(process.git(self.repo, "rev-parse", "HEAD").strip(), self.base)
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 7):
            self.assertEqual(self.go()["index"], 1)
