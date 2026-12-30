"""Third lot: remaining corrections, fewer calls and reads, model policy and quota evidence."""
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from test_routing import NO_CREDITS
from src import (
    agent_orchestrator as bridge, cli_events, controller as c, engine, process, routing, search, settings, store, validation, workspace)
import test_controller
import test_lot2
import test_routing


def only_own_tests(case):
    """The inherited cases already run in test_lot2."""
    for name in dir(case):
        if name.startswith("test_") and name not in vars(case):
            setattr(case, name, None)
    return case


@only_own_tests
class Cancelled(test_lot2.LaunchBudget):
    """A06: a cancellation that arrives after the reservation, but before the process, costs nothing."""

    def setUp(self):
        super().setUp()
        self.event = threading.Event()
        reserve = store.reserve_agent_calls
        def late(*args, **kwargs):
            reserve(*args, **kwargs)
            self.event.set()
        self.enterContext(patch.object(store, "reserve_agent_calls", side_effect=late))

    def records(self):
        with store.open_db() as db:
            return db.execute("SELECT name FROM sqlite_master WHERE name='agent_calls'").fetchall()

    def test_single_call_and_group(self):
        args = dict(self.args, agent="codex", mode="research")
        self.assertIn("Cancelled", bridge.call_tool("delegate_agent", args, cancel_event=self.event)["content"][0]["text"])
        self.event.clear()
        self.assertIn("Cancelled", self.consult(cancel_event=self.event))
        self.assertEqual((self.used(), self.records()), ("0/4 calls used; 0/3 distinct peer agents.", []))

    def test_implementation_resumes_as_if_never_asked(self):
        def implement():
            return engine.implement("codex", "write", self.repo, None, "ticket", "chat",
                               acceptance_commands=self.policy["commands"], cancel_event=self.event)
        for _ in range(4):  # Three identical failures would block the task.
            text, ok = implement()
            self.assertEqual((ok, "Cancelled before agent launch" in text), (False, True))
            self.event.clear()
        state = store.progress("ticket")
        self.assertEqual((state["phase"], state["authors"], self.records()), ("failed", [], []))
        self.assertIn("0/4", self.used())

    def test_a_started_process_stays_counted(self):
        def reserve(task, agents):
            store._agent_budget(task, agents, reserve=True)
        with patch.object(engine, "cli_command", return_value=[sys.executable, "-c", "import time; time.sleep(30)"]), \
                patch.object(store, "reserve_agent_calls", reserve):
            threading.Timer(2, self.event.set).start()
            bridge.call_tool("delegate_agent", dict(self.args, agent="codex", mode="research"), cancel_event=self.event)
        self.assertIn("1/4", self.used())


class SharedProof(test_lot2.Repository):
    """A08: the bridge and the controller run the same local checks again, never a provider."""

    def setUp(self):
        super().setUp()
        self.count = Path(self.repo).parent / "count"
        self.data = Path(self.repo).parent / "data.txt"
        self.data.write_text("one")
        self.code = "import sys; open(%r, 'a').write('x'); assert open('answer').read() == 'yes'" % str(self.count)
        self.sync(commands=[[sys.executable, "-c", self.code, str(self.data)]])

    def implement(self):
        return engine.implement("codex", "write answer", self.repo, None, "ticket", "chat",
                           acceptance_commands=self.policy["commands"])

    def runs(self):
        return len(self.count.read_text())

    def test_bridge_checks_again_before_integration(self):
        self.assertTrue(self.implement()[1])
        self.data.write_text("two")
        self.assertEqual(engine.finish_task(self.repo, "ticket", "integrate")["phase"], "integrated")
        self.assertEqual((self.calls, self.runs()), (["implement"], 2))

    def test_unprovable_tool_is_checked_again_once(self):
        with patch.object(workspace, "python_packages", return_value=None):
            self.assertTrue(self.implement()[1])
            self.assertIsNone(store.progress("ticket")["outside"])
            engine.finish_task(self.repo, "ticket", "integrate")
        self.assertEqual((self.calls, self.runs()), (["implement"], 2))

    def test_same_request_with_a_changed_input_does_not_call_the_agent(self):
        self.implement()
        self.data.write_text("two")
        self.assertTrue(self.implement()[1])
        self.assertEqual((self.calls, self.runs()), (["implement"], 2))

    def test_broken_input_blocks_integration(self):
        self.implement()
        with patch.object(process, "run_acceptance_commands", return_value=([dict(
                argv=["x"], exit_code=1, duration_seconds=0)], False, "red")), patch.dict(os.environ, LOT3="1"):
            with self.assertRaisesRegex(RuntimeError, "no longer pass"):
                engine.finish_task(self.repo, "ticket", "integrate")
        self.assertEqual(store.progress("ticket")["phase"], "failed")
        self.assertFalse(Path(self.repo, "answer").exists())

    def test_change_during_the_audit_is_checked_before_delivery(self):
        execute = engine.execute.side_effect
        def change(agent, prompt, mode, *args, **kwargs):
            if "technical audit" in prompt:
                self.data.write_text("two")
            return execute(agent, prompt, mode, *args, **kwargs)
        with patch.object(engine, "execute", side_effect=change):
            self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual((self.calls, self.runs()), (["research", "implement", "research"], 2))

    def test_relative_and_option_paths_are_inputs(self):
        self.sync(commands=[[sys.executable, "tool", "--data=../data.txt"]])
        policy = os.environ["ORCHESTRATOR_POLICY"]
        before = workspace.outside_key(self.repo, policy)
        self.data.write_text("two")
        self.assertNotEqual(before, workspace.outside_key(self.repo, policy))


