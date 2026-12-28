import io
import json
import unittest
from src import agent_orchestrator as bridge


class CoreParityTests(unittest.TestCase):
    def test_bounded_stream_retains_exact_tail_across_chunk_sizes(self):
        for size in (1, 7, 65536, 100000):
            with self.subTest(size=size):
                raw = bytes(range(128)) * 1200
                collect, text = bridge.read_bounded_stream(io.BytesIO(raw), size)
                collect()
                self.assertEqual(text(), "...[earlier output truncated]\n" + raw[-size:].decode("utf-8"))
        collect, text = bridge.read_bounded_stream(io.BytesIO(b"exact"), 5)
        collect()
        self.assertEqual(text(), "exact")

    def test_step_usage_sums_disjoint_counters_and_ignores_malformed_parts(self):
        events = [dict(type="step_finish", part=None, tokens=dict(input=3)),
                  dict(type="step_finish", part=dict(tokens=dict(output=5))),
                  dict(type="text", part=dict(text="result")),
                  dict(type="text", part=12)]
        raw = "\n".join(json.dumps(e) for e in events)
        self.assertEqual(bridge.extract_usage("opencode", raw, events),
                         ("result", dict(input_tokens=3, output_tokens=5)))
