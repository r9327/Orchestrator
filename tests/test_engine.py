"""One agent call: its command, its answer, its budget, its process, and the checks of its work."""
import contextlib
import json
import os
import signal
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from test_routing import NO_CREDITS
from fixtures import seed_repository
from src import cli_events, engine, process, settings, store


def decoded(agent, raw):
    return cli_events.extract_usage(agent, raw, cli_events.json_events(raw))


class CommandTests(unittest.TestCase):
    def test_codex_uses_separate_models_and_restricted_modes(self):
        agents = dict(settings.AGENTS)
        agents["codex"] = dict(agents["codex"], preferred_models={"research": "gpt-6.1-terra", "implement": "gpt-6-luna"})
        with mock.patch.object(settings, "AGENTS", agents):
            with mock.patch.object(settings, "PROFILES", {"native": {"models": {}}}):
                with mock.patch.object(settings, "agent_binary", return_value="/bin/codex"), \
                        mock.patch.object(engine, "personal_mcp_off", return_value=[]):
                    research = engine.cli_command("codex", "inspect this", "research")
                    implementation = engine.cli_command("codex", "edit this", "implement")
        self.assertEqual(research, ["/bin/codex", "exec", "--ephemeral", "--sandbox", "read-only", "--skip-git-repo-check", *settings.CODEX_MINIMAL[:-1], "--json", "--model", "gpt-6.1-terra", "--", "inspect this"])
        self.assertEqual(implementation, ["/bin/codex", "exec", "--ephemeral", "--sandbox", "workspace-write", "--skip-git-repo-check", *settings.CODEX_MINIMAL[:-1], "--json", "--model", "gpt-6-luna", "--", "edit this"])

    def test_claude_prompt_is_after_option_separator(self):
        with mock.patch.object(settings, "agent_binary", return_value="/bin/claude"):
            command = engine.cli_command("claude", "--review this", "implement")
        self.assertEqual(command[-2:], ["--", "--review this"])
        self.assertIn("acceptEdits", command)

    def test_agent_binary_uses_named_override(self):
        with mock.patch.dict(os.environ, {"CLAUDE_BIN": "/bin/claude"}):
            with mock.patch("os.path.isfile", return_value=True):
                self.assertEqual(settings.agent_binary("claude"), "/bin/claude")

    def test_profile_model_is_added_to_native_command(self):
        agents = dict(settings.AGENTS)
        agents["claude"] = dict(agents["claude"], preferred_models={"research": "haiku", "implement": "sonnet"})
        with mock.patch.object(settings, "AGENTS", agents):
            with mock.patch.object(settings, "PROFILES", {"native": {"models": {}}, "strong": {"models": {"claude": "opus"}}}):
                with mock.patch.object(settings, "agent_binary", return_value="/bin/claude"):
                    command = engine.cli_command("claude", "review this", "research", "strong")
                    default_command = engine.cli_command("claude", "review this", "research")
        self.assertIn("opus", command)
        self.assertNotIn("haiku", command)
        self.assertIn("haiku", default_command)

    def test_agent_can_choose_a_different_model_for_implementation(self):
        agents = dict(settings.AGENTS)
        agents["claude"] = dict(agents["claude"], preferred_models={"research": "opus", "implement": "sonnet"})
        with mock.patch.object(settings, "AGENTS", agents):
            with mock.patch.object(settings, "PROFILES", {"native": {"models": {}}}):
                with mock.patch.object(settings, "agent_binary", return_value="/bin/claude"):
                    research = engine.cli_command("claude", "task", "research")
                    implementation = engine.cli_command("claude", "task", "implement")
        self.assertIn("opus", research)
        self.assertIn("sonnet", implementation)

    def test_only_claude_and_codex_can_be_configured(self):
        for config in (dict(agents=dict(other=dict(preferred_model="x"))), dict(agents=dict(mine=dict(command="mine")))):
            with self.subTest(config), self.assertRaisesRegex(ValueError, "not supported: only codex and claude are. Remove it"):
                settings.load_config(config)
        self.assertEqual(set(settings.load_config(dict(agents=dict(other=dict(enabled=False))))[0]), {"codex", "claude"})


