import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src import capabilities as cap, ecc_install as ecc


class GuidanceTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(self.home / ".codex"),
                                     CLAUDE_CONFIG_DIR=str(self.home / ".claude")))
        self.root = self.home / "repo"
        self.root.mkdir()
        self.policy = dict(paths=["app.py"])
        self.agents = ["codex", "claude"]

    def guide(self, prompt="Create app.py", previous=None):
        return cap.guidance(self.root, self.agents, self.policy, prompt, previous)

    def test_missing_disabled_required(self):
        with patch.object(cap, "_rank") as rank:
            self.assertEqual(self.guide()[0]["mode"], "MISSING")
            self.policy.update(ecc="off")
            self.assertEqual(self.guide()[0]["mode"], "DISABLED")
            self.policy.update(ecc="required")
            with self.assertRaises(RuntimeError):
                self.guide()
            rank.assert_not_called()

    def test_conflict_denial_node_and_corrupt_archive(self):
        ecc.archive().parent.mkdir()
        ecc.archive().write_bytes(b"invalid")
        with patch.object(cap.shutil, "which", return_value=None):
            self.assertEqual(self.guide()[0]["mode"], "NODE_UNAVAILABLE")
        with patch.object(cap.shutil, "which", return_value=str(self.home / "node")):
            self.assertEqual(self.guide()[0]["mode"], "INCOMPATIBLE")
            self.policy["capabilities"] = {"claude": {"skill:python-patterns": {"allowed": False}}}
            self.assertEqual(self.guide()[0]["mode"], "DENIED")
            self.policy.pop("capabilities")
            folder = self.root / ".codex"
            folder.mkdir()
            (folder / "config.toml").write_text('[plugins."ecc@ecc"]\nenabled=false')
            self.assertEqual(self.guide()[0]["mode"], "EXTERNAL_CONFIG")

    @unittest.skipUnless(os.environ.get("ORCH_TEST_ECC_ZIP"), "Requires pinned ECC archive")
    def test_real_ranker(self):
        ecc.manage("install", Path(os.environ["ORCH_TEST_ECC_ZIP"]))
        with patch.object(cap, "_rank", wraps=cap._rank) as rank:
            receipt, tips = self.guide()
            self.assertEqual(receipt["native"], "UNVERIFIED")
            self.assertIn("Explicit is Better", tips["dev"])
            self.assertNotIn("plan", tips)
            self.assertEqual(self.guide(previous=receipt), (receipt, tips))
            rank.assert_called_once()
            self.policy.update(paths=["src/index.ts"])
            second, tips = self.guide("Add tests for auth security", receipt)
            self.assertIn("Validate at the Boundary", tips["dev"])
            self.assertIn("high-risk areas", tips["review"])
            self.assertNotIn("Add tests", str(second))
            self.assertEqual(rank.call_count, 2)
            self.policy.update(paths=["AGENTS.md"])
            self.assertEqual(self.guide("Update patterns and agents")[0]["hits"], [])
            ecc.archive().write_bytes(b"broken")
            self.assertEqual(self.guide(previous=receipt)[0]["mode"], "INCOMPATIBLE")
