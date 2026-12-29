import signal
import contextlib
import concurrent.futures
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from test_routing import NO_CREDITS
from fixtures import seed_repository
from src import agent_orchestrator as bridge, cli_events, engine, process, settings, store, workspace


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

    def test_agy_receives_prompt_as_print_value(self):
        agents = dict(settings.AGENTS)
        agents["agy"] = {key: value for key, value in agents["agy"].items() if key != "preferred_models"}
        with mock.patch.object(settings, "AGENTS", agents):
            with mock.patch.object(settings, "agent_binary", return_value="/bin/agy"):
                command = engine.cli_command("agy", "--review this", "research")
        self.assertEqual(command, ["/bin/agy", "--mode", "plan", "--output-format", "json", "--print=--review this"])

    def test_claude_prompt_is_after_option_separator(self):
        with mock.patch.object(settings, "agent_binary", return_value="/bin/claude"):
            command = engine.cli_command("claude", "--review this", "implement")
        self.assertEqual(command[-2:], ["--", "--review this"])
        self.assertIn("acceptEdits", command)

    def test_opencode_implementation_is_explicitly_automatic(self):
        with mock.patch.object(settings, "agent_binary", return_value="/bin/opencode"):
            command = engine.cli_command("opencode", "implement task", "implement")
        self.assertIn("--standalone", command)
        self.assertIn("--auto", command)
        self.assertEqual(command[-2:], ["--", "implement task"])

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

    def test_config_can_register_a_generic_agent(self):
        config = {
            "default_profile": "native",
            "profiles": {"native": {"description": "CLI default", "models": {}}},
            "agents": {
                "my-agent": {
                    "command": "my-agent", "label": "My agent",
                    "args": {"research": ["--plan"], "implement": ["--edit"]},
                    "task_args": {"research": ["--prompt", "{task}"], "implement": ["--prompt", "{task}"]},
                    "model_args": ["--model", "{model}"], "preferred_models": {"research": "model-x"},
                }
            },
        }
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "config.json")
            with open(path, "w", encoding="utf-8") as output:
                json.dump(config, output)
            agents, profiles, default = settings.load_config(settings.user_file(path))[:3]
        self.assertEqual(default, "native")
        self.assertEqual(agents["my-agent"]["preferred_models"]["research"], "model-x")
        self.assertIn("native", profiles)

    def test_custom_agent_command_template_uses_separate_arguments(self):
        spec = {
            "command": "my-agent", "label": "My agent", "preferred_model": "model-x",
            "model_args": ["--model", "{model}"],
            "args": {"research": ["--plan"], "implement": ["--edit"]},
            "task_args": {"research": ["--prompt", "{task}"], "implement": ["--prompt", "{task}"]},
        }
        with mock.patch.dict(settings.AGENTS, {"my-agent": spec}):
            with mock.patch.object(settings, "agent_binary", return_value="/bin/my-agent"):
                command = engine.cli_command("my-agent", "task with spaces", "implement")
        self.assertEqual(command, ["/bin/my-agent", "--edit", "--model", "model-x", "--prompt", "task with spaces"])


