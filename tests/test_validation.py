"""The local checks: selection, order, results and reuse."""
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


    def test_graph_cache_invalidation(self):
        with tempfile.TemporaryDirectory() as repo:
            path = v.Path(repo, "graphify-out", "graph.json")
            self.assertIsNone(v.graph_key(repo, "a", []))
            path.parent.mkdir()
            path.write_text('{"nodes":[1]}')
            key = v.graph_key(repo, "a", [])
            self.assertNotEqual(key, v.graph_key(repo, "b", []))
            path.write_text('{"nodes":[]}')
            self.assertNotEqual(key, v.graph_key(repo, "a", []))
    def test_preflight_order_and_cache(self):
        with tempfile.TemporaryDirectory() as repo:
            path = v.Path(repo)
            v.process.git(repo, "init", "-q")
            (path / "AGENTS.md").write_bytes(b"exact\r\nrule")
            build = ("import pathlib; p=pathlib.Path('graphify-out'); p.mkdir(exist_ok=True);"
                     " (p/'graph.json').write_text('{           \"nodes\":[1]}')")
            checks = [dict(name="env", stage="before", argv=[sys.executable, "--version"]),
                      dict(name="Graphify", stage="before", needs=["env"], argv=[sys.executable, "-c", build])]
            results, key = v.preflight(repo, checks, "sha")
            self.assertTrue(v.passed(results), results)
            self.assertIn("exact\r\nrule", v.context(repo, {}))
            results, _ = v.preflight(repo, checks, "sha", key)
            self.assertTrue(results[-1]["reused"])
            checks[0]["argv"] = ["missing-in-test"]
            results, _ = v.preflight(repo, checks, "sha")
            self.assertFalse(v.passed(results))
            self.assertEqual(len(results), 1)

    def test_refresh_requires_graph(self):
        with self.assertRaisesRegex(ValueError, "Graphify"):
            v.freeze('{"refresh_graph":true}')
