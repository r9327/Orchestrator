"""Each reason to stop has its own name, keeps the work and never becomes a repeated call."""
import json
import subprocess
import unittest
from unittest.mock import patch

from fixtures import CallCase, line, WorkflowCase
from src import cli_events, controller as c, engine, process, routing, settings, store

SESSION = dict(type="system", subtype="init", session_id="s1")


def command(name="pytest", code=1, status="completed"):
    return dict(type="item.completed", item=dict(type="command_execution", command=name, exit_code=code, status=status))


class Repetition(unittest.TestCase):
    def stuck(self, *events):
        stream = cli_events.EventStream()
        for event in events:
            stream.feed(line(**event))
        return stream.activity.stuck

    def test_the_same_failure_without_a_change_is_sterile(self):
        change = dict(type="item.completed", item=dict(type="file_change"))
        self.assertTrue(self.stuck(*[command()] * 6))
        self.assertFalse(self.stuck(*[command()] * 5))
        self.assertFalse(self.stuck(*[command()] * 5, change, *[command()] * 5))
        self.assertFalse(self.stuck(*[command(code=0)] * 9))
        self.assertFalse(self.stuck(*[command("test %d" % n) for n in range(9)]))

    def test_claude_reports_the_command_and_its_result_apart(self):
        def step(number, name="Bash", error=True, **data):
            use = dict(type="tool_use", id=str(number), name=name, input=data)
            answer = dict(type="tool_result", tool_use_id=str(number), is_error=error)
            return [dict(type="assistant", message=dict(id=number, content=[use])),
                    dict(type="user", message=dict(content=[answer]))]
        same = [event for n in range(5) for event in step(n, command="pytest")]
        self.assertTrue(self.stuck(*same, *step(9, command="pytest")))
        self.assertFalse(self.stuck(*same, *step(9, "Edit", False, file_path="a"), *step(10, command="pytest")))

    def test_a_declined_codex_command_is_a_refusal(self):
        stream = cli_events.EventStream()
        for event in (command(code=None, status="declined"), command(code=0)):
            stream.feed(line(**event))
        self.assertEqual(stream.activity.report()["refused"], 1)


class StoppedCall(CallCase):
    """The process itself is stopped, its session is kept and the provider stays usable."""

    def script(self, *events, then=""):
        return "".join("print(%r, flush=True); " % json.dumps(event) for event in events) + then

    def stopped(self, script):
        with patch.object(store, "progress") as progress, patch.object(routing, "record") as record:
            code, text, *_ = self.call(script, checkpoint={})
        record.assert_not_called()
        saved = next(call.kwargs for call in progress.call_args_list if call.kwargs)  # Before the quota is read.
        self.assertEqual((code, saved["session"], saved["attempt_metrics"]), (engine.STOPPED, "s1", None))
        self.assertEqual(saved["provider_issue"], text)
        return text

    def test_the_turn_limit(self):
        self.assertIn("turn limit", self.stopped(self.script(SESSION, dict(
            type="result", subtype="error_max_turns", is_error=True, session_id="s1", result="PASS"))))

    def test_a_sterile_repetition_ends_the_process(self):
        steps = []
        for number in range(6):
            steps += [dict(type="assistant", message=dict(id=number, content=[
                          dict(type="tool_use", id=str(number), name="Bash", input=dict(command="x"))])),
                      dict(type="user", message=dict(content=[dict(type="tool_result", tool_use_id=str(number), is_error=True)]))]
        self.assertIn("without changing a file", self.stopped(self.script(SESSION, *steps, then="import time; time.sleep(25)")))


