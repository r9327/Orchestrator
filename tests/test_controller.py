import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_routing import NO_CREDITS
from src import controller as c

b = c.bridge


def record_launch(agent, args, kwargs):
    if kwargs.get("reserve"):
        b.reserve_agent_calls(kwargs.get("task_id") or args[2], [agent])


class ControllerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        self.repo = str(home / "project")
        subprocess.run(["git", "init", "-q", "-b", "work/demo", self.repo], check=True)
        for k, v in (("user.name", "Test"), ("user.email", "test@example.org"), ("commit.gpgsign", "false")):
            b.git(self.repo, "config", k, v)
        Path(self.repo, "AGENTS.md").write_text("exact test rule")
        b.git(self.repo, "add", ".")
        b.git(self.repo, "commit", "-m", "seed")
        self.base = b.git(self.repo, "rev-parse", "HEAD").strip()
        self.enterContext(patch.object(b, "HOME", str(home)))
        self.enterContext(patch.object(b, "USAGE_DB", str(home / "db")))
        self.policy = dict(repo=self.repo, branch="work/demo", paths=["answer"], commit=True,
                           commands=[[sys.executable, "-c", "assert open('answer').read().strip() == 'yes'"]])
        self.enterContext(patch.dict(os.environ, ORCHESTRATOR_POLICY=json.dumps(self.policy)))
        self.enterContext(patch.object(c.routing, "preflight", return_value="ready"))
        self.enterContext(patch.object(c.routing.quota_sources, "read_codex", return_value=(None, [NO_CREDITS], ())))
        self.calls = []
        self.answers = ["yes"]
        self.defects = []
        def fake(agent, prompt, mode, cwd, *args, **kwargs):
            record_launch(agent, args, kwargs)
            self.calls.append(mode)
            if mode == "research":
                if prompt.startswith("Plan"):
                    self.assertIn("exact test rule", prompt)
                    text = "write answer"
                else:
                    issue = self.defects.pop(0) if self.defects else ""
                    text = json.dumps(dict(tree=json.loads(prompt.split("\n", 1)[1])["tree"],
                        status="FAIL" if issue else "PASS", findings=issue,
                        evidence={k: "answer checked against test for " + k for k in c.AUDIT_AREAS}))
            else:
                value = self.answers.pop(0)
                if value == "quota":
                    Path(cwd, "answer").write_text("partial")
                    c.routing.observe(agent, 1, "quota exceeded")
                    return 1, "quota exceeded", False, {}, True
                Path(cwd, "answer").write_text(value)
                text = "done"
            return 0, text, False, {}, True
        self.enterContext(patch.object(b, "execute", side_effect=fake))

    def go(self):
        return c.run(self.repo, "ticket", "write answer")

    def test_correct_then_resume(self):
        self.answers = ["no", "yes"]
        result = self.go()
        self.assertEqual(result["delivery"], "COMMITTED")
        self.assertEqual(self.go()["sha"], result["sha"])
        self.assertEqual(self.calls, ["research", "implement", "implement", "research"])

    def test_quota(self):
        self.answers = ["quota", "yes"]
        execute = b.execute.side_effect
        def partial(agent, prompt, mode, cwd, *args, **kwargs):
            if mode == "implement" and agent == "codex":
                self.assertEqual(Path(cwd, "answer").read_text(), "partial")
                self.assertEqual(b.progress("ticket").get("repeats", 0), 0)
            return execute(agent, prompt, mode, cwd, *args, **kwargs)
        with patch.object(b, "execute", side_effect=partial):
            self.assertIn("rescue", self.go()["review"])

    def test_only_the_independent_reviewer_must_be_available_after_validation(self):
        self.policy["independent"] = True
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        execute = b.execute.side_effect
        def unavailable(agent, prompt, mode, cwd, *args, **kwargs):
            result = execute(agent, prompt, mode, cwd, *args, **kwargs)
            if mode == "implement":
                c.routing.record(agent, "quota")
            return result
        with patch.object(b, "execute", side_effect=unavailable):
            result = self.go()
        self.assertEqual(result["audit"]["reviewer"], "codex")
        self.assertEqual(self.calls, ["research", "implement", "research"])

    def test_interrupted_validation_resumes_without_another_developer_call(self):
        with patch.object(b, "run_acceptance_commands", side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            self.go()
        saved = b.progress("ticket")
        self.assertEqual(saved["phase"], "checking")
        c.routing.record(saved["agent"], "quota")
        with patch.object(c.routing, "choose", wraps=c.routing.choose) as route:
            final = self.go()
        route.assert_called_once()
        self.assertEqual(final["tree"], saved["tree"])
        self.assertEqual(final["audit"]["reviewer"], "codex")
        self.assertEqual(final["roles"]["reviewer"], "codex")
        self.assertEqual(self.calls, ["research", "implement", "research"])

    def test_interrupted_saved_validation_reuses_the_original_usage_entry(self):
        execute = b.execute.side_effect
        def metered(agent, prompt, mode, cwd, *args, **kwargs):
            code, result, expired, usage, saved = execute(agent, prompt, mode, cwd, *args, **kwargs)
            if mode == "implement":
                usage = {"input_tokens": 30, "output_tokens": 0}
            return code, result, expired, usage, saved
        progress = b.progress
        def interrupt(task, **changes):
            if changes.get("phase") == "validated":
                raise KeyboardInterrupt
            return progress(task, **changes)
        with patch.object(b, "execute", side_effect=metered), \
                patch.object(b, "progress", side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        with b.open_db() as db:
            original = db.execute("SELECT id, input_tokens, output_tokens FROM agent_calls").fetchall()
        self.assertEqual(len(original), 1)
        self.assertEqual(original[0][1:], (30, 0))
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        with b.open_db() as db:
            self.assertEqual(db.execute("SELECT id, input_tokens, output_tokens FROM agent_calls").fetchall(), original)
        self.assertEqual(self.calls, ["research", "implement", "research"])

    def test_changed_validation_environment_revalidates_saved_tree_before_audit(self):
        choose = c.routing.choose
        def changed_environment(*args, **kwargs):
            if b.progress("ticket").get("phase") == "validated":
                os.environ["ORCHESTRATOR_QUOTA_FIXTURE_ENV"] = "changed"
            return choose(*args, **kwargs)
        with patch.dict(os.environ, ORCHESTRATOR_QUOTA_FIXTURE_ENV="initial"), \
                patch.object(c.routing, "choose", side_effect=changed_environment), \
                patch.object(b, "run_acceptance_commands", wraps=b.run_acceptance_commands) as checks:
            self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual(checks.call_count, 2)
        self.assertEqual(self.calls, ["research", "implement", "research"])

    def test_interrupted_revalidation_resumes_when_the_environment_is_back(self):
        with patch.object(c, "review", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        self.assertEqual(b.progress("ticket")["phase"], "validated")
        with patch.dict(os.environ, ORCHESTRATOR_TEST_TRANSIENT="yes"), \
                patch.object(b, "implement", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        self.assertEqual(b.progress("ticket")["phase"], "checking")
        with patch.object(b, "run_acceptance_commands", wraps=b.run_acceptance_commands) as checks:
            self.assertEqual(self.go()["delivery"], "COMMITTED")
        checks.assert_called_once()
        self.assertEqual(self.calls, ["research", "implement", "research"])

    def test_automatic_quota_wait_is_bounded_and_unlocked(self):
        self.policy["quota_wait_seconds"] = 10
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        blocked = dict(mode="blocked", retry_at=c.time.time() + 2)
        choose = c.routing.choose
        def route(*args, **kwargs):
            if not b.progress("ticket").get("provider_wait") and not self.calls:
                return blocked
            return choose(*args, **kwargs)
        def sleep(delay):
            self.assertGreater(delay, 0)
            self.assertLessEqual(delay, 10)
            self.assertEqual(self.calls, [])
            with b.developer_lock(self.repo):
                self.assertTrue(b.progress("ticket")["provider_wait"]["automatic"])
        with patch.object(c.routing, "choose", side_effect=route), patch.object(c, "time", wraps=c.time) as clock:
            clock.sleep.side_effect = sleep
            self.assertEqual(self.go()["delivery"], "COMMITTED")
        clock.sleep.assert_called_once()
        self.assertIsNone(b.progress("ticket")["provider_wait"])

    def test_unknown_or_out_of_budget_reset_preserves_task(self):
        self.policy["quota_wait_seconds"] = 1
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        for retry in (None, c.time.time() + 60):
            with self.subTest(retry=retry):
                with patch.object(c.routing, "choose", return_value=dict(mode="blocked", retry_at=retry)), \
                        patch.object(c, "time", wraps=c.time) as clock, self.assertRaisesRegex(c.Blocked, "resume"):
                    self.go()
                clock.sleep.assert_not_called()
                self.assertEqual(b.progress("ticket")["provider_wait"]["retry_at"], retry)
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

    def publish(self, fail, pending=False, interrupted=False):
        expected = "FAIL" if fail else "PASS"
        seen = []
        remote = str(Path(self.repo).parent / "remote.git")
        subprocess.run(["git", "init", "--bare", "-q", remote], check=True)
        b.git(self.repo, "remote", "add", "origin", remote)
        b.git(self.repo, "push", "origin", "HEAD")
        self.policy["publish"] = dict(url=remote, checks=["test"], base_sha=self.base)
        self.policy["ci_wait_seconds"] = 30 if interrupted else 0
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        def fake(root, branch, publish):
            sha = b.git(root, "ls-remote", "--refs", "origin", "refs/heads/" + branch).split()[0]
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
            with b.developer_lock(self.repo):
                self.assertEqual(b.progress("ticket")["delivery"], "PUSHED")
            raise KeyboardInterrupt
        with patch.object(c, "pull_request", side_effect=fake), patch.object(b, "git", wraps=b.git) as git:
            if interrupted:
                with patch.object(c, "time", wraps=c.time) as clock, self.assertRaises(KeyboardInterrupt):
                    clock.sleep.side_effect = interrupt
                    self.go()
                first = b.progress("ticket")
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
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(len(set(seen)), 1)

    def test_two_batches(self):
        self.enterContext(patch.object(b, "MAX_SESSION_AGENT_CALLS", 6))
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
        with patch.object(b, "MAX_SESSION_AGENT_CALLS", 5), self.assertRaisesRegex(c.Blocked, "agent calls"):
            self.go()
        self.assertEqual(self.calls, [])
        self.assertEqual(b.git(self.repo, "rev-parse", "HEAD").strip(), self.base)

    def test_timeout_and_network(self):
        def timeout(agent, prompt, mode, cwd, *args, **kwargs):
            record_launch(agent, args, kwargs)
            c.routing.observe(agent, 124, "timed out")
            return 124, "timed out", True, {}, True
        self.enterContext(patch.object(b, "execute", side_effect=timeout))
        with self.assertRaises(c.Blocked):
            self.go()
        self.assertEqual(b.progress("ticket")["roles"]["mode"], "blocked")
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
        self.enterContext(patch.object(b, "MAX_SESSION_AGENT_CALLS", 5))
        self.answers = ["yes", "yes\n"]
        self.defects = ["missing final newline"]
        state = self.go()
        self.assertEqual(self.calls.count("implement"), 2)
        self.assertEqual(state["audit"]["status"], "PASS")
        self.assertEqual(state["audit"]["reviewer"], "codex")
        self.assertTrue(c.audit_passed(state))
        self.assertFalse(c.audit_passed(dict(state, tree="different")))
        self.assertFalse(c.audit_passed(dict(state, validation=[])))

    def test_reject_bare_approval(self):
        with patch.object(c, "research", side_effect=["plan", "ACCEPT", "ACCEPT"]):
            with self.assertRaisesRegex(c.Blocked, "technical audit"):
                self.go()
        self.assertFalse(Path(self.repo, "answer").exists())
        with self.assertRaises(RuntimeError):
            b.finish_task(self.repo, "ticket", "integrate")

    def test_ignored_input_and_normal_cleanup(self):
        Path(self.repo, ".gitignore").write_text("tmp/\n")
        b.git(self.repo, "add", ".gitignore")
        b.git(self.repo, "commit", "-m", "ignore local cache")
        cache = Path(self.repo, "tmp")
        cache.mkdir()
        (cache / "data").write_text("preserve")
        state = self.go()
        self.assertFalse(Path(state["worktree"]).exists())
        self.assertEqual((cache / "data").read_text(), "preserve")

    def test_remote_moved_before_push(self):
        with patch.object(c, "ci_verdict", return_value="BLOCKED"), self.assertRaises(c.Blocked):
            self.publish(False)
        self.assertEqual(b.git(self.repo, "ls-remote", "origin", "refs/heads/work/demo").split()[0],
                         self.base)

    def test_empty_implementation(self):
        with patch.object(b, "execute", return_value=(0, "", False, {}, True)):
            with self.assertRaises(c.Blocked):
                self.go()
        self.assertFalse(Path(self.repo, "answer").exists())

    def test_intermediate_targeting_and_final_expansion(self):
        self.enterContext(patch.object(b, "MAX_SESSION_AGENT_CALLS", 6))
        self.answers = ["yes", "yes\n"]
        self.policy.update(batches=["write", "newline"], targeted=True, checks=[
            dict(name="target", stage="target", paths=["answer"], argv=[sys.executable, "--version"]),
            dict(name="all", stage="final", argv=[sys.executable, "-c", "print('full')"])])
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        from src import validation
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
        original = b.execute.side_effect
        prompts = []
        def capture(agent, prompt, mode, cwd, *args, **kwargs):
            if mode == "implement":
                prompts.append(prompt)
                b.progress("ticket", session="observed")
            return original(agent, prompt, mode, cwd, *args, **kwargs)
        with patch.object(b, "execute", side_effect=capture):
            self.go()
        self.assertIn("exact test rule", prompts[0])
        self.assertNotIn("exact test rule", prompts[1])

    def test_existing_receipts_survive_upgrade(self):
        state = self.go()
        state.pop("ecc", None)
        state.pop("ecc_review", None)
        state.pop("authors")
        state["audit"].pop("independent")
        state["audit"]["proof"] = b.fingerprint([state["workflow"], state["base"], state["tree"],
            state.get("index", 0), state["environment"], state["validation"], state.get("checks", [])])
        self.assertTrue(c.audit_passed(state))
        state["ecc"] = {"mode": "ADVISORY"}
        self.assertFalse(c.audit_passed(state))

    def test_old_receipt_without_provenance_never_authorizes_a_new_delivery(self):
        """A01/A14: only a finished delivery keeps the receipt of an earlier version."""
        done = self.go()
        old = dict(done, authors=["codex", "claude"], planning="inline",
                   audit={k: v for k, v in done["audit"].items() if k != "independent"})
        def signed(**changes):
            state = dict(old, **changes)
            state["audit"] = dict(state["audit"], proof=c.audit_key(state))
            return state
        self.assertTrue(c.audit_passed(signed(), dict(independent=True)))
        self.assertFalse(c.audit_passed(dict(signed(), tree="other")))
        for phase, delivery in (("validated", None), ("integrating", None), ("integrated", None)):
            with self.subTest(phase):
                self.assertFalse(c.audit_passed(signed(phase=phase, delivery=delivery), dict(independent=True)))
                self.assertFalse(c.audit_passed(signed(phase=phase, delivery=delivery, authors=["claude"])))

    def test_undelivered_old_receipt_is_audited_again(self):
        finish = b.finish_task
        with patch.object(b, "finish_task", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        state = b.progress("ticket")
        state["audit"].pop("independent")
        b.progress("ticket", audit=dict(state["audit"], proof=c.audit_key(state)))
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual(self.calls, ["research", "implement", "research", "research"])
        self.assertIn("independent", b.progress("ticket")["audit"])
        self.assertIs(b.finish_task, finish)

    def test_selective_review_after_correction(self):
        self.answers = ["no", "yes"]
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(dict(self.policy, ecc="auto"))
        state = c.run(self.repo, "ticket", "Repair authentication")
        prompts = [call.args[1] for call in b.execute.call_args_list]
        self.assertEqual(len(prompts), 4)
        self.assertFalse(any("SQL injection" in p for p in prompts[:-1]))
        self.assertIn("SQL injection", prompts[-1])
        self.assertTrue(c.audit_passed(state))
        state["ecc_review"] = {}
        self.assertFalse(c.audit_passed(state))

    def test_preflight_sends_status_not_raw_logs(self):
        self.policy.update(checks=[dict(name="check", stage="before", argv=[
            sys.executable, "-c", "print('private-raw-log' * 100)"])])
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        self.go()
        prompts = [call.args[1] for call in b.execute.call_args_list]
        self.assertIn('["check", "PASS"]', prompts[0])
        self.assertFalse(any("private-raw-log" in prompt for prompt in prompts))

    def test_required_checklist_blocks_before_work(self):
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(dict(self.policy, ecc="required"))
        with self.assertRaisesRegex(RuntimeError, "Required ECC"):
            self.go()
        self.assertEqual(self.calls, [])
