"""What must hold before and after the only push of a delivery. GitHub is simulated, Git is real."""
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from fixtures import seed_repository
from src import controller as c, process, store

URL = "https://github.com/owner/project"


class GitHub(unittest.TestCase):
    """The answers of the GitHub CLI, one part changed at a time."""
    def setUp(self):
        self.publish = dict(url=URL + ".git", checks=["test"])
        self.answers = dict(
            repo=dict(url=URL, sshUrl="git@github.com:owner/project.git", viewerPermission="WRITE"),
            pr=dict(number=7, state="OPEN", headRefOid="head", baseRefName="main"),
            pulls=dict(head=dict(sha="head"), base=dict(ref="main", sha="base")),
            branches=dict(commit=dict(sha="base"), protected=True, protection=dict(required_status_checks=dict(contexts=["test"]))))

    def read(self, code=0, **changes):
        answers = copy.deepcopy(self.answers)
        for part, values in changes.items():
            answers[part].update(values)

        def gh(argv, *args, **kwargs):
            asked = argv[1] if argv[1] != "api" else argv[2].split("/")[3]
            return code, json.dumps(answers[asked]), ""
        with patch.object(process, "run_local", side_effect=gh):
            return c.pull_request("root", "work/demo", self.publish)

    def test_the_base_is_the_live_one(self):
        self.assertEqual((self.read()["number"], self.read()["baseRefOid"]), (7, "base"))
        self.publish["url"] = "git@github.com:owner/project.git"
        self.assertEqual(self.read(branches=dict(protected=False, protection={}))["number"], 7)

    def test_each_difference_with_the_approval_blocks(self):
        for reason, changes in (
                ("access failed", dict(code=1)),
                ("permissions mismatch", dict(repo=dict(viewerPermission="READ"))),
                ("permissions mismatch", dict(repo=dict(url=URL + "-fork", sshUrl="git@github.com:other/project.git"))),
                ("changed while reading", dict(pr=dict(baseRefName="release"))),
                ("changed while reading", dict(pulls=dict(head=dict(sha="other")))),
                ("changed while reading", dict(pulls=dict(base=dict(ref="release", sha="base")))),
                ("Base moved", dict(branches=dict(commit=dict(sha="newer")))),
                ("Required checks unavailable", dict(branches=dict(protection={}))),
                ("omits required", dict(branches=dict(protection=dict(required_status_checks=dict(contexts=["test", "lint"])))))):
            with self.subTest(reason, **changes), self.assertRaisesRegex(c.Blocked, reason):
                self.read(**changes)


