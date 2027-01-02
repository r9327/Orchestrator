"""The evidence and cost report of a native run."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import native_evidence as report
from src import store


class EvidenceTests(unittest.TestCase):
    def test_absence_partial_and_redaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "ledger.db")
            with patch.object(store, "USAGE_DB", str(path)):
                self.assertEqual(report.evidence("example")["status"], "NOT_RUN")
                self.assertFalse(path.exists())
                store.progress("example", session="private", feedback="private", phase="failed")
                store.store_usage("example", "codex", "native", "research", 1,
                                          False, 2, {"input_tokens": 14}, session_id="private")
                state = report.evidence("example")
                self.assertNotIn("private", json.dumps(state))
                self.assertEqual(state["ci"], "NOT_RUN")
                self.assertFalse(state["audit"])
                self.assertEqual(state["calls"][0]["input_tokens"], 14)
                self.assertIsNone(state["calls"][0]["output_tokens"])
