"""A quota never waits for a person: each refusal is tested again alone, and only a paid usage stops the work."""
import json
import os
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fixtures import NO_CREDITS, RoutingCase, window, WorkflowCase
from src import controller as c, engine, quota_state, routing as r, settings, store

HOUR = r.RETRY_SECONDS


def limit(**info):
    return json.dumps(dict(type="rate_limit_event", rate_limit_info=dict(dict(rateLimitType="five_hour"), **info)))


class Retries(RoutingCase):
    def claude(self, now, model=None):
        with patch.object(r.time, "time", return_value=now):
            return r.check("claude", model)

    def observe(self, now, code, output, agent="claude", started=None):
        with patch.object(r.time, "time", return_value=now):
            return r.observe(agent, code, output, started=started)

    def test_a_dated_refusal_permits_calls_after_its_reset_and_nothing_before(self):
        self.observe(100, 1, limit(status="rejected", resetsAt=200))
        self.assertEqual([self.claude(now) for now in (199, 229, 230)], [("quota", 230)] * 2 + [("ready", None)])
        self.assertIsNone(r.take_turn("claude", now=230))  # Nothing to reserve: each task goes on, as before.
        self.observe(231, 1, limit(status="rejected", resetsAt=200))  # Refused again after its own reset.
        self.assertEqual(self.claude(232), ("quota", 231 + HOUR))

    def test_every_refusal_without_a_usable_date_is_tested_one_hour_later(self):
        for output, reason in ((limit(status="rejected"), "quota"), (limit(status="rejected", rateLimitType=None), "quota"),
                               (limit(status="a_new_status", resetsAt=90000), "unrecognized_limit"),
                               ("quota exceeded", "quota"), ("rate_limit_error", "rate_limit"),
                               ("the plan limit of tomorrow", "unrecognized_limit")):
            with self.subTest(output):
                self.observe(1000, 1, output)
                self.assertEqual(self.claude(1001)[0], reason)
                self.assertEqual(self.choose(1001)["retry_at"], 1000 + HOUR)
                self.assertEqual(self.claude(1000 + HOUR), ("ready", None))
                self.assertEqual([r.take_turn("claude", now=1000 + HOUR), r.take_turn("claude", now=1001 + HOUR)], [True, False])
                self.assertEqual(self.choose(1002 + HOUR)["retry_at"], 1000 + 2 * HOUR)
                self.observe(1010 + HOUR, 0, '{"type":"result","subtype":"success"}', started=1001 + HOUR)
                self.assertEqual(self.claude(1011 + HOUR), ("ready", None))
                self.assertIsNone(r.take_turn("claude", now=1012 + HOUR))

    def test_a_limit_read_in_the_text_of_codex_is_spaced_too(self):
        self.observe(1000, 1, "rate_limit_error", agent="codex")
        self.assertEqual(self.choose(1400)["retry_at"], 1000 + HOUR)
        self.assertEqual(self.choose(1000 + HOUR)["availability"]["codex"], "ready")
        self.assertEqual([r.take_turn("codex", now=1000 + HOUR) for _ in range(2)], [True, False])

    def test_only_one_program_tests_a_refusal(self):
        self.observe(1000, 1, limit(status="rejected"))
        self.assertFalse(r.take_turn("claude", now=1001))
        with ThreadPoolExecutor(max_workers=8) as pool:
            turns = list(pool.map(lambda _: r.take_turn("claude", now=1000 + HOUR), range(16)))
        self.assertEqual(turns.count(True), 1)

    def test_only_a_call_started_after_the_refusal_lifts_it(self):
        self.observe(1000, 1, limit(status="rejected"))
        self.observe(1100, 0, '{"type":"result","subtype":"success"}', started=900)
        self.assertEqual(self.claude(1101)[0], "quota")

    def test_a_refusal_of_one_model_does_not_reserve_the_calls_of_another(self):
        r.quota_state.save("claude", [window("seven_day_opus", status="rejected", model="opus")])
        self.assertIsNone(r.take_turn("claude", "sonnet", 101))
        self.assertFalse(r.take_turn("claude", "opus", 101))

    def test_what_older_versions_left_waiting_for_a_confirmation_is_tested_again(self):
        for row in (dict(window("five_hour", status="rejected", reset=200), source="claude_event"),
                    window("seven_day", status="rejected", reset=90), window("unrecognized", status="rejected"),
                    window("five_hour", used=100, reset=90), window("unscoped", status="rejected")):
            with self.subTest(row["window"], source=row["source"]):
                r.quota_state.save("claude", [row])
                self.assertEqual(self.claude(100 + HOUR), ("ready", None))
                quota_state.forget("claude", quota_state.read("claude"))

    def test_a_clock_corrected_backwards_does_not_block_for_long(self):
        self.observe(9_000_000, 1, limit(status="rejected"))
        self.assertEqual(self.claude(1000), ("ready", None))
        self.assertTrue(r.take_turn("claude", now=1000))

    def test_the_status_says_when_and_asks_nothing(self):
        self.observe(1000, 1, limit(status="rejected"))
        [row] = r.status(1001)["claude"]["windows"]
        self.assertEqual(row["retry_at"], r._local_time(1000 + HOUR))
        self.assertNotIn("needs_confirmation", row)

    def test_a_paid_usage_stops_until_the_next_launch_and_no_longer(self):
        paid = (limit(status="allowed", isUsingOverage=True), limit(status="allowed", overageEnabled=True),
                json.dumps(dict(type="result", subtype="error", is_error=True, result="Credit balance is too low")))
        for output in paid:
            with self.subTest(output):
                self.observe(1000, 1, output)
                for now in (1001, 1000 + 30 * HOUR):
                    self.assertEqual(self.claude(now), ("billing", None))
                r.forget_billing()
                self.assertEqual(self.claude(1002), ("ready", None))
                self.observe(1003, 1, output)  # Not corrected: the first event stops it again.
                self.assertEqual(self.claude(1004), ("billing", None))
                r.forget_billing()

    def test_an_unknown_kind_of_window_is_tested_every_hour_whatever_its_date(self):
        self.observe(1000, 1, limit(status="rejected", rateLimitType="future_window_type", resetsAt=1000 + 170 * HOUR))
        self.assertEqual(self.claude(1001), ("quota", 1000 + HOUR))
        self.assertEqual(self.claude(1000 + HOUR), ("ready", None))
        self.assertTrue(r.take_turn("claude", now=1000 + HOUR))

    def test_a_test_longer_than_the_interval_stays_alone_and_still_lifts_the_refusal(self):
        with patch.object(r, "RETRY_SECONDS", 2):
            for output in (limit(status="rejected"), "rate_limit_error"):
                self.observe(time.time() - 3, 1, output)
            started = time.time()
            self.assertTrue(r.take_turn("claude"))
            with r.hold_turn("claude"):
                time.sleep(3)
                self.assertFalse(r.take_turn("claude"))
                self.assertEqual(r.check("claude")[0], "rate_limit")
            r.observe("claude", 0, '{"type":"result","subtype":"success"}', started=time.time())
            self.assertGreater(time.time() - started, 2)
            self.assertIsNone(r.take_turn("claude"))

    def test_a_newer_refusal_does_not_end_the_reservation_of_a_running_test(self):
        with patch.object(r, "RETRY_SECONDS", 2):
            self.observe(time.time() - 3, 1, limit(status="rejected", rateLimitType="seven_day_opus"))
            started = time.time()
            self.assertTrue(r.take_turn("claude", "opus"))
            with r.hold_turn("claude", "opus"):
                time.sleep(.5)
                self.observe(time.time(), 1, limit(status="rejected", rateLimitType="seven_day_opus"))  # Seen by another call.
                time.sleep(3)
                self.assertFalse(r.take_turn("claude", "opus"))
            [row] = quota_state.read("claude")
            self.assertTrue(started + .4 < row["observed"] < started + 2)  # Its own date, which this test does not lift.
            r.observe("claude", 0, '{"type":"result","subtype":"success"}', started=started, model="opus")
            self.assertEqual(len(quota_state.read("claude")), 1)

    def test_a_payment_refusal_of_the_previous_version_leaves_nothing_after_a_new_launch(self):
        r.record("claude", "billing", now=1000)  # It saved both, at the same instant.
        r.quota_state.save("claude", [r._rejection(1000)])
        r.forget_billing()
        self.assertEqual(self.claude(1002), ("ready", None))
        self.assertIsNone(r.take_turn("claude", now=1002))
        r.quota_state.save("claude", [r._rejection(1000)])
        r.record("claude", "billing", now=1100)  # A later attempt dated only this one again.
        r.forget_billing()
        self.assertEqual(self.claude(1102), ("ready", None))
        r.record("claude", "billing", now=1000)
        r.quota_state.save("claude", [r._rejection(1100)])  # A real quota refusal, seen later.
        r.forget_billing()
        self.assertEqual(self.claude(1102)[0], "quota")

    def test_a_new_launch_reads_the_codex_account_at_once_after_a_payment_refusal(self):
        self.read.return_value = ("account", [window("billing-credits", status="rejected")], ())
        self.assertEqual(self.choose(101)["availability"]["codex"], "billing")
        self.read.return_value = ("account", [dict(NO_CREDITS, observed=103)], ())
        self.assertEqual(self.choose(102)["availability"]["codex"], "billing")
        r.forget_billing()
        self.assertEqual(self.choose(103)["availability"]["codex"], "ready")
        self.assertEqual(self.read.call_count, 2)
        r.forget_billing()  # Nothing to forget: the cadence of the readings is kept.
        self.choose(104)
        self.assertEqual(self.read.call_count, 2)


