"""Route B: the next independent lot is written while the other provider reviews the previous one."""
import contextvars
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from fixtures import seed_repository
from src import cli, controller as c, engine, pipeline, process, routing, settings, skills, store, tools, validation, workspace

CHECK = ("import os, runpy; ns = [runpy.run_path(name) for name in ('x.py', 'y.py')]; "
         "assert ns[1]['use'](ns[0]['make']) == 'ok'")
SEED = {"x.py": "def make():\n    return 'ok'\n", "y.py": "def use(make):\n    return make()\n", "AGENTS.md": "rule"}


class TwoLots(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.repo = seed_repository(home / "project", "work/demo", SEED)
        self.base = process.git(self.repo, "rev-parse", "HEAD").strip()
        for owner, name, value in ((settings, "HOME", str(home)), (store, "USAGE_DB", str(home / "db"))):
            self.enterContext(patch.object(owner, name, value))
        self.policy = dict(repo=self.repo, branch="work/demo", paths=["x.py", "y.py"], commit=True, pipeline=True,
                           criteria=["the check passes"], batches=["change x", "change y"],
                           batch_paths=[["x.py"], ["y.py"]], commands=[[sys.executable, "-c", CHECK]])
        self.enterContext(patch.dict(os.environ))
        self.sync()
        self.enterContext(patch.dict(settings.TOOLS, dict.fromkeys(tools.NAMES, False)))  # Never an installed tool.
        self.enterContext(patch.object(routing, "preflight", return_value="ready"))
        self.enterContext(patch.object(engine, "sandbox_starts", return_value=None))
        no_credits = dict(group="subscription", window="billing-credits", status="allowed", used=None, reset=None,
                          observed=100, model=None, source="fixture")
        self.enterContext(patch.object(routing.quota_sources, "read_codex", return_value=("account", [no_credits], ())))
        self.log, self.lock = [], threading.Lock()
        self.writes = {"x": ["# x\n" + SEED["x.py"]], "y": ["# y\n" + SEED["y.py"]]}
        self.verdicts = []
        self.during = {}  # What happens inside a call, by its name.
        # Only the process of the provider is simulated: the launcher, its refusals and its budget are the real ones.
        self.enterContext(patch.object(engine, "cli_command", side_effect=lambda agent, prompt, mode, *_: [
            "simulated-agent", agent, mode, "--", prompt]))
        local = process.run_local

        def run_local(argv, cwd, *args, **kwargs):
            if argv[0] != "simulated-agent":
                return local(argv, cwd, *args, **kwargs)
            answer = self.call(argv[1], argv[-1], argv[2], cwd)
            events = [dict(type="result", subtype="success", result=answer)] if argv[1] == "claude" else [
                dict(type="item.completed", item=dict(type="agent_message", text=answer)), dict(type="turn.completed", usage={})]
            return 0, "\n".join(map(json.dumps, events)), ""
        self.enterContext(patch.object(process, "run_local", side_effect=run_local))

    def sync(self, **changes):
        self.policy.update(changes)
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)

    def call(self, agent, prompt, mode, cwd):
        lot = next((name for name in "xz" if "batch: change " + name in prompt), "y")
        name = ("write " if mode == "implement" else "review " if "technical audit" in prompt else "plan ") + lot
        with self.lock:
            self.log.append((name, agent))
        self.during.get(name, lambda: None)()
        if mode == "implement":
            text = self.writes[lot].pop(0)
            if text is not None:
                Path(cwd, lot + ".py").write_text(text)
            return "done"
        if name.startswith("plan"):
            return "change one line"
        issue = self.verdicts.pop(0) if self.verdicts else ""
        return json.dumps(dict(tree=json.loads(prompt.split("\n", 1)[1])["tree"], status="FAIL" if issue else "PASS",
                                  findings=issue, evidence={area: "%s.py checked for %s" % (lot, area)
                                                            for area in validation.AUDIT_AREAS}))

    def go(self):
        return c.run(self.repo, "ticket", "two changes")

    def names(self):
        return sorted(name for name, _ in self.log)

    def meet(self):
        """Prove that the review and the next development run at the same moment."""
        barrier = threading.Barrier(2, timeout=60)
        self.during.update({"review x": barrier.wait, "write y": barrier.wait})

    def delivered(self, state):
        self.assertEqual((state["delivery"], state["index"]), ("COMMITTED", 1))
        self.assertTrue(validation.audit_passed(state))
        self.assertEqual(process.git(self.repo, "status", "--porcelain"), "")
        self.assertEqual(process.git(self.repo, "rev-list", "--count", self.base + "..HEAD").strip(), "2")
        self.assertEqual(process.git(self.repo, "rev-parse", "HEAD^{tree}").strip(), state["audit"]["tree"])

    def test_the_second_lot_is_written_during_the_first_review(self):
        self.meet()
        state = self.go()
        self.delivered(state)
        self.assertEqual(self.names(), ["review x", "review y", "write x", "write y"])
        self.assertEqual({agent for name, agent in self.log if name.startswith("write")}, {state["agent"]})
        self.assertNotIn(state["audit"]["reviewer"], [state["agent"]])
        self.assertEqual(state["base"], state["history"][0]["sha"])  # The audited tree holds both lots.
        self.assertEqual(store.used_slots("ticket")[0], 4)
        self.assertEqual(self.go()["sha"], state["sha"])
        self.assertEqual(len(self.log), 4)

    def test_without_the_approval_the_lots_follow_each_other(self):
        self.sync(pipeline=False)
        self.delivered(self.go())
        self.assertEqual([name for name, _ in self.log], ["write x", "review x", "write y", "review y"])

    def test_a_lot_that_uses_the_current_one_is_not_written_ahead(self):
        self.assertTrue(pipeline.independent(self.repo, ["x.py"], ["y.py"]))
        Path(self.repo, "y.py").write_text("# uses x\n" + SEED["y.py"])
        process.git(self.repo, "commit", "-qam", "y uses x")
        self.base = process.git(self.repo, "rev-parse", "HEAD").strip()
        self.assertFalse(pipeline.independent(self.repo, ["x.py"], ["y.py"]))
        Path(self.repo, "lib").mkdir()
        Path(self.repo, "lib", "parser.py").write_text("")
        process.git(self.repo, "add", "lib")
        Path(self.repo, "use.py").write_text("from parser import parse")
        self.assertFalse(pipeline.independent(self.repo, ["lib/"], ["use.py"]))  # The files of a folder count, not its name.
        self.assertTrue(pipeline.independent(self.repo, ["x.py"], ["new.py"]))
        self.assertTrue(pipeline.independent(self.repo, ["empty/"], ["use.py"]))
        with patch.object(Path, "read_bytes", side_effect=PermissionError):
            self.assertFalse(pipeline.independent(self.repo, ["x.py"], ["y.py"]))
        Path(self.repo, "use.ps1").write_bytes("# é\nimport parser".encode("utf-16"))
        self.assertFalse(pipeline.independent(self.repo, ["lib/"], ["use.ps1"]))
        Path(self.repo, "use.ps1").unlink()
        process.git(self.repo, "rm", "-qrf", "lib")
        Path(self.repo, "use.py").unlink()
        self.delivered(self.go())
        self.assertEqual([name for name, _ in self.log], ["write x", "review x", "write y", "review y"])

    def test_three_lots_keep_their_order(self):
        self.enterContext(patch.object(settings, "MAX_SESSION_AGENT_CALLS", 8))
        Path(self.repo, "z.py").write_text("")
        process.git(self.repo, "add", "z.py")
        process.git(self.repo, "commit", "-qm", "z")
        self.base = process.git(self.repo, "rev-parse", "HEAD").strip()
        self.writes["z"] = ["# z\n"]
        self.sync(paths=["x.py", "y.py", "z.py"], batches=["change x", "change y", "change z"], batch_paths=[["x.py"], ["y.py"], ["z.py"]])
        state = self.go()
        self.assertEqual((state["delivery"], state["index"], len(self.log)), ("COMMITTED", 2, 6))
        changed = process.git(self.repo, "log", "--reverse", "--name-only", "--format=", self.base + "..HEAD").split()
        self.assertEqual(changed, ["x.py", "y.py", "z.py"])

    def test_both_directions(self):
        roles = routing.choose
        with patch.object(routing, "choose", side_effect=lambda *a, **k: roles(*a, **dict(k, authors=k["authors"] or ["codex"]))):
            self.meet()
            state = self.go()
        self.delivered(state)
        self.assertEqual((state["agent"], state["audit"]["reviewer"]), ("codex", "claude"))

    def test_a_refused_first_lot_is_corrected_and_the_second_is_kept(self):
        self.enterContext(patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6))
        self.verdicts = ["x.py: missing word"]
        self.writes["x"].append("# x fixed\n" + SEED["x.py"])
        self.meet()
        self.during["review x"] = lambda wait=self.during["review x"], once=[1]: once and once.pop() and wait()
        self.delivered(self.go())
        self.assertEqual(self.names(), ["review x", "review x", "review y", "write x", "write x", "write y"])

    def test_a_semantic_conflict_is_found_by_the_tests_of_the_whole(self):
        """Each lot is correct alone and Git merges them, but the call no longer matches the function."""
        self.enterContext(patch.object(settings, "MAX_SESSION_AGENT_CALLS", 5))
        self.writes["x"] = ["def make(value):\n    return value\n"]
        self.sync(commands=[[sys.executable, "-c", "import runpy; make = runpy.run_path('x.py')['make']; "
                             "use = runpy.run_path('y.py')['use']; import inspect; "
                             "assert '# y' not in open('y.py').read() or use(make) == 'ok'"]])
        self.writes["y"].append("# y\ndef use(make):\n    return make('ok')\n")
        state = self.go()
        self.delivered(state)
        self.assertEqual(self.names(), ["review x", "review y", "write x", "write y", "write y"])

    def test_a_change_outside_the_lot_is_not_adopted(self):
        def stray():
            Path(store.progress("ticket#1")["worktree"], "x.py").write_text("stray")
            self.during.pop("write y")
        self.during["write y"] = stray
        self.enterContext(patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6))
        self.writes["y"] *= 2
        self.delivered(self.go())
        self.assertEqual(store.progress("ticket#1")["phase"], "failed")
        self.assertTrue(Path(store.progress("ticket#1")["worktree"]).exists())
        self.assertNotIn("stray", Path(self.repo, "x.py").read_text())

    def test_a_failed_second_lot_never_stops_the_first(self):
        def crash():
            self.during.pop("write y")
            raise RuntimeError("provider lost")
        self.during["write y"] = crash
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6):
            self.delivered(self.go())
        self.assertEqual(self.names().count("write y"), 2)

    def test_an_interruption_stops_both_and_resumes(self):
        started = threading.Event()

        def leave():
            started.wait(60)
            raise KeyboardInterrupt
        self.during = {"review x": leave, "write y": lambda: (started.set(), threading.Event().wait(.3))}
        with self.assertRaises(KeyboardInterrupt):
            self.go()
        self.assertEqual([thread for thread in threading.enumerate() if thread.name.startswith("ahead")], [])
        with workspace.developer_lock(self.repo):  # Released.
            pass
        self.during = {}
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6):
            self.delivered(self.go())
        self.assertEqual(self.names().count("write x"), 1)

    def test_a_crash_around_the_adoption_loses_and_repeats_nothing(self):
        for name in ("read-tree", "update-ref"):
            with self.subTest(name):
                self.log.clear()
                self.doCleanups()
                self.setUp()
                git = process.git

                def killed(path, *args, **kwargs):
                    result = git(path, *args, **kwargs)
                    if args[0] == name and "worktrees" in path:
                        raise KeyboardInterrupt
                    return result
                with patch.object(process, "git", side_effect=killed), self.assertRaises(KeyboardInterrupt):
                    self.go()
                self.delivered(self.go())
                self.assertEqual(self.names(), ["review x", "review y", "write x", "write y"])

    def test_a_refused_resume_leaves_the_next_lot_to_the_right_policy(self):
        with patch.object(c.pipeline, "adopt", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        right = dict(self.policy)
        self.policy["criteria"] = ["something else"]
        self.sync()
        with self.assertRaisesRegex(c.Blocked, "Changed objective or policy"):
            self.go()
        self.policy = right
        self.sync()
        self.delivered(self.go())
        self.assertEqual(self.names(), ["review x", "review y", "write x", "write y"])

    def test_a_worktree_changed_meanwhile_is_kept_and_named(self):
        def meddle(*args):
            Path(store.progress("ticket#1")["worktree"], "y.py").write_text("someone else")
            return advance(*args)
        advance = c.advance
        with patch.object(c, "advance", side_effect=meddle), self.assertRaisesRegex(RuntimeError, "changed"):
            self.go()
        self.assertEqual(Path(store.progress("ticket#1")["worktree"], "y.py").read_text(), "someone else")

    def test_another_program_cannot_work_on_the_repository_meanwhile(self):
        """The review and the next development run under one lock, seen by a second real process."""
        seen = []

        def try_lock():
            code = "import sys; from src import workspace\nwith workspace.developer_lock(sys.argv[1]): pass"
            seen.append(subprocess.run([sys.executable, "-c", code, self.repo], capture_output=True, text=True,
                                       cwd=Path(__file__).parents[1]).stderr)
        self.during["write y"] = try_lock
        self.delivered(self.go())
        self.assertIn("Developer lock unavailable", seen[0])

    def test_a_verdict_is_saved_before_the_writer_ends(self):
        seen = []

        def slow():
            for _ in range(100):
                if store.progress("ticket").get("audit"):
                    break
                threading.Event().wait(.1)
            seen.append(store.progress("ticket").get("audit"))
        self.during["write y"] = slow
        self.delivered(self.go())
        self.assertEqual(seen[0]["status"], "PASS")

    def test_a_lot_written_just_before_a_crash_is_not_bought_again(self):
        original = store.progress

        def killed(task, *args, **changes):
            state = original(task, *args, **changes)
            if task == "ticket#1" and changes.get("phase") == "checking":
                raise SystemExit  # The state is saved, and nothing after it.
            return state
        with patch.object(store, "progress", side_effect=killed):
            self.delivered(self.go())
        self.assertEqual(self.names(), ["review x", "review y", "write x", "write y"])

    def test_each_lot_gets_only_its_own_skill_cards(self, pipeline=True):
        self.sync(skills="auto", pipeline=pipeline, batches=["change x after the PowerShell crash", "change y to speed up"])
        seen = {}
        select = skills.select

        def observe(policy, role, objective, files, root, *args, **kwargs):
            receipt, text = select(policy, role, objective, files, root, *args, **kwargs)
            with self.lock:
                seen[role, kwargs["batch"]] = [card["name"] for card in receipt["selected"]]
            return receipt, text

        with patch.object(skills, "select", side_effect=observe):
            state = c.run(self.repo, "ticket", "Repair PowerShell crash and speed up")
        self.delivered(state)
        self.assertEqual(seen, {("developer", 0): ["diagnosis", "windows"], ("reviewer", 0): ["windows"],
                                ("developer", 1): ["diagnosis"], ("reviewer", 1): []})
        told = [{role: [card["name"] for card in lot[key]["selected"]] for role, key in (("developer", "skills"), ("reviewer", "review_skills"))}
                for lot in cli.summary("ticket")["skills_by_batch"]]  # The delivery of a batch keeps what it received.
        self.assertEqual(told, [{role: seen[role, lot] for role in ("developer", "reviewer")} for lot in (0, 1)])

    def test_each_lot_gets_only_its_own_skill_cards_one_after_the_other(self):
        self.test_each_lot_gets_only_its_own_skill_cards(pipeline=False)

    def test_a_paid_lot_written_ahead_is_recovered_without_its_skill_card(self):
        self.sync(skills="auto", batches=["change x", "change y after the PowerShell crash"])
        original = store.progress

        def killed(task, *args, **changes):
            state = original(task, *args, **changes)
            if task == "ticket#1" and changes.get("phase") == "checking":
                self.enterContext(patch.object(skills, "FOLDER", Path(self.repo, "absent")))
                raise SystemExit  # Paid and saved, but not yet marked as ready.
            return state
        with patch.object(store, "progress", side_effect=killed):
            state = self.go()
        self.delivered(state)
        self.assertEqual(self.names(), ["review x", "review y", "write x", "write y"])
        self.assertEqual([card["name"] for card in state["skills"]["selected"]], ["diagnosis", "windows"])

    def test_a_stop_while_the_quota_is_read_loses_no_answer(self):
        """The answer is paid once its process ends. Reading the quota then takes seconds."""
        measure, progress = routing.measure, store.progress
        for options, calls in ((dict(pipeline=True), 4), (dict(pipeline=False, planning="full"), 6)):
            for number in range(1, calls + 1):
                with self.subTest(number=number, **options):
                    self.doCleanups()
                    self.setUp()
                    self.sync(**options)
                    # A call that still ran at the stop is really lost. Without one, there is no room for a second one.
                    self.enterContext(patch.object(settings, "MAX_SESSION_AGENT_CALLS", calls + options["pipeline"]))
                    seen = []

                    def killed(agent):
                        with self.lock:
                            seen.append(agent)
                        return measure(agent) if alive() else None

                    def alive():
                        if len(seen) >= number:  # The whole program stops, whatever its threads do.
                            raise KeyboardInterrupt
                        return True
                    with patch.object(routing, "measure", side_effect=killed), patch.object(threading, "excepthook"), \
                            patch.object(store, "progress", side_effect=lambda *args, **changes: (
                                not changes or alive()) and progress(*args, **changes)), self.assertRaises(KeyboardInterrupt):
                        self.go()
                    self.delivered(self.go())
                    answered = [name for name, agent in self.log if agent == seen[number - 1]]
                    self.assertEqual(len(answered), len(set(answered)), self.log)

    def test_a_paid_verdict_is_used_even_when_it_took_the_last_quota(self):
        def killed(agent):
            if self.names() == ["review x", "write x"]:
                routing.observe(agent, 1, "quota exceeded")
                raise KeyboardInterrupt
        self.sync(pipeline=False, batches=["change x"], batch_paths=[["x.py", "y.py"]])
        with patch.object(routing, "measure", side_effect=killed), patch.object(routing, "consumption", return_value=[]), \
                self.assertRaises(KeyboardInterrupt):
            self.go()
        self.assertEqual((self.go()["delivery"], self.names()), ("COMMITTED", ["review x", "write x"]))

    def test_a_kept_answer_never_replaces_the_check_of_the_next_call(self):
        """The question changed after the stop: the answer is dropped, and the usual route decides who is asked."""
        self.sync(pipeline=False, batches=["change x"], batch_paths=[["x.py", "y.py"]])
        with patch.object(routing, "measure", side_effect=lambda agent: self.stop_after("review x")), \
                patch.object(routing, "consumption", return_value=[]), self.assertRaises(KeyboardInterrupt):
            self.go()
        store.progress("ticket", answer=dict(store.progress("ticket")["answer"], asked="another question"))
        self.assertEqual((self.go()["delivery"], self.names()), ("COMMITTED", ["review x", "review x", "write x"]))
        self.assertIsNone(store.progress("ticket")["answer"])

    def stop_after(self, name):
        if name in self.names():
            raise KeyboardInterrupt

    def test_an_interrupted_writer_is_not_taken_for_a_finished_one(self):
        local, stopped = process.run_local.side_effect, []

        def run_local(argv, cwd, *args, **kwargs):
            result = local(argv, cwd, *args, **kwargs)
            if argv[:3] == ["simulated-agent", argv[1], "implement"] and "batch: change y" in argv[-1] and not stopped:
                stopped.append(True)
                return 130, "", ""
            return result
        self.writes["y"].insert(0, "# half\n" + SEED["y.py"])
        with patch.object(process, "run_local", side_effect=run_local), patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6):
            with patch.object(c, "deliver", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                self.go()
            self.assertEqual(store.progress("ticket#1")["phase"], "running")
            self.delivered(self.go())
        self.assertEqual(self.names(), ["review x", "review y", "write x", "write y", "write y"])

    def test_an_edit_during_an_interrupted_adoption_is_kept(self):
        original = store.progress

        def killed(task, *args, **changes):
            state = original(task, *args, **changes)
            if changes.get("phase") == "merging":
                raise KeyboardInterrupt
            return state
        with patch.object(store, "progress", side_effect=killed), self.assertRaises(KeyboardInterrupt):
            self.go()
        edited = Path(store.progress("ticket#1")["worktree"], "y.py")
        edited.write_text("someone else")
        with self.assertRaisesRegex(RuntimeError, "changed"):
            self.go()
        self.assertEqual(edited.read_text(), "someone else")

    def test_a_replaced_commit_is_not_the_base_of_the_next_lot(self):
        for ahead in (False, True):
            with self.subTest(pipeline=ahead):
                self.log.clear()
                self.doCleanups()
                self.setUp()
                self.sync(pipeline=ahead)
                advance = c.advance

                def leave(*args):
                    advance(*args)
                    raise KeyboardInterrupt
                with patch.object(c, "advance", side_effect=leave), self.assertRaises(KeyboardInterrupt):
                    self.go()
                Path(self.repo, "x.py").write_text("# never reviewed\n" + SEED["x.py"])
                process.git(self.repo, "commit", "-q", "--amend", "-a", "-m", "replaced")
                with self.assertRaisesRegex(RuntimeError, "approved commit"):
                    self.go()

    def test_a_task_has_one_controller_at_a_time(self):
        """Even while no agent works, for example during a quota wait: a second one would act on an old state."""
        seen = []

        def second(*args, **kwargs):
            if not seen:
                before = store.progress("ticket")
                with self.assertRaisesRegex(RuntimeError, "already runs") as refused:
                    contextvars.Context().run(self.go)  # Another program knows nothing of this one.
                seen.append(str(refused.exception))
                self.assertEqual(store.progress("ticket"), before)
            return choose(*args, **kwargs)
        choose = routing.choose
        with patch.object(routing, "choose", side_effect=second):
            self.delivered(self.go())
        self.assertEqual(self.names(), ["review x", "review y", "write x", "write y"])
        self.assertIn("ticket", seen[0])

    def interrupted_adoption(self, before):
        """Stop around the move of the branch of the next lot, and return its worktree."""
        git = process.git

        def killed(path, *args, **kwargs):
            moves = args[0] == "update-ref" and "worktrees" in path
            if moves and before:
                raise KeyboardInterrupt
            result = git(path, *args, **kwargs)
            if moves:
                raise KeyboardInterrupt
            return result
        with patch.object(process, "git", side_effect=killed), self.assertRaises(KeyboardInterrupt):
            self.go()
        return Path(store.progress("ticket#1")["worktree"])

    def test_an_ignored_file_put_back_during_an_interrupted_adoption_is_kept(self):
        self.doCleanups()
        with patch.dict(SEED, {"local.cfg": "theirs"}):
            self.setUp()
        with open(Path(self.repo, ".git/info/exclude"), "a") as exclude:
            exclude.write("\nlocal.cfg\n")
        self.sync(paths=["x.py", "y.py", "local.cfg"], batch_paths=[["x.py", "local.cfg"], ["y.py"]])
        self.during["write x"] = lambda: Path(store.progress("ticket")["worktree"], "local.cfg").unlink()
        mine = self.interrupted_adoption(before=True) / "local.cfg"
        self.assertFalse(mine.exists())
        for text, refusal in (("mine", "changed"), ("theirs", "Ignored file")):
            mine.write_text(text)
            with self.assertRaisesRegex(RuntimeError, refusal):
                self.go()
            self.assertEqual(mine.read_text(), text)

    def test_what_the_user_staged_after_the_branch_moved_is_kept(self):
        folder = self.interrupted_adoption(before=False)
        Path(folder, "y.py").write_text("staged")
        process.git(str(folder), "add", "y.py")
        Path(folder, "y.py").write_text("later")
        with self.assertRaisesRegex(RuntimeError, "changed"):
            self.go()
        self.assertEqual(process.git(str(folder), "show", ":y.py"), "staged")
        self.assertEqual(Path(folder, "y.py").read_text(), "later")

    def test_a_lot_stopped_while_written_ahead_continues_in_its_worktree(self):
        """Its verdict was saved, so no review comes back to wait for the other writer."""
        def killed():
            raise SystemExit  # Only the thread ends, as when its controller is killed.
        self.during["write y"] = killed
        with patch.object(c, "deliver", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        stopped = store.progress("ticket#1")
        self.assertEqual((stopped["phase"], validation.audit_passed(store.progress("ticket"))), ("running", True))
        self.during = {}
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6):
            state = self.go()
        self.delivered(state)
        self.assertEqual(state["worktree"], stopped["worktree"])
        self.assertEqual(self.names(), ["review x", "review y", "write x", "write y", "write y"])

    def stopped_after_the_verdict(self):
        """The first lot is approved and not delivered. The writer of the second one was killed."""
        def killed():
            raise SystemExit
        self.during["write y"] = killed
        with patch.object(c, "deliver", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        self.during = {}
        self.assertEqual(self.names(), ["review x", "write x", "write y"])

    def test_a_stopped_lot_waits_when_the_approved_one_cannot_be_delivered(self):
        for name in ("worktree", "source"):
            with self.subTest(name):
                self.doCleanups()
                self.setUp()
                self.stopped_after_the_verdict()
                Path(store.progress("ticket")["worktree"] if name == "worktree" else self.repo, "x.py").write_text("later")
                with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6), self.assertRaises(RuntimeError):
                    self.go()
                self.assertEqual((len(self.log), store.progress("ticket#1")["phase"]), (3, "running"))

    def test_a_stopped_lot_whose_review_cannot_be_paid_waits_for_the_budget_in_its_worktree(self):
        self.stopped_after_the_verdict()
        stopped = store.progress("ticket#1")
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 4), self.assertRaisesRegex(c.Blocked, "Raise max_task_calls to 5"):
            self.go()
        self.assertEqual(len(self.log), 3)
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 5):
            state = self.go()
        self.delivered(state)
        self.assertEqual(state["worktree"], stopped["worktree"])

    def test_the_budget_of_a_stopped_lot_counts_the_plan_of_the_published_one(self):
        process.git(self.repo, "remote", "add", "origin", "x")
        self.sync(batches=["change x", "change y", "change z"], batch_paths=[["x.py"], ["y.py"], ["z.py"]],
                  paths=["x.py", "y.py", "z.py"], publish=dict(url="x", checks=["test"], base_sha=self.base))
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 7):
            self.stopped_after_the_verdict()
            with self.assertRaisesRegex(c.Blocked, "Raise max_task_calls to 8"):
                self.go()
        self.assertEqual(len(self.log), 3)

    def test_the_route_and_the_plan_agree_on_the_lot_to_publish(self):
        """Or a lot waits for a model that nobody calls. test_controller proves the push itself."""
        policy = dict(self.policy, publish=dict(url="x"))
        self.assertEqual([c.short_plan(policy, (), index) for index in (0, 1)], [True, False])
        self.assertEqual(c.lots_calls(policy), 5)

    def test_an_edit_after_the_branch_moved_is_not_taken_for_the_work_of_the_agent(self):
        git = process.git

        def killed(path, *args, **kwargs):
            result = git(path, *args, **kwargs)
            if args[0] == "update-ref" and "worktrees" in path:
                raise KeyboardInterrupt
            return result
        with patch.object(process, "git", side_effect=killed), self.assertRaises(KeyboardInterrupt):
            self.go()
        edited = Path(store.progress("ticket#1")["worktree"], "y.py")
        edited.write_text("someone else")
        with self.assertRaisesRegex(RuntimeError, "changed"):
            self.go()
        self.assertEqual(edited.read_text(), "someone else")

    def test_a_commit_made_during_an_interrupted_adoption_is_kept(self):
        git = process.git

        def killed(path, *args, **kwargs):
            if args[0] == "update-ref" and "worktrees" in path:
                raise KeyboardInterrupt
            return git(path, *args, **kwargs)
        with patch.object(process, "git", side_effect=killed), self.assertRaises(KeyboardInterrupt):
            self.go()
        folder = store.progress("ticket#1")["worktree"]
        git(folder, "commit", "-q", "-m", "someone else")
        with patch.object(process, "git", wraps=git) as calls, self.assertRaisesRegex(RuntimeError, "changed"):
            self.go()
        self.assertNotIn("read-tree", [call.args[1] for call in calls.call_args_list])

    def test_a_message_changed_before_the_next_lot_is_not_the_approved_commit(self):
        with patch.object(c, "advance", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        process.git(self.repo, "commit", "-q", "--amend", "-m", "another message")
        with self.assertRaisesRegex(RuntimeError, "approved commit"):
            self.go()

    def test_work_that_an_install_makes_unprovable_is_not_bought_again(self):
        self.sync(pipeline=False, batches=["change x"], batch_paths=[["x.py", "y.py"]])
        real = workspace.tree_environment

        def refused(folder, commands):
            if self.names():
                raise workspace.Unprovable("editable install")
            return real(folder, commands)
        with patch.object(workspace, "tree_environment", side_effect=refused):
            for _ in range(2):
                with self.assertRaisesRegex(RuntimeError, "editable install"):
                    self.go()
        self.assertEqual(self.names(), ["write x"])
        self.assertEqual((self.go()["phase"], self.names()), ("integrated", ["review x", "write x"]))

    def test_the_budget_holds_the_whole_delivery_first(self):
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 3), self.assertRaisesRegex(c.Blocked, "needs 4"):
            self.go()
        self.assertEqual(self.log, [])

    def test_only_separate_lots_can_overlap_in_time(self):
        for change, reason in ((dict(batch_paths=[["x.py"], ["x.py"]]), "overlap"),
                               (dict(paths=["src/"], batch_paths=[["src/"], ["src/a.py"]]), "overlap"),
                               (dict(paths=["x.py", "X.py"], batch_paths=[["x.py"], ["X.py"]]), "overlap"),
                               (dict(paths=["x.py", "./x.py"], batch_paths=[["x.py"], ["./x.py"]]), "overlap"),
                               (dict(paths=["src/", "SRC/a.py"], batch_paths=[["src/"], ["SRC/a.py"]]), "overlap"),
                               (dict(batch_paths=[["x.py"], ["z.py"]]), "approved"),
                               (dict(batch_paths=[["x.py"]]), "each batch"), (dict(batch_paths=None), "batch_paths"),
                               (dict(commit=False), "commit"), (dict(pipeline="yes"), "true or false")):
            with self.subTest(change), self.assertRaisesRegex(ValueError, reason):
                validation.freeze(json.dumps(dict(self.policy, **change)))
        self.assertEqual(validation.freeze(json.dumps(self.policy)), [])


