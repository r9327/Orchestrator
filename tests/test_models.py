"""The model, the effort and the login of each call, checked until its launch."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from fixtures import NO_CREDITS, record_launch, RoutingCase, window, WorkflowCase
from src import cli_events, controller as c, engine, process, routing, settings, store, validation


def limit_event(used, kind="seven_day", **extra):
    return dict(type="rate_limit_event", rate_limit_info=dict(
        dict(status="allowed", rateLimitType=kind, utilization=used, resetsAt=time.time() + 9000), **extra))


class Models(WorkflowCase):
    """Each phase has an approved model and effort, checked again at the launch."""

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
                record_launch(agent, args, kwargs)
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
                       {"plan": {"codex": [["x", "low"], "y"]}}):
            with self.subTest(phases), self.assertRaises(ValueError):
                settings.check_phases("mine", phases, settings.AGENTS)


class Launch(unittest.TestCase):
    """At the last gate, with a local program in place of the provider."""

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

    def test_a_long_silence_is_shown_and_recorded_but_never_stops_the_call(self):
        done = dict(type="result", subtype="success", result="ok")
        with patch.object(engine, "SILENCE", 0.3), contextlib.redirect_stderr(io.StringIO()) as said:
            result, _, details = self.run_cli("claude", done, pause=2)
        self.assertEqual(result[:2], (0, "ok"))
        self.assertRegex(said.getvalue(), r"claude has sent nothing for \d+ s\. The call goes on, for 60 s at most")
        self.assertGreater(details["silence_s"], 1.5)
        # Something arrives just after the minute: the silence was said before.
        stream, said = cli_events.EventStream(), io.StringIO()
        with patch.object(engine, "SILENCE", 1), contextlib.redirect_stderr(said), engine.silence_shown("claude", stream, 60):
            time.sleep(.2)
            stream.feed(b"x")
            time.sleep(1.12)
            stream.feed(b"x")
        self.assertIn("sent nothing", said.getvalue())
        with contextlib.redirect_stderr(io.StringIO()) as said:
            self.run_cli("claude", done)
        self.assertNotIn("sent nothing", said.getvalue())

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
        """Its servers and hooks run outside the sandbox. Observed with the real programs: docs/archive/roadmap/18-local-tools-context.md."""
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
        for number, event in enumerate((limit_event(1, isUsingOverage=True), limit_event(1, overageEnabled=True),
                                        dict(type="system", subtype="init", apiKeySource="ANTHROPIC_API_KEY"))):
            with self.subTest(event["type"]), patch.object(store, "USAGE_DB", os.path.join(self.root, "%d.db" % number)):
                started = time.monotonic()
                result, _, _ = self.run_cli("claude", event, pause=40)
                self.assertLess(time.monotonic() - started, 20)
                self.assertNotEqual(result[0], 0)
                self.assertEqual(routing.check("claude", "sonnet")[0], "billing")

    def test_subscription_login_is_not_paid(self):
        for source in ("none", "oauth", None):
            self.assertFalse(routing.quota_sources.paid("claude", [dict(type="system", subtype="init", apiKeySource=source)]))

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


class Reserve(RoutingCase):
    """Development does not start when nothing is left for the audit."""

    def test_margin_before_development_only(self):
        routing.quota_state.save("codex", [window("week", used=96, reset=900)], account="account")
        roles = routing.choose(None, 101, audit="audit")
        self.assertEqual((roles["availability"]["codex"], roles["worker"]), ("audit_reserve", "codex"))
        self.assertEqual(routing.choose(None, 102)["availability"]["codex"], "ready")
        routing.quota_state.save("claude", [window("week", used=97, reset=800)])
        roles = routing.choose(None, 103, audit="audit")
        self.assertEqual((roles["mode"], roles["retry_at"]), ("blocked", 800))


    def test_margin_is_the_one_of_the_audit_model(self):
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


class Technical(unittest.TestCase):
    """One login reading serves the routing and the launch, until something can have changed it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.binary = self.home / "codex.exe"
        for path in (self.binary, self.home / "auth.json"):
            path.write_text("one")
        self.enterContext(patch.dict(routing._LOGINS, clear=True))
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(self.home)))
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
