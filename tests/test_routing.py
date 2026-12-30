import os
import tempfile
import unittest
from unittest.mock import patch

from src import process, routing as r, settings, store


def window(name, *, status="allowed", used=None, reset=None, seen=100, model=None):
    return dict(group="subscription", window=name, status=status, used=used, reset=reset,
                observed=seen, model=model, source="fixture")


# What a real account reading reports when no paid credit can be used.
NO_CREDITS = window("billing-credits")


class RoutingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        process.git(self.root, "init", "-q")
        self.enterContext(patch.object(store, "USAGE_DB", os.path.join(self.root, "usage.db")))
        self.read = self.enterContext(patch.object(r.quota_sources, "read_codex", return_value=("account", [NO_CREDITS], ())))
        self.auth = r.preflight
        self.probe = self.enterContext(patch.object(r, "preflight", return_value="ready"))

    def choose(self, now=101, authors=()):
        self.roles = r.choose(getattr(self, "roles", {}).get("last_worker"), now, authors=authors)
        return self.roles

    def test_batch_boundaries_and_continuity(self):
        self.assertEqual(self.choose()["worker"], "claude")
        r.quota_state.save("claude", [window("week", status="rejected", reset=150)])
        self.assertEqual(self.choose(103)["mode"], "blocked")
        self.assertEqual(self.choose(105, ["codex"])["mode"], "blocked")
        r.quota_state.save("claude", [window("week", used=25, reset=750, seen=106)])
        self.assertEqual(self.choose(107, ["codex"])["worker"], "codex")
        self.assertEqual(self.choose(108)["reason"], "continuity")
        self.read.assert_called_once()

    def test_an_account_that_codex_does_not_name_allows_nothing(self):
        """Its credits are off, but nothing ties this answer to the account that will work."""
        self.read.return_value = (None, [NO_CREDITS], ())
        self.assertEqual(self.choose()["availability"]["codex"], "unverified")
        self.read.return_value = ("account", [NO_CREDITS], ())
        self.assertEqual(self.choose(101 + r.RESET_PROBE_SECONDS)["availability"]["codex"], "ready")

    def test_a_review_needs_only_a_ready_provider_that_wrote_nothing(self):
        def review(*authors):
            roles = r.choose("claude", 101, authors=authors, reviewing=True)
            return roles["lead"], roles["mode"], roles["retry_at"]
        r.quota_state.save("claude", [window("week", status="rejected", reset=150)])
        self.assertEqual(review("claude"), ("codex", "pair", None))  # The author itself is not asked again.
        self.assertEqual(review("codex"), (None, "blocked", 150 + r.RESET_PROBE_SECONDS))
        self.assertEqual(review("claude", "codex"), (None, "blocked", None))
        r.quota_state.save("codex", [window("week", status="rejected", reset=140)])
        self.assertEqual(review("claude"), (None, "blocked", 140))

    def test_latest_applicable_reset_and_unverified_expiry(self):
        r.quota_state.save("codex", [window("five_hour", status="rejected", reset=110),
                                    window("week", status="rejected", reset=140)])
        self.assertEqual(self.choose(103)["retry_at"], 140)
        r.quota_state.save("codex", [window("five_hour", used=0, reset=500, seen=111)])
        self.assertEqual(self.choose(112)["availability"]["codex"], "quota")
        self.assertEqual(self.choose(141)["mode"], "blocked")
        self.assertEqual(self.choose(142)["retry_at"], 141 + r.RESET_PROBE_SECONDS)
        r.quota_state.save("codex", [window("week", used=0, reset=750, seen=143)])
        self.assertEqual(self.choose(144)["mode"], "pair")

    def test_warning_changes_preference_but_keeps_independent_reviewer(self):
        with patch.object(r.time, "time", return_value=100):
            r.observe("claude", 0, '{"type":"rate_limit_event","rate_limit_info":'
                      '{"status":"allowed_warning","rateLimitType":"seven_day","utilization":0.97,"resetsAt":300}}')
        roles = self.choose()
        self.assertEqual((roles["mode"], roles["worker"], roles["lead"]), ("pair", "codex", "claude"))
        self.assertEqual(roles["reason"], "quota_headroom")
        self.assertEqual(r.status(101)["claude"]["windows"][0]["used"], 97)
        self.assertEqual(r.status(401)["claude"]["state"], "STALE")
        self.assertEqual(self.choose(401)["availability"]["claude"], "ready")

    def test_model_scope_uses_approved_role_models(self):
        r.quota_state.save("claude", [window("seven_day_opus", status="rejected", reset=150, model="opus")])
        def model(agent, _profile, mode):
            return "sonnet" if mode == "implement" else "claude-opus-4-7"
        with patch.object(settings, "agent_model", side_effect=model):
            roles = self.choose()
        self.assertEqual(roles["availability"]["claude"], "quota")
        self.assertEqual((roles["worker"], roles["lead"]), ("claude", "codex"))

    def test_technical_failure_does_not_replace_quota(self):
        r.record("codex", "quota", 150, now=100)
        r.record("codex", "network", now=101)
        self.assertEqual(self.choose(102)["availability"]["codex"], "network")
        r.record("codex", "ready", now=103)
        self.assertEqual(self.choose(104)["availability"]["codex"], "quota")
        self.assertEqual(self.choose(151)["availability"]["codex"], "quota")

    def test_affirmative_native_billing_denial_survives_refresh_cooldown(self):
        self.read.side_effect = r.quota_sources.NativeReadError("billing", reason="billing")
        self.assertEqual(self.choose()["availability"]["codex"], "billing")
        self.assertEqual(self.choose(102)["availability"]["codex"], "billing")
        with patch.object(r.time, "time", return_value=103):
            self.assertEqual(r.check("codex"), ("billing", None))
        self.read.assert_called_once()
        self.read.side_effect = r.quota_sources.NativeReadError("timeout")
        self.assertEqual(self.choose(500)["availability"]["codex"], "billing")
        with patch.object(r.time, "time", return_value=501):
            self.assertEqual(r.check("codex"), ("billing", None))
        self.read.side_effect = None
        self.assertEqual(self.choose(900)["availability"]["codex"], "ready")

    def test_observed_extra_usage_is_never_an_eligible_route(self):
        r.quota_state.save("claude", [window("billing", status="rejected")])
        r.quota_state.save("codex", [window("billing-credits", status="rejected")])
        roles = self.choose()
        self.assertEqual(roles["mode"], "blocked")
        self.assertEqual(roles["availability"], {"codex": "billing", "claude": "billing"})
        self.assertIsNone(roles["retry_at"])

    def test_unknown_and_zero_are_distinct(self):
        r.quota_state.save("codex", [window("primary", used=0), window("secondary", status="unknown")])
        result = r.status(101)
        self.assertEqual(result["claude"]["state"], "UNKNOWN")
        self.assertEqual([w["remaining"] for w in result["codex"]["windows"]], [100, None])
        self.assertEqual([w["freshness"] for w in r.status(99)["codex"]["windows"]], ["STALE", "STALE"])

    def test_subscription_preflight(self):
        for message, reason in (("token could not be refreshed", "auth"), ("connection reset", "network"),
                                ("quota exceeded", "quota"), ("rate_limit_error", "rate_limit")):
            self.assertEqual(r.classify(message), reason)
        with patch.dict(os.environ, {}, clear=True), patch.object(settings, "agent_binary", return_value="cli"), \
                patch.object(process, "run_local") as run:
            self.assertEqual(self.auth("codex"), "billing")
            os.environ["ORCHESTRATOR_CODEX_EXTRA_USAGE_DISABLED"] = "1"
            run.return_value = (0, "Logged in using ChatGPT", "")
            self.assertEqual(self.auth("codex"), "ready")
            with patch.dict(os.environ, OPENAI_API_KEY="fixture"):
                self.assertEqual(self.auth("codex"), "billing")
            run.return_value = (0, '{"loggedIn":true,"authMethod":"apiKey"}', "")
            self.assertEqual(self.auth("claude"), "billing")
            os.environ["ORCHESTRATOR_CLAUDE_EXTRA_USAGE_DISABLED"] = "1"
            self.assertEqual(self.auth("claude"), "auth")
            run.return_value = (0, '{"loggedIn":true,"authMethod":"claude.ai","subscriptionType":"max"}', "")
            self.assertEqual(self.auth("claude"), "ready")

    def test_codex_counters_without_a_credit_answer_do_not_authorize(self):
        """A03: included usage and paid credits look the same without an explicit answer."""
        def answer(**bucket):
            payload = dict(ordinaryUsageAllowed=True, rateLimits=dict(
                primary=dict(usedPercent=10), secondary=dict(usedPercent=20), **bucket))
            return ("account", *r.quota_sources.codex_snapshot(payload, now))
        off = dict(hasCredits=False, unlimited=False)
        for now, bucket, expected in (
                (1000, {}, "billing_unverified"), (2000, dict(spendControlReached=False), "billing_unverified"),
                (3000, dict(credits=dict(hasCredits=False)), "billing_unverified"), (4000, dict(credits=off), "ready"),
                (5000, {}, "billing_unverified"), (6000, dict(credits=dict(off, hasCredits=True)), "billing"),
                (7000, dict(credits=off, spendControlReached=True), "billing")):
            with self.subTest(bucket=bucket, now=now), patch.object(r.time, "time", return_value=now):
                self.read.return_value = answer(**bucket)
                self.assertEqual(r.check("codex", "gpt-6.2-sol")[0], expected)

    def test_full_claude_window_permits_one_call_after_its_reset(self):
        """No reading can confirm a Claude reset. A window seen full before its reset permits a call after it,
        and one seen full after it still needs a check."""
        def full(seen, reset):
            info = dict(status="allowed", rateLimitType="five_hour", utilization=1, resetsAt=reset)
            r.quota_state.save("claude", r.quota_sources.claude_event(info, seen))
        full(100, 200)
        state = lambda now: r.judge_windows("claude", "sonnet", now, r.quota_state.read("claude"))[:2]
        self.assertEqual([state(now) for now in (150, 201, 229, 230)], [("quota", 230)] * 3 + [("ready", None)])
        self.assertEqual([r.unverified("claude", now) for now in (150, 201, 230)], [[], [], []])
        full(231, 200)
        self.assertEqual((state(5000), r.unverified("claude", 5000)), (("quota", None), ["claude:five_hour"]))
        self.assertEqual(r.confirm("claude:five_hour", 5001), [])
        self.assertEqual(state(5002)[0], "ready")
        r.quota_state.save("claude", [window("five_hour", status="rejected", reset=5100, seen=5010)])
        r.quota_state.save("claude", [window("five_hour", used=2, reset=9000, seen=5110)])
        self.assertEqual(state(5111)[0], "ready")
        r.quota_state.save("claude", [window("five_hour", status="rejected", used=100, reset=9000, seen=5120)])
        self.assertEqual(state(5121)[0], "quota")