class UsageTests(unittest.TestCase):
    def test_structured_cli_failure_overrides_zero_exit(self):
        self.assertEqual(cli_events.agent_exit_status("codex", 0, cli_events.json_events('{"type":"turn.failed"}')), 1)

    def test_claude_structured_failure_overrides_zero_exit(self):
        for payload in (
                {"type": "result", "is_error": True},
                {"type": "result", "subtype": "error_max_turns"}):
            with self.subTest(payload=payload):
                self.assertEqual(cli_events.agent_exit_status("claude", 0, cli_events.json_events(json.dumps(payload))), 1)
                self.assertEqual(cli_events.agent_exit_status("claude", 7, cli_events.json_events(json.dumps(payload))), 7)
        self.assertEqual(cli_events.agent_exit_status("claude", 0, cli_events.json_events('{"type":"result","subtype":"success","is_error":false}')), 0)

    def test_codex_json_stream_reports_usage_and_final_answer(self):
        raw = '\n'.join([
            '{"type":"item.completed","item":{"type":"agent_message","text":"READY"}}',
            '{"type":"turn.completed","usage":{"input_tokens":120,"cached_input_tokens":80,"output_tokens":15}}',
        ])
        answer, usage = decoded("codex", raw)
        self.assertEqual(answer, "READY")
        self.assertEqual(usage, {"input_tokens": 120, "output_tokens": 15, "cached_input_tokens": 80})

    def test_claude_json_usage(self):
        answer, usage = decoded("claude", '{"result":"Done","usage":{"input_tokens":10,"output_tokens":4,"cache_read_input_tokens":7}}')
        self.assertEqual((answer, usage["cached_input_tokens"]), ("Done", 7))

    def test_extract_usage_preserves_truncation_marker(self):
        raw = "...[earlier output truncated]\n" + '{"result":"Done","usage":{"input_tokens":4,"output_tokens":2}}'
        answer, usage = decoded("claude", raw)
        self.assertEqual(answer, "...[earlier output truncated]\nDone")
        self.assertEqual(usage, {"input_tokens": 4, "output_tokens": 2})

    def test_the_call_journal_keeps_counters_and_no_text(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "usage.sqlite3")
            with mock.patch.object(store, "USAGE_DB", path):
                store.store_usage("task-demo", "codex", "gpt-6-luna", "implement", 0, False, 2.5,
                                  {"input_tokens": 100, "output_tokens": 0})
            with contextlib.closing(sqlite3.connect(path)) as database:
                columns = {row[1] for row in database.execute("PRAGMA table_info(agent_calls)")}
                counters = database.execute("SELECT input_tokens, output_tokens, total_tokens FROM agent_calls").fetchall()
        self.assertEqual(counters, [(100, 0, None)])  # Zero is a value. A counter that was not reported is not one.
        self.assertFalse({"prompt", "response"} & columns)


class BudgetTests(unittest.TestCase):
    def test_budget_counts_parallel_calls_and_rejects_the_fifth(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "usage.sqlite3")
            self.enterContext(mock.patch.object(store, "USAGE_DB", path))
            store.reserve_agent_calls("task-budget", ["codex", "claude"])
            store.reserve_agent_calls("task-budget", ["codex"])
            store.reserve_agent_calls("task-budget", ["claude"])
            with self.assertRaisesRegex(ValueError, "used 4/4"):
                store.reserve_agent_calls("task-budget", ["claude"])
            store.reserve_agent_calls("another", ["claude"])  # Each task has its own budget.
            self.assertEqual((store.used_slots("task-budget")[0], store.used_slots("another")[0]), (4, 1))

    def test_budget_limits_distinct_agents(self):
        with tempfile.TemporaryDirectory() as directory:
            self.enterContext(mock.patch.object(store, "USAGE_DB", os.path.join(directory, "usage.sqlite3")))
            self.enterContext(mock.patch.object(settings, "MAX_SESSION_PEERS", 1))
            store.reserve_agent_calls("task-peers", ["claude"])
            with self.assertRaisesRegex(ValueError, "limit is 1"):
                store.reserve_agent_calls("task-peers", ["codex"])

    def test_a_call_over_the_budget_is_rejected_before_its_launch(self):
        with tempfile.TemporaryDirectory() as directory:
            self.enterContext(mock.patch.object(store, "USAGE_DB", os.path.join(directory, "usage.sqlite3")))
            with mock.patch.object(engine, "launch_refusal", return_value=None), \
                    mock.patch("src.routing.measure", return_value=[]), \
                    mock.patch.object(engine, "cli_command", return_value=["claude", "--", "x"]), \
                    mock.patch.object(process, "run_local", return_value=(0, "ok", "")) as run:
                def call():
                    return engine.execute("claude", "x", "research", directory, 10, task_id="task-one", reserve=True)
                for _ in range(4):
                    call()
                with self.assertRaisesRegex(ValueError, "used 4/4"):
                    call()
        self.assertEqual(run.call_count, 4)

    def test_agent_calls_require_a_stable_task_id(self):
        with self.assertRaisesRegex(ValueError, "task_id is required"):
            store.required_task_id({})
        self.assertEqual(store.required_task_id({"task_id": "task-ok"}), "task-ok")

    def test_session_limits_can_be_configured_and_validated(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "config.json")
            with open(path, "w", encoding="utf-8") as output:
                json.dump({"max_session_calls": 8, "max_session_peers": 4}, output)
            _, _, _, max_calls, max_peers = settings.load_config(settings.user_file(path))
            self.assertEqual((max_calls, max_peers), (8, 4))

            with open(path, "w", encoding="utf-8") as output:
                json.dump({"max_session_calls": 0}, output)
            with self.assertRaisesRegex(ValueError, "positive integer"):
                settings.load_config(settings.user_file(path))


