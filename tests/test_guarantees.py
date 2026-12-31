"""Each refusal that protects an approval, one cause at a time. No provider is called: the refusal comes first."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from fixtures import WorkflowCase
from src import controller as c, engine, process, settings, store, workspace


class Approval(WorkflowCase):
    """A lot whose checks passed, just before its review."""
    def setUp(self):
        super().setUp()
        review = c.review
        with patch.object(c, "review", side_effect=c.Blocked("stop here")), self.assertRaisesRegex(c.Blocked, "stop here"):
            self.go()
        self.review, self.state = review, store.progress("ticket")
        self.assertEqual(self.state["phase"], "validated")
        self.calls.clear()

    def refused(self, reason, action, kind=RuntimeError):
        with self.assertRaisesRegex(kind, reason):
            action()
        self.assertEqual(self.calls, [])

    def ask(self):
        return self.review("ticket", self.state["roles"], "write answer")

    def test_a_review_needs_the_evidence_of_the_checks(self):
        for lost in (dict(phase="failed"), dict(validation=[])):
            with self.subTest(lost):
                store.progress("ticket", **lost)
                self.refused("Missing validation evidence", self.ask)
                store.progress("ticket", phase="validated", validation=self.state["validation"])

    def test_a_review_needs_the_source_that_was_checked(self):
        process.git(self.repo, "commit", "--allow-empty", "-qm", "moved")
        self.refused("Source branch changed", self.ask)

    def test_a_review_needs_the_tree_that_was_checked(self):
        Path(self.state["worktree"], "answer").write_text("other")
        self.refused("Changed checkout", self.ask)

    def test_a_contributor_never_reviews_even_when_the_roles_say_so(self):
        for authors in (["claude", "codex"], None):
            with self.subTest(authors=authors):
                store.progress("ticket", authors=authors)
                self.refused("Independent review required", self.ask)

    def test_a_passed_review_is_not_paid_again(self):
        with patch.object(c, "deliver", side_effect=c.Blocked("not yet")), self.assertRaisesRegex(c.Blocked, "not yet"):
            self.go()
        self.assertEqual(self.calls, ["research"])
        self.calls.clear()
        self.assertEqual((self.ask(), self.calls), ("", []))

    def test_nothing_is_delivered_or_integrated_without_its_approval(self):
        self.refused("Missing approval", lambda: c.deliver(self.repo, "ticket", self.policy, True))
        self.refused("Technical audit required", lambda: engine.finish_task(self.repo, "ticket", "integrate"))
        self.assertEqual(process.git(self.repo, "rev-parse", "HEAD").strip(), self.base)
        self.assertFalse(Path(self.repo, "answer").exists())

    def test_a_task_ends_only_from_a_state_and_a_checkout_that_allow_it(self):
        self.refused("Unknown task", lambda: engine.finish_task(self.repo, "another", "integrate"), ValueError)
        store.progress("ticket", root="elsewhere")
        self.refused("Unknown task", lambda: engine.finish_task(self.repo, "ticket", "integrate"), ValueError)
        store.progress("ticket", root=self.state["root"], phase="failed")
        self.refused("not ready", lambda: engine.finish_task(self.repo, "ticket", "integrate"), ValueError)
        self.assertEqual(engine.finish_task(self.repo, "ticket", "abandon")["phase"], "abandoned")
        self.assertTrue(Path(self.state["worktree"], "answer").exists())
        self.refused("Task is abandoned.*Start a new task", self.go)

    def approve(self):
        with patch.object(c, "deliver", side_effect=c.Blocked("approved")), self.assertRaisesRegex(c.Blocked, "approved"):
            self.go()
        self.calls.clear()

    def test_an_integration_needs_the_policy_that_was_approved(self):
        self.approve()
        with patch.dict(os.environ, ORCHESTRATOR_POLICY=json.dumps(dict(self.policy, commit=False))):
            self.refused("Changed host policy", lambda: engine.finish_task(self.repo, "ticket", "integrate"), ValueError)

    def test_an_integrated_task_is_integrated_once(self):
        self.approve()
        first = engine.finish_task(self.repo, "ticket", "integrate")
        with patch.object(workspace, "integrate_tree", side_effect=AssertionError):
            self.assertEqual(engine.finish_task(self.repo, "ticket", "integrate"), first)

    def test_another_request_or_policy_does_not_continue_this_task(self):
        self.refused("Changed objective", lambda: c.run(self.repo, "ticket", "something else"))
        with patch.dict(os.environ, ORCHESTRATOR_POLICY=json.dumps(dict(self.policy, quota_wait_seconds=1))):
            self.refused("Changed objective", self.go)

    def test_a_nested_controller_is_refused(self):
        with patch.dict(os.environ, ORCHESTRATOR_CHILD="1"):
            self.refused("Nested controller", self.go)

    def test_a_policy_that_cannot_run_is_refused_before_any_call(self):
        for reason, change in (("quota_wait_seconds must", dict(quota_wait_seconds=-1)), ("ci_wait_seconds must", dict(ci_wait_seconds=True)),
                               ("Invalid batch list", dict(batches=[])), ("Invalid batch list", dict(batches=[1])),
                               ("authorized local commits", dict(batches=["a", "b"], commit=False))):
            with self.subTest(change), patch.dict(os.environ, ORCHESTRATOR_POLICY=json.dumps(dict(self.policy, **change))):
                self.refused(reason, lambda: c.run(self.repo, "new", "write answer"))

    def test_the_next_lot_starts_only_from_the_approved_commit(self):
        state = store.progress("ticket", sha=self.base)
        Path(self.repo, "extra").write_text("x")
        self.refused("uncommitted changes", lambda: c.advance(self.repo, "ticket", "work/demo", state, 1))
        Path(self.repo, "extra").unlink()
        store.progress("ticket", moved=True)
        self.refused("Another controller", lambda: c.advance(self.repo, "ticket", "work/demo", state, 1))


class Preflight(WorkflowCase):
    def test_a_check_before_the_work_cannot_change_it(self):
        """Its edit would be read as the work of the developer."""
        self.policy["checks"] = [dict(name="env", stage="before", argv=[sys.executable, "-c", "open('answer', 'w').write('yes')"])]
        with patch.dict(os.environ, ORCHESTRATOR_POLICY=json.dumps(self.policy)), \
                self.assertRaisesRegex(RuntimeError, "Preflight changed the checkout"):
            self.go()
        self.assertNotIn("implement", self.calls)


class Settings(unittest.TestCase):
    """A wrong setting stops the start and names itself, instead of changing what is launched."""
    def test_each_wrong_setting_is_named(self):
        def profile(**value):
            return dict(profiles=dict(mine=value))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "config.json")
            for reason, value in (
                    ("JSON object", []), ("'agents' must be an object", dict(agents=[])), ("'profiles' must be", dict(profiles=[])),
                    ("max_session_calls", dict(max_task_calls=0)), ("max_session_peers", dict(max_task_peers=True)),
                    ("agent 'other' is not supported", dict(agents=dict(other={}))),
                    ("agent 'claude' cannot use another parser any more. Remove", dict(agents=dict(claude=dict(parser="plain")))), ("settings must be an object", dict(agents=dict(codex=1))),
                    ("needs args", dict(agents=dict(codex=dict(args=dict(research="x"))))),
                    ("profile names", dict(profiles={"Bad name": {}})), ("models object", dict(profiles=dict(mine=1))),
                    ("unknown agents: absent", profile(models=dict(absent="m"))), ("names must be strings", profile(models=dict(codex=1))),
                    ("needs model_args to use", dict(profiles=dict(economical={}, mine=dict(models=dict(codex="m"))), agents=dict(codex=dict(model_args=[])))),
                    ("phases must be among", profile(phases=dict(other={}))),
                    ("lists of \\[model, effort\\]", profile(phases=dict(audit=dict(codex=[["m", "huge"]])))),
                    ("default_profile", dict(default_profile="absent"))):
                with self.subTest(reason, value=value):
                    path.write_text(json.dumps(value))
                    with self.assertRaisesRegex(ValueError, reason):
                        settings.load_config(settings.user_file(str(path)))

    def test_a_disabled_agent_is_absent_and_its_built_in_choices_are_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "config.json")
            path.write_text(json.dumps(dict(agents=dict(codex=dict(enabled=False)))))
            self.assertNotIn("codex", settings.load_config(settings.user_file(str(path)))[0])
        self.assertIn("codex", settings.DEFAULT_AGENTS)

    def test_an_unknown_profile_or_a_missing_program_starts_nothing(self):
        with self.assertRaisesRegex(ValueError, "unknown model profile"):
            settings.agent_model("codex", "absent")
        with patch.dict(os.environ, CODEX_BIN=os.path.join(tempfile.gettempdir(), "absent.exe")), \
                self.assertRaisesRegex(RuntimeError, "set CODEX_BIN"):
            settings.agent_binary("codex")