@only_own_tests
class NaturalScope(test_lot2.Scope):
    """A15: a request without a path works inside the approved perimeter, and nowhere else."""

    def test_request_without_a_path(self):
        code, out, err = self.cli("Corrige l'arrondi des prix")
        self.assertEqual((code, out[0]["paths"]), (0, ["setup.cfg", "src/"]), err)

    def test_a_precise_request_without_a_path_needs_two_calls(self):
        """S2.1: the names used by the request locate it. The rights stay those of the perimeter."""
        self.sources(prices="def total_price(): pass", report="from src.prices import total_price", other="x = 1")
        self.target = "src/prices.py"
        for prompt, calls, located in (
                ("Corrige l'arrondi de total_price", 2, ["src/prices.py", "src/report.py"]),
                ("Corrige l'arrondi dans le module prices", 2, ["src/prices.py"]),
                ("Corrige l'arrondi des montants", 3, []),
                ("Rends le projet meilleur, sans rien casser", 3, [])):
            with self.subTest(prompt):
                (Path(self.repo).parent / "db").unlink(missing_ok=True)
                self.calls.clear()
                self.asked.clear()
                code, out, err = self.cli(prompt, criteria=["Amounts are rounded to two decimals"], commit=False)
                self.assertEqual((code, out[0]["located"], out[0]["budget_needed"]["minimum"]), (0, located, calls), err)
                self.assertEqual(out[0]["paths"], ["setup.cfg", "src/"])
                self.assertEqual((len(self.asked), out[-1]["status"]["calls_reserved"]), (1, calls))
                self.assertEqual(out[-1]["status"]["planning"], "inline" if calls == 2 else "separate")
                self.assertEqual(out[-1]["status"]["review"], "independent")
                process.git(self.repo, "reset", "-q", "--hard")

    def test_risk_or_missing_criteria_keep_the_plan(self):
        self.sources(prices="def total_price(): pass")
        located = search.locate(self.repo, ["src/"], "Corrige total_price")
        self.assertEqual(located, ["src/prices.py"])
        policy = dict(paths=["src/"], criteria=["done"])
        self.assertTrue(c.short_plan(policy, located))
        for change in (dict(complex=True), dict(planning="full"), dict(criteria=None), dict(publish={"url": "x"}),
                       dict(batches=["a", "b"])):
            self.assertFalse(c.short_plan(dict(policy, **change), located), change)

    def test_a_widely_used_name_is_not_a_narrow_request(self):
        self.sources(**{name: "total_price()" for name in ("one", "two", "three", "four")})
        self.assertEqual(search.locate(self.repo, ["src/"], "Corrige total_price"), [])
        self.assertEqual(search.locate(self.repo, ["src/one.py"], "Corrige total_price"), [])
        self.assertEqual(search.locate(self.repo, ["src/"], "Corrige `x)` et la main"), [])

    def sources(self, **files):
        Path(self.repo, "src").mkdir(exist_ok=True)
        for name, text in files.items():
            Path(self.repo, "src", name + ".py").write_text(text)
        process.git(self.repo, "add", ".")
        process.git(self.repo, "commit", "-qm", "sources")

    def test_nothing_is_widened(self):
        for target, reason in (("lib.py", "Scope changed"), ("src/.env.local", "Protected"),
                               ("srcs/a.py", "Scope changed")):
            with self.subTest(target):
                self.target = target
                (Path(self.repo).parent / "db").unlink(missing_ok=True)
                original = engine.execute.side_effect
                def fake(agent, prompt, mode, cwd, *args, **kwargs):
                    Path(cwd, "srcs").mkdir(exist_ok=True)
                    return original(agent, prompt, mode, cwd, *args, **kwargs)
                with patch.object(engine, "execute", side_effect=fake):
                    code, _, err = self.cli("Corrige l'arrondi des prix")
                self.assertEqual(code, 3)
                self.assertIn(reason, err["reason"])

    def test_rules_below_an_open_folder_are_sent(self):
        Path(self.repo, "src/deep").mkdir(parents=True)
        Path(self.repo, "src/deep/AGENTS.md").write_text("deep rule")
        Path(self.repo, "python.md").write_text("python rule")
        process.git(self.repo, "add", ".")
        policy = json.dumps(dict(paths=["src/"], scoped_rules={"src/*.py": "python.md", "docs/*": "missing.md"}))
        text = validation.context(self.repo, json.loads(policy))
        self.assertIn("deep rule", text)
        self.assertIn("python rule", text)
        # S2.2: once the files are known, the other rules are named instead of sent. None disappears.
        Path(self.repo, "src/a.py").write_text("x")
        Path(self.repo, "src/deep/b.txt").write_text("x")
        short = validation.context(self.repo, json.loads(policy), ["src/a.py"])
        self.assertIn("python rule", short)
        self.assertNotIn("deep rule", short)
        self.assertIn("src/deep/AGENTS.md", short.split("Mandatory rules")[1])
        short = validation.context(self.repo, json.loads(policy), ["src/deep/b.txt"])
        self.assertIn("deep rule", short)
        self.assertIn("python.md (for src/*.py)", short.split("Mandatory rules")[1])
        self.assertNotIn("Mandatory rules", validation.context(self.repo, dict(paths=["src/a.py"])))

    def test_the_reviewer_gets_the_rules_of_the_real_change(self):
        """The developer may leave the files that the request named: the audit then names the rules of the new ones."""
        Path(self.repo, "src/deep").mkdir(parents=True)
        Path(self.repo, "src/deep/AGENTS.md").write_text("deep rule")
        self.sources(prices="def total_price(): pass")
        self.target = "src/deep/new.py"
        code, out, err = self.cli("Corrige total_price", criteria=["done"])
        self.assertEqual(code, 0, err)
        self.assertIn("Mandatory rules", self.asked[0])
        self.assertNotIn("deep rule", self.asked[0])
        audit = json.loads(engine.execute.call_args_list[-1].args[1].split("\n", 1)[1])
        self.assertEqual(audit["rules"], ["src/deep/AGENTS.md"])  # Codex loads the root rules itself.