class ProcessCancellationTests(unittest.TestCase):
    def test_a_cancelled_call_ends_with_its_process(self):
        """What the pipeline does with a lot written ahead: it marks the call, then stops its process."""
        with tempfile.TemporaryDirectory() as directory:
            event, codes = threading.Event(), []
            command = [sys.executable, "-c", "import time; time.sleep(30)"]
            worker = threading.Thread(target=lambda: codes.append(process.run_local(command, directory, 20, event)[0]))
            worker.start()
            deadline = time.monotonic() + 5
            while not process.ACTIVE_CHILD_GROUPS and time.monotonic() < deadline:
                time.sleep(0.01)
            event.set()
            process.stop_active_children()
            worker.join(5)
            self.assertFalse(worker.is_alive())
            self.assertEqual((codes, process.ACTIVE_CHILD_GROUPS), ([130], set()))

    def test_bounded_stream_marks_truncation_across_multiple_and_exact_chunks(self):
        class ChunkStream:
            def __init__(self, chunks):
                self._chunks = iter(chunks)
            def read(self, _size):
                return next(self._chunks, b"")

        collect, read_text = process.read_bounded_stream(ChunkStream([b"HEAD", b"X" * 8]), max_bytes=8)
        collect()
        self.assertEqual(read_text(), "...[earlier output truncated]\n" + "X" * 8)

        collect2, read_text2 = process.read_bounded_stream(ChunkStream([b"12345", b"67890", b"AB"]), max_bytes=8)
        collect2()
        self.assertEqual(read_text2(), "...[earlier output truncated]\n567890AB")

    def test_stop_active_children_escalates_to_sigkill(self):
        process.ACTIVE_CHILD_GROUPS.add(999999)
        try:
            with mock.patch.object(process, "signal_child_group") as kill_mock:
                process.stop_active_children(grace_seconds=0.05)
            signals = [call.args[1] for call in kill_mock.call_args_list]
            self.assertEqual(signals, [signal.SIGTERM, process.KILL_SIGNAL])
        finally:
            process.ACTIVE_CHILD_GROUPS.discard(999999)

    def test_drain_reader_signals_stuck_grandchild_group(self):
        fake_reader = mock.Mock()
        fake_reader.is_alive.side_effect = [True, True]
        with mock.patch.object(process, "signal_child_group") as kill_mock:
            process.drain_reader(fake_reader, 12345)
        self.assertEqual(
            [call.args for call in kill_mock.call_args_list],
            [(12345, signal.SIGTERM), (12345, process.KILL_SIGNAL)],
        )