class UsageTests(unittest.TestCase):
    def test_structured_cli_failure_overrides_zero_exit(self):
        self.assertEqual(cli_events.agent_exit_status("agy", 0, cli_events.json_events('{"status":"ERROR","error":"permission denied"}')), 1)
        self.assertEqual(cli_events.agent_exit_status("agy", 0, cli_events.json_events('{"status":"SUCCESS","response":"ok"}')), 0)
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

    def test_claude_and_agy_json_usage(self):
        claude, claude_usage = decoded("claude", '{"result":"Done","usage":{"input_tokens":10,"output_tokens":4,"cache_read_input_tokens":7}}')
        agy, agy_usage = decoded("agy", '{"response":"Done","usage":{"input_tokens":10,"output_tokens":4,"thinking_tokens":2,"total_tokens":14}}')
        self.assertEqual((claude, claude_usage["cached_input_tokens"]), ("Done", 7))
        self.assertEqual((agy, agy_usage["reasoning_tokens"], agy_usage["total_tokens"]), ("Done", 2, 14))

    def test_opencode_step_usage_and_missing_usage_label(self):
        raw = '{"type":"step_finish","part":{"tokens":{"input":30,"output":8,"reasoning":3,"cache":{"read":20,"write":1}}}}'
        _, usage = decoded("opencode", raw)
        self.assertEqual(usage["input_tokens"], 30)
        self.assertEqual(usage["cached_input_tokens"], 20)
        self.assertEqual(usage["reasoning_tokens"], 3)
        self.assertIn("not reported", bridge.usage_summary(None))

    def test_extract_usage_preserves_truncation_marker(self):
        raw = "...[earlier output truncated]\n" + '{"result":"Done","usage":{"input_tokens":4,"output_tokens":2}}'
        answer, usage = decoded("claude", raw)
        self.assertEqual(answer, "...[earlier output truncated]\nDone")
        self.assertEqual(usage, {"input_tokens": 4, "output_tokens": 2})

    def test_usage_ledger_groups_calls_without_storing_prompts(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "usage.sqlite3")
            with mock.patch.object(store, "USAGE_DB", path):
                store.store_usage("task-demo", "codex", "gpt-6-luna", "implement", 0, False, 2.5,
                                   {"input_tokens": 100, "output_tokens": 20, "cached_input_tokens": 60})
                store.store_usage("task-demo", "claude", "sonnet", "research", 0, False, 1.0,
                                   {"input_tokens": 50, "output_tokens": 10, "total_tokens": 60})
                detail = bridge.usage_report({"task_id": "task-demo"})
                recent = bridge.usage_report({"limit": 5})
            self.assertIn("2 calls", detail)
            self.assertIn("codex / gpt-6-luna: 1 calls, 1 with usage reported", detail)
            self.assertIn("input 100 (1/1)", detail)
            self.assertIn("claude / sonnet: 1 calls, 1 with usage reported", detail)
            self.assertIn("total 60 (1/1)", detail)
            self.assertNotIn("150", detail)
            self.assertIn("each provider reports them", detail)
            self.assertNotIn("subset", detail)
            self.assertIn("task-demo", recent)
            self.assertIn("  - codex / gpt-6-luna", recent)
            with contextlib.closing(sqlite3.connect(path)) as database:
                columns = {row[1] for row in database.execute("PRAGMA table_info(agent_calls)")}
            self.assertNotIn("prompt", columns)
            self.assertNotIn("response", columns)

    def test_custom_agent_parser_reuses_structured_extraction(self):
        config = {
            "agents": {
                "my-claude": {
                    "command": "my-claude", "label": "My Claude", "parser": "claude",
                    "args": {"research": ["--plan"], "implement": ["--edit"]},
                    "task_args": {"research": ["{task}"], "implement": ["{task}"]},
                }
            }
        }
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "config.json")
            with open(path, "w", encoding="utf-8") as output:
                json.dump(config, output)
            agents, _, _ = settings.load_config(settings.user_file(path))[:3]
        with mock.patch.object(settings, "AGENTS", agents):
            answer, usage = decoded("my-claude", '{"result":"OK","usage":{"input_tokens":5,"output_tokens":2}}')
        self.assertEqual(answer, "OK")
        self.assertEqual(usage, {"input_tokens": 5, "output_tokens": 2})