class Calls(RoutingCase):
    """The real launch path. Only the program of the provider is simulated."""
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, ORCHESTRATOR_POLICY="{}"))
        self.enterContext(patch.object(engine, "cli_command", return_value=["cli"]))
        self.enterContext(patch.object(settings, "agent_binary", return_value="cli"))
        self.enterContext(patch.object(engine.capabilities, "missing", return_value={}))

    def call(self, output, code=1):
        with patch.object(engine, "run_cli", return_value=(code, output, False, None)) as run:
            result = engine.execute("claude", "x", "research", self.root, 10, task_id="ticket", reserve=True)
        return result[0], run.call_count, store.used_slots("ticket")[0]

    def test_a_refused_test_costs_no_call_of_the_budget_and_the_next_one_waits(self):
        now = time.time()
        with patch.object(r.time, "time", return_value=now - HOUR):
            r.record("claude", "quota")
        self.assertEqual(self.call(limit(status="rejected")), (1, 1, 0))
        [details] = store.select("agent_calls", "SELECT details_json FROM agent_calls")
        self.assertTrue(json.loads(details[0])["released"])  # The count of a real trial needs it.
        self.assertEqual(self.call("never launched"), (126, 0, 0))

    def test_a_refused_test_that_worked_is_paid(self):
        with patch.object(r.time, "time", return_value=time.time() - HOUR):
            r.record("claude", "quota")
        edit = dict(type="assistant", message=dict(id="1", content=[dict(type="tool_use", id="a", name="Edit", input={})]))
        def run(agent, argv, cwd, timeout, model, effort, stream, cancel):
            stream.feed((json.dumps(edit) + "\n" + limit(status="rejected") + "\n").encode())
            return 1, "", False, None
        with patch.object(engine, "run_cli", side_effect=run):
            code, *_ = engine.execute("claude", "x", "implement", self.root, 10, task_id="ticket", reserve=True)
        self.assertEqual((code, store.used_slots("ticket")[0]), (1, 1))

    def test_a_first_refusal_is_paid_and_an_accepted_test_ends_it(self):
        self.assertEqual(self.call(limit(status="rejected")), (1, 1, 1))
        with store.open_db() as db, db:
            db.execute("UPDATE quota_windows SET observed=observed-?", (HOUR,))
        self.assertEqual(self.call('{"type":"result","subtype":"success","result":"ok"}', 0), (0, 1, 2))
        self.assertEqual(quota_state.read("claude"), [])


