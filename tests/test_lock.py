import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from src import controller, process, store, workspace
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
                    self.assertTrue(workspace.observe(process.git, repo, "work/demo").holds(base, tree))
                    self.assertEqual(Path(repo, "late.py").read_text(), "new\n")

    def test_an_interrupted_deletion_keeps_an_edit_that_git_ignores(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = seed_repository(folder, "work/demo", {"local.cfg": "old\n", "kept.py": "old\n"})
            base = process.git(repo, "rev-parse", "HEAD").strip()
            process.git(repo, "rm", "-q", "local.cfg")
            tree = process.git(repo, "write-tree").strip()
            process.git(repo, "reset", "-q", "--hard")
            with open(Path(repo, ".git/info/exclude"), "a") as exclude:
                exclude.write("\nlocal.cfg\n")
            Path(repo, "local.cfg").write_text("mine\n")
            with self.assertRaisesRegex(RuntimeError, "local.cfg"):
                workspace.integrate_tree(repo, "work/demo", base, tree, interrupted=True)
            self.assertEqual(Path(repo, "local.cfg").read_text(), "mine\n")
            Path(repo, "local.cfg").write_text("old\n")
            workspace.integrate_tree(repo, "work/demo", base, tree, interrupted=True)
            self.assertFalse(Path(repo, "local.cfg").exists())

    def test_an_interrupted_change_of_case_is_completed_or_kept(self):
        """Where the case is ignored, the old name still finds the new file."""
        for edited in (False, True):
            with self.subTest(edited), tempfile.TemporaryDirectory() as folder:
                repo = seed_repository(folder, "work/demo", {"Foo.py": "old\n", "Dir/a.py": "old\n"})
                base = process.git(repo, "rev-parse", "HEAD").strip()
                process.git(repo, "mv", "Foo.py", "foo.py")
                process.git(repo, "mv", "Dir", "other")
                process.git(repo, "mv", "other", "dir")
                for name in ("foo.py", "dir/a.py"):
                    Path(repo, name).write_text("new\n")
                process.git(repo, "add", "-A")
                tree = process.git(repo, "write-tree").strip()
                process.git(repo, "read-tree", base)
                if edited:
                    Path(repo, "foo.py").write_text("mine\n")
                    with self.assertRaisesRegex(RuntimeError, "(?i)foo.py"):
                        workspace.integrate_tree(repo, "work/demo", base, tree, interrupted=True)
                    self.assertEqual(Path(repo, "foo.py").read_text(), "mine\n")
                else:
                    workspace.integrate_tree(repo, "work/demo", base, tree, interrupted=True)
                    self.assertTrue(workspace.observe(process.git, repo, "work/demo").holds(base, tree))
                    self.assertEqual(Path(repo, "dir/a.py").read_text(), "new\n")

    def test_an_edit_hidden_from_git_enters_the_tree(self):
        """The checks run the file of the folder, so the reviewer must see this one."""
        with tempfile.TemporaryDirectory() as folder:
            repo = seed_repository(folder, "work/demo", {"a.py": "old\n"})
            base = process.git(repo, "rev-parse", "HEAD").strip()
            process.git(repo, "update-index", "--assume-unchanged", "a.py")
            Path(repo, "a.py").write_text("hidden\n")
            with patch.dict(os.environ, ORCHESTRATOR_POLICY='{"commands": []}'):
                tree = workspace.snapshot(process.git, repo, base, "work/demo")
            self.assertEqual(process.git(repo, "show", tree + ":a.py"), "hidden\n")

    def test_a_task_excludes_another_program_until_its_crash(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(store, "USAGE_DB", str(Path(folder, "db"))):
            script = ("from src import store, workspace\nimport sys, time\nstore.USAGE_DB = sys.argv[1]\n"
                      "with workspace.file_lock(store.task_file('ticket'), 'x'):\n print('locked', flush=True)\n time.sleep(20)")
            with subprocess.Popen([sys.executable, "-c", script, store.USAGE_DB], stdout=subprocess.PIPE, text=True) as proc:
                try:
                    self.assertEqual(proc.stdout.readline().strip(), "locked")
                    with self.assertRaisesRegex(RuntimeError, "already runs"):
                        controller.run(folder, "ticket", "x")
                    with workspace.file_lock(store.task_file("Ticket"), "Another task, although Windows ignores the case"):
                        pass
                finally:
                    proc.kill()
            with workspace.file_lock(store.task_file("ticket"), "The crash released it"):
                pass

    def test_an_interrupted_integration_compares_whole_entries(self):
        """A mode, a link or a staged deletion is an edit too, even when the bytes are the same."""
        def seeded(folder):
            repo = seed_repository(folder, "work/demo", {"run.sh": "old\n", "kept.py": "old\n"})
            base = process.git(repo, "rev-parse", "HEAD").strip()
            Path(repo, "run.sh").write_text("new\n")
            process.git(repo, "add", "-A")
            tree = process.git(repo, "write-tree").strip()
            process.git(repo, "reset", "-q", "--hard")
            return repo, base, tree
        for name in ("staged deletion", "mode"):
            with self.subTest(name), tempfile.TemporaryDirectory() as folder:
                repo, base, tree = seeded(folder)
                if name == "mode":
                    process.git(repo, "update-index", "--chmod=+x", "kept.py")
                else:
                    process.git(repo, "rm", "-q", "--cached", "kept.py")
                before = process.git(repo, "status", "--porcelain=v2")
                with self.assertRaisesRegex(RuntimeError, "kept.py"):
                    workspace.integrate_tree(repo, "work/demo", base, tree, interrupted=True)
                self.assertEqual(process.git(repo, "status", "--porcelain=v2"), before)

    def test_an_interrupted_integration_knows_modes_that_the_folder_cannot_show(self):
        """Windows keeps no executable bit: only the index of each side knows it."""
        for change in ("deleted", "mode and content"):
            with self.subTest(change), tempfile.TemporaryDirectory() as folder:
                repo = seed_repository(folder, "work/demo", {"tool": "old\n", "kept.py": "old\n"})
                tool = Path(repo, "tool")

                def executable():
                    tool.chmod(0o755)
                    process.git(repo, "update-index", "--chmod=+x", "tool")
                if change == "deleted":
                    executable()
                    process.git(repo, "commit", "-qm", "executable")
                base = process.git(repo, "rev-parse", "HEAD").strip()
                if change == "deleted":
                    process.git(repo, "rm", "-q", "tool")
                else:
                    tool.write_text("new\n")
                    process.git(repo, "add", "tool")
                    executable()
                tree = process.git(repo, "write-tree").strip()
                process.git(repo, "reset", "-q", "--hard")
                workspace.integrate_tree(repo, "work/demo", base, tree, interrupted=True)
                self.assertTrue(workspace.observe(process.git, repo, "work/demo").holds(base, tree))

    @unittest.skipIf(sys.platform == "win32", "Windows needs a privilege to create a link")
    def test_an_interrupted_integration_knows_its_own_links(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = seed_repository(folder, "work/demo", {"a.py": "old\n"})
            base = process.git(repo, "rev-parse", "HEAD").strip()
            Path(repo, "link").symlink_to("a.py")
            Path(repo, "tool").write_text("x")
            Path(repo, "tool").chmod(0o755)
            process.git(repo, "add", "-A")
            tree = process.git(repo, "write-tree").strip()
            process.git(repo, "read-tree", base)
            workspace.integrate_tree(repo, "work/demo", base, tree, interrupted=True)
            self.assertTrue(workspace.observe(process.git, repo, "work/demo").holds(base, tree))

    @unittest.skipIf(sys.platform == "win32", "Windows ends every agent with its controller")
    def test_a_child_holds_only_the_lock_of_its_own_work(self):
        with tempfile.TemporaryDirectory() as folder:
            repos = [str(Path(folder, name)) for name in "ab"]
            for repo in repos:
                subprocess.run(["git", "init", "-q", repo], check=True)
            held, done, seen = threading.Event(), threading.Event(), []

            def other():
                with workspace.developer_lock(repos[0]):
                    held.set()
                    done.wait(30)
            worker = threading.Thread(target=other)
            worker.start()
            held.wait(30)
            with workspace.developer_lock(repos[1]):
                code = ("import os\nfor name in os.listdir('/proc/self/fd'):\n try: print(os.readlink('/proc/self/fd/' + name))\n"
                        " except OSError: pass")
                seen = process.run_local([sys.executable, "-c", code], None, 30, None, None)[1]
            done.set()
            worker.join()
        self.assertIn(str(Path(repos[1]).resolve() / ".git/orchestrator.lock"), seen)
        self.assertNotIn(str(Path(repos[0]).resolve() / ".git/orchestrator.lock"), seen)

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