class UsageGroupingTests(unittest.TestCase):
    def store(self, path, task_id, agent, model, usage):
        with mock.patch.object(store, "USAGE_DB", path):
            store.store_usage(task_id, agent, model, "implement", 0, False, 1.0, usage)

    def test_mixed_agents_are_never_summed_together(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "usage.sqlite3")
            self.store(path, "task-mix", "codex", "gpt-a", {"input_tokens": 100, "cached_input_tokens": 80})
            self.store(path, "task-mix", "claude", "sonnet", {"input_tokens": 50, "cache_write_tokens": 7})
            with mock.patch.object(store, "USAGE_DB", path):
                detail = bridge.usage_report({"task_id": "task-mix"})
                recent = bridge.usage_report({"limit": 5})
        for text in (detail, recent):
            self.assertIn("codex / gpt-a: 1 calls, 1 with usage reported | input 100 (1/1), output unavailable (0/1), cached input 80 (1/1)", text)
            self.assertIn("claude / sonnet: 1 calls, 1 with usage reported | input 50 (1/1), output unavailable (0/1), cached input unavailable (0/1), cache write 7 (1/1)", text)
            self.assertNotIn("150", text)

    def test_same_agent_with_different_models_is_split(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "usage.sqlite3")
            self.store(path, "task-models", "codex", "gpt-research", {"input_tokens": 10})
            self.store(path, "task-models", "codex", "gpt-implement", {"input_tokens": 20})
            with mock.patch.object(store, "USAGE_DB", path):
                detail = bridge.usage_report({"task_id": "task-models"})
        self.assertIn("codex / gpt-research: 1 calls, 1 with usage reported | input 10 (1/1)", detail)
        self.assertIn("codex / gpt-implement: 1 calls, 1 with usage reported | input 20 (1/1)", detail)
        self.assertNotIn("input 30", detail)

    def test_missing_fields_stay_unavailable_while_zero_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "usage.sqlite3")
            self.store(path, "task-zero", "agy", "model-x", {"input_tokens": 0, "output_tokens": 5})
            self.store(path, "task-zero", "agy", "model-x", {"output_tokens": 3})
            with mock.patch.object(store, "USAGE_DB", path):
                detail = bridge.usage_report({"task_id": "task-zero"})
                recent = bridge.usage_report({"limit": 5})
        line = "agy / model-x: 2 calls, 2 with usage reported | input 0 (1/2), output 8 (2/2), cached input unavailable (0/2)"
        self.assertIn(line, detail)
        self.assertIn("  - " + line, recent)
        self.assertIn("reasoning unavailable (0/2)", detail)

    def test_recent_summary_lists_each_task_and_respects_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "usage.sqlite3")
            self.store(path, "task-old", "codex", "gpt-a", {"input_tokens": 1})
            self.store(path, "task-new", "codex", "gpt-a", {"input_tokens": 2})
            self.store(path, "task-new", "claude", "sonnet", {"input_tokens": 3})
            with mock.patch.object(store, "USAGE_DB", path):
                recent = bridge.usage_report({"limit": 5})
                latest_only = bridge.usage_report({"limit": 1})
        self.assertLess(recent.index("task_id=task-new"), recent.index("task_id=task-old"))
        self.assertIn("  - codex / gpt-a: 1 calls, 1 with usage reported | input 2 (1/1)", recent)
        self.assertIn("  - claude / sonnet: 1 calls, 1 with usage reported | input 3 (1/1)", recent)
        self.assertIn("task_id=task-new", latest_only)
        self.assertNotIn("task-old", latest_only)


class BudgetTests(unittest.TestCase):
    def test_budget_counts_parallel_calls_and_rejects_the_fifth(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "usage.sqlite3")
            self.enterContext(mock.patch.object(store, "USAGE_DB", path))
            store.reserve_agent_calls("task-budget", ["agy", "claude"])
            store.reserve_agent_calls("task-budget", ["opencode"])
            store.reserve_agent_calls("task-budget", ["agy"])
            with self.assertRaisesRegex(ValueError, "used 4/4"):
                store.reserve_agent_calls("task-budget", ["claude"])
            with contextlib.closing(sqlite3.connect(path)) as database:
                row = database.execute("SELECT calls_reserved FROM task_agent_budgets WHERE task_id = ?",
                                       ("task-budget",)).fetchone()
        self.assertEqual(row[0], 4)

    def test_budget_limits_distinct_peer_agents(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "usage.sqlite3")
            self.enterContext(mock.patch.object(store, "USAGE_DB", path))
            store.reserve_agent_calls("task-peers", ["agy", "claude", "opencode"])
            with self.assertRaisesRegex(ValueError, "limit is 3"):
                store.reserve_agent_calls("task-peers", ["codex"])

    def test_task_budgets_isolated_within_same_chat(self):
        with tempfile.TemporaryDirectory() as directory:
            usage_path = os.path.join(directory, "usage.sqlite3")
            self.enterContext(mock.patch.object(store, "USAGE_DB", usage_path))
            args_a = {"task": "research", "cwd": directory, "agent": "agy", "mode": "research",
                      "task_id": "task-a", "session_id": "same-chat"}
            args_b = {"task": "research", "cwd": directory, "agent": "agy", "mode": "research",
                      "task_id": "task-b", "session_id": "same-chat"}
            with mock.patch.object(settings, "HOME", os.path.realpath(directory)), \
                    mock.patch.object(store, "USAGE_DB", usage_path), \
                    mock.patch.object(engine, "cli_command", return_value=["agy"]), \
                    mock.patch.object(process, "run_local", return_value=(0, "ok", "")):
                for _ in range(4):
                    bridge.call_tool("delegate_agent", args_a)
                with self.assertRaisesRegex(ValueError, "used 4/4"):
                    bridge.call_tool("delegate_agent", args_a)
                bridge.call_tool("delegate_agent", args_b)
            self.assertIn("4/4 calls used", bridge.session_budget_line("task-a"))
            self.assertIn("1/4 calls used", bridge.session_budget_line("task-b"))

    def test_tool_call_is_rejected_before_fifth_agent_launch(self):
        with tempfile.TemporaryDirectory() as directory:
            usage_path = os.path.join(directory, "usage.sqlite3")
            args = {"task": "research", "cwd": directory, "agent": "agy", "mode": "research",
                    "task_id": "task-one", "session_id": "chat-one"}
            with mock.patch.object(settings, "HOME", os.path.realpath(directory)), \
                    mock.patch.object(store, "USAGE_DB", usage_path), \
                    mock.patch.object(engine, "cli_command", return_value=["agy"]), \
                    mock.patch.object(process, "run_local", return_value=(0, "ok", "")) as execute:
                for _ in range(4):
                    bridge.call_tool("delegate_agent", args)
                with self.assertRaisesRegex(ValueError, "used 4/4"):
                    bridge.call_tool("delegate_agent", args)
        self.assertEqual(execute.call_count, 4)

    def test_agent_calls_require_a_stable_task_id(self):
        with self.assertRaisesRegex(ValueError, "task_id is required"):
            store.required_task_id({})
        self.assertEqual(store.required_task_id({"task_id": "task-ok"}), "task-ok")
        with self.assertRaisesRegex(ValueError, "session_id is required"):
            store.required_session_id({})
        self.assertEqual(store.required_session_id({"session_id": "chat-ok"}), "chat-ok")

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