class Tasks(WorkflowCase):
    """Whole tasks, with a clock that only the sleeps move."""
    def setUp(self):
        super().setUp()
        del self.policy["quota_wait_seconds"]  # The default is what a normal user gets.
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        self.now, self.slept = time.time(), 0
        for module in (c, r):
            clock = self.enterContext(patch.object(module, "time", wraps=time))
            clock.time.side_effect = clock.monotonic.side_effect = lambda: self.now
            clock.sleep.side_effect = self.sleep

    def sleep(self, delay):
        self.now += delay
        self.slept += delay

    def test_a_refusal_without_a_date_ends_without_anybody(self):
        self.answers = ["quota", "yes"]
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertAlmostEqual(self.slept, HOUR, delta=1)

    def test_a_stopped_wait_resumes_with_the_same_date(self):
        self.answers = ["quota", "yes"]
        wait = self.sleep
        def stop(delay):
            wait(delay)
            if self.slept >= 1200:
                raise KeyboardInterrupt
        c.time.sleep.side_effect = stop
        with self.assertRaises(KeyboardInterrupt):
            self.go()
        self.assertEqual(self.calls, ["research", "implement"])
        c.time.sleep.side_effect = wait
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertAlmostEqual(self.slept, HOUR, delta=1)
        self.assertEqual(self.calls, ["research", "implement", "implement", "research"])

    def test_a_paid_usage_stops_at_once_and_a_new_launch_is_enough(self):
        r.quota_state.save("claude", [window("billing", status="rejected", seen=self.now)])
        with patch.object(r, "forget_billing"), self.assertRaisesRegex(c.Blocked, "claude reported paid usage.*launch the same task again"):
            self.go()
        self.assertEqual((self.calls, self.slept), ([], 0))
        self.assertEqual(self.go()["delivery"], "COMMITTED")

    def test_a_key_that_could_pay_is_named_and_never_shown(self):
        with patch.dict(os.environ, ANTHROPIC_API_KEY="sk-private"), patch.object(r, "preflight", side_effect=lambda agent: (
                "billing" if agent == "claude" else "ready")), self.assertRaises(c.Blocked) as stopped:
            self.go()
        self.assertIn("ANTHROPIC_API_KEY", str(stopped.exception))
        self.assertNotIn("sk-private", str(stopped.exception))
        self.assertEqual(self.go()["delivery"], "COMMITTED")  # The variable is gone: nothing else to do.


class NoQuestion(unittest.TestCase):
    def test_no_source_script_launcher_or_active_guide_asks_for_a_confirmation(self):
        root = Path(__file__).resolve().parents[1]
        files = [root / "Orchestrator.ps1", root / "README.md", root / "AGENTS.md", *(root / "docs").glob("*.md"),
                 *(root / "src").rglob("*.py"), *(path for path in (root / "scripts").iterdir() if path.is_file())]
        for path in files:
            text = path.read_text(encoding="utf-8")
            for word in ("EXTRA_USAGE_DISABLED", "confirm-quota", "confirm_quota", "ConfirmQuota", "needs_confirmation", "Read-Host", "input("):
                self.assertNotIn(word, text, path.name)


if __name__ == "__main__":
    unittest.main()