class SharedBudget(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(store, "USAGE_DB", str(Path(folder, "u.db"))))

    def test_lots_share_one_budget_and_never_one_state(self):
        store.progress("t", phase="reviewing")
        store.progress("t#1", phase="running")
        self.assertEqual((store.progress("t"), store.progress("t#1")), (dict(phase="reviewing"), dict(phase="running")))
        granted, barrier = [], threading.Barrier(8)

        def reserve(name):
            barrier.wait()
            try:
                store.reserve_agent_calls(name, ["claude"])
                granted.append(name)
            except ValueError:
                pass
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 4):
            threads = [threading.Thread(target=reserve, args=(("t", "t#1")[n % 2],)) for n in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual((len(granted), store.used_slots("t")[0], store.used_slots("t#1")[0]), (4, 4, 4))
        store.release_agent_call("t#1", "claude")
        self.assertEqual(store.used_slots("t")[0], 3)
        store.store_usage("t#1", "claude", "m", "implement", 0, False, 1, None)
        with store.open_db() as db:
            self.assertEqual(db.execute("SELECT task_id FROM agent_calls").fetchall(), [("t",)])

    def test_a_user_cannot_name_a_lot(self):
        with self.assertRaises(ValueError):
            store.resolve_task_id("t#1")

    def test_moving_two_states_is_all_or_nothing(self):
        first, second = store.progress("a", n=1), store.progress("b", n=1)
        self.assertFalse(store.swap(("a", first, dict(n=2)), ("b", dict(n=9), dict(n=2))))
        self.assertEqual((store.progress("a"), store.progress("b")), (first, second))
        self.assertTrue(store.swap(("a", first, dict(n=2)), ("b", second, dict(n=3))))
        self.assertEqual((store.progress("a"), store.progress("b")), (dict(n=2), dict(n=3)))
