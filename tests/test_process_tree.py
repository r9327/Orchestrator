import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from src import engine, process, settings


class ProcessTreeTests(unittest.TestCase):
    def test_explicit_root_and_literal_arguments(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "été & (tests)")
            repo.mkdir()
            with patch.object(settings, "HOME", str(Path(tmp, "home"))), patch.dict(
                    os.environ, ORCHESTRATOR_REPO=str(repo)):
                _, cwd = engine.validate_args({"cwd": str(repo)}, False)
                with self.assertRaises(ValueError):
                    engine.validate_args({"cwd": str(repo) + "-other"}, False)
                arg = "été & | %PATH% !"
                cmd = [sys.executable, "-X", "utf8", "-c", "import sys; print(sys.argv[1])", arg]
                _, passed, output = process.run_acceptance_commands(cwd, [cmd], 10)
                self.assertTrue(passed, output)
                self.assertEqual(output.splitlines()[-1], arg)

    def test_descendants(self):
        for mode in ("cancel", "shutdown", "exit", "timeout"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                event = threading.Event()
                ready = Path(tmp, "ready")
                child = ("from pathlib import Path; import time; Path('ready').touch(); "
                         "time.sleep(2); Path('leaked').touch()")
                parent = ("import subprocess,sys,time,os\n"
                          f"subprocess.Popen([sys.executable,'-c',{child!r}])\n"
                          "while not os.path.exists('ready'): time.sleep(.01)\n")
                if mode != "exit":
                    parent += "time.sleep(15)"
                cmd = [sys.executable, "-c", parent]
                results = []
                with patch.dict(process.MCP_REQUESTS, {mode: event}):
                    worker = threading.Thread(target=lambda: results.append(
                        process.run_acceptance_commands(tmp, [cmd], 1 if mode == "timeout" else 10,
                                                       mode, event)))
                    worker.start()
                    deadline = time.monotonic() + 5
                    while not ready.exists() and time.monotonic() < deadline:
                        time.sleep(.01)
                    self.assertTrue(ready.exists())
                    if mode == "cancel":
                        process.cancel_request(mode)
                    elif mode == "shutdown":
                        process.stop_active_children()
                    worker.join(4)
                    self.assertFalse(worker.is_alive())
                    self.assertEqual(results[0][1], mode == "exit")
                    time.sleep(2.2)
                    self.assertFalse(Path(tmp, "leaked").exists())
