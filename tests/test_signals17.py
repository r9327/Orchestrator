"""Quota signals seen in real streams: wording, long output, order and recheck dates."""
import json
import unittest
from unittest.mock import patch

from src import agent_orchestrator as b
from src import quota_sources, routing as r
import test_routing


def limit_event(status="allowed", window="five_hour", **extra):
    return dict(type="rate_limit_event", rate_limit_info=dict(status=status, rateLimitType=window, **extra))


class Wording(unittest.TestCase):
    setUp = test_routing.RoutingTests.setUp
    choose = test_routing.RoutingTests.choose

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
            dict(ordinaryUsageAllowed=True, rateLimits=dict(primary=dict(usedPercent=1), secondary=None)), 500)
        self.read.return_value = (None, rows, verified)
        self.assertEqual(self.choose(500)["availability"]["codex"], "ready")

    def test_unknown_types_block_without_a_billing_claim(self):
        bucket = dict(rateLimitReachedType="future_kind", primary=dict(usedPercent=1))
        rows, _ = quota_sources.codex_snapshot(dict(ordinaryUsageAllowed=True, rateLimits=bucket), 100)
        r.quota_state.save("codex", rows)
        r.quota_state.save("claude", quota_sources.events("claude", [limit_event("paused")], 100))
        self.assertEqual(self.choose()["availability"], dict.fromkeys(r.AGENTS, "unrecognized_limit"))
        paid = quota_sources.codex_bucket("codex", dict(rateLimitReachedType="workspace_owner_credits_depleted"), 1, "x")
        self.assertEqual([row["window"] for row in paid], ["billing-spend"])
        bucket["rateLimitReachedType"] = None
        rows, _ = quota_sources.codex_snapshot(dict(ordinaryUsageAllowed=True, rateLimits=bucket), 110)
        r.quota_state.save("codex", rows)
        self.assertEqual(self.choose(111)["availability"]["codex"], "ready")
