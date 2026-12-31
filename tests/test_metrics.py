"""Costs are measured once, from what the CLI and the engine already produce."""
import json
import os
import sys
import threading
import time
import unittest
from unittest.mock import patch

from fixtures import REAL_EXECUTE, WorkflowCase
from src import cli_events, engine, metrics, process, store


def claude(blocks, id="m1", **usage):
    return dict(type="assistant", message=dict(id=id, model="claude-sonnet-5-6", usage=usage, content=blocks))


def tool(name, id, **data):
    return dict(type="tool_use", id=id, name=name, input=data)


def answer(id, text):
    return dict(type="user", message=dict(content=[dict(type="tool_result", tool_use_id=id, content=text)]))


class Spans(unittest.TestCase):
    def setUp(self):
        metrics.start()

    def test_nested_work_is_counted_once(self):
        with metrics.span("validation"):
            time.sleep(.05)
            with metrics.span("git"):
                time.sleep(.1)
            with metrics.span("git"):
                pass
        spans = metrics.report()["spans"]
        self.assertEqual(spans["git"]["count"], 2)
        self.assertLessEqual(spans["validation"]["seconds"], spans["validation"]["total"] - .09)
        self.assertGreaterEqual(spans["validation"]["total"], .14)
        self.assertLess(sum(row["seconds"] for row in spans.values()), spans["validation"]["total"] + .02)

    def test_a_span_inside_itself_does_not_double_its_total(self):
        with metrics.span("context"), metrics.span("context"):
            time.sleep(.05)
        report = metrics.report()
        self.assertLessEqual(report["spans"]["context"]["total"], report["seconds"])

    def test_failed_work_still_counts(self):
        with self.assertRaises(ValueError), metrics.span("git"):
            raise ValueError
        self.assertEqual(metrics.report()["spans"]["git"]["count"], 1)

    def test_threads_do_not_subtract_from_each_other(self):
        def work():
            with metrics.span("git"):
                time.sleep(.05)
        with metrics.span("provider"):
            thread = threading.Thread(target=work)
            thread.start()
            thread.join()
        self.assertGreaterEqual(metrics.report()["spans"]["provider"]["seconds"], .045)

    @unittest.skipUnless(os.name == "nt", "Windows job objects")
    def test_child_cpu_and_memory_belong_to_their_operation(self):
        with metrics.span("tests"):
            process.run_local([sys.executable, "-c", "x = bytearray(80 * 2**20)\nfor i in range(3 * 10**6): pass"],
                        None, 30)
        row = metrics.report()["spans"]["tests"]
        self.assertGreater(row["child_cpu_s"], 0)
        self.assertGreater(row["child_ram_mib"], 80)


class Activity(unittest.TestCase):
    def test_claude_tools_files_and_context_are_counted(self):
        seen = metrics.Activity()
        first = dict(input_tokens=2, cache_read_input_tokens=100, cache_creation_input_tokens=10)
        for event in (
                claude([tool("Read", "t1", file_path="a.py")], **first),
                claude([tool("Read", "t2", file_path="b.py")], **first),
                answer("t1", "12345"), answer("t2", [dict(type="text", text="123")]),
                claude([tool("Read", "t3", file_path="a.py"), tool("Bash", "t4", command="secret")], id="m2",
                       input_tokens=2, cache_read_input_tokens=200),
                answer("t3", "12345"), answer("t4", "1234567"),
                dict(type="system", subtype="permission_denied", tool_name="Bash")):
            seen.add(event)
        found = seen.report()
        self.assertEqual(found, dict(steps=2, tools={"Read": 3, "Bash": 1}, refused=1, files_read=2, files_reread=1,
                                     read_chars=13, tool_chars=20, context_first=112, context_last=202))
        self.assertNotIn("secret", json.dumps(found))

    def test_codex_items_are_counted_and_the_rest_stays_unknown(self):
        seen = metrics.Activity()
        for item in (dict(type="command_execution", command="cat a.py", aggregated_output="12345"),
                     dict(type="file_change"), dict(type="reasoning"), dict(type="agent_message", text="x")):
            seen.add(dict(type="item.completed", item=item))
        found = seen.report()
        self.assertEqual((found["tools"], found["tool_chars"]), ({"command_execution": 1, "file_change": 1}, 5))
        for key in ("steps", "files_read", "files_reread", "read_chars", "context_first"):
            self.assertIsNone(found[key], key)

    def test_malformed_events_and_endless_names_stay_bounded(self):
        seen = metrics.Activity()
        for event in (dict(type="assistant"), dict(type="assistant", message=[]), claude("text"), claude([1, dict(type="tool_use")]),
                      dict(type="user", message=dict(content="x")), dict(type="item.completed", item=3)):
            seen.add(event)
        for number in range(3000):
            seen.add(claude([tool("T%d" % number, str(number), file_path=str(number))], id=str(number)))
        self.assertLessEqual(len(seen.report()["tools"]), metrics.MAX_NAMES + 1)


class Recorded(WorkflowCase):
    def test_claude_reasoning_tokens_are_read(self):
        usage = dict(input_tokens=14, output_tokens=2008, output_tokens_details=dict(thinking_tokens=431))
        self.assertEqual(cli_events.normalized_usage(usage)["reasoning_tokens"], 431)

    def test_each_call_keeps_what_it_did_without_its_content(self):
        events = [dict(type="system", subtype="init", model="claude-sonnet-5-6"),
                  claude([tool("Read", "t", file_path="private.py")]), answer("t", "text"),
                  dict(type="result", subtype="success", result="ok", usage=dict(input_tokens=1, output_tokens=2))]
        script = "import json\nfor event in json.loads(%r): print(json.dumps(event), flush=True)" % json.dumps(events)
        with patch.object(engine, "cli_command", return_value=[sys.executable, "-c", script]), \
                patch.object(engine, "launch_refusal", return_value=None):
            REAL_EXECUTE("claude", "x" * 50, "research", self.repo, 30, "economical", task_id="t1", phase="audit")
        with store.open_db() as db:
            raw = db.execute("SELECT details_json FROM agent_calls").fetchone()[0]
        details = json.loads(raw)
        self.assertEqual((details["prompt_chars"], details["activity"]["files_read"]), (50, 1))
        self.assertGreater(details["first_event_s"], 0)
        self.assertNotIn("private.py", raw)

    def test_a_run_saves_its_local_costs_once(self):
        metrics.start()
        self.go()
        store.save_run("ticket", metrics.report())
        with store.open_db() as db:
            [(data,)] = db.execute("SELECT data FROM runs WHERE task_id='ticket'").fetchall()
        spans = json.loads(data)["spans"]
        for name in ("git", "tests", "context", "rules", "fingerprints", "sqlite", "validation", "delivery"):
            self.assertIn(name, spans)


if __name__ == "__main__":
    unittest.main()