class Workflow(WorkflowCase):
    def stop(self, wanted, value="stopped"):
        execute = engine.execute.side_effect

        def fake(agent, prompt, mode, cwd, *args, **kwargs):
            if mode == wanted and not self.calls[1:].count("stop"):
                execute(agent, prompt, mode, cwd, *args, **kwargs)
                self.calls[-1] = "stop"
                if mode == "implement":
                    store.progress("ticket", session="s1", provider_issue=value)
                return engine.STOPPED, value, False, {}, True
            return execute(agent, prompt, mode, cwd, *args, **kwargs)
        return patch.object(engine, "execute", side_effect=fake)

    def test_a_stopped_developer_waits_for_the_user_then_resumes(self):
        self.answers = ["partial", "yes"]
        with self.stop("implement"), self.assertRaisesRegex(c.Blocked, "stopped"):
            self.go()
        saved = store.progress("ticket")
        self.assertEqual((saved["session"], saved["phase"], self.calls), ("s1", "failed", ["research", "stop"]))
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual(self.calls, ["research", "stop", "implement", "research"])

    def test_an_empty_implementation_says_why(self):
        def nothing(agent, prompt, mode, cwd, *args, **kwargs):
            if mode == "research":
                return 0, "plan", False, {}, True
            store.progress("ticket", call_details=dict(activity=dict(refused=2)))
            return 0, "I could not start python.", False, {}, True
        with patch.object(engine, "execute", side_effect=nothing), \
                self.assertRaisesRegex(c.Blocked, "Empty implementation: 2 refused actions.*could not start python"):
            self.go()


class CodexSandbox(unittest.TestCase):
    """Codex runs commands under another Windows account. Its own sandbox answers without any model."""

    def setUp(self):
        engine.sandbox_starts.cache_clear()
        self.addCleanup(engine.sandbox_starts.cache_clear)
        self.enterContext(patch.object(settings, "agent_binary", return_value="codex.exe"))

    def starts(self, answer):
        engine.sandbox_starts.cache_clear()
        with patch.object(process, "run_local", side_effect=[answer]) as run:
            return engine.sandbox_starts("implement", "folder", ("python", "--version")), run.call_args.args[0]

    def test_only_a_proven_refusal_is_a_refusal(self):
        found, argv = self.starts((0, "Python 3", ""))
        self.assertTrue(found)
        self.assertEqual(argv, ["codex.exe", "sandbox", "-P", ":workspace", "-C", "folder", "--", "python", "--version"])
        # What Codex 0.179 says on Windows. The second one stopped a paid trial, because it was not recognized.
        for said in ("runner failed during SpawnChild: CreateProcessAsUserW failed: 5",
                     "runtime registration requires a client in the service's installed package family"):
            self.assertIs(self.starts((1, "windows sandbox failed: " + said, ""))[0], False)
        self.assertIs(self.starts((1, "CreateProcessAsUserW failed: 5", ""))[0], False)
        self.assertIsNone(self.starts((128, "fatal: not a git repository", ""))[0])
        self.assertIsNone(self.starts((2, "error: unrecognized subcommand 'sandbox'", ""))[0])
        self.assertIsNone(self.starts(subprocess.TimeoutExpired("codex", 1))[0])

    def test_an_unusable_sandbox_blocks_before_the_call(self):
        with patch.object(engine.os, "name", "nt"), patch.object(routing, "check", return_value=("ready", None)), \
                patch.object(settings, "trusted_policy", return_value={}), \
                patch.object(engine.capabilities, "missing", return_value={}), \
                patch.object(engine, "sandbox_starts", return_value=False), self.assertRaisesRegex(RuntimeError, "sandbox"):
            engine.launch_refusal("codex", None, "folder", "m", "research")

    def test_codex_runs_the_tests_only_where_it_can(self):
        commands = [["python", "-m", "unittest"]]
        with patch.object(engine.os, "name", "nt"):
            with patch.object(engine, "sandbox_starts", return_value=False):
                self.assertIn("do not run them", engine.test_advice("codex", ".", commands))
            with patch.object(engine, "sandbox_starts", return_value=None):
                self.assertIn("unittest", engine.test_advice("codex", ".", commands))
        self.assertIn("do not run them", engine.test_advice("claude", ".", commands))
