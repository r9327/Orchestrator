import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from src import process, workspace
from tests.fixtures import seed_repository


class LockTests(unittest.TestCase):
    def test_linked_worktree_exclusion_and_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = str(Path(tmp, "repo"))
            linked = str(Path(tmp, "linked"))
            subprocess.run(["git", "init", "-q", repo], check=True)
            process.git(repo, "-c", "user.name=Test", "-c", "user.email=t@example.org",
                       "commit", "--allow-empty", "-m", "seed")
            process.git(repo, "worktree", "add", "--detach", linked)
            script = ("from src.workspace import developer_lock\n"
                      "import sys,time\nwith developer_lock(sys.argv[1]):\n"
                      " print('locked', flush=True)\n time.sleep(20)")
            with subprocess.Popen([sys.executable, "-c", script, repo],
                                  stdout=subprocess.PIPE, text=True) as proc:
                try:
                    self.assertEqual(proc.stdout.readline().strip(), "locked")
                    with self.assertRaisesRegex(RuntimeError, "Developer lock"):
                        with workspace.developer_lock(linked):
                            self.fail()
                finally:
                    proc.kill()
            with workspace.developer_lock(linked):
                self.assertTrue(process.git(repo, "rev-parse", "HEAD"))

    def test_lock_follows_a_repaired_worktree(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, new, linked = (str(Path(tmp, name)) for name in ("old", "new", "linked"))
            subprocess.run(["git", "init", "-q", old], check=True)
            process.git(old, "-c", "user.name=Test", "-c", "user.email=t@example.org",
                       "commit", "--allow-empty", "-m", "seed")
            process.git(old, "worktree", "add", "--detach", linked)
            with workspace.developer_lock(linked):
                pass
            Path(old).rename(new)
            process.git(new, "worktree", "repair", linked)
            with workspace.developer_lock(linked), self.assertRaisesRegex(RuntimeError, "Developer lock"):
                with workspace.developer_lock(new):
                    self.fail()

    @unittest.skipIf(sys.platform == "win32", "The job of Windows ends the agent with its controller")
    def test_an_agent_that_outlives_its_controller_keeps_the_lock(self):
        with tempfile.TemporaryDirectory() as repo:
            subprocess.run(["git", "init", "-q", repo], check=True)
            script = ("import sys\nfrom src import process, workspace\nwith workspace.developer_lock(sys.argv[1]):\n"
                      " process.run_local([sys.executable, '-c', 'import os, time; open(\"pid\", \"w\").write(str(os.getpid())); "
                      "time.sleep(60)'], sys.argv[1], 60, None, None)")
            pid = Path(repo, "pid")
            with subprocess.Popen([sys.executable, "-c", script, repo]) as controller:
                try:
                    deadline = time.monotonic() + 30
                    while not (pid.exists() and pid.read_text()) and time.monotonic() < deadline:
                        time.sleep(.05)
                finally:
                    controller.kill()
            agent = int(pid.read_text())
            try:
                with self.assertRaisesRegex(RuntimeError, "Developer lock"), workspace.developer_lock(repo):
                    pass
            finally:
                os.kill(agent, signal.SIGKILL)
            for _ in range(100):  # The system closes the files of a killed process a little later.
                try:
                    with workspace.developer_lock(repo):
                        return
                except RuntimeError:
                    time.sleep(.05)
            self.fail("The lock outlived the agent")

    def test_an_interrupted_integration_is_completed_or_kept(self):
        """Git died after it wrote some files, and before it wrote the index."""
        for edited in (None, "changed.py", "other.py"):
            with self.subTest(edited), tempfile.TemporaryDirectory() as folder:
                repo = seed_repository(folder, "work/demo", dict.fromkeys(("changed.py", "gone.py", "late.py", "other.py"), "old\n"))
                base = process.git(repo, "rev-parse", "HEAD").strip()
                for name in ("changed.py", "new.py", "late.py"):
                    Path(repo, name).write_text("new\n")
                Path(repo, "gone.py").unlink()
                process.git(repo, "add", "-A")
                tree = process.git(repo, "write-tree").strip()
                process.git(repo, "read-tree", base)
                Path(repo, "late.py").write_text("old\n")
                if edited:
                    Path(repo, edited).write_text("mine\n")
                with self.assertRaises(RuntimeError):  # Only a resumed integration may find a partial checkout.
                    workspace.integrate_tree(repo, "work/demo", base, tree)
                if edited:
                    with self.assertRaisesRegex(RuntimeError, edited):
                        workspace.integrate_tree(repo, "work/demo", base, tree, interrupted=True)
                    self.assertEqual(Path(repo, edited).read_text(), "mine\n")
                    self.assertEqual(Path(repo, "late.py").read_text(), "old\n")
                else:
                    workspace.integrate_tree(repo, "work/demo", base, tree, interrupted=True)
                    self.assertEqual(workspace.staged_tree(process.git, repo, "work/demo"), (base, tree))
                    self.assertEqual(Path(repo, "late.py").read_text(), "new\n")

    def test_exact_integration(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = str(Path(tmp, "repo"))
            linked = str(Path(tmp, "linked"))
            subprocess.run(["git", "init", "-q", "-b", "work/demo", repo], check=True)
            Path(repo, "old").write_bytes(b"old")
            process.git(repo, "add", ".")
            process.git(repo, "-c", "user.name=Test", "-c", "user.email=t@example.org",
                       "commit", "-m", "seed")
            base = process.git(repo, "rev-parse", "HEAD").strip()
            process.git(repo, "worktree", "add", "-b", "developer", linked)
            Path(linked, "old").unlink()
            binary = bytes(range(256))
            Path(linked, "new").write_bytes(binary)
            tree = workspace.snapshot(process.git, linked, base, "developer")
            with workspace.developer_lock(repo):
                for branch, commit in (("main", base), ("work/demo", "0" * 40)):
                    with self.assertRaises(RuntimeError):
                        workspace.integrate_tree(repo, branch, commit, tree)
                Path(repo, "old").write_bytes(b"user")
                with self.assertRaises(RuntimeError):
                    workspace.integrate_tree(repo, "work/demo", base, tree)
                self.assertEqual(Path(repo, "old").read_bytes(), b"user")
                Path(repo, "old").write_bytes(b"old")
                workspace.integrate_tree(repo, "work/demo", base, tree)
            self.assertFalse(Path(repo, "old").exists())
            self.assertEqual(Path(repo, "new").read_bytes(), binary)
