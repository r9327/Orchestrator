import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from src import controller as c

b = c.bridge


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
        self.calls = []
        self.answers = ["yes"]
        self.defects = []
        def fake(agent, prompt, mode, cwd, *args, **kwargs):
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
        self.assertIn("rescue", self.go()["review"])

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

    def test_ci_repair(self):
        self.publish(True)

    def publish(self, fail):
        self.enterContext(patch.object(b, "MAX_SESSION_AGENT_CALLS", 6))
        self.answers = ["yes", "yes\n"]
        seen = []
        remote = str(Path(self.repo).parent / "remote.git")
        subprocess.run(["git", "init", "--bare", "-q", remote], check=True)
        b.git(self.repo, "remote", "add", "origin", remote)
        b.git(self.repo, "push", "origin", "HEAD")
        self.policy["publish"] = dict(url=remote, checks=["test"], base_sha=self.base)
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        original = b.run_local
        def fake(argv, *args, **kwargs):
            if argv[0] != "gh":
                return original(argv, *args, **kwargs)
            data = self.pr(b.git(self.repo, "rev-parse", "HEAD").strip())
            data["baseRefOid"] = self.base
            if fail and not seen:
                data["statusCheckRollup"][0]["conclusion"] = "FAILURE"
            seen.append(data["headRefOid"])
            return 0, json.dumps(data), ""
        with patch.object(b, "run_local", side_effect=fake):
            self.assertEqual(self.go()["ci"], "PASS")
            self.assertEqual(self.go()["ci"], "PASS")
        self.assertEqual(len(self.calls), 6 if fail else 3)
        self.assertEqual(len(set(seen)), 2 if fail else 1)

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

    def test_timeout_and_network(self):
        self.enterContext(patch.object(b, "execute", return_value=(124, "timed out", True, {}, True)))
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
        with patch.object(c, "research", side_effect=["plan", "ACCEPT"]):
            with self.assertRaisesRegex(c.Blocked, "technical audit"):
                self.go()
        self.assertFalse(Path(self.repo, "answer").exists())
        with self.assertRaises(RuntimeError):
            b.finish_task(self.repo, "ticket", "integrate")