class Technical(unittest.TestCase):
    """A16: one login reading serves the routing and the launch, until something can have changed it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.binary = self.home / "codex.exe"
        for path in (self.binary, self.home / "auth.json"):
            path.write_text("one")
        self.enterContext(patch.dict(routing._LOGINS, clear=True))
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(self.home), ORCHESTRATOR_CODEX_EXTRA_USAGE_DISABLED="1"))
        for name in settings.BILLING:
            os.environ.pop(name, None)
        self.enterContext(patch.object(store, "USAGE_DB", str(self.home / "db")))
        self.enterContext(patch.object(settings, "agent_binary", return_value=str(self.binary)))
        self.run_local = self.enterContext(patch.object(process, "run_local", return_value=(0, "Logged in using ChatGPT", "")))

    def ready(self, calls, expected="ready"):
        self.assertEqual((routing.preflight("codex"), self.run_local.call_count), (expected, calls))

    def test_shared_until_an_input_changes(self):
        self.ready(1)
        self.ready(1)
        with patch.dict(os.environ, OPENAI_API_KEY="fixture"):
            self.ready(1, "billing")
        (self.home / "auth.json").write_text("another account")
        self.ready(2)
        self.binary.write_text("new version")
        self.ready(3)
        routing.record("codex", "auth")
        self.ready(4)
        with patch.object(routing.time, "monotonic", return_value=time.monotonic() + routing.FRESH_SECONDS + 1):
            self.ready(5)

    def test_failures_and_unobservable_logins_are_not_shared(self):
        self.run_local.return_value = (0, "Logged in using an API key", "")
        self.ready(1, "auth")
        self.ready(2, "auth")
        self.run_local.return_value = (0, "Logged in using ChatGPT", "")
        (self.home / "auth.json").unlink()
        self.ready(3)
        self.ready(4)


class AuditRepair(test_lot2.Repository):
    """B02: an answer without a usable proof never sends the validated work back to a developer."""

    def spoil(self, *answers):
        execute, self.prompts, answers = engine.execute.side_effect, [], list(answers)
        def fake(agent, prompt, mode, *args, **kwargs):
            result = execute(agent, prompt, mode, *args, **kwargs)
            if "technical audit" in prompt:
                self.prompts.append(prompt)
                if answers:
                    return 0, answers.pop(0), *result[2:]
            return result
        return patch.object(engine, "execute", side_effect=fake)

    def test_only_the_audit_runs_again(self):
        with self.spoil("Everything looks fine."):
            state = self.go()
        self.assertEqual(self.calls, ["research", "implement", "research", "research"])
        self.assertEqual((state["delivery"], state["audit_refused"], state["repeats"]), ("COMMITTED", None, 1))
        self.assertNotIn("refused_answer", self.prompts[0])
        repeated = json.loads(self.prompts[1].split("\n", 1)[1])["refused_answer"]
        self.assertEqual(repeated, dict(reason="no JSON object at the end of the answer", answer="Everything looks fine."))

    def test_second_refusal_stops_then_a_resume_only_audits(self):
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6):
            with self.spoil("bad", "worse"), self.assertRaisesRegex(c.Blocked, "Incomplete or inconsistent"):
                self.go()
            self.assertEqual((self.calls.count("implement"), len(self.prompts)), (1, 2))
            self.assertEqual(store.progress("ticket")["phase"], "validated")
            self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual(self.calls.count("implement"), 1)

    def test_no_budget_for_the_repair_names_both_causes(self):
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 3), self.spoil("bad"):
            with self.assertRaisesRegex(c.Blocked, "technical audit: no JSON.*Raise max_task_calls to 4"):
                self.go()
        self.assertEqual(self.calls, ["research", "implement", "research"])


def limit_event(used, kind="seven_day", **extra):
    return dict(type="rate_limit_event", rate_limit_info=dict(
        dict(status="allowed", rateLimitType=kind, utilization=used, resetsAt=time.time() + 9000), **extra))


class Models(test_lot2.Repository):
    """B04: each phase has an approved model and effort, checked again at the launch."""

    def launches(self):
        """Phase of every call, with the choice that the real gate would make."""
        found = []
        for call in engine.execute.call_args_list:
            agent, _, mode, _, _, profile, *_ = call.args
            phase = call.kwargs["phase"]
            found.append((agent, phase, *settings.model_options(agent, profile, mode, phase)[0]))
        return found

    def test_each_phase_of_a_corrected_lot(self):
        self.answers = ["no", "yes"]
        state = self.go()
        self.assertEqual(self.launches(), [
            ("codex", "plan", "gpt-6.2-sol", "medium"), ("claude", "implement", "sonnet", "medium"),
            ("claude", "correction", "sonnet", "low"), ("codex", "audit", "gpt-6.2-sol", "medium")])
        self.assertEqual(state["roles"]["models"]["codex research"], "gpt-6.2-sol medium")

    def test_a_plan_that_no_call_makes_needs_no_model(self):
        phases = {"plan": {"codex": [["planner", "medium"]]}, "audit": {"codex": [["auditor", "medium"]]}}
        with patch.dict(settings.PROFILES, mine=dict(phases=phases)):
            self.sync(criteria=["yes"], profile="mine")
            now = time.time()
            routing.quota_state.save("codex", [dict(group="model", window="model:planner", model="planner", status="rejected",
                                                    used=None, reset=now + 900, observed=now, source="execution")])
            self.go()
            self.assertEqual([row[:2] for row in self.launches()], [("claude", "implement"), ("codex", "audit")])

    def test_complex_and_critical_are_approved_by_the_policy_only(self):
        self.sync(complex=True, critical=True, criteria=["yes"])
        self.go()
        self.assertEqual([row[1:] for row in self.launches()], [
            ("plan", "gpt-6.2-sol", "medium"), ("complex", "opus", "medium"), ("critical_audit", "gpt-6.3-astra", "low")])

    def test_one_escalation_for_each_finding_then_an_explained_stop(self):
        self.sync(escalate=True)
        self.answers = ["no", "nope", "never", "yes"]
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 9), self.assertRaisesRegex(c.Blocked, "stronger attempt"):
            self.go()
        self.assertEqual([row[1] for row in self.launches()], ["plan", "implement", "correction", "escalation"])

    def test_an_interrupted_attempt_is_made_again(self):
        """Stopped before its launch or during its call, it proved nothing about the finding."""
        self.sync(escalate=True)
        develop, normal = engine.implement, engine.execute.side_effect
        for number, (phase, launched) in enumerate((("correction", False), ("correction", True),
                                                    ("escalation", False), ("escalation", True))):
            stops = [phase]

            def before(*args, **kwargs):
                if not launched and [kwargs.get("phase")] == stops:
                    stops.clear()
                    raise KeyboardInterrupt
                return develop(*args, **kwargs)

            def during(*args, **kwargs):
                if launched and [kwargs["phase"]] == stops:
                    stops.clear()
                    raise KeyboardInterrupt
                return normal(*args, **kwargs)
            self.answers = ["no", *(["nope"] if phase == "escalation" else []), "yes"]
            engine.execute.reset_mock()
            with self.subTest(phase=phase, launched=launched), patch.object(settings, "MAX_SESSION_AGENT_CALLS", 9), \
                    patch.object(engine, "implement", side_effect=before):
                engine.execute.side_effect = during
                task = "stopped%d" % number
                with self.assertRaises(KeyboardInterrupt):
                    c.run(self.repo, task, "write answer")
                before_resume = len(self.launches())
                with patch.object(c, "deliver", side_effect=lambda root, task, *_: store.progress(task)):
                    c.run(self.repo, task, "write answer")
                self.assertEqual([row[1] for row in self.launches()][before_resume:], [phase, "audit"])
                engine.execute.side_effect = normal

    def test_only_a_finished_attempt_counts(self):
        """Wherever a stop falls, the saved state alone tells whether the attempt proved something."""
        trying = dict(mark="escalated", cause="x", before="old")
        state = dict(feedback="x", corrected="x", worktree="w", trying=trying, attempt_id="new", phase="failed", exit_code=0)
        self.assertRaisesRegex(c.Blocked, "stronger attempt", c.work_phase, state, dict(escalate=True))
        for cut in (dict(attempt_id="old"), dict(phase="running"), dict(phase="quota_wait"), dict(exit_code=1)):
            with self.subTest(cut):
                self.assertEqual(c.work_phase(dict(state, **cut), dict(escalate=True)), "escalation")
                first = dict(state, corrected=None, trying=dict(trying, mark="corrected"))
                self.assertEqual(c.work_phase(first, dict(escalate=True)), "escalation")
                self.assertEqual(c.work_phase(dict(first, **cut), dict(escalate=True)), "correction")

    def test_provider_failure_is_not_a_failed_correction(self):
        self.sync(escalate=True)
        self.answers = ["no", "yes"]
        normal = engine.execute.side_effect
        def crash(agent, prompt, mode, cwd, *args, **kwargs):
            if kwargs["phase"] == "correction" and not crash.done:
                crash.done = True
                test_controller.record_launch(agent, args, kwargs)
                return 1, "crash", False, {}, True
            return normal(agent, prompt, mode, cwd, *args, **kwargs)
        crash.done = False
        engine.execute.side_effect = crash
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 9):
            self.go()
        self.assertEqual([row[1] for row in self.launches()], ["plan", "implement", "correction", "correction", "audit"])

    def test_no_escalation_without_permission(self):
        self.answers = ["no", "nope", "yes"]
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 9):
            self.go()
        self.assertEqual([row[1] for row in self.launches()], ["plan", "implement", "correction", "correction", "audit"])

    def test_solved_escalation_is_still_audited(self):
        self.sync(escalate=True)
        self.answers = ["no", "nope", "yes"]
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 9):
            self.assertEqual(self.go()["delivery"], "COMMITTED")

    def test_high_effort_needs_the_policy(self):
        phases = {"audit": {"codex": [["gpt-6.2-sol", "high"]]}}
        with patch.dict(settings.PROFILES, mine=dict(phases=phases)):
            with self.assertRaisesRegex(ValueError, "needs effort high"):
                settings.model_options("codex", "mine", "research", "audit")
            self.sync(efforts=["low", "medium", "high"])
            self.assertEqual(settings.model_options("codex", "mine", "research", "audit"), [("gpt-6.2-sol", "high")])
        self.assertEqual(len(settings.model_options("codex", "economical", "research", "critical_audit")), 2)
        for key, value in (("efforts", ["huge"]), ("complex", "yes"), ("profile", "absent")):
            with self.subTest(key), self.assertRaises(ValueError):
                validation.freeze(json.dumps({key: value}))

    def test_operator_preferences_replace_the_built_in_profile(self):
        self.assertEqual(settings.work_profile({}), "economical")
        self.assertEqual(settings.work_profile(dict(profile="native")), "native")
        agents = dict(settings.AGENTS, claude=dict(settings.AGENTS["claude"], preferred_models={"implement": "opus"}))
        with patch.object(settings, "AGENTS", agents):
            self.assertEqual(settings.work_profile({}), "native")
            self.assertEqual(settings.model_options("claude", "native", "implement"), [("opus", "")])

    def test_invalid_profiles_are_refused(self):
        for phases in ({"dream": {}}, {"plan": []}, {"plan": {"codex": [["x", "turbo"]]}}, {"plan": {"nobody": [["x", ""]]}},
                       {"plan": {"agy": [["x", "low"]]}}):
            with self.subTest(phases), self.assertRaises(ValueError):
                settings.check_phases("mine", phases, settings.AGENTS)


class Launch(unittest.TestCase):
    """B04 and B05 at the last gate, with a local program in place of the provider."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        self.enterContext(patch.object(store, "USAGE_DB", os.path.join(self.root, "usage.db")))
        self.enterContext(patch.object(routing, "preflight", return_value="ready"))
        self.read = self.enterContext(patch.object(routing.quota_sources, "read_codex", return_value=("account", [NO_CREDITS], ())))
        self.options = []

    def run_cli(self, agent, *events, code=0, phase=None, pause=0):
        script = "import time\nfor line in %r: print(line, flush=True)\ntime.sleep(%d)\nraise SystemExit(%d)" % (
            [json.dumps(event) for event in events], pause, code)
        def command(agent, task, mode, profile, option=None, root=None):
            self.options.append(option)
            return [sys.executable, "-c", script]
        with patch.object(engine, "cli_command", side_effect=command):
            result = engine.execute(agent, "x", "research", self.root, 60, "economical", "t", phase=phase)
        with store.open_db() as db:
            rows = db.execute("SELECT model, details_json FROM agent_calls ORDER BY id").fetchall()
        return result, rows[-1][0], json.loads(rows[-1][1])

    def test_command_carries_the_choice_and_a_minimal_profile(self):
        with patch.object(settings, "agent_binary", return_value="cli"):
            codex = engine.cli_command("codex", "x", "research", "economical")
            claude = engine.cli_command("claude", "x", "implement", "economical")
        self.assertEqual(codex[-6:], ["--model", "gpt-6.2-sol", "-c", 'model_reasoning_effort="medium"', "--", "x"])
        self.assertEqual(claude[-6:], ["--model", "sonnet", "--effort", "medium", "--", "x"])
        self.assertIn("features.plugins=false", codex)
        self.assertEqual([codex.count("read-only"), claude.count("acceptEdits")], [1, 1])
        for option in ("--strict-mcp-config", "--disable-slash-commands"):
            self.assertIn(option, claude)
        self.assertEqual(claude[claude.index("--setting-sources") + 1], "project,local")

    def test_refused_model_gives_way_to_the_approved_alternative_only(self):
        error = dict(type="result", subtype="error", is_error=True, result="There's an issue with the selected model (opus).")
        choices = {"audit": {"claude": [["opus", "medium"], ["sonnet", "medium"]]}}
        with patch.dict(settings.PROFILES, economical=dict(phases=choices)):
            self.run_cli("claude", error, code=1, phase="audit")
            self.assertEqual(routing.check("claude", "opus")[0], "model")
            self.assertEqual(routing.check("claude", "sonnet"), ("ready", None))
            _, model, details = self.run_cli("claude", dict(type="result", subtype="success", result="ok"), phase="audit")
            self.assertEqual((model, details["choice"], self.options), ("sonnet", 2, [("opus", "medium"), ("sonnet", "medium")]))
            routing.record("claude", "ready")
            with patch.dict(choices["audit"], claude=[["opus", "medium"]]):
                result = engine.execute("claude", "x", "research", self.root, 9, "economical", "t", phase="audit")
        self.assertEqual(result[:2], (126, "Subscription preflight: model"))

    def test_quota_of_one_model_leaves_the_other_usable(self):
        routing.quota_state.save("claude", [routing.quota_sources.quota_window(
            "subscription", "seven_day_opus", time.time(), "x", "rejected", model="opus")])
        self.assertEqual(routing.usable("claude", [("opus", "medium"), ("sonnet", "low")]), ("sonnet", "low"))

    def test_observed_values_are_recorded_and_never_invented(self):
        init = dict(type="system", subtype="init", model="claude-sonnet-5-6", apiKeySource="none", tools=["Read", "Bash"],
                    mcp_servers=[], skills=[], plugins=[])
        done = dict(type="result", subtype="success", result="ok")
        _, _, details = self.run_cli("claude", init, done)
        self.assertEqual((details["observed_model"], details["effort"]), ("claude-sonnet-5-6", "medium"))
        self.assertEqual(details["loaded"], dict(tools=2, mcp_servers=0, skills=0, plugins=0))
        self.assertIsNone(details["substitute"])
        report = bridge.usage_report({"task_id": "t"})
        self.assertIn("effort medium requested, applied unknown", report)
        self.assertIn("loaded 2 tools, 0 mcp_servers", report)

    def test_forced_effort_variable_does_not_reach_the_cli(self):
        with patch.dict(os.environ, CLAUDE_CODE_EFFORT_LEVEL="max"), \
                patch.object(settings, "agent_binary", return_value="cli"), \
                patch.object(process, "run_local", return_value=(0, "", "")) as run:
            engine.execute("claude", "x", "research", self.root, 9, "economical", "t")
        self.assertNotIn("CLAUDE_CODE_EFFORT_LEVEL", run.call_args.kwargs["env"])

    def test_unapproved_model_stops_the_call(self):
        init = dict(type="system", subtype="init", model="claude-sonnet-5-6")
        later = dict(type="assistant", message=dict(model="claude-opus-5-6", content=[]))
        done = dict(type="result", subtype="success", result="ok")
        for number, (events, pause) in enumerate((
                ([dict(init, model="claude-opus-5-6")], 40), ([init, later], 40), ([init, later, done], 0))):
            with self.subTest(number), patch.object(store, "USAGE_DB", os.path.join(self.root, "%d.db" % number)):
                started = time.monotonic()
                result, _, details = self.run_cli("claude", *events, pause=pause)
                self.assertLess(time.monotonic() - started, 20)
                self.assertNotEqual(result[0], 0)
                self.assertIn("claude-opus-5-6 answered instead of the approved sonnet", result[1])
                self.assertEqual(details["substitute"], "claude-opus-5-6")
                self.assertEqual(routing.check("claude", "sonnet")[0], "model")
                self.assertEqual(routing.check("claude", "opus")[0], "ready")

    def test_same_model_under_another_name_is_accepted(self):
        for asked, seen in (("sonnet", "claude-sonnet-5-6"), ("sonnet", "claude-sonnet-5-6[1m]"), ("claude-opus-5-6", "claude-opus-5-6"),
                            ("claude-opus-5-6[1m]", "claude-opus-5-6-20261101"), ("best", "claude-opus-5-6"), ("", "claude-haiku-5-5")):
            self.assertIsNone(cli_events.substitute(asked, {seen}), (asked, seen))
        for asked, seen in (("claude-opus-5", "claude-opus-5-6"), ("sonnet", "claude-haiku-5-5"), ("opus", "gpt-6")):
            self.assertEqual(cli_events.substitute(asked, {seen}), seen)

    def test_personal_codex_servers_are_off_for_the_call_only(self):
        config = Path(self.root, "config.toml")
        config.write_text('[mcp_servers.alpha]\ncommand = "a"\n[mcp_servers."b.c"]\ncommand = "b"\n')
        before = config.read_bytes()
        with patch.object(settings, "agent_binary", return_value="cli"), patch.dict(os.environ, CODEX_HOME=self.root):
            command = engine.cli_command("codex", "x", "research")
        with patch.object(settings, "agent_binary", return_value="cli"), patch.dict(  # The CLI starts with this folder expanded.
                os.environ, CODEX_HOME="~/profile", HOME=self.root, USERPROFILE=self.root):
            Path(self.root, "profile").mkdir()
            Path(self.root, "profile/config.toml").write_text('[mcp_servers.work]\ncommand = "a"\n')
            self.assertIn('mcp_servers={"work"={enabled=false}}', engine.cli_command("codex", "x", "research"))
        self.assertIn('mcp_servers={"alpha"={enabled=false},"b.c"={enabled=false}}', command)
        self.assertNotIn("{personal_mcp_off}", command)
        self.assertEqual(config.read_bytes(), before)

    def test_nothing_that_a_repository_declares_starts_with_an_agent(self):
        """Its servers and hooks run outside the sandbox. Observed with the real programs: docs/roadmap/18-local-tools-context.md."""
        inner = Path(self.root, "repo", "app")
        for folder, text in ((inner, '[mcp_servers.near]\ncommand = "a"\n'), (inner.parent, '[mcp_servers.far]\nurl = "http://a"\n'),
                             (inner.parent.parent, '[mcp_servers.outside]\ncommand = "a"\n')):
            Path(folder, ".codex").mkdir(parents=True)
            Path(folder, ".codex/config.toml").write_text(text)
        Path(inner.parent, ".git").mkdir()
        with patch.object(settings, "agent_binary", return_value="cli"), patch.dict(os.environ, CODEX_HOME=self.root):
            command = engine.cli_command("codex", "x", "research", root=str(inner))
            claude = engine.cli_command("claude", "x", "implement", root=str(inner))
        self.assertIn('mcp_servers={"far"={enabled=false,url="off"},"near"={enabled=false,command="off"}}', command)
        self.assertNotIn("outside", " ".join(command))
        given = json.loads(claude[claude.index("--settings") + 1])
        self.assertEqual((given["disableAllHooks"], given["apiKeyHelper"]), (True, ""))

    def test_paid_usage_stops_the_running_call(self):
        for number, event in enumerate((limit_event(1, isUsingOverage=True),
                                        dict(type="system", subtype="init", apiKeySource="ANTHROPIC_API_KEY"))):
            with self.subTest(event["type"]), patch.object(store, "USAGE_DB", os.path.join(self.root, "%d.db" % number)):
                started = time.monotonic()
                result, _, _ = self.run_cli("claude", event, pause=40)
                self.assertLess(time.monotonic() - started, 20)
                self.assertNotEqual(result[0], 0)
                self.assertEqual(routing.check("claude", "sonnet")[0], "billing")

    def test_subscription_login_is_not_paid(self):
        for source in ("none", "oauth", None):
            self.assertFalse(routing.quota_sources.paid([dict(type="system", subtype="init", apiKeySource=source)]))

    def test_change_of_a_window_is_known_only_between_two_fresh_readings(self):
        done = dict(type="result", subtype="success", result="ok")
        reset = dict(resetsAt=time.time() + 5000)
        _, _, first = self.run_cli("claude", limit_event(0.10, **reset), done)
        self.assertEqual([(row["before"], row["after"], row["change"]) for row in first["quota"]], [(None, 10, None)])
        _, _, second = self.run_cli("claude", limit_event(0.125, **reset), done)
        self.assertEqual([(row["window"], row["before"], row["change"]) for row in second["quota"]], [("seven_day", 10, 2.5)])
        _, _, same = self.run_cli("claude", limit_event(0.125, **reset), done)
        self.assertEqual(same["quota"][0]["change"], 0)
        _, _, silent = self.run_cli("claude", done)
        self.assertIsNone(silent["quota"][0]["change"])
        with patch.object(routing, "FRESH_SECONDS", 0):
            _, _, old = self.run_cli("claude", limit_event(0.2, **reset), done)
        self.assertIsNone(old["quota"][0]["change"])
        self.assertIn("quota seven_day 10% -> 12.5% (+2.5 points)", bridge.usage_report({"task_id": "t"}))

    def test_one_codex_reading_serves_the_end_of_a_call_and_the_next_routing(self):
        clock = [time.time()]
        done = dict(type="turn.completed")
        with patch.object(routing.time, "time", side_effect=lambda: clock[0]):
            self.run_cli("codex", done)
            self.assertEqual(self.read.call_count, 1)  # The reading of the gate is still recent.
            clock[0] += 60
            self.run_cli("codex", done)
            self.assertEqual(self.read.call_count, 2)
            routing.check("codex")
            self.assertEqual(self.read.call_count, 2)


