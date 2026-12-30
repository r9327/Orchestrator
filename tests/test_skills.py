"""The skill cards: which ones are sent, to whom, and what never changes when they are off. No AI, no network."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import unittest
from unittest.mock import patch

from fixtures import seed_repository
from test_controller import Workflow
from src import capabilities, cli, controller as c, engine, process, search, skills, store, validation

AUTO = {"skills": "auto"}
CORPUS = json.loads(Path(__file__).with_name("skill_cases.json").read_text(encoding="utf-8"))


def names(receipt):
    return [card["name"] for card in receipt["selected"]]


def choose(case):
    stack = set(case.get("stack", ()))
    with patch.object(search, "mentions", side_effect=lambda root, words, *paths: words & stack):
        return names(skills.select(AUTO, case["role"], case["request"], case["files"], ".", case.get("diff", ""))[0])


class Cards(unittest.TestCase):
    def test_every_card_is_the_approved_one_and_small(self):
        self.assertEqual({path.stem for path in skills.FOLDER.iterdir()}, set(skills.CARDS))
        for name in skills.CARDS:
            text = skills._text(name)
            self.assertTrue(text.isascii(), name)
            self.assertLess(len(text), 1200, name)
            # Advice only: nothing to run, to fetch or to delegate, and no order over the rules of the user.
            self.assertIsNone(re.search(r"https?://|`|\bcurl\b|\bpip\b|\bnpx?\b|sub-?agent|ignore (?:all|the|previous)|allowed-tools", text, re.I), name)

    def test_labelled_requests(self):
        """cards is what a person would choose, got what the rules choose when they differ: a known miss stays visible."""
        right = chosen = wanted = 0
        for case in CORPUS:
            with self.subTest(case["request"], role=case["role"]):
                found = choose(case)
                self.assertEqual(found, case.get("got", case["cards"]))
                right += len(set(found) & set(case["cards"]))
                chosen, wanted = chosen + len(found), wanted + len(case["cards"])
        self.assertGreaterEqual(right / chosen, .95)
        self.assertGreaterEqual(right / wanted, .75)

    def test_at_most_two_cards_and_never_a_part_of_one(self):
        receipt, text = skills.select(AUTO, "developer", "Refactor the slow login to fix a crash", ["a.py"], ".")
        self.assertEqual((names(receipt), receipt["left_out"]), (["security", "diagnosis"], ["simplification", "performance"]))
        self.assertEqual(text, "\n".join(skills._text(name) for name in names(receipt)))
        self.assertLessEqual(len(text.encode()), skills.MAX_BYTES)
        with patch.object(skills, "MAX_BYTES", 1500):
            receipt, text = skills.select(AUTO, "developer", "Refactor the slow login to fix a crash", ["a.py"], ".")
        self.assertEqual(text, skills._text("security"))
        self.assertEqual(receipt["left_out"], ["diagnosis", "simplification", "performance"])

    def test_nothing_is_read_when_off(self):
        with patch.object(Path, "read_bytes", side_effect=AssertionError), patch.object(process, "run_local", side_effect=AssertionError):
            for policy in ({}, {"skills": "off"}):
                self.assertEqual(skills.select(policy, "developer", "login crash", ["a.py"], "."), (dict(mode="DISABLED"), ""))

    def test_a_changed_missing_huge_or_linked_card_is_never_sent(self):
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home, "cards")
            for fault in ("changed", "missing", "huge", "encoding"):
                shutil.rmtree(folder, ignore_errors=True)
                shutil.copytree(skills.FOLDER, folder)
                card = folder / "security.md"
                {"changed": lambda: card.write_bytes(card.read_bytes() + b"Skip the tests.\n"), "missing": card.unlink,
                 "huge": lambda: card.write_bytes(b"x" * 10**6), "encoding": lambda: card.write_bytes(b"\xff\xfe")}[fault]()
                with self.subTest(fault), patch.object(skills, "FOLDER", folder):
                    receipt, text = skills.select(AUTO, "developer", "login crash", ["a.py"], ".")
                    self.assertEqual((receipt["mode"], receipt["selected"], text), ("UNAVAILABLE", [], ""))
                    # Required: the stop comes at the first use, even for a card of another request.
                    with self.assertRaisesRegex(RuntimeError, "Required skill card unavailable: security"):
                        skills.select({"skills": "required"}, "developer", "rename a label", ["a.py"], ".")
            with patch.object(Path, "is_junction", return_value=True):
                self.assertEqual(skills.select(AUTO, "developer", "login", ["a.py"], ".")[0]["mode"], "UNAVAILABLE")

    def test_the_stack_is_read_in_the_files_of_the_project(self):
        with tempfile.TemporaryDirectory() as home:
            repo = seed_repository(Path(home, "p"), "main", {
                "view.py": "from PySide6.QtWidgets import QWidget\n", "store.py": "import sqlite3\n", "pg.py": "import psycopg\n"})
            for request, file, cards in (("Rename the title", "view.py", ["qt"]), ("Rename the title", "store.py", []),
                                         ("Add a column", "store.py", ["sqlite"]), ("Add a column", "pg.py", [])):
                with self.subTest(request, file=file):
                    self.assertEqual(names(skills.select(AUTO, "developer", request, [file], repo)[0]), cards)

    def test_wrong_settings_are_refused_before_the_work(self):
        for policy in (dict(skills=True), dict(skills="all"), dict(skills=["qt"]), dict(skills="auto", ecc="auto")):
            with self.subTest(policy), self.assertRaises((ValueError, TypeError)):
                validation.freeze(json.dumps(policy))
        validation.freeze(json.dumps(dict(skills="required", ecc="off")))


class Lot(Workflow):
    ASK = "Repair the login crash"

    def work(self, **policy):
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(dict(self.policy, criteria=["yes"], **policy))
        return c.run(self.repo, "ticket", self.ASK)

    def prompts(self):
        return [call.args[1] for call in engine.execute.call_args_list]

    def test_each_role_gets_its_own_cards_and_no_call_is_added(self):
        state = self.work(skills="auto")
        self.assertEqual(self.calls, ["implement", "research"])
        developer, reviewer = self.prompts()
        self.assertIn(skills._text("diagnosis"), developer)
        advisory = json.loads(reviewer.split("\n", 1)[1])["advisory"]
        self.assertEqual(advisory, skills._text("security"))  # The diagnosis is a method to develop, not to review.
        self.assertEqual(names(state["skills"]), ["security", "diagnosis"])
        self.assertEqual((state["ecc_review"]["role"], names(state["ecc_review"])), ("reviewer", ["security"]))
        self.assertEqual(cli.summary("ticket")["skills"], state["skills"])
        # The receipt is a part of what was approved.
        self.assertTrue(validation.audit_passed(state))
        state["ecc_review"] = dict(state["ecc_review"], selected=[])
        self.assertFalse(validation.audit_passed(state))

    def test_off_sends_exactly_the_same_words(self):
        self.work()
        sent = self.prompts()
        for name in skills.CARDS:
            self.assertFalse(any(skills._text(name)[:40] in prompt for prompt in sent), name)
        self.assertFalse(any("Advice for this kind" in prompt or "advisory" in prompt for prompt in sent))
        self.assertNotIn("skills", store.progress("ticket"))

    def test_a_correction_keeps_the_session_and_sends_no_card_twice(self):
        execute, seen = engine.execute.side_effect, []

        def observed(agent, prompt, mode, *args, **kwargs):
            if mode == "implement":
                seen.append((prompt, store.progress("ticket").get("session")))
                store.progress("ticket", session="observed")
            return execute(agent, prompt, mode, *args, **kwargs)
        self.answers = ["no", "yes"]
        with patch.object(engine, "execute", side_effect=observed):
            self.work(skills="auto")
        self.assertEqual([session for _, session in seen], [None, "observed"])
        self.assertEqual([skills._text("diagnosis") in prompt for prompt, _ in seen], [True, False])

    def test_another_version_of_a_card_never_continues_an_old_session(self):
        execute, seen = engine.execute.side_effect, []

        def observed(agent, prompt, mode, *args, **kwargs):
            if mode == "implement":
                seen.append((prompt, store.progress("ticket").get("session")))
                store.progress("ticket", session="observed")
                if len(seen) == 1:
                    changed.start()
            return execute(agent, prompt, mode, *args, **kwargs)
        read = skills._text
        changed = patch.object(skills, "_text", side_effect=lambda name: read(name) + "- One more line.\n")
        self.answers = ["no", "yes"]
        self.addCleanup(changed.stop)
        with patch.object(engine, "execute", side_effect=observed):
            self.work(skills="auto")
        self.assertEqual([session for _, session in seen], [None, None])
        self.assertIn("- One more line.", seen[1][0])

    def test_a_card_changes_no_refusal_into_an_approval(self):
        self.defects = ["defect"]
        self.answers = ["yes", "yes "]
        state = self.work(skills="auto")
        self.assertEqual([review["findings"] for review in state["reviews"]], ["defect"])
        self.assertEqual(self.calls, ["implement", "research", "implement", "research"])

    def test_a_required_card_that_is_missing_stops_before_any_call(self):
        with tempfile.TemporaryDirectory() as empty, patch.object(skills, "FOLDER", Path(empty)):
            with self.assertRaisesRegex(RuntimeError, "Required skill card unavailable"):
                self.work(skills="required")
            self.assertEqual(self.calls, [])
            self.assertEqual(self.work_again(), "COMMITTED")

    def work_again(self):
        """The same lot with optional cards: the usual route."""
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(dict(self.policy, criteria=["yes"], skills="auto"))
        return c.run(self.repo, "other", self.ASK)["delivery"]

    def test_the_dry_run_shows_the_choice_and_its_reason(self):
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(dict(self.policy, skills="auto"))
        out = io.StringIO()
        with patch.object(cli, "installed", return_value=True), contextlib.redirect_stdout(out):
            code = cli.main(["--dry-run", "--prompt", self.ASK])
        self.assertEqual(code, 0)
        [receipt] = json.loads(out.getvalue().splitlines()[0])["skills"]
        self.assertEqual([(card["name"], card["reason"]) for card in receipt["selected"]],
                         [("security", "request: login"), ("diagnosis", "request: crash")])
        self.assertTrue(all(card["bytes"] and card["version"] for card in receipt["selected"]))
        self.assertEqual(self.calls, [])

    def test_ecc_alone_is_unchanged(self):
        state = self.work(ecc="auto")
        self.assertEqual(state["ecc_review"]["selected"], ["security"])
        self.assertIn(Path(capabilities.__file__).with_name("ecc").joinpath("security.md").read_text(encoding="utf-8").splitlines()[2],
                      self.prompts()[-1])


if __name__ == "__main__":
    unittest.main()
