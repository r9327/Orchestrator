"""Second hardening lot: budget, evidence outside Git, graphs, checks, capabilities, audit and scope."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from src import (
    agent_orchestrator as bridge, capabilities, cli, controller as c, engine, process, routing, search, settings, store, validation, workspace)
import test_controller

REAL_EXECUTE = engine.execute


class Repository(unittest.TestCase):
    setUp = test_controller.ControllerTests.setUp
    go = test_controller.ControllerTests.go

    def sync(self, **changes):
        self.policy.update(changes)
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)

    def used(self, task="ticket"):
        return bridge.session_budget_line(task).split(": ")[1]


class LaunchBudget(Repository):
    """A06: only a launched process consumes a slot."""

    def setUp(self):
        super().setUp()
        self.gate = {"codex": "ready", "claude": "ready"}
        self.enterContext(patch.object(engine, "cli_command", side_effect=lambda agent, *a: [
            sys.executable, "-c", "print('ok')", "--", agent]))
        self.enterContext(patch.object(settings, "available_agents", side_effect=lambda: settings.AGENTS))
        self.enterContext(patch.object(routing, "check", side_effect=lambda agent, *a, **k: (self.gate[agent], None)))
        self.enterContext(patch.object(engine, "execute", REAL_EXECUTE))
        self.args = dict(task="look", cwd=self.repo, task_id="ticket", session_id="chat")

    def consult(self, **extra):
        return bridge.consult(dict(self.args, agents=["codex", "claude"]), **extra)["content"][0]["text"]

    def test_consultation_starts_the_model_that_was_admitted(self):
        offers = iter([("first", "")] * 2 + [("other", "")] * 2)
        with patch.object(routing, "usable", side_effect=lambda *a: next(offers)), \
                patch.object(engine, "cli_command", side_effect=lambda agent, *a: [sys.executable, "-c", "print()"]) as command:
            self.consult()
        self.assertEqual([call.args[4] for call in command.call_args_list], [("first", "")] * 2)
        self.assertIn("2/4", self.used())

    def test_a_consultant_that_cannot_start_does_not_stop_the_other(self):
        with patch.object(engine, "launch_refusal", side_effect=lambda agent, *a: self.fail("no sandbox") if agent == "codex" else None), \
                patch.object(engine, "cli_command", side_effect=lambda *a: [sys.executable, "-c", "print('advice')"]):
            text = self.consult()
        self.assertIn("The launch check failed: no sandbox", text)
        self.assertIn("### claude — exit", text)
        self.assertIn("1/4", self.used())

    def test_refused_research_and_implementation_cost_nothing(self):
        self.gate["codex"] = "quota"
        for mode in ("research", "implement"):
            args = dict(self.args, agent="codex", mode=mode)
            if mode == "implement":
                args["acceptance_commands"] = self.policy["commands"]
            for _ in range(5):
                text = bridge.call_tool("delegate_agent", args)["content"][0]["text"]
                self.assertIn("quota", text)
        self.gate["codex"] = "ready"
        self.sync(capabilities={"codex": {"tool:absent-tool": {"required": True}}})
        text = bridge.call_tool("delegate_agent", dict(args, task_id="other"))["content"][0]["text"]
        with store.open_db() as db:
            self.assertEqual(db.execute("SELECT name FROM sqlite_master WHERE name='agent_calls'").fetchall(), [])
        self.assertIn("tool:absent-tool", text)
        self.assertEqual(store.progress("other")["phase"], "quota_wait")
        self.assertIn("0/4", self.used())

    def test_group_reserves_only_ready_agents_and_stays_atomic(self):
        self.gate["codex"] = "auth"
        self.assertIn("codex — not started", self.consult())
        self.assertEqual(self.used(), "1/4 calls used; 1/3 distinct peer agents.")
        self.gate["codex"] = "ready"
        store.reserve_agent_calls("ticket", ["claude", "claude"])
        with patch.object(process, "run_local") as run, self.assertRaisesRegex(ValueError, "used 3/4"):
            self.consult()
        run.assert_not_called()
        self.assertIn("3/4", self.used())

    def test_required_capability_is_checked_at_every_launch(self):
        self.sync(capabilities={"codex": {"tool:absent-tool": {"required": True}}})
        text = bridge.call_tool("delegate_agent", dict(self.args, agent="codex", mode="research"))["content"][0]["text"]
        self.assertIn("tool:absent-tool", text)
        self.assertIn("claude", self.consult())
        self.assertEqual(self.used(), "1/4 calls used; 1/3 distinct peer agents.")

    def test_cancelled_group_costs_nothing(self):
        event = threading.Event()
        event.set()
        self.assertIn("Cancelled", self.consult(cancel_event=event))
        self.assertIn("0/4", self.used())

    def test_failed_start_is_returned_but_a_started_call_is_not(self):
        with patch.object(process, "launch", side_effect=FileNotFoundError("codex")):
            with self.assertRaises(OSError):
                bridge.call_tool("delegate_agent", dict(self.args, agent="codex", mode="research"))
            self.consult()
        self.assertEqual(self.used(), "0/4 calls used; 0/3 distinct peer agents.")
        with patch.object(engine, "cli_command", return_value=[sys.executable, "-c", "raise SystemExit(1)"]):
            bridge.call_tool("delegate_agent", dict(self.args, agent="codex", mode="research"))
        self.assertIn("1/4", self.used())

    def test_concurrent_calls_never_exceed_the_limit(self):
        refused = []
        def call():
            try:
                bridge.call_tool("delegate_agent", dict(self.args, agent="codex", mode="research"))
            except ValueError:
                refused.append(1)
        threads = [threading.Thread(target=call) for _ in range(7)]
        for step in ("start", "join"):
            for thread in threads:
                getattr(thread, step)()
        self.assertEqual((len(refused), self.used()[:3]), (3, "4/4"))

    def test_budget_of_an_older_record_is_kept(self):
        store.reserve_agent_calls("ticket", ["codex"])
        with store.open_db() as db, db:
            db.execute("UPDATE task_agent_budgets SET agents_json='[\"claude\", \"codex\"]', calls_reserved=2")
        store.reserve_agent_calls("ticket", ["codex"])
        self.assertEqual(self.used(), "3/4 calls used; 2/3 distinct peer agents.")


class CheckDependencies(unittest.TestCase):
    """A12: a selected check brings the checks it needs, and nothing else."""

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


class Graph(Repository):
    """A11: a graph is fresh only if the approved generator wrote it for these sources."""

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
                                              dict(refresh_graph=True), False, None, None)
            self.assertEqual((passed, len(self.log.read_text())), (True, runs))

    def test_missing_generator_stays_optional(self):
        check = dict(self.check(), argv=["missing-graph-tool"], required=False)
        results, key = validation.preflight(self.repo, [check], self.tree)
        self.assertEqual((results[0]["status"], key, validation.passed(results)), ("NOT_RUN", None, True))


class OutsideProof(Repository):
    """A08: a changed input outside Git reruns the tests, never a provider."""

    def setUp(self):
        super().setUp()
        home = Path(self.repo).parent
        self.count, self.script, self.folder = home / "count", home / "check.py", home / "data"
        self.script.write_text("open(%r, 'a').write('x'); assert open('answer').read().strip() == 'yes'" % str(self.count))
        self.folder.mkdir()
        (self.folder / "input").write_text("one")
        self.sync(commands=[[sys.executable, "-B", str(self.script), str(self.folder)]])
        Path(self.repo, ".gitignore").write_text("cache/\n")
        process.git(self.repo, "add", ".")
        process.git(self.repo, "commit", "-m", "ignore")

    def stop(self, where):
        """Interrupt the run just before the review or just before the integration."""
        with patch.object(c, where, side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()

    def runs(self):
        return len(self.count.read_text())

    def test_unchanged_inputs_reuse_everything(self):
        self.stop("deliver")
        calls = list(self.calls)
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual((self.calls, self.runs()), (calls, 1))

    def test_changed_input_reruns_tests_and_keeps_the_audit(self):
        self.stop("deliver")
        worktree = Path(store.progress("ticket")["worktree"])
        def ignored():
            (worktree / "cache").mkdir()
            (worktree / "cache/lib").write_text("new")
        changes = (lambda: self.script.write_text(self.script.read_text() + "\n"),
                   lambda: (self.folder / "input").write_text("two"), ignored,
                   lambda: os.environ.update(LOT2_CHANGED="1"))
        calls = list(self.calls)
        with patch.dict(os.environ):
            for number, change in enumerate(changes, 2):
                change()
                self.stop("deliver")
                self.assertEqual((self.calls, self.runs()), (calls, number))
            self.assertTrue(validation.audit_passed(store.progress("ticket")))
            self.assertEqual(self.go()["audit"]["status"], "PASS")
        self.assertEqual(self.calls, calls)

    def test_reusable_receipt_depends_on_outside_folders(self):
        def key():
            policy = os.environ["ORCHESTRATOR_POLICY"]
            return workspace.validation_key(self.repo, self.repo, self.base, "tree", policy, "x", None, 1,
                                    workspace.environment_key(self.repo, policy), workspace.outside_key(self.repo, policy))
        before = key()
        self.assertEqual(before, key())
        (self.folder / "input").write_text("two")
        self.assertNotEqual(before, key())
        with patch.object(workspace, "MAX_OUTSIDE_FILES", 0):
            self.assertIsNone(key())

    def test_an_input_changed_during_the_checks_is_not_proven(self):
        """The tests read one version, and the proof would name the other."""
        target = self.folder / "input"
        self.script.write_text(self.script.read_text() + "; open(%r, 'a').write('x')" % str(target))
        self.stop("deliver")
        calls = list(self.calls)
        self.assertIsNone(store.progress("ticket")["outside"])
        self.assertEqual(self.go()["delivery"], "COMMITTED")  # A report that the tests write there forbids nothing.
        self.assertEqual((self.calls, self.runs()), (calls, 2))

    def test_an_input_changed_by_an_early_check_is_not_proven(self):
        touch = "import sys; open(sys.argv[1] + '/input', 'a').write('x')"
        self.sync(checks=[dict(name="env", stage="before", argv=[sys.executable, "-c", touch, str(self.folder)])])
        self.stop("deliver")
        self.assertIsNone(store.progress("ticket")["outside"])

    def test_an_early_check_is_not_compared_with_the_finished_work(self):
        absent = "import os, sys; sys.exit(os.path.exists('answer'))"
        self.sync(checks=[dict(name="env", stage="before", required=False, argv=[sys.executable, "-c", absent])])
        with patch.object(c, "commit_lot", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        (self.folder / "input").write_text("two")
        self.assertEqual(self.go()["delivery"], "COMMITTED")

    def test_an_optional_check_that_fails_after_the_review_stops_the_delivery(self):
        optional = "import sys; sys.exit(open(sys.argv[1] + '/input').read() != 'one')"
        self.sync(checks=[dict(name="extra", stage="final", required=False, argv=[sys.executable, "-c", optional, str(self.folder)])])
        with patch.object(c, "commit_lot", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        calls, head = list(self.calls), process.git(self.repo, "rev-parse", "HEAD")
        (self.folder / "input").write_text("two")
        for _ in range(2):
            with self.assertRaisesRegex(c.Blocked, "since the review.*extra"):
                self.go()
        self.assertEqual((self.calls, process.git(self.repo, "rev-parse", "HEAD")), (calls, head))
        (self.folder / "input").write_text("one")
        self.assertEqual((self.go()["delivery"], self.calls), ("COMMITTED", calls))

    def test_restored_input_is_accepted_again(self):
        self.stop("deliver")
        target = self.folder / "input"
        target.write_text("two")
        with self.assertRaises(workspace.StaleProof):
            workspace.require_proof(store.progress("ticket"), os.environ["ORCHESTRATOR_POLICY"])
        target.write_text("one")
        self.go()
        self.assertEqual(self.runs(), 1)

    def test_broken_dependency_voids_the_audit(self):
        self.stop("deliver")
        self.script.write_text("raise SystemExit(1)")
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 3), self.assertRaises(c.Blocked):
            self.go()
        self.assertFalse(validation.audit_passed(store.progress("ticket")))
        self.assertEqual(process.git(self.repo, "log", "-1", "--format=%s").strip(), "ignore")

    def test_unprovable_volume_is_tested_once_per_run(self):
        with patch.object(workspace, "MAX_OUTSIDE_FILES", 0):
            self.stop("deliver")
            self.assertIsNone(store.progress("ticket")["outside"])
            self.go()
        self.assertEqual(self.runs(), 2)

    def test_installed_package_changes_the_proof(self):
        packages = Path(self.repo).parent / "venv/Lib/site-packages/tool-1.dist-info"
        packages.mkdir(parents=True)
        binary = Path(self.repo).parent / "venv/Scripts/python"
        binary.parent.mkdir()
        binary.write_text("x")
        (packages / "RECORD").write_text("a")
        before = workspace.python_packages(binary)
        (packages / "RECORD").write_text("ab")
        self.assertNotEqual(before, workspace.python_packages(binary))


class Capabilities(Repository):
    """A13: the selected agent must have its required capabilities, not only a configured name."""

    def setUp(self):
        super().setUp()
        self.agents = []
        self.present = {"tool": True}
        execute = engine.execute.side_effect
        def record(agent, prompt, mode, cwd, *args, **kwargs):
            self.agents.append((agent, "audit" if "technical audit" in prompt else mode))
            result = execute(agent, prompt, mode, cwd, *args, **kwargs)
            self.after(agent, mode)
            return result
        self.after = lambda agent, mode: None
        self.enterContext(patch.object(engine, "execute", side_effect=record))
        which = capabilities.shutil.which
        self.enterContext(patch.object(capabilities.shutil, "which", side_effect=lambda name, *a, **k: (
            "/tool" if self.present["tool"] else None) if name == "lot2-tool" else which(name, *a, **k)))

    def need(self, agent, name="tool:lot2-tool", **extra):
        self.sync(capabilities={agent: {name: {"required": True}}}, **extra)

    def test_agent_without_the_capability_gets_no_role(self):
        self.present["tool"] = False
        self.need("codex")
        with self.assertRaisesRegex(c.Blocked, "codex tool:lot2-tool"):
            self.go()
        self.assertEqual(self.agents, [])

    def test_configured_name_is_not_enough(self):
        Path(self.repo, ".mcp.json").write_text('{"mcpServers": {"reader": {"command": "x"}}}')
        process.git(self.repo, "add", ".")
        process.git(self.repo, "commit", "-m", "configure")
        self.need("claude", "mcp:reader")
        with self.assertRaisesRegex(c.Blocked, "claude mcp:reader"):
            self.go()
        self.assertEqual(self.agents, [])

    def test_loss_before_the_audit_keeps_the_lot_then_resumes(self):
        self.need("codex")
        self.after = lambda agent, mode: self.present.update(tool=mode != "implement")
        with self.assertRaisesRegex(c.Blocked, "Independent review required; .*codex tool:lot2-tool"):
            self.go()
        self.assertEqual(self.agents, [("codex", "research"), ("claude", "implement")])
        self.present["tool"] = True
        self.assertEqual(self.go()["audit"]["reviewer"], "codex")
        self.assertEqual(self.agents[2:], [("codex", "audit")])


class Audit(Repository):
    """A14: an approval needs seven concrete areas and the reviewer that was really called."""

    def read(self, status="PASS", findings="", drop=(), text="answer checked for ", references=("answer", "unit")):
        evidence = {area: ("Nothing to report on " if area in drop else text) + area for area in validation.AUDIT_AREAS}
        answer = dict(tree="t", status=status, findings=findings, evidence=evidence)
        return c.read_audit(json.dumps(answer), "t", set(references), {"answer"})

    def test_every_area_must_be_concrete(self):
        self.assertEqual(self.read()[0], "PASS")
        for arguments, reason in ((dict(drop=["performance"]), "not demonstrated: performance"),
                                  (dict(text="NOT_RUN answer was not read for "), "only 0 of 7"),
                                  (dict(text="unit is green for "), "no area names a changed file")):
            with self.subTest(reason), self.assertRaisesRegex(ValueError, reason):
                self.read(**arguments)
        self.assertEqual(self.read("FAIL", "answer:1 wrong", drop=["performance"])[0], "FAIL")

    def test_only_passed_checks_are_references(self):
        state = self.go()
        state.update(worktree=self.repo, checks=[dict(name="unit", status="PASS"), dict(name="lint", status="NOT_RUN")])
        references, changed = c.audit_references(state)
        self.assertEqual((references, changed), ({"answer", "AGENTS.md", "unit"}, {"answer"}))

    def test_receipt_is_bound_to_its_reviewer_and_tree(self):
        state = self.go()
        self.assertTrue(validation.audit_passed(state))
        for change in (dict(reviewer="claude"), dict(tree="other"), dict(status="FAIL"),
                       dict(evidence=dict(state["audit"]["evidence"], objective="answer looks good enough"))):
            with self.subTest(change):
                self.assertFalse(validation.audit_passed(dict(state, audit=dict(state["audit"], **change))))
        state["authors"] = ["claude", "codex"]
        state["audit"]["proof"] = validation.receipt_proof(state, state["audit"])
        self.assertFalse(validation.audit_passed(state))


class Scope(Repository):
    """A15: one approved profile for several objectives, with an exact reason and next step."""

    def setUp(self):
        super().setUp()
        self.profile = Path(self.repo).parent / "it's a profile.json"
        self.target = "src/a.py"
        self.asked = []
        audit = engine.execute.side_effect

        def fake(agent, prompt, mode, cwd, *args, **kwargs):
            if mode == "research":
                code, text, *rest = audit(agent, prompt, mode, cwd, *args, **kwargs)
                return code, text.replace("answer checked", self.target + " checked"), *rest
            test_controller.record_launch(agent, args, kwargs)
            self.asked.append(prompt)
            Path(cwd, "src").mkdir(exist_ok=True)
            Path(cwd, self.target).write_text("new")
            return 0, "done", False, {}, True
        self.enterContext(patch.object(engine, "execute", side_effect=fake))
        self.policy.pop("paths")
        self.policy.update(perimeter=["src/", "setup.cfg"], commands=[[sys.executable, "--version"]])

    def cli(self, prompt, *extra, **changes):
        self.profile.write_text(json.dumps(dict(self.policy, **changes)))
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            code = cli.main(["--policy", str(self.profile), "--prompt", prompt, *extra])
        out, err = ([json.loads(line) for line in text.getvalue().splitlines() if line.startswith("{")]
                    for text in (out, err))
        return code, out, err[-1] if err else {}

    def test_two_objectives_share_one_profile(self):
        for name in ("src/a.py", "src/deep/../b.py", "src/b.py"):
            self.target = name.replace("deep/../", "")
            code, out, err = self.cli("Corrige l'erreur de `%s:12`." % name)
            if ".." in name:
                self.assertEqual((code, len(self.asked)), (3, 1))
                self.assertIn("Outside the approved perimeter: src/deep/../b.py", err["reason"])
            else:
                self.assertEqual((code, out[0]["paths"]), (0, [name]), err)

    def test_edit_outside_the_named_file_is_refused(self):
        self.target = "src/other.py"
        code, _, err = self.cli("Fix src/a.py")
        self.assertEqual(code, 3)
        self.assertIn("Scope changed", err["reason"])

    def test_refusals_say_what_to_change_and_start_nothing(self):
        for prompt, changes, reason in (
                ("Fix src/a.py and lib/b.py", {}, "Outside the approved perimeter: lib/b.py"),
                ("Fix src/a.py", dict(batches=["src/a.py", "docs/x.md"]), "docs/x.md"),
                ("Fix src/.env.local", {}, "Protected"),
                ("Fix src/a.py", dict(perimeter=["*"]), "without wildcards"),
                ("Fix src/a.py", dict(perimeter=["../x/"]), "without wildcards"),
                ("Fix src/a.py", dict(paths=["src/a.py"]), "replaces paths")):
            with self.subTest(reason):
                code, _, err = self.cli(prompt, **changes)
                self.assertEqual(code, 3)
                self.assertIn(reason, err["reason"])
                self.assertNotIn("resume", err)
        self.assertEqual((self.asked, self.calls), ([], []))

    def test_addresses_and_context_words_are_not_paths(self):
        found = workspace.scope_paths(self.policy, "See https://site.org/src/z.py and HTTP/1 in src: update setup.cfg, v1.2")
        self.assertEqual(found, ["setup.cfg"])

    def test_bridge_applies_the_perimeter_too(self):
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        with self.assertRaisesRegex(ValueError, "Outside the approved perimeter"):
            engine.implement("codex", "Fix lib/a.py", self.repo, None, "ticket", "chat",
                        acceptance_commands=self.policy["commands"])
        self.assertEqual(self.asked, [])

    def test_unavailable_audit_gives_phase_and_working_command(self):
        choose = c.routing.choose
        with patch.object(c.routing, "choose", side_effect=lambda *args, **kwargs: dict(
                choose(*args, **kwargs), **(dict(mode="blocked", lead=None) if kwargs["reviewing"] else {}))):
            code, _, err = self.cli("Fix src/a.py", "--repo", self.repo)
        self.assertEqual((code, err["phase"]), (3, "validated"))
        self.assertIn("Independent review required", err["reason"])
        self.assertIn(err["task"], err["resume"])
        self.assertIn("it''s a profile.json", err["resume"])
        self.assertNotIn("src/a.py", err["resume"])
        with patch.object(search, "locate", side_effect=AssertionError("the saved answer is the one that counts")):
            self.assertEqual(self.cli("Fix src/a.py", "--repo", self.repo, "--resume", err["task"])[0], 0)
        self.assertEqual(len(self.asked), 1)


class BatchBudget(Repository):
    """A15: a lot is not committed when the following ones can no longer be finished."""

    def test_audit_keeps_the_calls_of_the_next_batch(self):
        self.sync(batches=["one", "two"])
        self.answers = ["yes", "yes\n"]
        real = c.review
        def spend(task, *args):
            if store.progress(task).get("index", 0) == 0 and not getattr(self, "spent", False):
                self.spent = True
                store.reserve_agent_calls(task, ["claude"])
            return real(task, *args)
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6), patch.object(c, "review", side_effect=spend):
            with self.assertRaisesRegex(c.Blocked, "Raise max_task_calls to 7"):
                self.go()
        state = store.progress("ticket")
        self.assertEqual((state["phase"], self.calls), ("validated", ["research", "implement"]))
        self.assertEqual(process.git(self.repo, "rev-parse", "HEAD").strip(), self.base)
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 7):
            self.assertEqual(self.go()["index"], 1)


if __name__ == "__main__":
    unittest.main()
