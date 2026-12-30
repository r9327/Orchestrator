"""Fewer calls and tokens for the same accepted work: shared criteria, targeted corrections, grouping, long sessions."""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from scripts import native_evidence
from src import controller as c, engine, process, routing, settings, store, validation
from tests import test_controller


class Lot(test_controller.Workflow):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(settings, "MAX_SESSION_AGENT_CALLS", 8))
        self.sync(criteria=["answer says yes"])

    def sync(self, **changes):
        self.policy.update(changes)
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)

    def sent(self, mode):
        return [call.args[1] for call in engine.execute.call_args_list if call.args[2] == mode]

    def given(self):
        return [json.loads(prompt.split("\n", 1)[1]) for prompt in self.sent("research")]


class SharedCriteria(Lot):
    def test_the_developer_knows_what_the_reviewer_refuses(self):
        self.go()
        self.assertEqual(self.calls, ["implement", "research"])  # No call was added for that.
        for prompt in (*self.sent("implement"), *self.sent("research")):
            self.assertEqual(prompt.count(validation.REFUSED), 1)


class TargetedReview(Lot):
    def test_the_next_review_gets_the_findings_and_the_whole_change(self):
        self.answers, self.defects = ["yes", " yes"], ["answer:1 has no margin"]
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        first, second = self.given()
        self.assertNotIn("previous_reviews", first)
        self.assertEqual(second["previous_reviews"], ["answer:1 has no margin"])
        self.assertIn("-yes", second["changed_since"])
        self.assertIn("+ yes", second["changed_since"])
        self.assertIn("+ yes", second["diff"])
        self.assertNotIn("-yes", second["diff"])  # The complete change is compared with the base, not with the refused version.
        self.assertIn("answer:1 has no margin", self.sent("implement")[1])

    def test_a_defect_added_by_the_correction_is_refused_too(self):
        self.answers, self.defects = ["yes", " yes", "yes "], ["first defect", "second defect"]
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual(self.calls, ["implement", "research"] * 3)
        self.assertEqual([given.get("previous_reviews") for given in self.given()],
                         [None, ["first defect"], ["first defect", "second defect"]])
        last = self.sent("implement")[-1]
        self.assertLess(last.index("second defect"), last.index("Earlier findings"))
        self.assertLess(last.index("Earlier findings"), last.index("first defect"))
        self.assertEqual(native_evidence.evidence("ticket")["refusals"], ["first defect", "second defect"])

    def test_an_interruption_after_the_refusal_keeps_the_findings(self):
        self.answers, self.defects = ["yes", " yes"], ["first defect"]
        develop = c.develop

        def stopped(*args):
            if self.defects:
                return develop(*args)
            raise KeyboardInterrupt
        with patch.object(c, "develop", side_effect=stopped), self.assertRaises(KeyboardInterrupt):
            self.go()
        self.assertEqual(self.calls, ["implement", "research"])
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        self.assertEqual(self.calls, ["implement", "research"] * 2)
        self.assertEqual(self.given()[-1]["previous_reviews"], ["first defect"])

    def test_the_difference_is_named_when_it_cannot_be_given(self):
        tree = process.git(self.repo, "rev-parse", "HEAD^{tree}").strip()
        state = dict(worktree=self.repo, tree=tree, reviews=[dict(tree="0" * 40, findings="old")])
        self.assertEqual(c.earlier_reviews(state), dict(previous_reviews=["old"], changed_since="unknown"))
        Path(self.repo, "answer").write_text("x\n" * c.MAX_SINCE)
        process.git(self.repo, "add", "answer")
        state.update(tree=process.git(self.repo, "write-tree").strip(), reviews=[dict(tree=tree, findings="old")])
        self.assertEqual(c.earlier_reviews(state)["changed_since"], ["answer"])


class LocalRule(Lot):
    """A defect that comes back becomes a check of the project: the same defect then costs one review less."""
    RULE = [sys.executable, "-c", "assert open('answer').read().endswith(' ')"]

    def calls_for(self, **changes):
        self.sync(**changes)
        self.answers = ["yes", "yes "]
        self.assertEqual(self.go()["delivery"], "COMMITTED")
        return self.calls

    def test_without_the_rule_a_review_is_spent_on_it(self):
        self.defects = ["the last space is missing"]
        self.assertEqual(self.calls_for(), ["implement", "research", "implement", "research"])

    def test_with_the_rule_the_defect_never_reaches_the_reviewer(self):
        self.assertEqual(self.calls_for(commands=[*self.policy["commands"], self.RULE]), ["implement", "implement", "research"])