class AcceptanceTests(unittest.TestCase):
    def test_validate_acceptance_requires_argv_lists(self):
        self.assertEqual(settings.validate_acceptance(None), [])
        self.assertEqual(settings.validate_acceptance([["python", "-m", "unittest"]]), [["python", "-m", "unittest"]])
        with self.assertRaisesRegex(ValueError, "acceptance_commands"):
            settings.validate_acceptance("python -m unittest")
        with self.assertRaisesRegex(ValueError, "argv"):
            settings.validate_acceptance([["python"] * 40])
        with self.assertRaisesRegex(ValueError, "argv"):
            settings.validate_acceptance([[]])
        with self.assertRaisesRegex(ValueError, "acceptance_timeout"):
            settings.validate_acceptance_timeout(0)
        with self.assertRaisesRegex(ValueError, "acceptance_timeout"):
            settings.validate_acceptance_timeout(True)

    def test_run_acceptance_stops_at_first_failure(self):
        ok = [sys.executable, "-c", "print('ok')"]
        fail = [sys.executable, "-c", "import sys; sys.exit(3)"]
        with tempfile.TemporaryDirectory() as directory:
            records, passed, output = process.run_acceptance_commands(directory, [ok, fail, ok], 30)
        self.assertFalse(passed)
        self.assertEqual([record["exit_code"] for record in records], [0, 3, None])
        self.assertTrue(records[2]["skipped"])
        self.assertTrue(output.startswith("$ ") and "sys.exit(3)" in output and "print('ok')" not in output)  # Only the failure.

    def test_run_acceptance_timeout_is_a_failure(self):
        sleep = [sys.executable, "-c", "import time; time.sleep(30)"]
        with tempfile.TemporaryDirectory() as directory:
            records, passed, _output = process.run_acceptance_commands(directory, [sleep], 1)
        self.assertFalse(passed)
        self.assertEqual(records[0]["exit_code"], 124)
        self.assertTrue(records[0]["timed_out"])


