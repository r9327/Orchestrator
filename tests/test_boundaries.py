"""External data is untrusted: a wrong value never crashes a call, hides a failure or grants a success."""
from concurrent.futures import ThreadPoolExecutor
import contextlib
import io
import itertools
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import venv
from unittest.mock import patch

from src import agent_orchestrator as mcp
from src import cli_events, engine, metrics, process, quota_sources, routing, settings, store, workspace
from tests.fixtures import seed_repository, write_link


def line(**event):
    return json.dumps(event).encode() + b"\n"


class Counters(unittest.TestCase):
    def test_only_a_storable_whole_number_is_a_counter(self):
        for wrong in (float("inf"), float("nan"), 1.8, 2**70, -1, True, "12", None, [3]):
            with self.subTest(wrong=wrong):
                self.assertEqual(cli_events.normalized_usage(dict(input_tokens=wrong, output_tokens=4)), dict(output_tokens=4))
        self.assertEqual(cli_events.normalized_usage(dict(input_tokens=0, output_tokens=3.0)),
                         dict(input_tokens=0, output_tokens=3))
        self.assertIsNone(cli_events.normalized_usage(dict(input_tokens=float("inf"))))

    def test_sums_and_the_text_total_stay_storable(self):
        steps = [dict(type="step_finish", part=dict(tokens=dict(input=2**62))) for _ in range(4)]
        self.assertIsNone(cli_events.extract_usage("opencode", "", steps)[1])
        self.assertIsNone(cli_events.extract_usage("codex", "tokens used 9" + "0" * 40, [])[1])

    def test_a_wrong_counter_loses_neither_the_answer_nor_its_record(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(store, "USAGE_DB", str(Path(folder, "u.db"))):
            events = [dict(type="result", subtype="success", result="done", usage=dict(input_tokens=2**70, output_tokens=5))]
            output, usage = cli_events.extract_usage("claude", "", events)
            store.store_usage("t", "claude", "m", "research", 0, False, 1, usage)
            with store.open_db() as db:
                self.assertEqual(db.execute("SELECT input_tokens, output_tokens FROM agent_calls").fetchall(), [(None, 5)])
            self.assertEqual(output, "done")


class Stream(unittest.TestCase):
    HOSTILE = (
        dict(type="assistant", message=dict(id=[1], content=[dict(type="tool_use", id=[], name={}, input=dict(file_path=[]))])),
        dict(type="assistant", message=dict(id="a", content=[dict(type="tool_use", id=["x"], name="Read", input=dict(file_path="a"))])),
        dict(type="user", message=dict(content=[dict(type="tool_result", tool_use_id=[], content=[dict(text=3)])])),
        dict(type=["result"]), dict(type={}), dict(type="item.completed", item=dict(type=["x"], aggregated_output=[1])),
        dict(type="assistant", message=dict(usage=dict(input_tokens=-1))),
        dict(type="rate_limit_event", rate_limit_info=[]), dict(method=[], params=3))

    def test_an_unexpected_type_costs_only_its_own_telemetry(self):
        stream = cli_events.EventStream()
        for event in self.HOSTILE:
            stream.feed(line(**event))
        stream.feed(line(type="result", subtype="success", result="ok"))
        events = stream.events()
        self.assertEqual(events[-1]["result"], "ok")
        self.assertEqual(cli_events.agent_exit_status("claude", 0, events), 0)
        self.assertEqual(cli_events.agent_exit_status("codex", 0, events), 1)
        json.dumps(stream.activity.report())

    def test_any_split_gives_the_same_events(self):
        raw = line(type="x", text="é") + b"noise\n{broken\n" + line(type="result", subtype="success")
        for size in (1, 2, 7, len(raw)):
            stream = cli_events.EventStream()
            for start in range(0, len(raw), size):
                stream.feed(raw[start:start + size])
            self.assertEqual([event["type"] for event in stream.events()], ["x", "result"])

    def test_essential_events_have_a_total_limit_and_a_loss_is_known(self):
        stream = cli_events.EventStream(max_bytes=1000)
        for number in range(30):
            stream.feed(line(type="rate_limit_event", rate_limit_info=dict(status=str(number), pad="x" * 200)))
        self.assertLessEqual(sum(len(json.dumps(event)) for event in stream.essentials()), 1000)
        self.assertTrue(stream.lost)

    def run_script(self, script, observe):
        return process.run_local([sys.executable, "-c", script], None, 30, None, None, observe=observe)

    def test_a_failing_observer_neither_blocks_the_child_nor_passes(self):
        def broken(chunk):
            raise TypeError("unexpected value")
        started = time.monotonic()
        with self.assertRaises(process.UnreadOutput):  # The child writes more than a pipe holds.
            self.run_script("print('x' * 3000000)", broken)
        self.assertLess(time.monotonic() - started, 20)
        self.assertFalse(process.ACTIVE_CHILD_GROUPS)


class CallOutcome(unittest.TestCase):
    """What a provider process did, whatever its text claims."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.enterContext(patch.object(store, "USAGE_DB", str(Path(folder.name, "u.db"))))
        self.enterContext(patch.object(engine, "launch_refusal", return_value=None))
        self.enterContext(patch.object(routing, "measure", return_value=[]))

    def call(self, script, agent="claude", cancel=None, **options):
        with patch.object(engine, "cli_command", return_value=[sys.executable, "-c", script]):
            return engine.execute(agent, "work", "research", self.folder, 30, task_id="t", cancel_event=cancel, **options)

    def test_a_success_text_never_hides_a_failure(self):
        passed = json.dumps(dict(type="result", subtype="success", result="PASS"))
        for name, script in dict(
                exit_code="print(%r); raise SystemExit(3)" % passed,
                empty="pass",
                malformed="print(%r)" % passed[:-1],
                other_event="print('{\"type\": \"assistant\"}')").items():
            with self.subTest(name):
                self.assertNotEqual(self.call(script)[0], 0)
        self.assertEqual(self.call("print(%r)" % passed)[:2], (0, "PASS"))

    def test_a_cancellation_at_the_end_is_not_a_success(self):
        event = threading.Event()
        passed = json.dumps(dict(type="result", subtype="success", result="PASS"))
        threading.Timer(1.5, event.set).start()
        code, *_ = self.call("import time; print(%r, flush=True); time.sleep(3)" % passed, cancel=event)
        self.assertEqual(code, 130)

    def test_only_a_call_that_started_keeps_its_slot_after_a_cancellation(self):
        """The provider may have worked and used its quota: the slot stays spent."""
        started, event = Path(self.folder, "started"), threading.Event()

        def cancel_once_started():
            while not started.exists():
                time.sleep(0.02)
            process.cancel_request("r")
        self.enterContext(patch.dict(process.MCP_REQUESTS, r=event))
        threading.Thread(target=cancel_once_started, daemon=True).start()
        script = "import pathlib, time; pathlib.Path(%r).touch(); time.sleep(60)" % str(started)
        for used in (1, 1):  # The event is already set for the second one, which never starts.
            self.assertEqual(self.call(script, cancel=event, reserve=True, request_id="r")[0], 130)
            with store.open_db() as db:
                self.assertEqual(db.execute("SELECT calls_reserved FROM task_agent_budgets").fetchall(), [(used,)])

    def test_unreadable_output_is_recorded_as_a_failed_call(self):
        with patch.object(cli_events.EventStream, "feed", side_effect=TypeError("bad")):
            code, text, *_ = self.call("print('{}')")
        self.assertEqual(code, 1)
        self.assertIn("could not be read", text)
        with store.open_db() as db:
            self.assertEqual(db.execute("SELECT exit_code FROM agent_calls").fetchall(), [(1,)])

    def test_no_agent_receives_a_secret_or_a_key_that_can_pay(self):
        script = ("import json, os; print(json.dumps(dict(type='result', subtype='success', "
                  "result=' '.join(sorted(os.environ)))))")
        with patch.dict(os.environ, OPENAI_API_KEY="x", ANTHROPIC_BASE_URL="x", GITHUB_TOKEN="x",
                        Db_Password="x", PLAIN="x", GIT_DIR="elsewhere", GIT_WORK_TREE="elsewhere"):
            names = self.call(script)[1].split()
        self.assertFalse({*settings.BILLING, "GITHUB_TOKEN", "DB_PASSWORD"} & {name.upper() for name in names})
        self.assertFalse({"GIT_DIR", "GIT_WORK_TREE"} & set(names))
        self.assertIn("PLAIN", names)
        if os.name == "nt":
            self.assertIn("SYSTEMROOT", names)

    def test_a_secret_is_known_by_the_words_of_its_name_or_by_its_address(self):
        secrets = ("AWS_SECRET_ACCESS_KEY AWS_ACCESS_KEY_ID DJANGO_SECRET_KEY SSH_KEY AZURE_STORAGE_KEY GITHUB_PAT DB_PASS "
                   "MYSQL_PWD PGPASSWORD PASSPHRASE NPM_TOKEN MY_TOKEN_FILE APP_SECRETS githubToken DB_PASSWORD2 API_KEY_1 KEY3_ID "
                   "REDISCLI_AUTH NPM_CONFIG__AUTH DOCKER_AUTH_CONFIG AZURE_STORAGE_CONNECTION_STRING ConnectionStrings__Shop SLACK_WEBHOOK_URL").split()
        kept = "PATH PWD OLDPWD KEYBOARD CLAUDE_CODE_MAX_OUTPUT_TOKENS CODEX_HOME COMPASS PATTERN SSH_AUTH_SOCK GIT_AUTHOR_NAME".split()
        addresses = dict(DATABASE_URL="postgres://user:x@host/db", REDIS="redis://:x@host")
        # A provider program needs its proxy to connect, even one with a password.
        plain = dict(SITE="https://host/a:b@c", HTTPS_PROXY="http://user:x@proxy:8080")
        with patch.dict(os.environ, {**dict.fromkeys((*secrets, *kept), "x"), **addresses, **plain}, clear=True):
            self.assertEqual({name.upper() for name in settings.clean_environment()}, {*kept, *plain})

    def test_lost_final_events_are_a_failure(self):
        script = "import json; print(json.dumps(dict(type='result', subtype='success', result='PASS')))"
        with patch.object(cli_events.EventStream, "KEPT", 0):
            code, text, *_ = self.call(script)
        self.assertEqual((code, "cannot be trusted" in text), (1, True))


class Environment(unittest.TestCase):
    def test_an_empty_environment_is_not_a_missing_one(self):
        with patch.dict(os.environ, LEAK="secret"):
            _, names, _ = process.run_local([sys.executable, "-c", "import os; print(*os.environ)"], None, 30, None, None, env={})
        self.assertNotIn("LEAK", names)


class Protocol(unittest.TestCase):
    def exchange(self, *lines):
        """Run the real server loop on raw lines and return its replies."""
        raw = b"\n".join(text if isinstance(text, bytes) else text.encode() for text in lines) + b"\n"
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw))), contextlib.redirect_stdout(out), \
                patch.object(mcp.signal, "signal"), patch.object(mcp, "call_tool", side_effect=AssertionError("agent")):
            mcp.main()
        return [json.loads(reply) for reply in out.buffer.getvalue().decode().splitlines()]

    def test_a_malformed_request_gets_an_error_and_the_next_one_works(self):
        wrong = ({"method": 7, "id": 1}, {"method": ["ping"], "id": 1}, {"id": 1}, {"method": None, "id": 1}, [], 3, None,
                 {"method": "ping", "id": {}}, {"method": "ping", "id": True}, {"method": "ping", "id": 1.5},
                 {"method": "ping", "id": 1, "params": []}, {"method": "tools/call", "id": 1, "params": {"name": []}},
                 {"method": "tools/call", "id": 1, "params": {"name": "delegate_agent", "arguments": 3}})
        for request in wrong:
            with self.subTest(request=request):
                replies = self.exchange(json.dumps(request), json.dumps({"jsonrpc": "2.0", "method": "ping", "id": 9}))
                self.assertEqual([reply["id"] for reply in replies][-1], 9)
                self.assertEqual(len(replies), 2)
                self.assertIn("error", replies[0])

    def test_unreadable_lines_do_not_stop_the_server(self):
        replies = self.exchange("{", "[" * 200000, b"\xff\xfe{", json.dumps({"method": "ping", "id": 9}))
        self.assertEqual([reply.get("error", {}).get("code") for reply in replies], [-32700] * 3 + [None])

    def test_an_internal_error_is_an_error_without_a_secret(self):
        with patch.object(mcp, "tools_for_host", side_effect=RuntimeError("https://me:pass@host sk-abcdefghijkl")):
            [reply] = self.exchange(json.dumps({"method": "tools/list", "id": 4}))
        self.assertEqual(reply["error"]["code"], -32603)
        self.assertNotIn("pass@", json.dumps(reply))
        self.assertNotIn("sk-abc", json.dumps(reply))


class Database(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name, "new", "u.db")
        self.enterContext(patch.object(store, "USAGE_DB", str(self.path)))

    @unittest.skipIf(os.name == "nt", "POSIX permissions")
    def test_the_file_is_private_before_sqlite_opens_it(self):
        seen, connect = [], sqlite3.connect

        def observed(path, **options):
            seen.append(stat.S_IMODE(os.stat(path).st_mode))
            return connect(path, **options)
        with patch.object(store.sqlite3, "connect", side_effect=observed):
            store.progress("t", phase="x")
        self.assertEqual(seen, [0o600])

    def test_a_damaged_state_is_refused_and_kept(self):
        store.progress("t", phase="x")
        for damaged in ("{", "[]", "3"):
            with store.transaction() as db:
                db.execute("UPDATE progress SET state=?", (damaged,))
            with self.subTest(damaged):
                for change in ({}, dict(phase="y")):
                    with self.assertRaisesRegex(RuntimeError, "damaged"):
                        store.progress("t", **change)
                with store.open_db() as db:
                    self.assertEqual(db.execute("SELECT state FROM progress").fetchone()[0], damaged)

    def test_a_file_that_is_not_a_database_is_kept(self):
        self.path.parent.mkdir()
        self.path.write_bytes(b"not a database" * 100)
        with self.assertRaises(sqlite3.DatabaseError):
            store.reserve_agent_calls("t", ["codex"])
        self.assertTrue(self.path.read_bytes().startswith(b"not a database"))

    def test_a_late_result_cannot_overwrite_the_next_attempt(self):
        store.progress("t", attempt_id="first")
        store.progress("t", attempt="first", session="a")
        store.progress("t", attempt_id="second")
        with self.assertRaisesRegex(RuntimeError, "another attempt"):
            store.progress("t", attempt="first", session="late")
        self.assertEqual(store.progress("t"), dict(attempt_id="second", session="a"))


class ConcurrentTime(unittest.TestCase):
    def test_wall_time_is_not_the_sum_of_parallel_work(self):
        metrics.start()
        barrier = threading.Barrier(2)

        def work():
            with metrics.span("provider"):
                barrier.wait()
                time.sleep(.2)
        threads = [threading.Thread(target=work) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        row = metrics.report()["spans"]["provider"]
        # Twice 0.2 s, less one tick of 16 ms for each reading: the clock of Python 3.12 on Windows.
        self.assertGreaterEqual(row["total"], .36)
        self.assertLess(row["wall"], row["total"] * .75)
        self.assertGreaterEqual(row["wall"], .18)

    def test_an_unavailable_counter_is_unknown_not_zero(self):
        metrics.start()
        with metrics.span("git"):
            metrics.child(None, None)
        row = metrics.report()["spans"]["git"]
        self.assertEqual((row["child_cpu_s"], row["child_ram_mib"]), (None, None))


class Probes(unittest.TestCase):
    def test_no_question_to_a_provider_carries_a_key_that_can_pay(self):
        """Login, account and sandbox are asked without any model, but by the same programs."""
        seen, launch = [], process.launch

        def record(argv, cwd, env, *args, **kwargs):
            seen.append({name.upper() for name in env})
            return launch([sys.executable, "-c", ""], cwd, env, *args, **kwargs)
        engine.sandbox_starts.cache_clear()
        self.addCleanup(engine.sandbox_starts.cache_clear)
        with patch.dict(os.environ, {name: "x" for name in settings.BILLING if name.startswith("ANTHROPIC")},
                        GITHUB_TOKEN="x", ORCHESTRATOR_CODEX_EXTRA_USAGE_DISABLED="1"), \
                patch.object(settings, "agent_binary", return_value=sys.executable), \
                patch.dict(routing._LOGINS, clear=True), patch.object(process, "launch", side_effect=record):
            routing.preflight("codex")
            with self.assertRaises(RuntimeError):
                quota_sources.read_codex()
            engine.sandbox_starts("research", os.getcwd(), ("git", "--version"))
        self.assertEqual(len(seen), 3)
        for names in seen:
            self.assertFalse({*settings.BILLING, "GITHUB_TOKEN"} & names)


class Accounts(unittest.TestCase):
    """What one account was refused says nothing about another one used from the same folder."""

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(store, "USAGE_DB", str(self.folder / "u.db")))
        self.enterContext(patch.dict(os.environ, CLAUDE_CONFIG_DIR=str(self.folder), CODEX_HOME=str(self.folder),
                                     ORCHESTRATOR_CLAUDE_EXTRA_USAGE_DISABLED="1", ORCHESTRATOR_CODEX_EXTRA_USAGE_DISABLED="1"))
        for name in settings.BILLING:
            os.environ.pop(name, None)
        self.enterContext(patch.object(settings, "agent_binary", return_value=sys.executable))
        self.enterContext(patch.dict(routing._LOGINS, clear=True))

    def login(self, email):
        (self.folder / ".credentials.json").write_text(email * 2)
        answer = dict(loggedIn=True, authMethod="claude.ai", subscriptionType="max", email=email, orgId="org")
        return patch.object(process, "run_local", return_value=(0, json.dumps(answer), ""))

    def test_a_refusal_of_claude_belongs_to_its_account(self):
        with self.login("a"):
            self.assertEqual(routing.check("claude")[0], "ready")
            routing.record("claude", "quota", time.time() + 3600)
            self.assertEqual(routing.check("claude")[0], "quota")
        with self.login("other"):
            self.assertEqual(routing.check("claude")[0], "ready")
        with self.login("a"):  # The first one is still refused.
            self.assertEqual(routing.check("claude")[0], "quota")
        self.assertNotIn(b"other", Path(store.USAGE_DB).read_bytes())

    def test_a_recent_refusal_of_claude_does_not_block_another_account(self):
        with self.login("a"):
            routing.check("claude")
            routing.record("claude", "billing")
            self.assertEqual(routing.check("claude")[0], "billing")
        with self.login("other"):
            self.assertEqual(routing.check("claude")[0], "ready")
        with self.login("a"):
            self.assertEqual(routing.check("claude")[0], "billing")

    def test_an_unnamed_codex_account_neither_uses_nor_changes_the_previous_one(self):
        credentials = self.folder / "auth.json"
        credentials.write_text("a")
        os.utime(credentials, (time.time() - 60,) * 2)

        def reading(key, status):
            row = dict(group="subscription", minutes=None, reset=None, model=None, source="codex_account_read")
            return lambda: (key, [dict(row, window="billing-credits", status="allowed", used=None, observed=time.time()),
                                  dict(row, window="week", status=status, used=10, observed=time.time())], ())
        with patch.object(process, "run_local", return_value=(0, "Logged in using ChatGPT", "")), \
                patch.object(quota_sources, "read_codex", side_effect=reading("A", "rejected")) as read:
            self.assertEqual(routing.check("codex")[0], "quota")
            credentials.write_text("another")
            read.side_effect = reading(None, "allowed")
            self.assertEqual(routing.check("codex")[0], "unverified")
            read.side_effect = reading("A", "rejected")
            credentials.write_text("a, a third time")
            self.assertEqual(routing.check("codex")[0], "quota")

    def test_a_late_reading_does_not_bring_back_the_previous_account(self):
        row = dict(group="subscription", window="week", status="allowed", used=1, observed=time.time(), source="codex_account_read")
        routing.quota_state.save("codex", [row], account="A", snapshot_started=time.time() - 20)
        started = time.time() - 10
        routing.quota_state.unbind("codex")
        routing.quota_state.save("codex", [row], account="A", snapshot_started=started)
        self.assertEqual(routing.quota_state.account("codex"), "")
        routing.quota_state.save("codex", [row], account="B", snapshot_started=time.time())
        self.assertEqual(routing.quota_state.account("codex"), "B")

    def test_a_reading_of_the_previous_account_does_not_end_the_wait_for_the_new_one(self):
        """The new account must be read first: its credits are unknown."""
        row = dict(group="subscription", window="billing-credits", status="allowed", observed=time.time(), source="codex_account_read")
        for failure, another in ((None, True), (None, False), (RuntimeError("late"), True), (RuntimeError("late"), False)):
            def reading():
                routing.quota_state.unbind("codex")
                if another:  # Another program already reads the new one.
                    self.assertTrue(routing.quota_state.claim("codex", time.time(), 30))
                if failure:
                    raise failure
                return "A", [row], ()
            with self.subTest(failure=failure, another=another), patch.object(quota_sources, "read_codex", side_effect=reading):
                routing.quota_state.unbind("codex")
                routing._read_account(time.time() - 1, 30)
                self.assertEqual(routing._failures("codex", time.time())[1], "pending")

    def test_a_new_login_of_codex_is_read_at_once(self):
        credentials = self.folder / "auth.json"
        credentials.write_text("a")
        allowed = dict(group="subscription", window="billing-credits", status="allowed", used=None, reset=None,
                       observed=time.time(), model=None, source="codex_account_read")
        with patch.object(process, "run_local", return_value=(0, "Logged in using ChatGPT", "")), \
                patch.object(quota_sources, "read_codex", side_effect=lambda: ("key", [allowed], ())) as read:
            os.utime(credentials, (time.time() - 60,) * 2)
            routing.check("codex")
            routing.check("codex")
            self.assertEqual(read.call_count, 1)
            os.utime(credentials, (time.time() + 1,) * 2)
            time.sleep(1.1)
            routing.check("codex")
            self.assertEqual(read.call_count, 2)
            routing.check("codex")
            self.assertEqual(read.call_count, 2)


# What setuptools writes for a package, a single module or a namespace that no folder of the path gives.
SETUPTOOLS = '''import sys
from importlib.machinery import ModuleSpec, PathFinder
from importlib.util import spec_from_file_location
from pathlib import Path
MAPPING: dict[str, str] = %r
NAMESPACES: dict[str, list[str]] = %r
class _EditableFinder:
    @classmethod
    def find_spec(cls, name, *args):
        if name in NAMESPACES:
            spec = ModuleSpec(name, None, is_package=True)
            spec.submodule_search_locations = NAMESPACES[name]
            return spec
        if name in MAPPING:
            place = Path(MAPPING[name])
            return next((spec_from_file_location(name, file) for file in (
                place / "__init__.py", place.with_suffix(".py")) if file.exists()), None)
        parent = name.rpartition(".")[0]
        return PathFinder.find_spec(name, [MAPPING[parent]]) if parent in MAPPING else None
sys.meta_path.append(_EditableFinder)
'''
# Another build tool, which keeps its folders in its class or beside it.
HOOK = '''import sys
from importlib.util import spec_from_file_location
known = %s
class Finder:
    known = known
    @classmethod
    def find_spec(cls, name, *args): return spec_from_file_location(name, known[name]) if name in known else None
sys.meta_path.insert(0, Finder)
'''


class Isolation(unittest.TestCase):
    """What is captured is what the checks read, and all of it can be delivered."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = os.path.realpath(folder.name)
        self.repo = seed_repository(os.path.join(self.folder, "repo"), "work/demo", {"src/a.py": "A = 1\n"})
        self.base = process.git(self.repo, "rev-parse", "HEAD").strip()

    def captured(self):
        return workspace.snapshot(process.git, self.repo, self.base, "work/demo")

    def test_a_repository_inside_the_work_is_refused(self):
        """Git records only its commit: the checks would read files that nobody receives."""
        seed_repository(os.path.join(self.repo, "src", "lib"), "main", {"b.py": "B = 1\n"})
        with self.assertRaisesRegex(RuntimeError, "another Git repository.*src/lib"):
            self.captured()

    def test_a_link_that_leaves_the_work_is_refused(self):
        for name, target in (("up", "../repo"), ("here", "src")):
            write_link(self.repo, name, target)
        process.git(self.repo, "add", "-A")
        process.git(self.repo, "commit", "-qm", "links")
        self.base = process.git(self.repo, "rev-parse", "HEAD").strip()
        for target, refused in (("a.py", False), ("../../outside", True), (self.folder, True), ("../../repo/src/a.py", True),
                                (os.path.join(self.repo, "src", "a.py"), True), ("far", True), ("../here/a.py", False),
                                ("../up/src/a.py", True), ("../src/absent/../../..", True)):
            with self.subTest(target=target):
                write_link(self.repo, "src/far", target)
                if refused:
                    with self.assertRaisesRegex(RuntimeError, "outside.*src/far"):
                        self.captured()
                else:
                    self.assertTrue(self.captured())

    @unittest.skipUnless(os.name == "nt", "Only Windows finds a file under another case")
    def test_a_link_is_known_under_every_name_that_windows_accepts(self):
        for name in ("Upper", "\u00c9tage [1]"):
            write_link(self.repo, name, "../repo")
        process.git(self.repo, "add", "-A")
        process.git(self.repo, "commit", "-qm", "links")
        self.base = process.git(self.repo, "rev-parse", "HEAD").strip()
        for name, place, step in (("Upper", "Upper", "UPPER"), ("Upper", "Upper", "Upper."), ("Upper", "upper", "Upper"),
                                  ("\u00c9tage [1]", "\u00c9tage [1]", "\u00e9TAGE [1]")):
            with self.subTest(place=place, step=step):
                target = "../" + step + "/src/a.py"
                os.rename(Path(self.repo, name), Path(self.repo, place))  # Git keeps the name that it knows.
                write_link(self.repo, "src/far", target)
                with self.assertRaisesRegex(RuntimeError, "outside.*src/far"):
                    self.captured()

    def test_a_file_whose_name_holds_the_mode_of_a_link_is_a_file(self):
        Path(self.repo, "src", "Budget 120000 EUR.txt").write_text("/absolute")
        write_link(self.repo, "src/far", "Budget 120000 EUR.txt")
        self.assertTrue(self.captured())

    def test_a_good_link_is_accepted_in_a_very_large_repository(self):
        """The list of all its files is longer than what one Git command may answer."""
        write_link(self.repo, "src/near", "a.py")
        blob = process.git(self.repo, "rev-parse", "HEAD:src/a.py").strip()
        many = "".join("100644 {}\tlong/{}/{}\n".format(blob, "x" * 100, number) for number in range(16000))
        subprocess.run(["git", "-C", self.repo, "update-index", "--index-info"], input=many.encode(), check=True)
        tree = process.git(self.repo, "write-tree").strip()
        workspace.check_kinds(self.repo, {"src/near": (None, ("120000", blob))})
        with self.assertRaisesRegex(RuntimeError, "exceed|limit|large|output"):
            process.git(self.repo, "ls-tree", "-r", "-z", tree)

    @unittest.skipIf(os.name == "nt", "Windows needs a privilege to create a link")
    def test_a_link_is_followed_as_the_system_does(self):
        """A link is good when it leads to the same place in a copy that has another name."""
        os.makedirs(os.path.join(self.repo, "releases", "v2"))
        for name, target in (("here", "."), ("current", "releases/v2"), ("up", "../repo")):
            Path(self.repo, name).symlink_to(target)
        copy = os.path.join(self.folder, "elsewhere", "delivered")
        shutil.copytree(self.repo, copy, symlinks=True)
        steps, answers = ("..", "here", "current", "up", "src", "repo"), set()
        for count in range(1, 5):
            for parts in itertools.product(steps, repeat=count):
                target = "/".join(parts)
                for folder in (self.repo, copy):
                    Path(folder, "src", "far").symlink_to(target)
                led = os.path.realpath(os.path.join(copy, "src", "far"))
                inside = os.path.join(led, "").startswith(os.path.join(copy, ""))
                self.assertEqual(workspace.leaves(self.repo, "src/far"), not inside, target)
                answers.add(inside)
                for folder in (self.repo, copy):
                    os.unlink(os.path.join(folder, "src", "far"))
        self.assertEqual(answers, {True, False})

    @unittest.skipUnless(os.name == "nt", "Only Windows has junctions")
    def test_a_link_through_a_junction_is_refused(self):
        """A junction always names an absolute place, and Git does not deliver it."""
        link, outside, lib = Path(self.repo, "src", "far"), os.path.join(self.folder, "outside"), os.path.join(self.repo, "lib")
        deps, back = os.path.join(self.repo, "deps"), os.path.join(outside, "back")
        os.makedirs(outside)
        os.makedirs(lib)
        real = os.readlink

        def junction(place, target):
            subprocess.run(["cmd", "/c", "mklink", "/J", place, target], check=True, capture_output=True)
            self.addCleanup(lambda: os.path.lexists(place) and os.rmdir(place))
        junction(back, lib)
        for target, written, refused in ((outside, "deps/config.json", True), (outside, "deps/back/config.json", True),
                                         (back, "deps/config.json", True), (lib, "deps/config.json", True),
                                         (lib, "lib/config.json", False)):
            junction(deps, target)
            # Creating the link itself needs a privilege: only this one is simulated.
            with self.subTest(target=target, written=written), patch.object(
                    os, "readlink", lambda path: "../" + written if path == link else real(path)), patch.object(
                    Path, "is_symlink", lambda path: path == link):
                self.assertEqual(workspace.leaves(self.repo, "src/far"), refused)
            os.rmdir(deps)

    def test_a_program_that_cannot_be_read_runs_without_a_lasting_proof(self):
        tool = Path(self.folder, "bin", "python3.exe" if os.name == "nt" else "python3")
        tool.parent.mkdir()
        tool.write_text("x")
        tool.chmod(0o755)
        os.makedirs(os.path.join(self.folder, "lib", "python3", "site-packages"))
        policy = json.dumps(dict(commands=[[str(tool)]]))
        self.assertIsNotNone(workspace.outside_key(self.repo, policy))
        if os.name == "nt":  # Everyone loses the right to read the content.
            subprocess.run(["icacls", str(tool), "/deny", "*S-1-1-0:(RD)"], check=True, capture_output=True)
        else:
            tool.chmod(0o111)
        try:
            tool.read_bytes()
        except PermissionError:
            self.assertTrue(workspace.tools_key([[str(tool)]], self.repo))
            self.assertIsNone(workspace.outside_key(self.repo, policy))
        else:
            self.skipTest("This user can read everything")

    def test_an_edit_that_keeps_size_and_date_is_captured(self):
        path = Path(self.repo, "src", "a.py")
        os.utime(path, (10**9, 10**9))
        process.git(self.repo, "update-index", "--refresh")
        path.write_bytes(path.read_bytes().replace(b"1", b"2"))
        os.utime(path, (10**9, 10**9))
        self.assertEqual(workspace.changed_files(self.repo, self.base, self.captured()), ["src/a.py"])

    def test_a_repository_named_by_the_caller_is_not_used(self):
        """A Git hook or alias that starts this program names its own repository in the environment."""
        other = seed_repository(os.path.join(self.folder, "other"), "work/demo", {"src/a.py": "other\n"})
        Path(self.repo, "src", "a.py").write_text("A = 2\n")
        names = dict(GIT_DIR=os.path.join(other, ".git"), GIT_WORK_TREE=other, GIT_INDEX_FILE=os.path.join(other, ".git", "index"))
        for name, value in names.items():
            with self.subTest(name), patch.dict(os.environ, {name: value}):
                self.assertEqual(process.git(self.repo, "show", self.captured() + ":src/a.py"), "A = 2\n")
                shown = process.run_local([sys.executable, "-c", "import os; print(os.environ.get(%r))" % name], self.repo, 20, None, None)
                self.assertEqual(shown[1].strip(), "None")

    def test_a_replaced_object_does_not_hide_a_change(self):
        """git replace shows another object here, and only here: the published one keeps its content."""
        Path(self.repo, "src", "a.py").write_text("A = 2\n")
        tree = self.captured()
        process.git(self.repo, "replace", tree + ":src/a.py", self.base + ":src/a.py")
        self.assertEqual(process.git(self.repo, "show", tree + ":src/a.py"), "A = 2\n")
        # The approved checks and the agents see the same objects.
        shown = process.run_local(["git", "show", tree + ":src/a.py"], self.repo, 20, None, None)
        self.assertEqual(shown[1], "A = 2\n")

    @unittest.skipIf(os.name == "nt", "Windows finds a program from the folder of the controller")
    def test_a_proof_covers_the_program_of_its_own_folder(self):
        tool = Path(self.repo, "check")
        tool.write_text("one")
        tool.chmod(0o755)
        for command, path in ("./check", os.environ["PATH"]), ("check", "."):
            with self.subTest(command), patch.dict(os.environ, PATH=path):
                before = workspace.tools_key([[command]], self.repo)
                tool.write_text(tool.read_text() + " more")
                self.assertNotEqual(before, workspace.tools_key([[command]], self.repo))

    def test_a_proof_covers_the_content_of_a_program(self):
        tool = Path(self.folder, "tool.exe")
        keys = set()
        for content in (b"one", b"two"):
            tool.write_bytes(content)
            tool.chmod(0o755)
            os.utime(tool, (10**9, 10**9))
            keys.add(workspace.tools_key([[str(tool)]], self.repo))
        self.assertEqual(len(keys), 2)

    def test_a_program_that_disappears_during_the_reading_has_no_lasting_proof(self):
        """An update of the interpreter can remove it between two readings."""
        tool = Path(self.folder, "bin", "python3.exe" if os.name == "nt" else "python3")
        tool.parent.mkdir()
        tool.write_text("x")
        tool.chmod(0o755)
        os.makedirs(os.path.join(self.folder, "lib", "python3", "site-packages"))
        with patch("builtins.open", side_effect=FileNotFoundError):
            self.assertIsNone(workspace.python_packages(tool))
            self.assertTrue(workspace.tools_key([[str(tool)]], self.repo))
        # It comes back after one failed reading: either no lasting proof, or one that covers its content.
        policy, digest = json.dumps(dict(commands=[[str(tool)]])), workspace.file_digest
        for missed in range(3):
            proofs = []
            for content in "one", "two":
                tool.write_text(content)
                reads = itertools.count()

                def read(path):
                    if Path(path) == tool and next(reads) == missed:
                        raise FileNotFoundError(path)
                    return digest(path)
                with patch.object(workspace, "file_digest", read):
                    proofs.append(workspace.proof_inputs(self.repo, policy))
            with self.subTest(missed=missed):
                self.assertTrue(proofs[0]["outside"] is None or proofs[0] != proofs[1])

    def test_the_files_that_usually_hold_a_key_are_protected(self):
        for name in (".npmrc", "web/.git-credentials", "id_ed25519", "deploy/id_ecdsa", "a.p12", ".netrc", ".pypirc", ".gitmodules"):
            with self.subTest(name), self.assertRaisesRegex(RuntimeError, "Protected"):
                workspace.check_paths([name], {})


class CheckedTree(unittest.TestCase):
    """An exit code proves something about the lot only if the command reads the files of the lot."""

    def imported(self, layout, files=("pyproject.toml",), finder=False, flags=(), user=False, change=None, init="__init__.py"):
        """What a check of the worktree imports when the main checkout is installed in editable mode."""
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, PYTHONUSERBASE=os.path.join(folder, "user")):
            root = Path(folder).resolve()
            venv.create(root / "env", system_site_packages=user)
            python = str(root / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
            package = (Path(layout) / ("pkg/" + init if init else "pkg.py")).as_posix()
            main = seed_repository(root / "main", "main", {package: "where = 'main'", **dict.fromkeys(files, "")})
            process.git(main, "worktree", "add", "-q", "-b", "other", str(root / "worktree"))
            (root / "worktree" / package).write_text("where = 'worktree'")
            if change:
                change((root / "worktree" / package).parent)
            (root / "check.py").write_text("import pkg%s as pkg; print('read ' + pkg.where)" % ("" if init in (None, "__init__.py") else "." + init[:-3]))
            packages = Path(subprocess.run([python, "-c", "import site, sysconfig; print(%s)" % (
                "site.getusersitepackages()" if user else "sysconfig.get_path('purelib')")],
                check=True, capture_output=True, text=True).stdout.strip())
            packages.mkdir(parents=True, exist_ok=True)
            source = os.path.normpath(root / "main" / layout)
            hook = HOOK % repr({"pkg": os.path.join(source, "pkg", "__init__.py")})
            written = {"hook": hook, "globals": hook.replace("    known = known\n", ""),
                       "mapping": SETUPTOOLS % ({"pkg": os.path.join(source, "pkg")}, {}),
                       "namespace": SETUPTOOLS % ({}, {"pkg": [os.path.join(source, "pkg")]})}.get(finder)
            if written:
                (packages / "redirect.py").write_text(written)
                (packages / "editable.pth").write_text("import redirect")
            elif finder == "strict":  # Links or copies in a folder of the main checkout that Git ignores.
                shutil.copytree(source, root / "main/build/links")
                (packages / "editable.pth").write_text(str(root / "main/build/links"))
            elif finder:  # What setuptools writes when the packages have no common folder.
                (packages / "__editable___pkg_finder.py").write_text(
                    "import sys\nfrom importlib.machinery import PathFinder\nMAPPING: dict[str, str] = %r\n"
                    "class _EditableFinder:\n    @classmethod\n    def find_spec(cls, name, *args):\n"
                    "        parent = name.rpartition('.')[0]\n"
                    "        return PathFinder.find_spec(name, [MAPPING[parent]]) if parent in MAPPING else None\ndef install():\n    sys.meta_path.append(_EditableFinder)\n"
                    "    sys.path.append(%r)\n" % ({"pkg": os.path.join(source, finder)}, source))
                (packages / "editable.pth").write_text("import __editable___pkg_finder; __editable___pkg_finder.install()")
            else:
                (packages / "editable.pth").write_text(source)
            commands = [[python, *flags, str(root / "check.py")]]
            tree = str(root / "worktree")
            code, passed, output = process.run_acceptance_commands(
                tree, commands, 60, env=workspace.tree_environment(tree, commands))
            self.assertTrue(passed, output)
            return output.rsplit("read ", 1)[1].strip()

    def test_an_editable_install_does_not_answer_for_the_worktree(self):
        for layout, options in (("src", {}), (".", {}), ("lib", {}), ("python/core", dict(finder="pkg")), ("lib", dict(files=())),
                                ("lib", dict(files=("json.py",))),
                                ("lib", dict(finder="mapping")), ("lib", dict(finder="mapping", init=None)),
                                ("lib", dict(finder="namespace", init="part.py")), ("lib", dict(user=True)), ("lib", dict(flags=["-X", "utf8", "-B"]))):
            with self.subTest(layout, **options):
                self.assertEqual(self.imported(layout, **options), "worktree")

    def test_an_install_that_cannot_be_redirected_is_refused_only_when_it_is_used(self):
        for options in (dict(flags=["-I"]), dict(finder="other"), dict(finder="hook"), dict(finder="globals"), dict(finder="strict"), dict(change=shutil.rmtree), dict(change=shutil.rmtree, init="part.py"),
                        dict(change=lambda folder: folder.rename(folder.with_name("renamed")))):
            with self.subTest(options), self.assertRaisesRegex(workspace.Unprovable, "editable"):
                self.imported("lib", **options)
        def gone(*names):
            def change(folder):
                for name in names:
                    (folder / name).unlink()
            return change
        # The rest of the package stays, so Python completes it, or replaces it, with the one of the main checkout.
        shared = "lib/pkg/other.py", "lib/pkg/__init__.py"
        for options in (dict(change=lambda folder: (folder / "pkg.py").unlink(), init=None, finder="mapping"),
                        dict(files=shared[:1], change=gone("part.py"), init="part.py", finder="namespace"),
                        dict(files=shared[:1], change=gone("part.py"), init="part.py"),
                        dict(files=shared[:1], change=gone("__init__.py")),
                        dict(files=shared, change=gone("part.py"), init="part.py", finder="pkg")):
            with self.subTest(options), self.assertRaisesRegex(workspace.Unprovable, "editable"):
                self.imported("lib", **options)
        # A package that has its own __init__.py is never completed by another folder of the path.
        with self.assertRaisesRegex(AssertionError, "No module named"):
            self.imported("lib", files=shared, change=gone("part.py"), init="part.py")
        with self.assertRaisesRegex(AssertionError, "No module named"):  # Python itself never loads it.
            self.imported("lib", finder="other", flags=["-S"])

    def test_the_options_of_python_end_where_its_program_starts(self):
        for command, kept, script in (
                ("-m unittest -v", "", None), ("-mcompileall -q src", "", None), ("-Bmunittest", "-B", None), ("-Ic1", "-I", None),
                ("-X utf8 -Werror -m a", "-X utf8 -Werror", None), ("-BXutf8 a.py -m", "-BXutf8", "a.py"), ("-W error a.py", "-W error", "a.py"),
                ("-X Vh -m a", "-X Vh", None), ("--check-hash-based-pycs always -m a", "--check-hash-based-pycs always", None),
                ("- -B", "", None), ("-B -- a.py -V", "-B", "a.py"), ("-B", "-B", None), ("a.py --version", "", "a.py"),
                # The launcher of Windows takes the version to run from these, and prints nothing.
                ("-V:3.12 -I -m unittest", "-V:3.12 -I", None), ("-V:Astral/cpython3.12 a.py", "-V:Astral/cpython3.12", "a.py"),
                ("-3.12-64 a.py", "-3.12-64", "a.py"), ("-3 -m a", "-3", None),
                # Nobody knows this one here. It stays, so that Python itself accepts or refuses it.
                ("-J --new -m a", "-J --new", None)):
            with self.subTest(command):
                self.assertEqual(workspace.python_options(command.split()), (kept.split(), script))
        for command in ("--version", "-VV", "-B -V a.py", "-BVm a", "-?", "-V:3.12 -V", "--help", "--help-env", "--help-xoptions", "--help-all"):
            with self.subTest(command):
                self.assertIsNone(workspace.python_options(command.split()), "Such a command imports nothing")

    def test_python_itself_agrees_on_what_runs(self):
        """A form that runs a program but is taken for a printed version would skip the check of the imports."""
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder, "ran.py")
            script.write_text("print('the program ran')")
            programs = [sys.executable, *(["py"] if os.name == "nt" and shutil.which("py") else [])]
            commands = [[program, *options.split(), *rest] for program in programs for options, *rest in (
                ("", str(script)), ("-bb", str(script)), ("-B --", str(script)), ("-i -mran",), ("-W Vh -X Vh -m ran",),
                ("-BXutf8 -mran",), ("--check-hash-based-pycs always -m ran",), ("-OOuqsm ran",), ("-P", str(script)), ("-V -m ran",),
                ("-BV", str(script)), ("-h -m ran",), ("--help-all -m ran",), ("-J -m ran",), ("--unknown -m ran",))]

            def agreed(argv):
                code, output, _ = process.run_local(argv, folder, 60, None, None, separate=True)
                known = workspace.interpreter(argv, folder)
                try:
                    read = known is not None and bool(workspace.imports(*known, folder))
                except workspace.Unprovable:
                    read = False
                return output.strip().endswith("the program ran"), read
            with ThreadPoolExecutor(4) as pool:
                for argv, (ran, read) in zip(commands, pool.map(agreed, commands)):
                    with self.subTest(argv):
                        self.assertEqual(ran, read)

    def test_the_python_of_an_installed_program_is_found(self):
        """pip, pipx and uv write it in the program, which can be far from it."""
        with tempfile.TemporaryDirectory() as folder:
            for name, content, python in (
                    ("a.exe", b"MZ\0 stub \0#!C:\\env\\python.exe\r\nPK\3\4", ("C:\\env\\python.exe",)),
                    ("b.exe", b'MZ\0#!"C:\\my env\\python.exe" -E\nPK\3\4', ("C:\\my env\\python.exe", "-E")),
                    ("c", b"#!/env/bin/python3 -sE\nimport a", ("/env/bin/python3", "-sE")),
                    ("d", b"#!/usr/bin/env python3\n", ("/usr/bin/env", "python3")),
                    ("e", b"#!/bin/sh\n'''exec' \"/my env/bin/python\" \"$0\" \"$@\"\n' '''\n", ("/my env/bin/python",)),
                    ("i", b"#!/opt/pypy/bin/pypy3\n", ("/opt/pypy/bin/pypy3",)), ("j", b"#!/opt/bin/graalpy -I\n", ("/opt/bin/graalpy", "-I")),
                    ("f.exe", b"MZ\0 another program", None), ("g", b"#!/bin/sh\nexec python a.py\n", None), ("h", b"", None)):
                with self.subTest(name):
                    Path(folder, name).write_bytes(content)
                    self.assertEqual(workspace.interpreter([os.path.join(folder, name)], folder), python and (python, b""))

    def test_every_python_is_recognized_by_its_name(self):
        for name in ("python", "python3", "python3.13t", "python3.13.exe", "pythonw.exe", "pythonw3.14.exe", "python_d.exe", "pypy3", "pypy3.11.exe", "graalpy", "py", "pyw.exe"):
            with self.subTest(name):
                self.assertEqual(workspace.interpreter([name, "-B", "-m", "a"], ""), ((name, "-B"), b""))
        for name in ("node", "pytest", "python-config", "pythonize", "pyright"):
            with self.subTest(name):
                self.assertIsNone(workspace.interpreter([name + "-absent"], ""))

    @unittest.skipIf(os.name == "nt", "Windows finds a program from the folder of the controller")
    def test_a_program_is_found_from_the_folder_of_its_command(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as elsewhere:
            for place, python in ((folder + "/tools", "mine"), (elsewhere, "other")):
                os.makedirs(place, exist_ok=True)
                Path(place, "check").write_text("#!/bin/echo %s python3\n" % python)
                os.chmod(place + "/check", 0o755)
            os.symlink("tools/check", folder + "/check")
            os.mkdir(elsewhere + "/deep")
            os.symlink(elsewhere + "/deep", folder + "/tools/link")  # So "tools/link/.." is not tools.
            for command, path in (("./check", elsewhere), ("tools/check", elsewhere), ("check", "tools:" + elsewhere),
                                  ("check", ":" + elsewhere), ("check", elsewhere + ":tools"), ("tools/link/../check", "tools")):
                with self.subTest(command, path=path), patch.dict(os.environ, PATH=path):
                    ran = process.run_local([command], folder, 20, None, None)[1].split()  # What the system really chose.
                    self.assertEqual(list(workspace.interpreter([command], folder)[0][1:]), ran[:2])

    def test_the_path_of_a_program_is_not_simplified(self):
        """A link before ".." leads elsewhere on Linux."""
        with tempfile.TemporaryDirectory() as folder:
            os.makedirs(Path(folder, "link"))
            Path(folder, "check").touch()
            os.chmod(Path(folder, "check"), 0o755)
            self.assertIn("..", workspace.program(os.path.join(folder, "link", "..", "check"), folder).parts)

    def test_a_program_that_is_not_found_is_not_read_elsewhere(self):
        """The command then says itself that it is missing."""
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as controller, contextlib.chdir(controller):
            for name in ("check", "tools/check"):
                os.makedirs(os.path.dirname(name) or ".", exist_ok=True)
                Path(name).write_text("#!/absent/python3\n")
            self.assertIsNone(workspace.interpreter(["check"], folder))
            if os.name != "nt":  # Windows does start the one of the controller.
                self.assertIsNone(workspace.interpreter(["tools/check"], folder))

    @unittest.skipUnless(os.name == "nt" and shutil.which("py"), "Only the launcher of Windows reads this line itself")
    def test_the_launcher_chooses_the_same_python_for_the_question(self):
        """A relative path in the first line starts from a folder that depends on how the script is written."""
        with tempfile.TemporaryDirectory() as folder:
            folder = os.path.join(os.path.realpath(folder), "work trees")
            os.mkdir(folder)
            for place in ("my env", "env", "sub/my env", "sub/env"):
                venv.create(Path(folder, place), with_pip=False)
            script, found = Path(folder, "sub", "a.py"), set()

            def ask(argv):
                return process.run_local(argv, folder, 20, None, None, separate=True)[1].strip()
            for line in ('"my env\\Scripts\\python.exe" -B', '"./my env/Scripts/python.exe"', '"..\\my env\\Scripts\\python.exe"',
                         '"%s\\my env\\Scripts\\python.exe"' % folder, ".\\env\\Scripts\\python.exe -B", "env/Scripts/python.exe",
                         "..\\my env\\Scripts\\python.exe -B", "my env\\Scripts\\python.exe", "%s\\my env\\Scripts\\python.exe -B" % folder,
                         "..\\env\\Scripts\\python -B", "/usr/bin/env python", "python3", "python3 -X a/b"):
                script.write_text("#!%s\nimport sys; print(sys.prefix)" % line)
                for name in ("sub\\a.py", "sub/a.py", str(script)):
                    with self.subTest(line, name=name):
                        ran = ask(["py", name])
                        try:
                            asked = workspace.imports(*workspace.interpreter(["py", name], folder), folder)[1]
                        except workspace.Unprovable:
                            asked = ""  # The command itself does not start.
                        self.assertEqual(asked, ran)
                        found.add(ran)
            self.assertLessEqual({"", os.path.join(folder, "my env"), os.path.join(folder, "sub", "my env")}, found)

    def test_the_python_beside_a_program_answers_for_a_relative_one(self):
        """A folder that can be moved holds no full path: "<launcher_dir>" then stands for the folder of the program."""
        with tempfile.TemporaryDirectory() as folder:
            scripts = Path(folder, "Scripts")
            scripts.mkdir()
            (scripts / "tool.exe").write_bytes(b"MZ\0#!<launcher_dir>\\python.exe\nPK")
            (scripts / "python.exe").touch()
            self.assertEqual(workspace.interpreter([str(scripts / "tool.exe")], folder), ((str(scripts / "python.exe"),), b""))

    def test_the_launcher_is_asked_with_the_first_line_of_the_script(self):
        """py runs the version that this line names, so the default one would answer for another Python."""
        with tempfile.TemporaryDirectory() as folder:
            repo = seed_repository(folder, "main", {"a.py": "#!python3.9\nimport b", "b.py": "import sys"})
            asked = []

            def run_local(argv, *args, **kwargs):
                asked.append(Path(argv[-1]).read_text("utf-8").splitlines()[0] if argv[-1].endswith(".py") else argv[-2])
                return 0, json.dumps([False, "/none", [], [], ""]), ""
            with patch.object(process, "run_local", side_effect=run_local):
                workspace.editable_folders(repo, [["py", "a.py"], ["py", "a.py", "-v"], ["py", "b.py"], ["py", "-m", "a"]])
                Path(repo, "c.py").write_bytes(b"\xef\xbb\xbf#!python3.8\n")
                workspace.editable_folders(repo, [["py", "c.py"]])
            self.assertEqual(asked, ["#!python3.9", "-c", "\ufeff#!python3.8"])

    def test_only_a_python_that_cannot_start_is_left_to_its_command(self):
        with tempfile.TemporaryDirectory() as folder:
            repo, commands = seed_repository(folder, "main", {"a.py": ""}), [[sys.executable, "a.py"]]
            with patch.object(process, "run_local", side_effect=process.NotLaunched("absent")):
                self.assertEqual(workspace.editable_folders(repo, commands), [])
                tool = Path(folder, "tool")  # This one starts, but not the Python that was read in it.
                tool.write_text("#!/absent/python3\n")
                with self.assertRaisesRegex(workspace.Unprovable, "did not say"):
                    workspace.editable_folders(repo, [[str(tool)]])
            with patch.object(tempfile, "TemporaryDirectory", side_effect=OSError("disk full")), self.assertRaises(OSError):
                workspace.editable_folders(repo, commands)

    def test_a_python_that_does_not_say_what_it_imports_proves_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = seed_repository(folder, "main", {"a.py": ""})
            for answer in (dict(return_value=(0, "not what was asked", "")), dict(side_effect=subprocess.TimeoutExpired("python", 20))):
                with self.subTest(answer), patch.object(process, "run_local", **answer), \
                        self.assertRaisesRegex(workspace.Unprovable, "did not say"):
                    workspace.editable_folders(repo, [[sys.executable, "-m", "unittest"]])

    def test_the_path_of_the_user_is_kept_after_the_tree(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, PYTHONPATH="mine"):
            self.assertIsNone(workspace.tree_environment(folder, []))  # Not a Python project: nothing changes.
            Path(folder, "pyproject.toml").touch()
            self.assertEqual(workspace.tree_environment(folder, [])["PYTHONPATH"], folder + os.pathsep + "mine")
