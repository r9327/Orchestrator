"""Fewer calls and tokens for the same accepted work: shared criteria, targeted corrections, grouping, long sessions."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from fixtures import WorkflowCase
from scripts import native_evidence
from src import controller as c, engine, process, routing, settings, store, validation


class Lot(WorkflowCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(settings, "MAX_SESSION_AGENT_CALLS", 8))
        self.sync(criteria=["answer says yes"])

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
        self.assertEqual(second["changed_since"], ["answer"])  # Names only: a restored file can hold a secret that no check saw.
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

    def test_what_changed_since_is_no_part_of_the_question(self):
        """A saved answer must stay usable when Git lost the refused tree: the difference is only a reading hint."""
        self.answers, self.defects = ["yes", " yes"], ["first defect"]
        with patch.object(c, "research", side_effect=c.research) as research:
            self.go()
        prompt, question = research.call_args.args[1], research.call_args.args[-1]
        self.assertIn('"changed_since":', prompt)
        self.assertNotIn('"changed_since":', question)
        self.assertIn('"previous_reviews":', question)

    def test_code_that_was_refused_is_never_reviewed_again(self):
        """The stop comes once the empty correction is validated, before the controller compares it."""
        self.answers, self.defects = ["yes", "yes"], ["first defect"]
        develop = c.develop

        def stopped(*args):
            result = develop(*args)
            if self.calls.count("implement") == 2:
                raise KeyboardInterrupt
            return result
        with patch.object(c, "develop", side_effect=stopped), self.assertRaises(KeyboardInterrupt):
            self.go()
        with self.assertRaisesRegex(c.Blocked, "changed nothing.*first defect"):
            self.go()
        self.assertEqual(self.calls, ["implement", "research", "implement"])

    def test_a_newer_refusal_ends_an_approval_that_was_set_aside(self):
        self.defects = ["first defect"]
        kept = dict(audit=dict(tree="any"), checks=[], untested=[])
        real = c.review

        def review(task, *args):
            store.progress(task, audit_kept=kept)
            return real(task, *args)
        self.answers = ["yes", "yes"]
        with patch.object(c, "review", side_effect=review), self.assertRaisesRegex(c.Blocked, "changed nothing"):
            self.go()
        self.assertIsNone(store.progress("ticket")["audit_kept"])

    def test_the_difference_is_named_when_it_cannot_be_given(self):
        tree = process.git(self.repo, "rev-parse", "HEAD^{tree}").strip()
        state = dict(worktree=self.repo, tree=tree, reviews=[dict(tree="0" * 40, findings="old")])
        self.assertEqual(c.earlier_reviews(state), dict(previous_reviews=["old"], changed_since="unknown"))
        Path(self.repo, "answer").write_text("x")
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


class Findings(unittest.TestCase):
    def test_a_quoted_secret_is_not_shown(self):
        text = native_evidence.finding("conf.py:3 DB_PASSWORD = 'hunter2 x' reaches the log, token: abc, and\n" + "a real defect " * 100)
        self.assertNotIn("hunter2", text)
        self.assertNotIn("abc", text)
        self.assertGreater(len(text), 1400)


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
        self.sync(quota_wait_seconds=c.MAX_QUOTA_WAIT, ci_wait_seconds=3600)
        self.assertEqual(self.go()["delivery"], "COMMITTED")  # The limits themselves are accepted.

    def test_the_budget_follows_the_lots_and_never_the_limit_of_the_user(self):
        self.sync(batches=list("abcdef"))
        self.assertEqual(settings.call_limit(), 8)
        with patch.object(settings, "MAX_SESSION_AGENT_CALLS", None):
            self.assertEqual(settings.call_limit(), 18)
            self.sync(batches=["a"])
            self.assertEqual(settings.call_limit(), 4)


class Overview(unittest.TestCase):
    def info(self, agent, corrected=False, **changes):
        def call(who, phase):
            return dict(agent=who, model="m", effort="medium", phase=phase, lot=0, duration_seconds=1, exit_code=0,
                                               input_tokens=10, output_tokens=5, cached_input_tokens=0)
        other = {"claude": "codex", "codex": "claude"}[agent]
        calls = [call(agent, "implement"), call(other, "audit")] + corrected * [call(agent, "correction"), call(other, "audit")]
        return dict(dict(calls=calls, index=0, audit=True, delivery="COMMITTED", ci="NOT_RUN", refusals=corrected * ["missing test"]), **changes)

    def test_every_call_of_the_lot_counts_until_it_is_accepted(self):
        rows = native_evidence.developers([self.info("claude"), self.info("claude", True), self.info("claude", audit=False)])
        row = rows["claude", "m", "medium"]
        self.assertEqual((row["lots"], row["accepted"], row["first"], len(row["calls"]), row["tokens"]), (3, 2, 1, 8, 60))
        self.assertIn("0 tâche(s) du contrôleur comptées, 2 écartées", native_evidence.overview([self.info("claude", lost_calls=1), dict(status="NOT_RUN")]))
        [red] = native_evidence.developers([self.info("claude", delivery="PUSHED", ci="FAIL")]).values()
        self.assertEqual((red["accepted"], red["tokens"]), (0, None))

    def test_the_author_of_the_lot_gets_its_result(self):
        """The first provider failed without a change: its call is paid, the lot is not its own."""
        info = self.info("codex")
        info["calls"].insert(0, dict(info["calls"][1], phase="implement", exit_code=1))
        [(key, row)] = native_evidence.developers([info]).items()
        self.assertEqual((key[0], len(row["calls"])), ("codex", 3))
        self.assertIn("missing test", native_evidence.overview([self.info("claude", True)]))


if __name__ == "__main__":
    unittest.main()