class Reserve(unittest.TestCase):
    """B05: development does not start when nothing is left for the audit."""
    setUp = test_routing.RoutingTests.setUp

    def test_margin_before_development_only(self):
        window = test_routing.window
        routing.quota_state.save("codex", [window("week", used=96, reset=900)], account="account")
        roles = routing.choose(None, 101, audit="audit")
        self.assertEqual((roles["availability"]["codex"], roles["worker"]), ("audit_reserve", "codex"))
        self.assertEqual(routing.choose(None, 102)["availability"]["codex"], "ready")
        routing.quota_state.save("claude", [window("week", used=97, reset=800)])
        roles = routing.choose(None, 103, audit="audit")
        self.assertEqual((roles["mode"], roles["retry_at"]), ("blocked", 800))


    def test_margin_is_the_one_of_the_audit_model(self):
        window = test_routing.window
        phases = {"plan": {"claude": [["sonnet", "medium"]]}, "audit": {"claude": [["opus", "medium"]]},
                  "critical_audit": {"claude": [["sonnet", "medium"]]}}
        for number, (row, reason) in enumerate(((window("seven_day_opus", used=97, reset=900, model="opus"), "audit_reserve"),
                              (window("seven_day_opus", status="rejected", reset=900, model="opus"), "quota"),
                              (window("seven_day_sonnet", used=97, reset=900, model="sonnet"), "ready"))):
            with self.subTest(reason), patch.dict(settings.PROFILES, mine=dict(phases=phases)), \
                    patch.object(store, "USAGE_DB", os.path.join(self.root, "%d.db" % number)):
                routing.quota_state.save("claude", [row])
                roles = routing.choose(None, 101, profile="mine", audit="audit")
                self.assertEqual(roles["availability"]["claude"], reason)
                self.assertEqual(roles["models"]["claude audit"], "opus medium")


