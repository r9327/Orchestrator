import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from fixtures import seed_repository
from test_routing import NO_CREDITS
from src import controller as c, engine, process, settings, store, tools, validation, workspace


def record_launch(agent, args, kwargs):
    if kwargs.get("reserve"):
        store.reserve_agent_calls(kwargs.get("task_id") or args[2], [agent])


class Workflow(unittest.TestCase):
    """One approved lot on a real repository, with simulated providers."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        self.repo = str(home / "project")
        seed_repository(self.repo, "work/demo", {"AGENTS.md": "exact test rule"})
        self.base = process.git(self.repo, "rev-parse", "HEAD").strip()
        self.enterContext(patch.object(settings, "HOME", str(home)))
        self.enterContext(patch.object(store, "USAGE_DB", str(home / "db")))
        self.policy = dict(repo=self.repo, branch="work/demo", paths=["answer"], commit=True, quota_wait_seconds=0,
                           commands=[[sys.executable, "-c", "assert open('answer').read().strip() == 'yes'"]])
        self.enterContext(patch.dict(os.environ, ORCHESTRATOR_POLICY=json.dumps(self.policy)))
        self.enterContext(patch.object(c.routing, "preflight", return_value="ready"))
        self.enterContext(patch.object(engine, "sandbox_starts", return_value=None))  # Never the installed Codex.
        self.enterContext(patch.dict(settings.TOOLS, dict.fromkeys(tools.NAMES, False)))  # Nor an installed tool.
        self.enterContext(patch.object(c.routing.quota_sources, "read_codex", return_value=("account", [NO_CREDITS], ())))
        self.calls = []
        self.answers = ["yes"]
        self.defects = []
        def fake(agent, prompt, mode, cwd, *args, **kwargs):
            record_launch(agent, args, kwargs)
            self.calls.append(mode)
            if mode == "research":
                if prompt.startswith("Plan"):
                    self.assertEqual("exact test rule" in prompt, agent != "codex")  # Codex loads the root rules itself.
                    text = "write answer"
                else:
                    issue = self.defects.pop(0) if self.defects else ""
                    given = json.loads(prompt.split("\n", 1)[1])
                    red = "".join(", %s is not from the change" % row["name"] for row in given.get("checks", []) if row["status"] == "FAIL")
                    text = json.dumps(dict(tree=given["tree"],
                        status="FAIL" if issue else "PASS", findings=issue,
                        evidence={k: "answer checked against test for " + k + red for k in validation.AUDIT_AREAS}))
            else:
                value = self.answers.pop(0)
                if value == "quota":
                    Path(cwd, "answer").write_text("partial")
                    c.routing.observe(agent, 1, "quota exceeded")
                    return 1, "quota exceeded", False, {}, True
                Path(cwd, "answer").write_text(value)
                text = "done"
            return 0, text, False, {}, True
        self.enterContext(patch.object(engine, "execute", side_effect=fake))

    def go(self):
        return c.run(self.repo, "ticket", "write answer")


class ControllerTests(Workflow):
    def test_correct_then_resume(self):
        self.answers = ["no", "yes"]
        result = self.go()
        self.assertEqual(result["delivery"], "COMMITTED")
        self.assertEqual(self.go()["sha"], result["sha"])
        self.assertEqual(self.calls, ["research", "implement", "implement", "research"])

    def test_an_edit_hidden_after_the_checks_is_never_delivered(self):
        """Until the commit, each step reads the checkout again: a mark cannot hide what the reviewer did not see."""
        execute = engine.execute.side_effect
        for mark in ("--assume-unchanged", "--skip-worktree"):
            def hidden(agent, prompt, mode, cwd, *args, **kwargs):
                result = execute(agent, prompt, mode, cwd, *args, **kwargs)
                if mode == "research" and not prompt.startswith("Plan"):
                    process.git(cwd, "update-index", mark, "answer")
                    Path(cwd, "answer").write_text("hidden")
                return result
            self.answers = ["yes"]
            with self.subTest(mark), patch.object(engine, "execute", side_effect=hidden), \
                    self.assertRaisesRegex(workspace.Unprovable, "answer"):
                c.run(self.repo, "ticket" + mark, "write answer")
            self.assertFalse(Path(self.repo, "answer").exists())

    def test_quota(self):
        """A partial change has one author: only that provider can finish it, or nobody could review it."""
        self.answers = ["quota", "yes"]
        with self.assertRaisesRegex(c.Blocked, "No eligible provider combination"):
            self.go()
        saved = store.progress("ticket")
        self.assertEqual((saved["authors"], saved.get("repeats", 0)), (["claude"], 0))
        self.assertEqual(Path(saved["worktree"], "answer").read_text(), "partial")
        c.routing.quota_state.forget("claude", c.routing.quota_state.read("claude"))
        final = self.go()
        self.assertEqual((final["authors"], final["audit"]["reviewer"]), (["claude"], "codex"))
        self.assertEqual(self.calls, ["research", "implement", "implement", "research"])

    def test_only_the_independent_reviewer_must_be_available_after_validation(self):
        execute = engine.execute.side_effect
        def unavailable(agent, prompt, mode, cwd, *args, **kwargs):
            result = execute(agent, prompt, mode, cwd, *args, **kwargs)
            if mode == "implement":
                c.routing.record(agent, "quota")
            return result
        with patch.object(engine, "execute", side_effect=unavailable):
            result = self.go()
        self.assertEqual(result["audit"]["reviewer"], "codex")
        self.assertEqual(self.calls, ["research", "implement", "research"])

    def test_interrupted_validation_resumes_without_another_developer_call(self):
        with patch.object(process, "run_acceptance_commands", side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            self.go()
        saved = store.progress("ticket")
        self.assertEqual(saved["phase"], "checking")
        c.routing.record(saved["agent"], "quota")
        with patch.object(c.routing, "choose", wraps=c.routing.choose) as route:
            final = self.go()
        route.assert_called_once()
        self.assertEqual(final["tree"], saved["tree"])
        self.assertEqual(final["audit"]["reviewer"], "codex")
        self.assertEqual(final["roles"]["lead"], "codex")
        self.assertEqual(self.calls, ["research", "implement", "research"])

    def test_interrupted_saved_validation_reuses_the_original_usage_entry(self):
        execute = engine.execute.side_effect
        def metered(agent, prompt, mode, cwd, *args, **kwargs):
            code, result, expired, usage, saved = execute(agent, prompt, mode, cwd, *args, **kwargs)
            if mode == "implement":
                usage = {"input_tokens": 30, "output_tokens": 0}
            return code, result, expired, usage, saved
        progress = store.progress
        def interrupt(*args, **changes):
            if changes.get("phase") == "validated":
                raise KeyboardInterrupt
            return progress(*args, **changes)
        with patch.object(engine, "execute", side_effect=metered), \
                patch.object(store, "progress", side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        with store.open_db() as db:
            original = db.execute("SELECT id, input_tokens, output_tokens FROM agent_calls").fetchall()
        self.assertEqual(len(original), 1)
        self.assertEqual(original[0][1:], (30, 0))
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        with store.open_db() as db:
            self.assertEqual(db.execute("SELECT id, input_tokens, output_tokens FROM agent_calls").fetchall(), original)
        self.assertEqual(self.calls, ["research", "implement", "research"])

    def test_changed_validation_environment_revalidates_saved_tree_before_audit(self):
        choose = c.routing.choose
        def changed_environment(*args, **kwargs):
            if store.progress("ticket").get("phase") == "validated":
                os.environ["ORCHESTRATOR_QUOTA_FIXTURE_ENV"] = "changed"
            return choose(*args, **kwargs)
        with patch.dict(os.environ, ORCHESTRATOR_QUOTA_FIXTURE_ENV="initial"), \
                patch.object(c.routing, "choose", side_effect=changed_environment), \
                patch.object(process, "run_acceptance_commands", wraps=process.run_acceptance_commands) as checks:
            self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual(checks.call_count, 2)
        self.assertEqual(self.calls, ["research", "implement", "research"])

    def test_interrupted_revalidation_resumes_when_the_environment_is_back(self):
        with patch.object(c, "review", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        self.assertEqual(store.progress("ticket")["phase"], "validated")
        with patch.dict(os.environ, ORCHESTRATOR_TEST_TRANSIENT="yes"), \
                patch.object(engine, "implement", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        self.assertEqual(store.progress("ticket")["phase"], "checking")
        with patch.object(process, "run_acceptance_commands", wraps=process.run_acceptance_commands) as checks:
            self.assertEqual(self.go()["delivery"], "COMMITTED")
        checks.assert_called_once()
        self.assertEqual(self.calls, ["research", "implement", "research"])

    def test_automatic_quota_wait_is_bounded_and_unlocked(self):
        self.policy["quota_wait_seconds"] = 10
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        now = [c.time.time()]  # Moved by the sleeps only: a slow machine would use up the two seconds.
        blocked = dict(mode="blocked", retry_at=now[0] + 2)
        choose = c.routing.choose
        def route(*args, **kwargs):
            if not store.progress("ticket").get("provider_wait") and not self.calls:
                return blocked
            return choose(*args, **kwargs)
        def sleep(delay):
            self.assertGreater(delay, 0)
            self.assertLessEqual(delay, 10)
            self.assertEqual(self.calls, [])
            with workspace.developer_lock(self.repo):
                self.assertTrue(store.progress("ticket")["provider_wait"]["automatic"])
            now[0] += delay
        with patch.object(c.routing, "choose", side_effect=route), patch.object(c, "time", wraps=c.time) as clock:
            clock.sleep.side_effect, clock.time.side_effect = sleep, lambda: now[0]
            self.assertEqual(self.go()["delivery"], "COMMITTED")
        clock.sleep.assert_called_once()
        self.assertIsNone(store.progress("ticket")["provider_wait"])

    def test_unknown_or_out_of_budget_reset_preserves_task(self):
        self.policy["quota_wait_seconds"] = 1
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        for retry in (None, c.time.time() + 60):
            with self.subTest(retry=retry):
                with patch.object(c.routing, "choose", return_value=dict(mode="blocked", retry_at=retry)), \
                        patch.object(c, "time", wraps=c.time) as clock, self.assertRaisesRegex(c.Blocked, "resume"):
                    self.go()
                clock.sleep.assert_not_called()
                self.assertEqual(store.progress("ticket")["provider_wait"]["retry_at"], retry)
        self.assertEqual(self.calls, [])

    def test_red_repeated(self):
        self.answers = ["no"] * 3
        with self.assertRaises(c.Blocked):
            self.go()
        self.assertFalse(Path(self.repo, "answer").exists())

    def test_preflight(self):
        self.policy["checks"] = [dict(name="required", stage="before", argv=["nonexistent-test"])]
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        with self.assertRaises(RuntimeError):
            self.go()
        self.assertEqual(self.calls, [])

    def test_publish(self):
        self.publish(False)

    def test_ci_failure_does_not_trigger_second_push(self):
        self.publish(True)

    def test_pending_ci_resume_does_not_push_twice(self):
        self.publish(False, pending=True)

    def test_interrupted_ci_wait_releases_lock_then_resumes_same_push(self):
        self.publish(False, pending=True, interrupted=True)

    def test_two_lots_are_published_by_one_push_of_the_last_commit(self):
        self.enterContext(patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6))
        self.answers = ["yes", "yes\n"]
        self.policy["batches"] = ["initial", "newline"]
        self.publish(False, calls=6)
        state = store.progress("ticket")
        self.assertEqual((state["index"], len(state["history"])), (1, 1))
        self.assertEqual(c.remote_head(self.repo, "work/demo"), state["sha"])

    def publish(self, fail, pending=False, interrupted=False, calls=3):
        expected = "FAIL" if fail else "PASS"
        seen = []
        remote = str(Path(self.repo).parent / "remote.git")
        subprocess.run(["git", "init", "--bare", "-q", remote], check=True)
        process.git(self.repo, "remote", "add", "origin", remote)
        process.git(self.repo, "push", "origin", "HEAD")
        self.policy["publish"] = dict(url=remote, checks=["test"], base_sha=self.base)
        self.policy["ci_wait_seconds"] = 30 if interrupted else 0
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        def fake(root, branch, publish):
            sha = process.git(root, "ls-remote", "--refs", "origin", "refs/heads/" + branch).split()[0]
            data = self.pr(sha)
            data.update(baseRefOid=self.base, number=1)
            if fail and sha != self.base:
                data["statusCheckRollup"][0]["conclusion"] = "FAILURE"
            if pending and sha != self.base and not seen:
                data["statusCheckRollup"][0]["status"] = "QUEUED"
            if sha != self.base:
                seen.append(sha)
            return data
        def interrupt(_delay):
            with workspace.developer_lock(self.repo):
                self.assertEqual(store.progress("ticket")["delivery"], "PUSHED")
            raise KeyboardInterrupt
        with patch.object(c, "pull_request", side_effect=fake), patch.object(process, "git", wraps=process.git) as git:
            if interrupted:
                with patch.object(c, "time", wraps=c.time) as clock, self.assertRaises(KeyboardInterrupt):
                    clock.sleep.side_effect = interrupt
                    self.go()
                first = store.progress("ticket")
                self.assertEqual(first["delivery"], "PUSHED")
            else:
                first = self.go()
                self.assertEqual(first["ci"], "PENDING" if pending else expected)
            final = self.go()
            self.assertEqual(final["ci"], expected)
            push_count = sum(call.args[1] == "push" for call in git.call_args_list)
        if pending:
            self.assertEqual(first["sha"], final["sha"])
        self.assertEqual(push_count, 1)
        self.assertEqual(len(self.calls), calls)
        self.assertEqual(len(set(seen)), 1)

    def test_two_batches(self):
        self.enterContext(patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6))
        self.answers = ["yes", "yes\n"]
        self.policy["batches"] = ["initial", "newline"]
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        result = self.go()
        self.assertEqual(result["index"], 1)
        self.assertEqual(len(result["history"]), 1)
        self.assertEqual(self.go()["sha"], result["sha"])
        self.assertEqual(len(self.calls), 6)

    def test_insufficient_multibatch_budget_blocks_before_first_provider_call(self):
        self.policy["batches"] = ["initial", "newline"]
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", 5), self.assertRaisesRegex(c.Blocked, "agent calls"):
            self.go()
        self.assertEqual(self.calls, [])
        self.assertEqual(process.git(self.repo, "rev-parse", "HEAD").strip(), self.base)

    def test_timeout_and_network(self):
        def timeout(agent, prompt, mode, cwd, *args, **kwargs):
            record_launch(agent, args, kwargs)
            c.routing.observe(agent, 124, "timed out")
            return 124, "timed out", True, {}, True
        self.enterContext(patch.object(engine, "execute", side_effect=timeout))
        with self.assertRaises(c.Blocked):
            self.go()
        self.assertEqual(store.progress("ticket")["roles"]["mode"], "blocked")
        self.assertFalse(Path(self.repo, "answer").exists())


    def pr(self, sha):
        return dict(state="OPEN", isCrossRepository=False, mergeable="MERGEABLE",
                    headRefOid=sha, headRefName="work/demo", baseRefOid="base",
                    statusCheckRollup=[dict(name="test", status="COMPLETED", conclusion="SUCCESS")])

    def test_verdict(self):
        def check(pr):
            return c.ci_verdict(pr, "sha", "work/demo", "base", ["test"])
        for field in ("mergeable", "baseRefOid", "headRefOid", "headRefName"):
            self.assertEqual(check(dict(self.pr("sha"), **{field: "changed"})), "BLOCKED")
        for value in ("CANCELLED", "SKIPPED", "FAILURE"):
            pr = self.pr("sha")
            pr["statusCheckRollup"][0]["conclusion"] = value
            self.assertEqual(check(pr), "FAIL")
        pr["statusCheckRollup"][0]["status"] = "QUEUED"
        self.assertEqual(check(pr), "PENDING")
        pr["statusCheckRollup"] = []
        self.assertEqual(check(pr), "NOT_RUN")

    def test_red_audit_requires_new_validation(self):
        self.enterContext(patch.object(settings, "MAX_SESSION_AGENT_CALLS", 5))
        self.answers = ["yes", "yes\n"]
        self.defects = ["missing final newline"]
        state = self.go()
        self.assertEqual(self.calls.count("implement"), 2)
        self.assertEqual(state["audit"]["status"], "PASS")
        self.assertEqual(state["audit"]["reviewer"], "codex")
        self.assertTrue(validation.audit_passed(state))
        self.assertFalse(validation.audit_passed(dict(state, tree="different")))
        self.assertFalse(validation.audit_passed(dict(state, validation=[])))

    def test_a_stop_during_the_integration_is_completed_without_another_call(self):
        original = workspace.integrate_tree

        def crash(*args, **kwargs):
            original(*args, **kwargs)
            raise KeyboardInterrupt
        with patch.object(workspace, "integrate_tree", side_effect=crash), self.assertRaises(KeyboardInterrupt):
            self.go()
        self.assertEqual(store.progress("ticket")["phase"], "integrating")
        calls = list(self.calls)
        with patch.object(workspace, "integrate_tree", side_effect=AssertionError):
            self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual(self.calls, calls)

    def test_reject_bare_approval(self):
        with patch.object(c, "research", side_effect=["plan", "ACCEPT", "ACCEPT"]):
            with self.assertRaisesRegex(c.Blocked, "technical audit"):
                self.go()
        self.assertFalse(Path(self.repo, "answer").exists())
        with self.assertRaises(RuntimeError):
            engine.finish_task(self.repo, "ticket", "integrate")

    def test_ignored_input_and_normal_cleanup(self):
        Path(self.repo, ".gitignore").write_text("tmp/\n")
        process.git(self.repo, "add", ".gitignore")
        process.git(self.repo, "commit", "-m", "ignore local cache")
        cache = Path(self.repo, "tmp")
        cache.mkdir()
        (cache / "data").write_text("preserve")
        state = self.go()
        self.assertFalse(Path(state["worktree"]).exists())
        self.assertEqual((cache / "data").read_text(), "preserve")

    def test_remote_moved_before_push(self):
        with patch.object(c, "ci_verdict", return_value="BLOCKED"), self.assertRaises(c.Blocked):
            self.publish(False)
        self.assertEqual(process.git(self.repo, "ls-remote", "origin", "refs/heads/work/demo").split()[0],
                         self.base)

    def test_empty_implementation(self):
        with patch.object(engine, "execute", return_value=(0, "", False, {}, True)):
            with self.assertRaises(c.Blocked):
                self.go()
        self.assertFalse(Path(self.repo, "answer").exists())

    def test_intermediate_targeting_and_final_expansion(self):
        self.enterContext(patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6))
        self.answers = ["yes", "yes\n"]
        self.policy.update(batches=["write", "newline"], targeted=True, checks=[
            dict(name="target", stage="target", paths=["answer"], argv=[sys.executable, "--version"]),
            dict(name="all", stage="final", argv=[sys.executable, "-c", "print('full')"])])
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        original = validation.run
        stages = []
        def observed(*args, **kwargs):
            result = original(*args, **kwargs)
            stages.append([item["name"] for item in result])
            return result
        with patch.object(validation, "run", side_effect=observed):
            self.go()
        self.assertEqual(stages, [["target"], ["target", "all"]])

    def test_confirmed_session_does_not_repeat_rules(self):
        self.answers = ["no", "yes"]
        original = engine.execute.side_effect
        prompts = []
        def capture(agent, prompt, mode, cwd, *args, **kwargs):
            if mode == "implement":
                prompts.append(prompt)
                store.progress("ticket", session="observed")
            return original(agent, prompt, mode, cwd, *args, **kwargs)
        with patch.object(engine, "execute", side_effect=capture):
            self.go()
        self.assertIn("exact test rule", prompts[0])
        self.assertNotIn("exact test rule", prompts[1])

    def resumed_session(self, change):
        """The session that the second attempt continues, after a change made while no agent was running."""
        sessions = []
        original = engine.execute.side_effect

        def capture(agent, prompt, mode, cwd, *args, **kwargs):
            if mode == "implement":
                sessions.append((store.progress("ticket").get("session"), "exact test rule" in prompt))
                store.progress("ticket", session="observed")
            return original(agent, prompt, mode, cwd, *args, **kwargs)
        self.answers = ["no", "yes"]
        with patch.object(engine, "execute", side_effect=capture):
            real = c.develop

            def interrupted(*args):
                if len(sessions) == 1:
                    change(Path(store.progress("ticket")["worktree"]))
                return real(*args)
            with patch.object(c, "develop", side_effect=interrupted):
                self.go()
        return sessions[1]

    def test_a_session_continues_only_on_the_tree_it_knows(self):
        self.assertEqual(self.resumed_session(lambda folder: None), ("observed", False))

    def test_a_tree_changed_by_someone_else_starts_a_new_session(self):
        self.assertEqual(self.resumed_session(lambda folder: Path(folder, "answer").write_text("edited")), (None, True))

    def test_receipt_without_provenance_authorizes_nothing(self):
        """A01/A14: a receipt that does not name its reviewer is audited again."""
        with patch.object(engine, "finish_task", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        state = store.progress("ticket")
        state["audit"].pop("reviewer")
        state["audit"]["proof"] = validation.audit_key(state)
        self.assertFalse(validation.audit_passed(state))
        store.progress("ticket", audit=state["audit"])
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual(self.calls, ["research", "implement", "research", "research"])

    def test_selective_review_after_correction(self):
        self.answers = ["no", "yes"]
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(dict(self.policy, ecc="auto"))
        state = c.run(self.repo, "ticket", "Repair authentication")
        prompts = [call.args[1] for call in engine.execute.call_args_list]
        self.assertEqual(len(prompts), 4)
        self.assertFalse(any("SQL injection" in p for p in prompts[:-1]))
        self.assertIn("SQL injection", prompts[-1])
        self.assertTrue(validation.audit_passed(state))
        state["ecc_review"] = {}
        self.assertFalse(validation.audit_passed(state))

    def test_preflight_sends_status_not_raw_logs(self):
        self.policy.update(checks=[dict(name="check", stage="before", argv=[
            sys.executable, "-c", "print('private-raw-log' * 100)"])])
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        self.go()
        prompts = [call.args[1] for call in engine.execute.call_args_list]
        self.assertIn('["check", "PASS"]', prompts[0])
        self.assertFalse(any("private-raw-log" in prompt for prompt in prompts))

    def test_required_checklist_blocks_before_work(self):
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(dict(self.policy, ecc="required"))
        with self.assertRaisesRegex(RuntimeError, "Required ECC"):
            self.go()
        self.assertEqual(self.calls, [])
