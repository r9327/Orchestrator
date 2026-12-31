"""Quota signals seen in real streams: wording, long output, order and recheck dates."""
import json
import os
import sys
from unittest.mock import patch

from fixtures import RoutingCase, window
from src import cli_events, engine, quota_sources, routing as r, store


def limit_event(status="allowed", window="five_hour", **extra):
    return dict(type="rate_limit_event", rate_limit_info=dict(status=status, rateLimitType=window, **extra))


class Wording(RoutingCase):
    def test_real_refusals_are_named(self):
        for text, reason in (
                ("You've hit your usage limit. Upgrade to Pro or purchase more credits.", "quota"),
                ("You\u2019ve hit your limit \u00b7 resets 3pm", "quota"),
                ("You've reached your weekly Opus limit", "quota"), ("5-hour limit reached", "quota"),
                ("Session limit reached", "quota"), ("You've hit your rate limit", "rate_limit"),
                ("Credit balance is too low", "billing"), ("You have hit your spend limit", "billing"),
                ("Your plan allowance changed", "unrecognized_limit"), ("Segmentation fault", "cli")):
            with self.subTest(text):
                self.assertEqual(r.classify(text), reason)

    def test_only_the_cli_error_is_classified(self):
        chat = dict(type="item.completed", item=dict(type="agent_message", text="usage limit reached in app.py"))
        failed = dict(type="turn.failed", error=dict(message="stream closed"))
        output = "\n".join(map(json.dumps, (chat, failed)))
        self.assertEqual(r.observe("codex", 1, output), "cli")
        failed["error"]["message"] = "You've hit your usage limit."
        self.assertEqual(r.observe("codex", 1, "\n".join(map(json.dumps, (chat, failed)))), "quota")

    def test_undated_codex_refusal_is_lifted_by_the_account_reading(self):
        with patch.object(r.time, "time", return_value=100):
            r.observe("codex", 1, '{"type":"turn.failed","error":{"message":"You\'ve hit your usage limit."}}')
        rows, verified = quota_sources.codex_snapshot(
            dict(ordinaryUsageAllowed=True, rateLimits=dict(
                primary=dict(usedPercent=1), secondary=None, credits=dict(hasCredits=False, unlimited=False))), 500)
        self.read.return_value = ("account", rows, verified)
        self.assertEqual(self.choose(500)["availability"]["codex"], "ready")

    def test_unknown_types_block_without_a_billing_claim(self):
        bucket = dict(rateLimitReachedType="future_kind", primary=dict(usedPercent=1))
        rows, _ = quota_sources.codex_snapshot(dict(ordinaryUsageAllowed=True, rateLimits=bucket), 100)
        r.quota_state.save("codex", rows, account="account")
        r.quota_state.save("claude", quota_sources.events("claude", [limit_event("paused")], 100))
        self.assertEqual(self.choose()["availability"], dict.fromkeys(r.AGENTS, "unrecognized_limit"))
        paid = quota_sources.codex_bucket("codex", dict(rateLimitReachedType="workspace_owner_credits_depleted"), 1, "x")
        self.assertEqual([row["window"] for row in paid], ["billing-spend"])
        bucket["rateLimitReachedType"] = None
        rows, _ = quota_sources.codex_snapshot(dict(ordinaryUsageAllowed=True, rateLimits=bucket), 110)
        r.quota_state.save("codex", rows, account="account")
        self.assertEqual(self.choose(111)["availability"]["codex"], "ready")


