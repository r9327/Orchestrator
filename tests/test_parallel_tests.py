"""The parallel run succeeds only when each requested test ran and passed."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "parallel_tests.py"
CASE = "import unittest\nclass T(unittest.TestCase):\n    def test_it(self): self.assertTrue(%s)\n"


class ParallelTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in ("scripts", "tests"):
            (self.root / name).mkdir()
        shutil.copy(SCRIPT, self.root / "scripts")
        self.write("test_good", CASE % True)

    def write(self, name, text):
        (self.root / "tests" / (name + ".py")).write_text(text)

    def run_it(self, *names):
        result = subprocess.run([sys.executable, str(self.root / "scripts" / SCRIPT.name), *names], capture_output=True, text=True)
        return result.returncode, result.stdout + result.stderr

    def test_a_module_can_be_named_in_every_usual_way(self):
        for name in ("test_good", "tests.test_good", "test_good.py", "tests/test_good.py", str(self.root / "tests" / "test_good.py")):
            with self.subTest(name):
                code, output = self.run_it(name)
                self.assertEqual(code, 0, output)
                self.assertIn("1 tests found, 1 run", output)

    def test_a_module_that_does_not_run_is_a_failure_even_beside_a_good_one(self):
        self.write("test_bad", CASE % False)
        self.write("test_broken", "import absent_module_of_this_test")
        self.write("test_empty", "")
        for name in ("test_bad", "test_broken", "test_empty", "test_absent", "tests.test_empty", "tests"):
            with self.subTest(name):
                code, output = self.run_it("test_good", name)
                self.assertNotEqual(code, 0, output)

    def test_a_broken_module_fails_the_whole_suite(self):
        self.assertEqual(self.run_it()[0], 0)
        self.write("test_broken", "import absent_module_of_this_test")
        self.assertNotEqual(self.run_it()[0], 0)


if __name__ == "__main__":
    unittest.main()