class IndependentAudit(test_lot2.Repository):
    """Defects found by the final audit of PR #15, made by the other provider."""

    def test_unfinished_account_reading_authorizes_nothing(self):
        now = time.time()
        self.assertTrue(routing.quota_state.claim("codex", now, 300))
        with patch.object(routing, "PENDING_SECONDS", 0.5):
            self.assertEqual(routing.check("codex")[0], "unverified")
        routing.quota_sources.read_codex.assert_not_called()
        # A reading that never ended is made again after the short interval.
        with patch.object(routing.time, "time", return_value=now + routing.RESET_PROBE_SECONDS):
            self.assertEqual(routing.check("codex")[0], "ready")
        routing.quota_sources.read_codex.assert_called_once()

    def test_reading_of_another_process_is_awaited(self):
        now = time.time()
        routing.quota_state.claim("codex", now, 300)
        threading.Timer(1, routing.record, ("codex", "native_billing"), dict(now=now)).start()
        self.assertEqual(routing.check("codex")[0], "billing")

    def test_model_without_effort_keeps_its_phase(self):
        profile = {"phases": {"plan": {"codex": [["planner", ""]]}, "critical_audit": {"codex": [["auditor", ""]]}}}
        execute = test_lot2.REAL_EXECUTE
        with patch.dict(settings.PROFILES, mixed=profile), patch.object(engine, "cli_command", side_effect=ValueError("stop")) as command, \
                self.assertRaisesRegex(ValueError, "stop"):
            execute("codex", "x", "research", self.repo, 5, "mixed", "t", phase="critical_audit")
        self.assertEqual(tuple(command.call_args.args[4]), ("auditor", ""))

    def test_hook_that_rewrites_the_commit_is_undone(self):
        hook = Path(self.repo, ".git/hooks/pre-commit")
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho other > answer\ngit add answer\n", newline="\n")
        hook.chmod(0o755)
        with self.assertRaisesRegex(c.Blocked, "Git hook changed the approved content"):
            self.go()
        self.assertEqual(process.git(self.repo, "rev-parse", "HEAD").strip(), self.base)
        self.assertEqual(Path(self.repo, "answer").read_text().strip(), "other")

    def interrupted(self, phase):
        """Stop once the tree is integrated, before its commit."""
        self.count = Path(self.repo).parent / "count"
        self.data = Path(self.repo).parent / "data.txt"
        self.data.write_text("good")
        code = "import sys; open(%r, 'a').write('x'); assert open(sys.argv[1]).read() != 'bad'" % str(self.count)
        self.sync(commands=[[sys.executable, "-c", code, str(self.data)]])
        finish = engine.finish_task

        def stop(*args):
            finish(*args)
            store.progress("ticket", phase=phase)
            raise KeyboardInterrupt
        with patch.object(engine, "finish_task", side_effect=stop), self.assertRaises(KeyboardInterrupt):
            self.go()
        self.assertEqual(process.git(self.repo, "rev-parse", "HEAD").strip(), self.base)
        return list(self.calls)

    def test_changed_input_is_tested_before_a_resumed_commit(self):
        for phase in ("integrated", "integrating"):
            with self.subTest(phase):
                calls = self.interrupted(phase)
                self.data.write_text("bad")
                with self.assertRaisesRegex(c.Blocked, "no longer pass"):
                    self.go()
                self.assertEqual(process.git(self.repo, "rev-parse", "HEAD").strip(), self.base)
                self.data.write_text("new")
                with patch.dict(os.environ, ANOTHER_TERMINAL="1"):
                    self.assertEqual(self.go()["delivery"], "COMMITTED")
                self.assertEqual((self.calls, len(self.count.read_text())), (calls, 3))
            self.doCleanups()
            self.setUp()

    def test_check_made_before_the_work_is_not_a_proof(self):
        self.sync(checks=[dict(name="loads", stage="before", argv=[sys.executable, "-c", "pass"])])
        self.go()
        evidence = json.loads(engine.execute.call_args_list[-1].args[1].split("\n", 1)[1])
        self.assertEqual([check["name"] for check in evidence["checks_before_work"]], ["loads"])
        self.assertNotIn("checks", evidence)
        state = dict(store.progress("ticket"), worktree=self.repo)
        self.assertNotIn("loads", c.audit_references(state)[0])