class ProtocolTests(unittest.TestCase):
    def call(self, request):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            bridge.handle(request)
        return [json.loads(line) for line in output.getvalue().splitlines()]

    def test_initialize_advertises_server(self):
        response = self.call({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})[0]
        self.assertEqual(response["result"]["serverInfo"]["name"], "agent-orchestrator")
        self.assertEqual(response["result"]["serverInfo"]["version"], "0.4.5")
        self.assertIn("session_id", response["result"]["instructions"])

    def test_invalid_tool_name_returns_json_rpc_error(self):
        response = self.call({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": []}})[0]
        self.assertEqual(response["error"]["code"], -32602)

    def test_notification_has_no_response(self):
        response = self.call({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual(response, [])

    def test_tool_validation_error_uses_mcp_error_result(self):
        args = {"task": "", "cwd": os.getcwd(), "agent": "agy", "mode": "research",
                "task_id": "task-error", "session_id": "chat-error"}
        output = io.StringIO()
        with contextlib.redirect_stdout(output), mock.patch.object(settings, "available_agents", return_value={"agy": {}}):
            bridge.handle({"jsonrpc": "2.0", "id": 10, "method": "tools/call",
                           "params": {"name": "delegate_agent", "arguments": args}})
        response = json.loads(output.getvalue())
        self.assertNotIn("error", response)
        self.assertTrue(response["result"]["isError"])

    def test_cancel_notification_sets_event_and_suppresses_tool_response(self):
        started, release = threading.Event(), threading.Event()
        output = io.StringIO()
        def slow_call(name, args, request_id=None, cancel_event=None):
            started.set()
            release.wait(2)
            return bridge.text_result("finished")
        with contextlib.redirect_stdout(output), concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool, \
                mock.patch.object(bridge, "call_tool", side_effect=slow_call):
            bridge.handle({"jsonrpc": "2.0", "id": 11, "method": "tools/call",
                           "params": {"name": "usage_report", "arguments": {}}}, pool)
            self.assertTrue(started.wait(1))
            bridge.handle({"jsonrpc": "2.0", "method": "notifications/cancelled",
                           "params": {"requestId": 11, "reason": "client cancelled"}}, pool)
            release.set()
            deadline = time.monotonic() + 1
            while 11 in process.MCP_REQUESTS and time.monotonic() < deadline:
                time.sleep(0.01)
        self.assertEqual(output.getvalue(), "")
        self.assertNotIn(11, process.MCP_REQUESTS)


    def test_host_orchestrator_is_excluded_from_tools(self):
        with mock.patch.object(settings, "ORCHESTRATOR", "claude"):
            tools = bridge.tools_for_host()
        delegate = next(item for item in tools if item["name"] == "delegate_agent")
        self.assertNotIn("claude", delegate["inputSchema"]["properties"]["agent"]["enum"])
        self.assertIn("agy", delegate["inputSchema"]["properties"]["agent"]["enum"])
        self.assertIn("profile", delegate["inputSchema"]["properties"])
        self.assertIn("native", delegate["inputSchema"]["properties"]["profile"]["enum"])

    def test_codex_is_peer_but_excluded_when_it_is_the_host(self):
        with mock.patch.object(settings, "ORCHESTRATOR", "claude"):
            claude_tools = bridge.tools_for_host()
        delegate = next(item for item in claude_tools if item["name"] == "delegate_agent")
        self.assertIn("codex", delegate["inputSchema"]["properties"]["agent"]["enum"])
        with mock.patch.object(settings, "ORCHESTRATOR", "codex"):
            codex_tools = bridge.tools_for_host()
        delegate = next(item for item in codex_tools if item["name"] == "delegate_agent")
        self.assertNotIn("codex", delegate["inputSchema"]["properties"]["agent"]["enum"])

    def test_agent_tool_descriptions_include_cost_aware_default(self):
        tools = {item["name"]: item for item in bridge.tools_for_host()}
        self.assertIn("at most 4 agent calls and 3 distinct peer agents", tools["consult_agents"]["description"])
        self.assertIn("only if independent opinions can change", tools["consult_agents"]["description"])
        self.assertIn("repeat a call only after a failure", tools["delegate_agent"]["description"])
        self.assertIn("task_id", tools["consult_agents"]["inputSchema"]["required"])
        self.assertIn("session_id", tools["consult_agents"]["inputSchema"]["required"])
        self.assertIn("task_id", tools["delegate_agent"]["inputSchema"]["required"])
        self.assertIn("session_id", tools["delegate_agent"]["inputSchema"]["required"])


class ProcessCancellationTests(unittest.TestCase):
    def test_cancellation_stops_local_child_process_group(self):
        with tempfile.TemporaryDirectory() as directory:
            request_id = "local-cancel-test"
            cancel_event = threading.Event()
            result_box = []
            with process.MCP_STATE_LOCK:
                process.MCP_REQUESTS[request_id] = cancel_event
            command = [os.sys.executable, "-c", "import time; time.sleep(30)"]
            with mock.patch.object(engine, "cli_command", return_value=command), \
                    mock.patch.object(store, "USAGE_DB", os.path.join(directory, "usage.sqlite3")):
                worker = threading.Thread(target=lambda: result_box.append(
                    engine.execute("agy", "sleep", "research", directory, 10, "native",
                                   "task-cancel-test", request_id, cancel_event)))
                worker.start()
                deadline = time.monotonic() + 2
                while not process.ACTIVE_CHILDREN_BY_REQUEST.get(request_id) and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertTrue(process.ACTIVE_CHILDREN_BY_REQUEST.get(request_id))
                self.assertTrue(process.cancel_request(request_id))
                worker.join(3)
            self.assertFalse(worker.is_alive())
            self.assertEqual(result_box[0][0], 130)
            with process.MCP_STATE_LOCK:
                process.MCP_REQUESTS.pop(request_id, None)


    def test_bounded_stream_keeps_tail_within_limit(self):
        stream = io.BytesIO(b"A" * 200 + b"TAIL")
        collect, read_text = process.read_bounded_stream(stream, max_bytes=32)
        collect()
        text = read_text()
        self.assertTrue(text.startswith("...[earlier output truncated]\n"))
        self.assertTrue(text.endswith("TAIL"))
        body = text.split("\n", 1)[1]
        self.assertEqual(len(body.encode("utf-8")), 32)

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
        request_id = "shutdown-escalation-test"
        cancel_event = threading.Event()
        with process.MCP_STATE_LOCK:
            process.MCP_REQUESTS[request_id] = cancel_event
            process.ACTIVE_CHILD_GROUPS.add(999999)
        try:
            with mock.patch.object(process, "signal_child_group") as kill_mock:
                process.stop_active_children(grace_seconds=0.05)
            signals = [call.args[1] for call in kill_mock.call_args_list]
            self.assertEqual(signals, [signal.SIGTERM, process.KILL_SIGNAL])
            self.assertTrue(cancel_event.is_set())
        finally:
            with process.MCP_STATE_LOCK:
                process.ACTIVE_CHILD_GROUPS.discard(999999)
                process.MCP_REQUESTS.pop(request_id, None)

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

    def test_tools_advertise_acceptance_and_outcome(self):
        tools = {item["name"]: item for item in bridge.tools_for_host()}
        self.assertIn("record_outcome", tools)
        self.assertEqual(tools["record_outcome"]["inputSchema"]["required"], ["task_id", "verdict"])
        delegate = tools["delegate_agent"]["inputSchema"]["properties"]
        self.assertIn("acceptance_commands", delegate)
        self.assertIn("acceptance_timeout", delegate)

    def test_research_mode_rejects_acceptance_commands(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(settings, "HOME", os.path.realpath(directory)):
                with self.assertRaisesRegex(ValueError, "only to implement"):
                    bridge.call_tool("delegate_agent", {
                        "task": "look", "cwd": directory, "agent": "agy", "mode": "research",
                        "task_id": "task-research", "session_id": "chat-research",
                        "acceptance_commands": [["python", "-m", "unittest"]]})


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
            head = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"],
                                  check=True, capture_output=True, text=True).stdout.strip()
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
                self.assertTrue(okay)
                self.assertIn("Acceptance: passed (1 commands)", report)
                self.assertIn("result.txt", report)
                with contextlib.closing(sqlite3.connect(usage_path)) as database:
                    database.row_factory = sqlite3.Row
                    row = database.execute(
                        "SELECT * FROM agent_calls WHERE task_id = 'task-acc'").fetchone()
                self.assertEqual(row["acceptance_status"], "passed")
                self.assertEqual(row["session_id"], "chat-acc")
                self.assertEqual(row["profile"], "native")
                self.assertEqual(row["base_commit"], head)
                self.assertEqual(len(row["diff_hash"]), 64)
                records = json.loads(row["acceptance_json"])
                self.assertEqual(records[0]["exit_code"], 0)
                self.assertEqual(records[0]["argv"], check)
                recorded = bridge.record_outcome(
                    {"task_id": "task-acc", "verdict": "accepted", "session_id": "chat-acc"})
                self.assertIn("accepted", recorded)
                original = workspace.integrate_tree
                def crash(*args, **kwargs):
                    original(*args, **kwargs)
                    raise KeyboardInterrupt
                changed = mock.patch.dict(os.environ, CHANGED_VALIDATION_INPUT="yes")
                with changed, mock.patch.object(workspace, "integrate_tree", side_effect=crash), mock.patch.object(
                        process, "run_acceptance_commands", wraps=process.run_acceptance_commands) as checks:
                    with self.assertRaises(KeyboardInterrupt):
                        engine.finish_task(repo, "task-acc", "integrate")
                    checks.assert_called_once()  # The new environment was checked before the integration.
                with self.assertRaisesRegex(RuntimeError, "environment"):
                    engine.finish_task(repo, "task-acc", "integrate")
                with changed, mock.patch.object(workspace, "integrate_tree") as apply:
                    state = engine.finish_task(repo, "task-acc", "integrate")
                    self.assertEqual(state["phase"], "integrated")
                    apply.assert_not_called()
                with self.assertRaises(RuntimeError):
                    engine.cleanup_task(repo, "task-acc")
                process.git(repo, "commit", "-m", "validated")
                process.git(state["worktree"], "commit", "-m", "retained")
                engine.cleanup_task(repo, "task-acc")
                self.assertFalse(os.path.exists(state["worktree"]))
                detail = bridge.usage_report({"task_id": "task-acc"})
            self.assertIn("verdict accepted", detail)
            self.assertIn("acceptance passed 1/1 run", detail)
            self.assertIn("verdicts accepted=1", detail)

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
                with self.assertRaises(ValueError):
                    bridge.record_outcome({"task_id": "task", "verdict": "accepted"})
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
                    self.assertIn("2/4", bridge.session_budget_line("stable"))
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
                self.assertIn("1/4", bridge.session_budget_line("ticket"))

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
            self.assertEqual(engine.cli_command("agy", task, "research")[-1], "--print=" + task)

    def test_a_prompt_too_long_for_a_command_line_still_reaches_the_agent(self):
        show = "import json, sys; print(json.dumps([sys.argv[1:], len(sys.stdin.buffer.read().decode('utf-8'))]))"
        long = "é\"\n" * 11000
        for agent, prompt, expected in (("codex", "short", [["--", "short"], 0]), ("codex", long, [["-"], len(long)]),
                                        ("codex", "\U0001F600" * 20000, [["-"], 20000]), ("claude", long, [[], len(long)])):
            with self.subTest(agent, size=len(prompt)):
                code, output, _, failure = engine.run_cli(agent, [sys.executable, "-c", show, "--", prompt], None, 30, None, None,
                                                          cli_events.EventStream(), None, None)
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
                result = bridge.call_tool("delegate_agent", {
                    "task": "make result.txt", "cwd": repo, "agent": "codex", "mode": "implement",
                    "task_id": "task-fail", "session_id": "chat-fail",
                    "acceptance_commands": [fail], "acceptance_timeout": 60})
                with contextlib.closing(sqlite3.connect(usage_path)) as database:
                    status = database.execute(
                        "SELECT acceptance_status FROM agent_calls WHERE task_id = 'task-fail'").fetchone()[0]
            self.assertTrue(result["isError"])
            self.assertIn("Acceptance: failed", result["content"][0]["text"])
            self.assertEqual(status, "failed")

    def test_implement_without_acceptance_rejected_before_launch(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(settings, "HOME", os.path.realpath(directory)), \
                    mock.patch.object(engine, "execute") as execute, \
                    mock.patch.object(store, "reserve_agent_calls") as reserve, \
                    mock.patch.object(process, "git") as git:
                with self.assertRaisesRegex(ValueError, "acceptance_commands are required"):
                    bridge.call_tool("delegate_agent", {
                        "task": "edit", "cwd": directory, "agent": "codex", "mode": "implement",
                        "task_id": "task-plain", "session_id": "chat-plain"})
                execute.assert_not_called()
                reserve.assert_not_called()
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
                detail = bridge.usage_report({"task_id": "task-old"})
                bridge.record_outcome({"task_id": "task-old", "verdict": "needs_rework"})
                detail = bridge.usage_report({"task_id": "task-old"})
            with contextlib.closing(sqlite3.connect(path)) as database:
                columns = {row[1] for row in database.execute("PRAGMA table_info(agent_calls)")}
            self.assertTrue({"session_id", "profile", "base_commit", "diff_hash",
                             "acceptance_status", "acceptance_json", "verdict"} <= columns)
            self.assertIn("acceptance passed", detail)
            self.assertIn("verdict needs_rework", detail)

    def test_reject_accepted_verdict_without_successful_checks(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "usage.sqlite3")
            self.enterContext(mock.patch.object(store, "USAGE_DB", path))
            for i, (exit_code, timed_out, acceptance) in enumerate([
                    (0, False, None), (0, False, "not_run"), (0, False, "failed"),
                    (0, True, "passed"), (1, False, "passed")]):
                task_id = "bad-{}".format(i)
                store.store_usage(task_id, "claude", "default", "implement", exit_code,
                                   timed_out, 1.0, {}, acceptance_status=acceptance)
                with self.assertRaisesRegex(ValueError, "passed acceptance checks"):
                    bridge.record_outcome({"task_id": task_id, "verdict": "accepted"})
                self.assertIn("needs_rework", bridge.record_outcome(
                    {"task_id": task_id, "verdict": "needs_rework"}))

    def test_record_outcome_requires_an_implementation_call(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "usage.sqlite3")
            with mock.patch.object(store, "USAGE_DB", path):
                store.store_usage("task-research", "agy", "model-x", "research", 0, False, 1.0, {})
                with self.assertRaisesRegex(ValueError, "No implementation call"):
                    bridge.record_outcome({"task_id": "task-research", "verdict": "accepted"})
                with self.assertRaisesRegex(ValueError, "verdict must be"):
                    bridge.record_outcome({"task_id": "task-research", "verdict": "maybe"})


if __name__ == "__main__":
    unittest.main()