class ImplementAcceptanceTests(unittest.TestCase):
    def make_repo(self, home):
        return seed_repository(os.path.join(home, "repo"), "work/test", {"seed.txt": "seed\n"})

    def fake_execute(self, *args, **kwargs):
        cwd = args[3]
        with open(os.path.join(cwd, "result.txt"), "w", encoding="utf-8") as output:
            output.write("done\n")
        return 0, "implemented", False, {"input_tokens": 5}, True

    def test_implement_runs_acceptance_and_records_outcome(self):
        with tempfile.TemporaryDirectory() as directory:
            home = os.path.realpath(directory)
            repo = self.make_repo(home)
            usage_path = os.path.join(home, "usage.sqlite3")
            head = process.git(repo, "rev-parse", "HEAD").strip()
            check = [sys.executable, "-c",
                     "import pathlib; assert pathlib.Path('result.txt').read_text().strip() == 'done'"]
            policy = json.dumps({"repo": repo, "branch": "work/test", "commands": [check]})
            with mock.patch.dict(os.environ, ORCHESTRATOR_POLICY=policy), \
                    mock.patch.object(settings, "HOME", home), \
                    mock.patch.object(store, "USAGE_DB", usage_path), \
                    mock.patch.object(engine, "execute", side_effect=self.fake_execute):
                report, okay = engine.implement(
                    "codex", "make result.txt", repo, None, "task-acc", "chat-acc",
                    acceptance_commands=[check], acceptance_timeout=60)
                self.assertTrue(okay, report)
                self.assertEqual(store.progress("task-acc")["phase"], "validated")
                with contextlib.closing(sqlite3.connect(usage_path)) as database:
                    database.row_factory = sqlite3.Row
                    row = database.execute("SELECT * FROM agent_calls WHERE task_id = 'task-acc'").fetchone()
            self.assertEqual((row["acceptance_status"], row["session_id"], row["profile"], row["base_commit"]),
                             ("passed", "chat-acc", "native", head))
            self.assertEqual(len(row["diff_hash"]), 64)
            records = json.loads(row["acceptance_json"])
            self.assertEqual((records[0]["exit_code"], records[0]["argv"]), (0, check))

    def test_host_policy_and_mutating_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.realpath(tmp)
            repo = self.make_repo(home)
            command = [sys.executable, "-c", "open('result.txt','w').write('different')"]
            policy = json.dumps({"repo": repo, "branch": "work/test", "commands": [command]})
            with mock.patch.dict(os.environ, ORCHESTRATOR_POLICY=policy), \
                    mock.patch.object(settings, "HOME", home), \
                    mock.patch.object(store, "USAGE_DB", os.path.join(home, "usage.sqlite3")), \
                    mock.patch.object(engine, "execute", side_effect=self.fake_execute) as execute:
                args = ("codex", "edit", repo, None, "task", "chat")
                with self.assertRaisesRegex(ValueError, "host-approved"):
                    engine.implement(*args, acceptance_commands=[["unapproved"]])
                execute.assert_not_called()
                report, okay = engine.implement(*args, acceptance_commands=[command])
                self.assertFalse(okay)
                self.assertIn("Validation changed", report)
                self.assertEqual(store.progress("task")["phase"], "failed")
                with mock.patch.object(engine, "execute", side_effect=self.fake_execute):
                    with mock.patch.object(process, "run_acceptance_commands",
                                           side_effect=lambda *a: (os.environ.update(
                                               ORCHESTRATOR_POLICY="{}"), True, "")):
                        report, okay = engine.implement(*args, acceptance_commands=[command])
                        self.assertFalse(okay)

    def test_resume_worktree_and_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.realpath(tmp)
            repo = self.make_repo(home)
            command = [sys.executable, "-c", "assert open('result.txt').read().strip() == 'done'"]
            policy = json.dumps({"repo": repo, "branch": "work/test", "commands": [command]})
            with mock.patch.dict(os.environ, ORCHESTRATOR_POLICY=policy), \
                    mock.patch.object(settings, "HOME", home), \
                    mock.patch.object(store, "USAGE_DB", os.path.join(home, "usage.sqlite3")):
                args = ("codex", "edit", repo, None, "stable", "chat")
                def reserved(*a, **kw):
                    self.assertTrue(kw["reserve"])
                    store.reserve_agent_calls("stable", ["codex"])
                    return 0, "", False, {}, False
                def interrupted(*a, **kw):
                    reserved(*a, **kw)
                    self.fake_execute(*a)
                    store.progress("stable", session="real-id")
                    raise KeyboardInterrupt
                with mock.patch.object(engine, "execute", side_effect=interrupted):
                    with self.assertRaises(KeyboardInterrupt):
                        engine.implement(*args, acceptance_commands=[command])
                before = store.progress("stable")
                with mock.patch.object(engine, "execute", side_effect=reserved) as execute:
                    with mock.patch.object(process, "run_acceptance_commands", side_effect=KeyboardInterrupt):
                        with self.assertRaises(KeyboardInterrupt):
                            engine.implement(*args, acceptance_commands=[command])
                    report, ok = engine.implement(*args, acceptance_commands=[command])
                    self.assertTrue(ok, report)
                    self.assertEqual(execute.call_args.kwargs["checkpoint"]["session"], "real-id")
                    self.assertEqual(before["worktree"], store.progress("stable")["worktree"])
                    self.assertEqual(store.used_slots("stable")[0], 2)
                    report, ok = engine.implement(*args, acceptance_commands=[command])
                    self.assertTrue(ok, report)
                    self.assertIn("Reused", report)
                    execute.assert_called_once()
                    process.git(repo, "commit", "--allow-empty", "-m", "advance")
                    with self.assertRaisesRegex(RuntimeError, "base"):
                        engine.implement(*args, acceptance_commands=[command])

    def test_expired_session_preserves_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "usage.sqlite3")
            self.enterContext(mock.patch.object(store, "USAGE_DB", path))
            store.reserve_agent_calls("ticket", ["codex"])
            command = [sys.executable, "-c", "print('session not found');exit(1)"]
            with mock.patch.object(store, "USAGE_DB", path), \
                    mock.patch("src.routing.preflight", return_value="ready"), \
                    mock.patch("src.routing.quota_sources.read_codex", return_value=("account", [NO_CREDITS], ())), \
                    mock.patch.object(engine, "cli_command", return_value=command + ["--", "task"]):
                store.progress("ticket", session="expired")
                engine.execute("codex", "task", "implement", tmp, 10, task_id="ticket",
                               defer_store=True, checkpoint=store.progress("ticket"))
                self.assertIsNone(store.progress("ticket")["session"])
                self.assertEqual(store.used_slots("ticket")[0], 1)

    def test_observed_sessions(self):
        self.assertEqual(cli_events.observed_session("codex", cli_events.json_events('{"type":"thread.started","thread_id":"abc"}')), "abc")
        self.assertEqual(cli_events.observed_session("claude", cli_events.json_events('{"type":"result","session_id":"def"}')), "def")
        self.assertIsNone(cli_events.observed_session("codex", cli_events.json_events('{"thread_id":"untrusted"}')))
        self.assertEqual(engine.session_command("codex", ["codex", "exec", "--ephemeral", "--", "fix"], "abc"),
                         ["codex", "exec", "resume", "abc", "--", "fix"])
        self.assertEqual(engine.session_command("claude", ["claude", "--", "fix"], "def"),
                         ["claude", "--resume", "def", "--", "fix"])

    def test_a_marker_inside_a_task_arrives_unchanged(self):
        task = "Keep {mode}, {model}, {effort}, {agent}, {task} and {personal_mcp_off} \\1"
        with mock.patch.object(settings, "agent_binary", return_value="cli"):
            for agent in ("codex", "claude"):
                self.assertEqual(engine.cli_command(agent, task, "research")[-1], task)

    def test_a_prompt_too_long_for_a_command_line_still_reaches_the_agent(self):
        show = "import json, sys; print(json.dumps([sys.argv[1:], len(sys.stdin.buffer.read().decode('utf-8'))]))"
        long = "é\"\n" * 11000
        for agent, prompt, expected in (("codex", "short", [["--", "short"], 0]), ("codex", long, [["-"], len(long)]),
                                        ("codex", "\U0001F600" * 20000, [["-"], 20000]), ("claude", long, [[], len(long)])):
            with self.subTest(agent, size=len(prompt)):
                code, output, _, failure = engine.run_cli(agent, [sys.executable, "-c", show, "--", prompt], None, 30, None, None,
                                                          cli_events.EventStream(), None)
                self.assertEqual((code, failure, json.loads(output)), (0, None, expected))
        resumed = engine.session_command("codex", ["codex", "exec", "--ephemeral", "--", long], "abc")
        self.assertEqual(engine.from_stdin("codex", resumed), (["codex", "exec", "resume", "abc", "-"], long))

    def test_failed_acceptance_marks_implementation_as_error(self):
        with tempfile.TemporaryDirectory() as directory:
            home = os.path.realpath(directory)
            repo = self.make_repo(home)
            usage_path = os.path.join(home, "usage.sqlite3")
            fail = [sys.executable, "-c", "import sys; sys.exit(3)"]
            policy = json.dumps({"repo": repo, "branch": "work/test", "commands": [fail]})
            with mock.patch.dict(os.environ, ORCHESTRATOR_POLICY=policy), \
                    mock.patch.object(settings, "HOME", home), \
                    mock.patch.object(store, "USAGE_DB", usage_path), \
                    mock.patch.object(engine, "execute", side_effect=self.fake_execute):
                report, okay = engine.implement("codex", "make result.txt", repo, None, "task-fail", "chat-fail", acceptance_commands=[fail])
                with contextlib.closing(sqlite3.connect(usage_path)) as database:
                    status = database.execute("SELECT acceptance_status FROM agent_calls").fetchone()[0]
            self.assertFalse(okay)
            self.assertIn("exit code 3", report)
            self.assertEqual(status, "failed")

    def test_implement_without_acceptance_rejected_before_launch(self):
        with mock.patch.object(engine, "execute") as execute, mock.patch.object(process, "git") as git, \
                self.assertRaisesRegex(ValueError, "acceptance_commands are required"):
            engine.implement("codex", "edit", ".", None, "task-plain", "chat-plain")
        execute.assert_not_called()
        git.assert_not_called()


