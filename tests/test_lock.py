from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from src import agent_orchestrator as bridge


class LockTests(unittest.TestCase):
    def test_linked_worktree_exclusion_and_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = str(Path(tmp, "repo"))
            linked = str(Path(tmp, "linked"))
            subprocess.run(["git", "init", "-q", repo], check=True)
            bridge.git(repo, "-c", "user.name=Test", "-c", "user.email=t@example.org",
                       "commit", "--allow-empty", "-m", "seed")
            bridge.git(repo, "worktree", "add", "--detach", linked)
            script = ("from src.agent_orchestrator import developer_lock\n"
                      "import sys,time\nwith developer_lock(sys.argv[1]):\n"
                      " print('locked', flush=True)\n time.sleep(20)")
            with subprocess.Popen([sys.executable, "-c", script, repo],
                                  stdout=subprocess.PIPE, text=True) as proc:
                try:
                    self.assertEqual(proc.stdout.readline().strip(), "locked")
                    with self.assertRaisesRegex(RuntimeError, "Developer lock"):
                        with bridge.developer_lock(linked):
                            self.fail()
                finally:
                    proc.kill()
            with bridge.developer_lock(linked):
                self.assertTrue(bridge.git(repo, "rev-parse", "HEAD"))

    def test_lock_follows_a_repaired_worktree(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, new, linked = (str(Path(tmp, name)) for name in ("old", "new", "linked"))
            subprocess.run(["git", "init", "-q", old], check=True)
            bridge.git(old, "-c", "user.name=Test", "-c", "user.email=t@example.org",
                       "commit", "--allow-empty", "-m", "seed")
            bridge.git(old, "worktree", "add", "--detach", linked)
            with bridge.developer_lock(linked):
                pass
            Path(old).rename(new)
            bridge.git(new, "worktree", "repair", linked)
            with bridge.developer_lock(linked), self.assertRaisesRegex(RuntimeError, "Developer lock"):
                with bridge.developer_lock(new):
                    self.fail()

    def test_exact_integration(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = str(Path(tmp, "repo"))
            linked = str(Path(tmp, "linked"))
            subprocess.run(["git", "init", "-q", "-b", "work/demo", repo], check=True)
            Path(repo, "old").write_bytes(b"old")
            bridge.git(repo, "add", ".")
            bridge.git(repo, "-c", "user.name=Test", "-c", "user.email=t@example.org",
                       "commit", "-m", "seed")
            base = bridge.git(repo, "rev-parse", "HEAD").strip()
            bridge.git(repo, "worktree", "add", "-b", "developer", linked)
            Path(linked, "old").unlink()
            binary = bytes(range(256))
            Path(linked, "new").write_bytes(binary)
            tree = bridge.snapshot(bridge.git, linked, base, "developer")
            with bridge.developer_lock(repo):
                for branch, commit in (("main", base), ("work/demo", "0" * 40)):
                    with self.assertRaises(RuntimeError):
                        bridge.integrate_tree(repo, branch, commit, tree)
                Path(repo, "old").write_bytes(b"user")
                with self.assertRaises(RuntimeError):
                    bridge.integrate_tree(repo, "work/demo", base, tree)
                self.assertEqual(Path(repo, "old").read_bytes(), b"user")
                Path(repo, "old").write_bytes(b"old")
                bridge.integrate_tree(repo, "work/demo", base, tree)
            self.assertFalse(Path(repo, "old").exists())
            self.assertEqual(Path(repo, "new").read_bytes(), binary)