class LongOutput(RoutingCase):
    def run_cli(self, script, timeout=60):
        argv = [sys.executable, "-c", "import json, sys, time\ndef out(**e): print(json.dumps(e), flush=True)\n" + script]
        with patch.object(engine, "cli_command", return_value=argv), patch.object(engine, "session_command", return_value=argv), \
                patch.object(r, "check", return_value=("ready", None)):
            result = engine.execute("claude", "x", "implement", self.root, timeout, task_id="long", checkpoint={},
                               defer_store=True)
        return result, store.progress("long")

    def test_quota_and_session_survive_a_long_answer(self):
        script = ("out(type='system', subtype='init', session_id='abc')\n"
                  "out(type='rate_limit_event', rate_limit_info=dict(status='allowed_warning', "
                  "rateLimitType='seven_day', utilization=0.95))\n"
                  "print('{broken')\n"
                  "for i in range(50): out(type='assistant', text='x' * 65536)\n")
        (code, _, _, usage, _), state = self.run_cli(
            script + "out(type='result', subtype='success', result='ok', usage=dict(input_tokens=3))")
        self.assertEqual((code, usage, state["session"]), (0, {"input_tokens": 3}, "abc"))
        self.assertEqual(r.quota_state.read("claude")[0]["used"], 95)
        (code, _, expired, _, _), state = self.run_cli(script.replace("abc", "cut") + "time.sleep(60)", timeout=4)
        self.assertEqual((code, expired, state["session"]), (124, True, "cut"))

    def test_memory_stays_bounded_and_split_lines_are_joined(self):
        stream = cli_events.EventStream(max_bytes=1000)
        for number in range(500):
            stream.feed(json.dumps(limit_event(window="w%d" % number)).encode() + b"\n")
        stream.feed(b'{"type":"thread.st')
        stream.feed(b'arted","thread_id":"t"}\n{"type":"big","x":"' + b"y" * 5000)
        stream.feed(b'"}\n{"type":"turn.completed"}')
        events = stream.events()
        self.assertLessEqual(len(events), 64 + 1000 // 40)
        self.assertEqual([event["type"] for event in events[-2:]], ["thread.started", "turn.completed"])


class Order(RoutingCase):
    def stream(self, *events, start=100, end=200, agent="claude", code=0):
        with patch.object(r.time, "time", return_value=end):
            r.observe(agent, code, "\n".join(map(json.dumps, events)), started=start)

    def state(self, window="five_hour"):
        return next(row["status"] for row in r.quota_state.read("claude") if row["window"] == window)

    def test_last_explicit_signal_of_a_stream_wins(self):
        refused, allowed = limit_event("rejected", resetsAt=900), limit_event("allowed", resetsAt=900)
        self.stream(refused, allowed, limit_event(None))
        self.assertEqual(self.state(), "allowed")
        self.stream(allowed, refused, start=210, end=220)
        self.assertEqual(self.state(), "rejected")
        self.stream(limit_event("allowed", "seven_day"), start=230, end=240)
        self.assertEqual(self.state(), "rejected")

    def test_paid_usage_is_not_lifted_within_a_stream(self):
        self.stream(limit_event(overageEnabled=True), limit_event(overageEnabled=False))
        self.assertEqual(self.state("billing"), "rejected")

    def test_refusal_wins_between_overlapping_streams(self):
        for first, second in (("rejected", "allowed"), ("allowed", "rejected")):
            with self.subTest(first):
                os.path.exists(store.USAGE_DB) and os.remove(store.USAGE_DB)
                self.stream(limit_event(first, resetsAt=900), start=100, end=200)
                self.stream(limit_event(second, resetsAt=900), start=150, end=250)
                self.assertEqual(self.state(), "rejected")

    def test_event_date_settles_the_order_when_present(self):
        self.stream(limit_event("rejected", resetsAt=900), start=100, end=200)
        self.stream(dict(limit_event("allowed", resetsAt=900), written_at="1970-01-01T00:04:00Z"), start=150, end=250)
        self.assertEqual(self.state(), "allowed")

    def test_real_claude_event_gives_each_window_counter(self):
        # Shape recorded with Claude Code 2.1.358.
        info = dict(resetsAt=900, overageStatus="rejected", overageDisabledReason="org_level_disabled",
                    isUsingOverage=False, unifiedWindows=dict(
                        five_hour=dict(utilization=0.17, resetsAt=900, status="allowed"),
                        seven_day=dict(utilization=0.03, resetsAt=9000, status="allowed")))
        rows = quota_sources.events("claude", [limit_event(**info)], 100)
        self.assertEqual({row["window"]: (row["status"], row["used"], row["reset"]) for row in rows}, {
            "seven_day": ("allowed", 3, 9000), "five_hour": ("allowed", 17, 900)})
        for name, saved, blocked in (("five_hour", "five_hour", "rejected"), ("seven_day", "unrecognized", "paused")):
            counters = dict(info["unifiedWindows"], **{name: dict(utilization=0.5, resetsAt=900, status=blocked)})
            rows = quota_sources.events("claude", [limit_event(**dict(info, unifiedWindows=counters))], 100)
            self.assertIn((saved, "rejected"), [(row["window"], row["status"]) for row in rows])
        paid = quota_sources.events("claude", [limit_event(**dict(info, isUsingOverage=True))], 100)
        self.assertIn(("billing", "rejected"), [(row["window"], row["status"]) for row in paid])


class Quotas(RoutingCase):
    def claude(self, now):
        with patch.object(r.time, "time", return_value=now):
            return r.check("claude")

    def test_a_newer_refusal_survives_what_lifts_the_older_one(self):
        r.quota_state.save("claude", [window("seven_day", status="rejected", reset=200)])
        rows = r.quota_state.read("claude")
        r.quota_state.save("claude", [window("seven_day", status="rejected", reset=900, seen=300)])
        self.assertFalse(r.quota_state.forget("claude", rows))
        self.assertEqual(self.claude(301)[0], "quota")

    def event(self, now, status, used, reset=600):
        info = dict(status=status, rateLimitType="seven_day", utilization=used, resetsAt=reset)
        with patch.object(r.time, "time", return_value=now):
            r.observe("claude", 0, json.dumps(dict(type="rate_limit_event", rate_limit_info=info)))

    def test_full_counter_never_authorizes_a_call_before_reset(self):
        self.event(100, "allowed", 0)
        self.assertEqual(self.claude(101), ("ready", None))
        self.event(110, "allowed_warning", 0.97)
        self.assertEqual(self.claude(111), ("ready", None))
        self.event(120, "allowed", 1)
        self.assertEqual(self.claude(121), ("quota", 630))
        self.assertEqual(self.claude(599), ("quota", 630))
        self.assertEqual(self.claude(601), ("quota", 630))
        self.event(610, "allowed_warning", 1, 900)
        self.assertEqual(self.claude(611), ("quota", 930))
        self.event(620, "allowed", 0.2, 900)
        self.assertEqual(self.claude(621), ("ready", None))
        self.event(630, "allowed", None, 900)
        self.assertEqual(self.claude(631), ("ready", None))

    def test_unreadable_codex_billing_blocks_until_a_reading_succeeds(self):
        self.read.side_effect = r.quota_sources.NativeReadError("timeout")
        roles = self.choose(101)
        self.assertEqual((roles["availability"]["codex"], roles["mode"]), ("unverified", "blocked"))
        with patch.object(r.time, "time", return_value=102):
            self.assertEqual(r.check("codex"), ("unverified", None))
        self.read.side_effect = None
        self.assertEqual(self.choose(110)["availability"]["codex"], "unverified")
        self.assertEqual(self.choose(132)["availability"]["codex"], "ready")
