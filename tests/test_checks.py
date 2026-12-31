"""The order of the supplemental checks, and the freshness of a graph."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from fixtures import WorkflowCase
from src import engine, process, store, validation


class CheckDependencies(unittest.TestCase):
    """A selected check brings the checks it needs, and nothing else."""

    def check(self, name, stage="target", code=0, **extra):
        return dict(name=name, stage=stage, argv=[sys.executable, "-c", "raise SystemExit(%d)" % code], **extra)

    def run_batch(self, *checks, file="b.py", prior=()):
        frozen = validation.freeze(json.dumps(dict(checks=checks)))
        with tempfile.TemporaryDirectory() as root:
            return {r["name"]: r["status"] for r in validation.run(root, frozen, [file], "batch", prior=prior)}

    def test_direct_and_transitive_needs_run_in_order(self):
        a, b_, c_ = (self.check("A", paths=["a.py"]), self.check("B", paths=["b.py"], needs=["A"]),
                     self.check("C", paths=["c.py"], needs=["B"]))
        other = self.check("other", paths=["d.py"])
        suite = self.check("suite", "final")
        checks = (a, other, b_, c_, suite)
        self.assertEqual(self.run_batch(*checks), {"A": "PASS", "B": "PASS"})
        self.assertEqual(list(self.run_batch(*checks, file="c.py")), ["A", "B", "C"])
        self.assertEqual(list(self.run_batch(*checks, file="d.py")), ["other"])

    def test_failed_optional_need_still_blocks_its_dependent(self):
        results = self.run_batch(self.check("A", code=1, paths=["a.py"], required=False),
                                 self.check("B", paths=["b.py"], needs=["A"]))
        self.assertEqual(results, {"A": "FAIL", "B": "NOT_RUN"})

    def test_before_results_are_reused(self):
        checks = (self.check("env", "before"), self.check("B", paths=["b.py"], needs=["env"]))
        self.assertEqual(self.run_batch(*checks, prior=[dict(name="env", status="PASS")]), {"B": "PASS"})
        self.assertEqual(self.run_batch(*checks), {"B": "NOT_RUN"})

    def test_impossible_profiles_are_refused_before_editing(self):
        for checks, reason in (
                ((self.check("A", "always"), self.check("B", "before", needs=["A"])), "cannot need a later one: B"),
                ((self.check("B", needs=["A"]), self.check("A")), "order: B"),
                ((self.check("A", needs=["A"]),), "order: A")):
            with self.subTest(reason), self.assertRaisesRegex(ValueError, reason):
                validation.freeze(json.dumps(dict(checks=checks)))


class Graph(WorkflowCase):
    """A graph is fresh only if the approved generator wrote it for these sources."""

    def setUp(self):
        super().setUp()
        self.log = Path(self.repo).parent / "runs"
        self.graph = Path(self.repo, "graphify-out", "graph.json")
        Path(self.repo, "src").mkdir()
        self.commit("src/a.py", "one")

    def commit(self, name, text):
        Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", name)
        self.tree = process.git(self.repo, "write-tree").strip()

    def check(self, write="True", **extra):
        code = ("import json, pathlib; open(%r, 'a').write('x'); g = pathlib.Path('graphify-out/graph.json')\n"
                "if %s: g.parent.mkdir(exist_ok=True); g.write_text(json.dumps(dict(nodes=[1])))" % (str(self.log), write))
        return dict(name="Graphify", stage="before", argv=[sys.executable, "-c", code], **extra)

    def build(self, check, previous=None):
        results, key = validation.preflight(self.repo, [check], self.tree, previous)
        return results[0]["status"], key, len(self.log.read_text()) if self.log.exists() else 0

    def old_graph(self):
        self.graph.parent.mkdir(exist_ok=True)
        self.graph.write_text('{"nodes": ["old"]}')

    def test_old_graph_and_idle_generator_are_not_fresh(self):
        self.old_graph()
        self.assertEqual(self.build(self.check("False")), ("UNVERIFIED", None, 2))
        self.assertIn("old", self.graph.read_text())
        self.assertFalse(validation.passed([dict(status="UNVERIFIED", required=True)]))

    def test_incremental_generator_is_forced_once(self):
        self.old_graph()
        status, key, runs = self.build(self.check("not g.exists()"))
        self.assertEqual((status, runs), ("PASS", 2))
        self.assertNotIn("old", self.graph.read_text())
        self.assertEqual([p.name for p in self.graph.parent.iterdir()], ["graph.json"])
        self.assertEqual(self.build(self.check("not g.exists()"), key), ("PASS", key, 2))

    def test_only_declared_sources_trigger_a_rebuild(self):
        check = self.check(paths=["src/*"])
        _, key, _ = self.build(check)
        self.commit("notes.txt", "outside")
        self.assertEqual(self.build(check, key), ("PASS", key, 1))
        with patch.dict(os.environ, UNRELATED="1"):
            self.assertEqual(self.build(check, key), ("PASS", key, 1))
        self.commit("src/a.py", "two")
        status, changed, runs = self.build(check, key)
        self.assertEqual((status, changed != key, runs), ("PASS", True, 2))
        self.graph.write_text('{"nodes": ["edited"]}')
        self.assertEqual(self.build(check, changed)[2], 3)

    def test_refresh_after_an_edit_skips_unrelated_changes(self):
        check = self.check(paths=["src/*"])
        _, key, _ = self.build(check)
        store.progress("ticket", graph_key=key)
        for name, runs in (("notes.txt", 1), ("src/a.py", 2)):
            start = self.tree
            self.commit(name, "edited")
            report = []
            passed, _ = engine.supplemental_checks(self.repo, self.tree, start, "ticket", [check], report, [name],
                                              dict(refresh_graph=True), False)
            self.assertEqual((passed, len(self.log.read_text())), (True, runs))

    def test_missing_generator_stays_optional(self):
        check = dict(self.check(), argv=["missing-graph-tool"], required=False)
        results, key = validation.preflight(self.repo, [check], self.tree)
        self.assertEqual((results[0]["status"], key, validation.passed(results)), ("NOT_RUN", None, True))
