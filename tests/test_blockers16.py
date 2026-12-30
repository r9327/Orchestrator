"""Regression tests for the four blocking audit findings and the generic audit receipt."""
import contextlib
import io
import json
import os
from pathlib import Path
import time
import unittest
from unittest.mock import patch

from src import cli, engine, process, routing as r, store, validation
from tests import test_controller, test_routing

c = test_controller.c
window = test_routing.window


class Provenance(unittest.TestCase):
    setUp = test_controller.ControllerTests.setUp
    go = test_controller.ControllerTests.go

    def test_returning_first_author_is_not_independent(self):
        both = ["claude", "codex"]
        self.assertEqual(c.validation.contributors({"agent": "claude", "authors": both}), both)
        self.assertEqual(c.validation.contributors({"agent": "claude", "authors": ["claude"]}), ["claude"])
        # A lot saved by an older version has no provenance to rely on.
        self.assertLessEqual(set(both), set(c.validation.contributors({"agent": "claude"})))
        # The author of an earlier lot of the same delivery is not independent either.
        earlier = {"agent": "claude", "authors": ["claude"], "history": [{"authors": ["codex"]}]}
        self.assertLessEqual(set(both), set(c.validation.contributors(earlier)))
        self.assertLessEqual(set(both), set(c.validation.contributors(dict(earlier, history=[{}]))))

    def test_no_policy_can_allow_a_self_review(self):
        self.policy["independent"] = False
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        with self.assertRaisesRegex(ValueError, "independent"):
            self.go()
        self.assertEqual(self.calls, [])

    def test_a_receipt_of_an_author_never_integrates(self):
        """The direct integration has no policy argument: it must refuse too."""
        with patch.object(engine, "finish_task", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        state = store.progress("ticket")
        self.assertTrue(validation.audit_passed(state))
        for authors in (["claude", "codex"], ["codex"], None):
            changed = dict(state, authors=authors)
            changed["audit"] = dict(state["audit"], proof=None)
            changed["audit"]["proof"] = validation.receipt_proof(changed, changed["audit"])
            store.progress("ticket", authors=authors, audit=changed["audit"])
            with self.subTest(authors), self.assertRaisesRegex(RuntimeError, "audit required"):
                engine.finish_task(self.repo, "ticket", "integrate")
        self.assertFalse(Path(self.repo, "answer").exists())

    def test_independent_lot_never_gets_a_second_author(self):
        self.answers = ["no", "yes"]
        execute = engine.execute.side_effect
        workers = []
        def warned(agent, prompt, mode, cwd, *args, **kwargs):
            if mode == "implement":
                workers.append(agent)
                now = time.time()
                c.routing.quota_state.save(agent, [window("week", status="allowed_warning", used=95,
                                                          seen=now, reset=now + 900)])
            return execute(agent, prompt, mode, cwd, *args, **kwargs)
        with patch.object(engine, "execute", side_effect=warned):
            state = self.go()
        self.assertEqual(workers, ["claude", "claude"])
        self.assertEqual((state["authors"], state["audit"]["reviewer"]), (["claude"], "codex"))

    def test_unknown_provenance_blocks_before_spending_a_call(self):
        with patch.object(process, "run_acceptance_commands", side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            self.go()
        with patch.object(c, "review", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.go()
        state = store.progress("ticket")
        self.assertEqual(state["phase"], "validated")
        del state["authors"]
        with store.open_db() as db, db:
            db.execute("UPDATE progress SET state=? WHERE task_id='ticket'", (json.dumps(state),))
        calls = list(self.calls)
        with self.assertRaisesRegex(c.Blocked, "No independent reviewer"):
            self.go()
        self.assertEqual(self.calls, calls)
        self.assertTrue(Path(state["worktree"], "answer").exists())

    def test_provider_that_changed_nothing_is_not_an_author(self):
        execute = engine.execute.side_effect
        def refused(agent, prompt, mode, cwd, *args, **kwargs):
            if mode == "implement" and agent == "claude":
                c.routing.observe(agent, 1, "quota exceeded")
                return 1, "quota exceeded", False, {}, True
            return execute(agent, prompt, mode, cwd, *args, **kwargs)
        with patch.object(engine, "execute", side_effect=refused), self.assertRaises(c.Blocked):
            self.go()
        self.assertEqual(store.progress("ticket")["authors"], [])

    def test_generic_receipt_is_refused_and_paths_are_accepted(self):
        execute = engine.execute.side_effect
        def generic(agent, prompt, mode, cwd, *args, **kwargs):
            result = list(execute(agent, prompt, mode, cwd, *args, **kwargs))
            if "technical audit" in prompt:
                data = json.loads(result[1])
                data["evidence"] = {k: "Unverified generic placeholder " + k for k in validation.AUDIT_AREAS}
                result[1] = json.dumps(data)
            return tuple(result)
        with patch.object(engine, "execute", side_effect=generic), \
                self.assertRaisesRegex(c.Blocked, "Incomplete or inconsistent"):
            self.go()
        saved = store.progress("ticket")["audit_refused"]
        self.assertIn("only 0 of 7", saved["reason"])
        self.assertIn("generic placeholder", saved["answer"])
        for text in ("src/a.py:12 is fine", "see ./src/a.py.", r"src\a.py holds", "`a.py` holds"):
            self.assertTrue(c.cites(text, {"src/a.py", "a.py"}), text)
        for text in ("data.python holds", "extra.py holds", "a.pyc holds"):
            self.assertFalse(c.cites(text, {"src/a.py", "a.py"}), text)

    def test_real_answer_formats(self):
        answer = {"tree": "a", "evidence": {"objective": "{x}"}}
        body = json.dumps(answer, indent=2)
        for text in (body, json.dumps(answer), "```json\n" + body + "\n```\n",
                     "I will inspect the diff.\n{not json}\n" + body):
            self.assertEqual(c.audit_answer(text), answer)
        for text in (body + "\nHowever, one test is missing.", "PASS", "[1]", ""):
            with self.assertRaises(ValueError):
                c.audit_answer(text)

    def test_answer_shapes_seen_with_real_models(self):
        good = {area: "a.py checked for " + area for area in validation.AUDIT_AREAS}
        def read(**changes):
            return c.read_audit(json.dumps(dict(dict(tree="t", status="PASS", findings="", evidence=good), **changes)),
                                "t", {"a.py"}, {"a.py"})
        for empty in ("", [], None, {}):
            self.assertEqual(read(findings=empty), ("PASS", "", good))
        self.assertEqual(read(status="FAIL", findings=["a.py:1 wrong", {"file": "a.py", "issue": "x"}])[1],
                         "a.py:1 wrong; a.py; x")
        shaped = {area: {"file": "a.py", "note": "checked for " + area} for area in validation.AUDIT_AREAS}
        self.assertEqual(read(evidence=shaped)[0], "PASS")
        partial = dict(good, duplication="No duplicated logic found")
        self.assertEqual(read(evidence=partial, status="FAIL", findings="a.py:1 wrong")[0], "FAIL")
        generic = {area: "Nothing to report on " + area for area in validation.AUDIT_AREAS}
        for changes, reason in ((dict(findings=["bug"]), "PASS with findings"), (dict(status="FAIL"), "FAIL without"),
                                (dict(tree="other"), "tree"), (dict(status="OK"), "neither"),
                                (dict(evidence={}), "seven areas"), (dict(evidence=generic), "only 0 of 7"),
                                (dict(evidence=partial), "not demonstrated: duplication")):
            with self.subTest(reason), self.assertRaisesRegex(ValueError, reason):
                read(**changes)


class Quotas(unittest.TestCase):
    setUp = test_routing.RoutingTests.setUp
    choose = test_routing.RoutingTests.choose

    def claude(self, now):
        with patch.object(r.time, "time", return_value=now):
            return r.check("claude")

    def test_operator_lifts_only_the_window_that_was_reset(self):
        r.quota_state.save("claude", [window("five_hour", status="rejected", reset=90),
                                      window("seven_day", status="rejected", reset=900),
                                      window("billing", status="rejected")])
        self.assertEqual(r.unverified("claude", 151), ["claude:five_hour"])
        for target in ("claude:seven_day", "claude:billing", "claude:nope", "claude", "codex:primary"):
            with self.subTest(target), self.assertRaises(ValueError):
                r.confirm(target, 151)
        self.assertEqual(r.confirm("claude:five_hour", 151), [])
        self.assertEqual({w["window"] for w in r.quota_state.read("claude")}, {"seven_day", "billing"})

    def test_only_a_known_reset_that_followed_the_refusal_rearms_without_a_confirmation(self):
        def refused(name="seven_day", **changes):
            r.quota_state.save("claude", [window(name, **dict(dict(status="rejected", reset=200), **changes))])
        refused()
        self.assertEqual([self.claude(now) for now in (199, 229, 230)], [("quota", 230)] * 2 + [("ready", None)])
        refused(seen=231)  # The call allowed by the reset was refused: there is no second one.
        self.assertEqual([self.claude(now) for now in (232, 5000)], [("quota", None)] * 2)
        r.confirm("claude:seven_day", 5000)
        self.assertEqual(self.claude(5001), ("ready", None))
        for name, changes in (("seven_day", dict(reset=None)), ("unrecognized", {}), ("restriction", {}), ("billing_overage", {})):
            with self.subTest(name):
                refused(name, **changes)
                state, retry = self.claude(5000)
                self.assertNotEqual(state, "ready")
                self.assertIsNone(retry)
            for target in r.unverified("claude", 5001):
                r.confirm(target, 5001)
            r.quota_state.save("claude", [window(name, seen=5001)])
        r.record("claude", "quota", now=5002)
        self.assertEqual(self.claude(5003), ("quota", None))
        self.assertEqual(r.confirm("claude:unscoped", 5004), [])
        self.assertEqual(self.claude(5005), ("ready", None))

    def test_a_billing_refusal_is_not_lifted_by_the_reset_of_a_window(self):
        for info in (dict(status="rejected", resetsAt=200), dict(status="allowed", utilization=1, resetsAt=200), None):
            events = [dict(type="rate_limit_event", rate_limit_info=dict(info, rateLimitType="five_hour"))] if info else []
            events.append(dict(type="result", subtype="error", is_error=True, result="Credit balance is too low"))
            with self.subTest(info), patch.object(r.time, "time", return_value=100):
                r.observe("claude", 1, "\n".join(map(json.dumps, events)))
            self.assertEqual(self.claude(101)[0], "billing")
            self.assertEqual(self.claude(5000), ("quota", None))
            self.assertEqual(r.unverified("claude", 5000), ["claude:unscoped"])
            r.confirm("claude:unscoped", 5000)

    def test_a_window_saved_by_an_older_version_still_waits_for_the_operator(self):
        r.quota_state.save("claude", [dict(window("five_hour", status="rejected", reset=200), source="claude_event")])
        self.assertEqual(self.claude(5000), ("quota", None))
        self.assertEqual(r.unverified("claude", 5000), ["claude:five_hour"])

    def test_newer_refusal_survives_a_stale_confirmation(self):
        r.quota_state.save("claude", [window("seven_day", status="rejected", reset=200)])
        rows = r.quota_state.read("claude")
        r.quota_state.save("claude", [window("seven_day", status="rejected", reset=900, seen=300)])
        self.assertFalse(r.quota_state.forget("claude", rows))
        self.assertEqual(self.claude(301)[0], "quota")

    def test_confirmation_command(self):
        def run(*args):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                return cli.main(list(args)), out.getvalue(), err.getvalue()
        r.quota_state.save("claude", [window("seven_day", status="rejected", reset=200, seen=201)])
        with patch.dict(os.environ, ORCHESTRATOR_CHILD="1"):
            code, _, err = run("--confirm-quota", "claude:seven_day")
            self.assertEqual((code, json.loads(err)["error"]), (3, "Blocked"))
        code, out, _ = run("--confirm-quota", "claude:seven_day")
        self.assertEqual((code, json.loads(out)["still_unverified"]), (0, []))
        code, _, err = run("--confirm-quota", "claude:seven_day")
        self.assertEqual((code, json.loads(err)["error"]), (3, "Blocked"))
        self.assertIn("not awaiting", err)

    def event(self, now, status, used, reset=600):
        info = dict(status=status, rateLimitType="seven_day", utilization=used, resetsAt=reset)
        with patch.object(r.time, "time", return_value=now):
            r.observe("claude", 0, json.dumps(dict(type="rate_limit_event", rate_limit_info=info)))

    def test_full_counter_never_authorizes_a_call_before_reset(self):
        self.event(100, "allowed", 0)
        self.assertEqual(self.claude(101), ("ready", None))
        self.event(110, "allowed_warning", 0.97)
        self.assertEqual(self.claude(111), ("ready", None))
        self.event(120, "allowed", 1)
        self.assertEqual(self.claude(121), ("quota", 630))
        self.assertEqual(self.claude(599), ("quota", 630))
        self.assertEqual(self.claude(601), ("quota", 630))
        self.event(610, "allowed_warning", 1, 900)
        self.assertEqual(self.claude(611), ("quota", 930))
        self.event(620, "allowed", 0.2, 900)
        self.assertEqual(self.claude(621), ("ready", None))
        self.event(630, "allowed", None, 900)
        self.assertEqual(self.claude(631), ("ready", None))

    def test_unreadable_codex_billing_blocks_until_a_reading_succeeds(self):
        self.read.side_effect = r.quota_sources.NativeReadError("timeout")
        roles = self.choose(101)
        self.assertEqual((roles["availability"]["codex"], roles["mode"]), ("unverified", "blocked"))
        with patch.object(r.time, "time", return_value=102):
            self.assertEqual(r.check("codex"), ("unverified", None))
        self.read.side_effect = None
        self.assertEqual(self.choose(110)["availability"]["codex"], "unverified")
        self.assertEqual(self.choose(132)["availability"]["codex"], "ready")


if __name__ == "__main__":
    unittest.main()