class AuditContext(test_lot2.Repository):
    """B03: the reviewer receives the change and a short reading list instead of searching for them."""

    def evidence(self):
        prompt = engine.execute.call_args_list[-1].args[1]
        return prompt, json.loads(prompt.split("\n", 1)[1])

    def test_small_change_is_supplied(self):
        Path(self.repo, "caller.py").write_text("open('answer')")
        Path(self.repo, "other.py").write_text("nothing")
        process.git(self.repo, "add", ".")
        process.git(self.repo, "commit", "-m", "callers")
        self.go()
        prompt, evidence = self.evidence()
        self.assertEqual(evidence["sources"], {"caller.py": "open('answer')"})
        self.assertIn("+yes", evidence["diff"])
        self.assertIn("Inspect the supplied diff", prompt)

    def test_reviewer_knows_the_command_behind_each_result(self):
        self.go()
        prompt, evidence = self.evidence()
        policy = json.loads(os.environ["ORCHESTRATOR_POLICY"])
        self.assertEqual([test["argv"] for test in evidence["tests"]], policy["commands"])
        self.assertEqual({test["exit_code"] for test in evidence["tests"]}, {0})
        self.assertIn("Being unable to run them again is not a defect", prompt)

    def test_theoretical_limits_are_reported_without_blocking(self):
        self.go()
        prompt, _ = self.evidence()
        self.assertIn("FAIL only when the change breaks an approved criterion, a project rule, a test, a caller of this "
                      "repo or a public interface others can rely on", prompt)
        self.assertIn("a concrete security, data loss or delivery risk", prompt)
        # Real reviews refused a sound rounding for decimal settings of the caller that the request never mentioned.
        self.assertIn("Each finding names which one and shows a supported use that breaks it", prompt)
        self.assertIn("unusual settings of the caller or of a library", prompt)
        self.assertIn("values built to reach a technical limit", prompt)
        self.assertIn("are not findings: state them in evidence", prompt)

    def test_long_change_is_left_to_the_reviewer(self):
        with patch.object(c, "MAX_AUDIT_DIFF", 10):
            self.go()
        prompt, evidence = self.evidence()
        self.assertNotIn("diff", evidence)
        self.assertRegex(prompt, "Inspect git diff HEAD TREE -- PATH for the paths in files, where TREE is the last field below,")

    def test_fresh_graph_completes_the_text_search(self):
        graph = json.dumps(dict(
            nodes=[dict(id="a", source_file="src\\a.py"), dict(id="b", source_file="src/b.py"), dict(id="c", source_file="c.py")],
            links=[dict(source="a", target="b"), dict(source="b", target="c")]))
        self.assertEqual(search.related(self.repo, ["src/a.py"], ["src/a.py"], graph=graph), (["src/b.py"], False))
        Path(self.repo, "a_user.py").write_text("import prices")
        process.git(self.repo, "add", "a_user.py")
        self.assertEqual(search.related(self.repo, ["src/a.py", "prices.py"], ["src/a.py"], graph=graph), (["src/b.py", "a_user.py"], False))
        with patch.object(search, "mentions", return_value={"x.py", "y.py"}):
            self.assertEqual(search.related(self.repo, ["src/b.py"], ["src/b.py"], graph=graph)[0][:2], ["c.py", "x.py"])
        with patch.object(search, "mentions", side_effect=search.Incomplete):
            self.assertEqual(search.related(self.repo, ["src/a.py"], ["src/a.py"], graph=graph), (["src/b.py"], True))


if __name__ == "__main__":
    unittest.main()
