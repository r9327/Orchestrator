import os
import tempfile
import unittest
from unittest.mock import patch

from src import routing as r


class RoutingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        r.bridge.git(self.root, "init", "-q")
        self.enterContext(patch.object(r.bridge, "USAGE_DB", os.path.join(self.root, "usage.db")))

    def test_batch_boundaries(self):
        with patch.object(r, "preflight", return_value="ready") as probe:
            def choose(t, review=False):
                return r.choose(self.root, "task", review, t)
            self.assertEqual(choose(1)["worker"], "claude")
            with r.bridge.developer_lock(self.root), self.assertRaises(RuntimeError):
                choose(2)
            r.record("claude", "quota", 20, now=3)
            self.assertEqual(choose(4)["worker"], "codex")
            self.assertFalse(choose(5)["cross_review_available"])
            self.assertEqual(choose(6, True)["mode"], "blocked")
            self.assertEqual(choose(7)["mode"], "rescue")
            r.record("codex", "quota", 30, now=7)
            probe.reset_mock()
            self.assertEqual(choose(8)["retry_at"], 20)
            probe.assert_not_called()
            self.assertEqual(choose(21)["lead"], "claude")
            self.assertEqual(choose(31)["mode"], "pair")
            r.record("codex", "quota", now=32)
            self.assertEqual(choose(10000)["mode"], "rescue")
            r.record("codex", "ready", now=10001)
            self.assertEqual(choose(10002)["mode"], "pair")

    def test_failures(self):
        for text, reason in (("token could not be refreshed", "auth"), ("connection reset", "network"),
                             ("quota exceeded", "quota"), ("bad argument", "cli")):
            self.assertEqual(r.classify(text), reason)
        with patch.dict(os.environ, OPENAI_API_KEY="fixture"):
            self.assertEqual(r.preflight("codex"), "billing")
        with patch.dict(os.environ, {}, clear=True), patch.object(r.bridge, "agent_binary", return_value="cli"), \
                patch.object(r.bridge, "run_local") as run:
            run.return_value = (0, "Logged in using ChatGPT", "")
            self.assertEqual(r.preflight("codex"), "ready")
            run.return_value = (0, '{"loggedIn":true,"authMethod":"apiKey"}', "")
            self.assertEqual(r.preflight("claude"), "billing")
            os.environ["ORCHESTRATOR_CLAUDE_EXTRA_USAGE_DISABLED"] = "1"
            self.assertEqual(r.preflight("claude"), "auth")
            run.return_value = (0, '{"loggedIn":true,"authMethod":"claude.ai","subscriptionType":"max"}', "")
            self.assertEqual(r.preflight("claude"), "ready")

    def test_inversion_and_lead_failure(self):
        with patch.object(r, "preflight", return_value="ready"):
            r.observe("claude", 1, '{"error":{"type":"usage_limit_reached","resets_at":4102444800}}')
            self.assertEqual(r.choose(self.root, "batch")["worker"], "codex")
            roles = r.choose(self.root, "batch", now=4102444801)
            self.assertEqual((roles["lead"], roles["worker"]), ("claude", "codex"))
            r.observe("claude", 1, "failed to connect")
            roles = r.choose(self.root, "batch")
            self.assertEqual(roles["mode"], "rescue")
            self.assertEqual(roles["availability"]["claude"], "network")
            self.assertEqual(roles["lead"], "codex")

    def test_structured_warning_waits_for_boundary(self):
        with patch.object(r, "preflight", return_value="ready"):
            r.observe("claude", 0, '{"type":"rate_limit_event","rate_limit_info":{"status":"allowed_warning","resetsAt":4102444800}}')
            roles = r.choose(self.root, "batch")
            self.assertEqual(roles["retry_at"], 4102444800)
            self.assertEqual(roles["worker"], "codex")