class Push(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.object(store, "USAGE_DB", str(Path(folder.name, "db"))))
        self.remote = str(Path(folder.name, "remote.git"))
        self.repo = seed_repository(Path(folder.name, "project"), "work/demo", {"a.py": "old"})
        subprocess.run(["git", "init", "--bare", "-q", self.remote], check=True)
        self.git("remote", "add", "origin", self.remote)
        self.git("push", "-q", "origin", "HEAD")
        self.base = self.git("rev-parse", "HEAD")
        self.sha = self.commit("approved")
        self.policy = dict(branch="work/demo", ci_wait_seconds=0, publish=dict(url=self.remote, checks=["test"], base_sha="main"))
        self.state = store.progress("ticket", base=self.base, sha=self.sha, delivery="COMMITTED")
        self.number = 7
        self.enterContext(patch.object(c, "pull_request", side_effect=self.pull_request))

    def git(self, *args):
        return process.git(self.repo, *args).strip()

    def commit(self, message):
        self.git("commit", "--allow-empty", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def pull_request(self, root, branch, publish):
        return dict(number=self.number, state="OPEN", isCrossRepository=False, mergeable="MERGEABLE", headRefName=branch,
                    headRefOid=c.remote_head(root, branch), baseRefOid="main",
                    statusCheckRollup=[dict(name="test", status="COMPLETED", conclusion="SUCCESS")])

    def push(self, **changes):
        return c.push(self.repo, "ticket", self.policy, dict(self.state, **changes))

    def test_the_approved_commit_is_pushed_once_then_judged_by_its_own_checks(self):
        self.assertEqual((self.push(), self.push(delivery="PUSHED")), (7, 7))
        self.assertEqual(c.remote_head(self.repo, "work/demo"), self.sha)
        self.assertEqual(c.await_ci(self.repo, "ticket", self.policy, self.sha, 7)["ci"], "PASS")

    def test_a_stop_just_after_the_push_never_pushes_twice(self):
        with patch.object(c.store, "progress", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.push()
        self.assertEqual((c.remote_head(self.repo, "work/demo"), store.progress("ticket")["delivery"]), (self.sha, "COMMITTED"))
        with patch.object(process, "git", wraps=process.git) as git:
            self.assertEqual(self.push(), 7)
        self.assertNotIn("push", [call.args[1] for call in git.call_args_list])
        self.assertEqual(store.progress("ticket")["delivery"], "PUSHED")
        self.assertEqual(c.await_ci(self.repo, "ticket", self.policy, self.sha, 7)["ci"], "PASS")

    def test_nothing_is_pushed_when_the_remote_is_not_the_approved_one(self):
        def refused(reason, **changes):
            with self.subTest(reason), self.assertRaisesRegex(c.Blocked, reason):
                self.push(**changes)
            self.assertEqual(c.remote_head(self.repo, "work/demo"), expected)
        expected = self.base
        refused("Different pull request", pr_number=8)
        refused("Previously pushed branch moved", delivery="PUSHED")
        for name, value in (("url", "elsewhere"), ("checks", []), ("base_sha", "")):
            with patch.dict(self.policy["publish"], {name: value}):
                refused("Unapproved remote")
        with patch.dict(self.policy["publish"], base_sha="moved"):
            refused("Remote PR, base or branch changed")
        self.git("push", "-q", "origin", "--delete", "work/demo")
        expected = None
        refused("existing unchanged PR branch")
        expected = self.commit("someone else")
        self.git("push", "-q", "origin", "HEAD")
        refused("existing unchanged PR branch")
        with patch.dict(self.policy["publish"], head_sha=expected):
            refused("commits that are not in this work")  # Approved as a start, but never overwritten.

    def test_two_lots_start_from_one_remote_commit_only(self):
        """The lots are pushed together: a branch found between them was moved by someone."""
        first, last = self.sha, self.commit("second lot")
        lots = dict(history=[dict(sha=first)], base=first, sha=last)  # What an older version also keeps of a lot.
        self.git("push", "-q", "origin", first + ":refs/heads/work/demo")
        with self.assertRaisesRegex(c.Blocked, "existing unchanged PR branch"):
            self.push(**lots)
        with patch.dict(self.policy["publish"], head_sha=first):
            self.git("push", "-q", "--force", "origin", self.base + ":refs/heads/work/demo")
            with self.assertRaisesRegex(c.Blocked, "existing unchanged PR branch"):
                self.push(**lots)  # The approved start comes before the one that the lots tell.
        self.assertEqual(c.remote_head(self.repo, "work/demo"), self.base)
        self.assertEqual((self.push(**lots), self.push(**lots)), (7, 7))  # The second one finds its own push.
        self.assertEqual(c.remote_head(self.repo, "work/demo"), last)

    def test_a_branch_that_moves_between_the_check_and_the_push_is_refused(self):
        first, last = self.sha, self.commit("second lot")

        def moved(*args):
            answer = self.pull_request(*args)
            self.git("push", "-q", "origin", first + ":refs/heads/work/demo")  # From another terminal.
            return answer
        with patch.object(c, "pull_request", side_effect=moved), self.assertRaisesRegex(RuntimeError, "push failed"):
            self.push(history=[dict(sha=first)], base=first, sha=last)
        self.assertEqual((c.remote_head(self.repo, "work/demo"), store.progress("ticket")["delivery"]), (first, "COMMITTED"))

    def test_a_green_answer_counts_only_if_nothing_moved_during_the_wait(self):
        self.push()

        def refused(reason):
            with self.subTest(reason), self.assertRaisesRegex(c.Blocked, reason):
                c.await_ci(self.repo, "ticket", self.policy, self.sha, 7)
            self.assertNotIn("ci", store.progress("ticket"))
        self.number = 8
        refused("Different pull request")
        self.number = 7
        self.git("switch", "-q", "-c", "work/other")
        refused("Local branch moved")
        self.git("switch", "-q", "work/demo")
        later = self.commit("later")
        refused("Local branch moved")
        self.git("push", "-q", "origin", later + ":refs/heads/work/demo")
        self.git("reset", "-q", "--hard", self.sha)
        refused("Remote branch moved")


if __name__ == "__main__":
    unittest.main()
