import io
import unittest
from src import process


class CoreParityTests(unittest.TestCase):
    def test_bounded_stream_retains_exact_tail_across_chunk_sizes(self):
        for size in (1, 7, 65536, 100000):
            with self.subTest(size=size):
                raw = bytes(range(128)) * 1200
                collect, text = process.read_bounded_stream(io.BytesIO(raw), size)
                collect()
                self.assertEqual(text(), "...[earlier output truncated]\n" + raw[-size:].decode("utf-8"))
        collect, text = process.read_bounded_stream(io.BytesIO(b"exact"), 5)
        collect()
        self.assertEqual(text(), "exact")