class Grouping(Lot):
    def group(self, **changes):
        policy = dict(repo=self.repo, group_batches=True, batches=["say yes", "write notes"], batch_paths=[["answer"], ["notes"]],
                      paths=["answer", "notes"], commands=self.policy["commands"], criteria=["both"], branch="work/demo", commit=True)
        policy.update(changes)
        return validation.grouped(policy)

    def test_two_small_independent_batches_cost_one(self):
        joined = self.group()
        self.assertEqual(joined["batch_paths"], [["answer", "notes"]])
        [text] = joined["batches"]
        self.assertTrue(text.startswith(validation.GROUPED))
        self.assertIn("[1] say yes\n[2] write notes", text)
        self.assertEqual(len(self.group(batches=["a", "b", "c"], batch_paths=[["a"], ["b"], ["d"]], paths=["a", "b", "d"])["batches"]), 2)  # Two at most.

    def test_the_others_stay_alone(self):
        for name, changes in dict(
                off=dict(group_batches=False), same_file=dict(batch_paths=[["answer"], ["Answer"]], paths=["answer", "Answer"]),
                folder=dict(batch_paths=[["answer"], ["notes/"]], paths=["answer", "notes/"]),
                wide=dict(batch_paths=[["answer", "a"], ["notes", "b"]], paths=["answer", "a", "notes", "b"]),
                sensitive=dict(batches=["say yes", "Repair the authentication of the login"]),
                complex=dict(complex=True), critical=dict(critical=True), no_paths=dict(batch_paths=None)).items():
            with self.subTest(name):
                self.assertEqual(len(self.group(**changes)["batches"]), 2)

    def deliver(self):
        self.policy = self.group()
        self.sync()
        real = engine.execute.side_effect

        def both(agent, prompt, mode, cwd, *args, **kwargs):
            result = real(agent, prompt, mode, cwd, *args, **kwargs)
            if mode == "implement":
                Path(cwd, "notes").write_text("notes")
                return result
            answer = json.loads(result[1])
            answer["evidence"]["objective"] = self.objectives.pop(0)
            return (0, json.dumps(answer), *result[2:])
        engine.execute.side_effect = both
        return self.go()

    def test_one_development_and_one_review_deliver_both(self):
        self.objectives = ["[1] answer says yes. [2] notes exists."]
        self.assertEqual(self.deliver()["delivery"], "COMMITTED")
        self.assertEqual(self.calls, ["implement", "research"])
        self.assertIn("judges each one after its mark", self.sent("research")[0])

    def test_an_approval_that_forgets_one_requirement_is_not_accepted(self):
        self.objectives = ["[1] answer says yes.", "[1] answer says yes. [2] notes exists."]
        self.assertEqual(self.deliver()["delivery"], "COMMITTED")
        self.assertEqual(self.calls, ["implement", "research", "research"])


class LongSession(Lot):
    def wait(self, hours, allowed, jump=None):
        """The controller waits for a Claude window that was full, with a clock that only the sleeps move."""
        self.sync(quota_wait_seconds=allowed)
        now, slept = [c.time.time()], []
        retry, choose = now[0] + hours * 3600, routing.choose
        def sleep(delay):
            slept.append(delay)
            now[0] += jump if jump and len(slept) == 2 else delay
        with patch.object(routing, "choose", side_effect=lambda *a, **k: choose(*a, **k) if now[0] >= retry else dict(
                mode="blocked", retry_at=retry)), patch.object(c, "time", wraps=c.time) as clock:
            clock.sleep.side_effect, clock.time.side_effect, clock.monotonic.side_effect = sleep, lambda: now[0], lambda: now[0]
            return self.go()["delivery"], slept

    def test_a_window_of_five_hours_is_waited_without_a_call(self):
        delivered, slept = self.wait(5, c.MAX_QUOTA_WAIT)
        self.assertEqual((delivered, round(sum(slept))), ("COMMITTED", 5 * 3600))
        self.assertLessEqual(max(slept), routing.RESET_PROBE_SECONDS)
        self.assertEqual(self.calls, ["implement", "research"])

    def test_a_computer_that_slept_resumes_at_once(self):
        delivered, slept = self.wait(5, c.MAX_QUOTA_WAIT, jump=5 * 3600)
        self.assertEqual((delivered, len(slept)), ("COMMITTED", 2))

    def test_a_weekly_window_stops_the_work(self):
        with self.assertRaisesRegex(c.Blocked, "resume"):
            self.wait(80, c.MAX_QUOTA_WAIT)
        self.assertEqual(self.calls, [])

    def test_the_wait_is_bounded(self):
        for name, value in (("quota_wait_seconds", c.MAX_QUOTA_WAIT + 1), ("ci_wait_seconds", 3601)):
            with self.subTest(name), self.assertRaisesRegex(c.Blocked, name):
                self.sync(quota_wait_seconds=0, ci_wait_seconds=0)
                self.sync(**{name: value})
                self.go()

    def test_the_budget_follows_the_lots_and_never_the_limit_of_the_user(self):
        self.sync(batches=list("abcdef"))
        self.assertEqual(settings.call_limit(), 8)
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", None):
            self.assertEqual(settings.call_limit(), 18)
            self.sync(batches=["a"])
            self.assertEqual(settings.call_limit(), 4)


class Overview(unittest.TestCase):
    def info(self, agent, corrected=False, **changes):
        call = lambda who, phase: dict(agent=who, model="m", effort="medium", phase=phase, lot=0, duration_seconds=1, exit_code=0,
                                       input_tokens=10, output_tokens=5, cached_input_tokens=0)
        other = {"claude": "codex", "codex": "claude"}[agent]
        calls = [call(agent, "implement"), call(other, "audit")] + corrected * [call(agent, "correction"), call(other, "audit")]
        return dict(dict(calls=calls, index=0, audit=True, delivery="COMMITTED", refusals=corrected * ["missing test"]), **changes)

    def test_every_call_of_the_lot_counts_until_it_is_accepted(self):
        rows = native_evidence.developers([self.info("claude"), self.info("claude", True), self.info("claude", audit=False)])
        row = rows["claude", "m", "medium"]
        self.assertEqual([row[key] for key in ("lots", "accepted", "first", "calls", "tokens")], [3, 2, 1, 8, 120])
        self.assertEqual(native_evidence.developers([self.info("claude", lost_calls=1)]), {})

    def test_roles_are_advised_from_enough_lots_of_both_only(self):
        few = [self.info("claude")] * 10 + [self.info("codex")] * 9
        self.assertIn("aucun conseil", native_evidence.overview(few))
        enough = [self.info("claude", number < 2) for number in range(12)] + [self.info("codex")] * 10
        text = native_evidence.overview(enough)
        self.assertIn("codex m medium développe", text)
        self.assertIn("missing test", text)


if __name__ == "__main__":
    unittest.main()
