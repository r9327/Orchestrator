import json
import sys
import tempfile
import unittest

from src import validation as v


class ValidationTests(unittest.TestCase):
    def test_select(self):
        checks = [dict(name="api", stage="target", paths=["api/*"]),
                  dict(name="ui", stage="target", paths=["ui/*"]),
                  dict(name="all", stage="final")]
        def names(file, stage="batch"):
            return [c["name"] for c in v.selected(checks, [file], stage)]
        self.assertEqual(names("api/a.py"), ["api"])
        for path in ("api/config.toml", "ui/requirements.txt", "unknown"):
            self.assertEqual(len(names(path)), 3)
        self.assertEqual(len(names("ui/view.py", "final")), 3)

    def test_local(self):
        checks = [dict(name="graph", stage="before", argv=["nonexistent-graph-tool"], required=False),
                  dict(name="version", stage="always", argv=[sys.executable, "--version"]),
                  dict(name="missing", stage="always", argv=["missing-executable"]),
                  dict(name="slow", stage="always", timeout=1,
                       argv=[sys.executable, "-c", "import time;time.sleep(10)"]),
                  dict(name="false", stage="always", json=True, argv=[sys.executable, "-c", "print('{}')"]),
                  dict(name="blocked", stage="always", needs=["slow"], argv=[sys.executable, "--version"])]
        frozen = v.freeze(json.dumps(dict(checks=checks)))
        with tempfile.TemporaryDirectory() as repo:
            before = v.run(repo, frozen, [], "before")
            self.assertTrue(v.passed(before))
            self.assertEqual(before[0]["status"], "NOT_RUN")
            results = v.run(repo, frozen, [], "final")
            self.assertFalse(v.passed(results))
            self.assertEqual([r["status"] for r in results],
                             ["PASS", "NOT_RUN", "TIMEOUT", "FAIL", "NOT_RUN"])
        self.assertTrue(v.atlas(["app/test.py"], True)[0]["required"])

    def test_graph_cache_invalidation(self):
        with tempfile.TemporaryDirectory() as repo:
            path = v.Path(repo, "graphify-out", "graph.json")
            self.assertIsNone(v.graph_key(repo, "a", []))
            path.parent.mkdir()
            path.write_text("{}")
            key = v.graph_key(repo, "a", [])
            self.assertNotEqual(key, v.graph_key(repo, "b", []))
            path.write_text('{"nodes":[]}')
            self.assertNotEqual(key, v.graph_key(repo, "a", []))