class OutcomeMigrationTests(unittest.TestCase):
    def test_old_usage_database_gains_outcome_columns(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "usage.sqlite3")
            with contextlib.closing(sqlite3.connect(path)) as database, database:
                database.execute("""CREATE TABLE agent_calls (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL, agent TEXT NOT NULL,
                    model TEXT NOT NULL, mode TEXT NOT NULL, created_at TEXT NOT NULL,
                    exit_code INTEGER NOT NULL, timed_out INTEGER NOT NULL, duration_seconds REAL NOT NULL,
                    usage_reported INTEGER NOT NULL, input_tokens INTEGER, output_tokens INTEGER,
                    cached_input_tokens INTEGER, cache_write_tokens INTEGER, reasoning_tokens INTEGER,
                    total_tokens INTEGER)""")
                database.execute(
                    "INSERT INTO agent_calls (task_id, agent, model, mode, created_at, exit_code, timed_out,"
                    " duration_seconds, usage_reported, input_tokens) VALUES"
                    " ('task-old', 'codex', 'gpt-a', 'implement', '2026-01-01T00:00:00Z', 0, 0, 1.0, 1, 10)")
            with mock.patch.object(store, "USAGE_DB", path):
                store.store_usage("task-old", "codex", "gpt-a", "implement", 0, False, 1.0, {"input_tokens": 20},
                                   session_id="chat-old", profile="native",
                                   acceptance_status="passed", acceptance=[{"argv": ["python"], "exit_code": 0}])
            with contextlib.closing(sqlite3.connect(path)) as database:
                rows = database.execute("SELECT input_tokens, session_id, acceptance_status FROM agent_calls ORDER BY id").fetchall()
            self.assertEqual(rows, [(10, None, None), (20, "chat-old", "passed")])


if __name__ == "__main__":
    unittest.main()
