"""The skill cards: which ones are sent, to whom, and what never changes when they are off. No AI, no network."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from fixtures import seed_repository, WorkflowCase
from src import capabilities, cli, controller as c, engine, process, search, skills, store, tools, validation, workspace

AUTO = {"skills": "auto"}
CORPUS = json.loads(Path(__file__).with_name("skill_cases.json").read_text(encoding="utf-8"))


def names(receipt):
    return [card["name"] for card in receipt["selected"]]


def choose(case):
    stack = set(case.get("stack", ()))
    with patch.object(search, "mentions", side_effect=lambda root, words, *paths: words & stack):
        return names(skills.select(AUTO, case["role"], case["request"], case["files"], ".", case.get("diff", "").splitlines())[0])


class Cards(unittest.TestCase):
    def test_every_card_is_the_approved_one_and_small(self):
        self.assertEqual({path.stem for path in skills.FOLDER.iterdir()}, set(skills.CARDS))
        for name in skills.CARDS:
            text = skills._text(name)
            self.assertTrue(text.isascii(), name)
            self.assertLessEqual(2 * len(text) + len(skills.HEADER), skills.MAX_BYTES, name)
            # Advice only: nothing to run, to fetch or to delegate, and no order over the rules of the user.
            self.assertIsNone(re.search(r"https?://|`|\bcurl\b|\bpip\b|\bnpx?\b|sub-?agent|ignore (?:all|the|previous)|allowed-tools", text, re.I), name)

    def test_labelled_requests(self):
        """cards is what a person would choose, got what the rules choose when they differ: a known miss stays visible."""
        totals = []
        for unseen in (False, True):  # Those that never tuned the rules count apart: the others must not hide a loss.
            right = chosen = wanted = 0
            for case in (case for case in CORPUS if case.get("unseen", False) is unseen):
                with self.subTest(case["request"], role=case["role"]):
                    found = choose(case)
                    self.assertEqual(found, case.get("got", case["cards"]))
                    right += len(set(found) & set(case["cards"]))
                    chosen, wanted = chosen + len(found), wanted + len(case["cards"])
            self.assertGreaterEqual(right / wanted, .75)
            totals.append((right, chosen))
        right, chosen = map(sum, zip(*totals))
        self.assertGreaterEqual(right / chosen, .95)

    def test_at_most_two_cards_and_never_a_part_of_one(self):
        receipt, text = skills.select(AUTO, "developer", "Fix the login crash when the list is empty", ["a.py"], ".")
        self.assertEqual((names(receipt), receipt["left_out"]), (["security", "diagnosis"], ["limits"]))
        self.assertEqual(text, skills.HEADER + "\n".join(skills._text(name) for name in names(receipt)))
        self.assertLessEqual(len(text.encode()), skills.MAX_BYTES)
        with patch.object(skills, "MAX_BYTES", 1500):
            receipt, text = skills.select(AUTO, "developer", "Fix the login crash when the list is empty", ["a.py"], ".")
        self.assertEqual(text, skills.HEADER + skills._text("security"))
        self.assertEqual(receipt["left_out"], ["diagnosis", "limits"])

    def test_a_specialised_card_never_leaves_its_technology(self):
        special = {"sqlite", "qt", "windows", "web_ui"}
        for request in ("Add an option to the command", "Fix the crash when the list is empty", "Speed up the export", "Retry the download"):
            for role in ("developer", "reviewer"):
                with self.subTest(request, role=role), patch.object(search, "mentions", return_value=set()):
                    self.assertFalse(special & set(names(skills.select(AUTO, role, request, ["tool.py"], ".")[0])))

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
            with patch.object(skills, "ONLINE_ONLY", 0x20 | 0x80):  # Stands for a file that is only online: any file has one of these.
                self.assertEqual(skills.select(AUTO, "developer", "login", ["a.py"], ".")[0]["mode"], "UNAVAILABLE" if os.name == "nt" else "ADVISORY")
            if os.name == "nt":  # A real junction to the right cards. It needs no privilege.
                junction = str(Path(home, "junction"))
                subprocess.run(["cmd", "/c", "mklink", "/J", junction, str(skills.FOLDER)], check=True, capture_output=True)
                try:
                    with patch.object(skills, "FOLDER", Path(junction)):
                        self.assertEqual(skills.select(AUTO, "developer", "login", ["a.py"], ".")[0]["mode"], "UNAVAILABLE")
                finally:
                    os.rmdir(junction)  # The link alone.

    def test_a_missing_third_card_costs_nothing(self):
        read = skills._text
        with patch.object(skills, "_text", side_effect=lambda name: read(name if name != "limits" else "absent")):
            receipt, _ = skills.select(AUTO, "developer", "Fix the login crash when the list is empty", ["a.py"], ".")
        self.assertEqual(names(receipt), ["security", "diagnosis"])

    def test_the_expected_files_keep_those_that_the_policy_names(self):
        self.assertEqual(skills.targets({}, ["docs/", "install.ps1"], ["docs/setup.md"]), ["docs/setup.md", "install.ps1"])
        self.assertEqual(skills.targets({}, ["a.py"], ["a.py"]), ["a.py"])
        self.assertEqual(skills.targets({}, ["src/"], []), ["src/"])
        # The located files belong to the whole request: a batch about the guide is not one about the script.
        both = dict(batches=["Document how install.ps1 resets the password in guide.md", "Change install.ps1"])
        self.assertEqual(skills.targets(both, ["docs/", "scripts/"], ["docs/guide.md", "scripts/install.ps1"]), [])
        both["batch_paths"] = [["docs/"], ["scripts/"]]
        self.assertEqual(skills.targets(both, ["docs/"], ["docs/guide.md", "scripts/install.ps1"]), ["docs/"])
        for files in (["guide.md"], ["README.markdown"], ["guide.MDX"], ["notes.txt"], ["docs/"], []):
            self.assertEqual(skills.select(AUTO, "developer", both["batches"][0], files, ".")[0]["mode"], "NOT_APPLICABLE")

    def test_only_the_current_batch_drives_selection(self):
        policy = dict(AUTO, batches=["Fix the login crash", "Change installer text"],
                      batch_paths=[["auth.py"], ["install.ps1"]])
        for role in ("developer", "reviewer"):
            with self.subTest(role=role):
                request = c.lot_request("Fix login crash and change installer", policy["batches"][1])
                self.assertEqual(names(skills.select(policy, role, request, ["install.ps1"], ".", batch=1)[0]), ["windows"])
                self.assertIn("security", names(skills.select(policy, role, request, ["auth.py"], ".", batch=0)[0]))

    def test_a_negated_compound_is_one_word_not_a_positive_request(self):
        for request in ("Do not re-encrypt the export", "Do not re-login", "Don't re-authenticate",
                        "Do not password-protect the export", "Do not re\u2011encrypt it"):
            for role in ("developer", "reviewer"):
                with self.subTest(request=request, role=role):
                    self.assertEqual(names(skills.select(AUTO, role, request, ["export.py"], ".")[0]), [])
        self.assertIn("security", names(skills.select(AUTO, "developer", "Re-encrypt the export", ["export.py"], ".")[0]))
        self.assertIn("security", names(skills.select(AUTO, "developer", "Do not re-encrypt it. Add authentication", ["export.py"], ".")[0]))

    def test_a_direct_negation_asks_for_nothing(self):
        for request in ("Ne refactorise pas", "N\u2019optimise rien", "Do not refactor", "Don\u2019t optimize", "Ne rien optimiser", "Do not encrypt it"):
            with self.subTest(request):
                self.assertEqual(names(skills.select(AUTO, "developer", request, ["a.py"], ".")[0]), [])
        for request, card in (("Le bouton ne marche pas", "diagnosis"), ("Allow access without authentication", "security")):
            with self.subTest(request):
                self.assertEqual(names(skills.select(AUTO, "developer", request, ["a.py"], ".")[0]), [card])

    def test_a_technology_is_named_by_the_request_or_read_in_certain_files(self):
        with tempfile.TemporaryDirectory() as home:
            store_file = "src/sqlite/migration.py"
            repo = seed_repository(Path(home, "p"), "main", {
                "view.py": "from PySide6.QtWidgets import QWidget\n", store_file: "import sqlite3\n", "pg.py": "import psycopg\n"})
            for request, file, cards in (("Rename the title", "view.py", ["qt"]), ("Rename the title", store_file, []),
                                         ("Add a column", store_file, ["sqlite"]), ("Add a column", "pg.py", []),
                                         ("Move the tables from Postgres to SQLite", "pg.py", ["sqlite"])):
                for role in ("developer", "reviewer"):
                    with self.subTest(request, file=file, role=role):
                        self.assertEqual(names(skills.select(AUTO, role, request, [file], repo)[0]), cards)
            for line in ('+query = "SELECT DISTINCT id FROM orders"', '+stmt = "DROP TABLE IF EXISTS cache_v1"'):
                self.assertEqual(names(skills.select(AUTO, "reviewer", "Remove the old rows", [store_file], repo, [line])[0]), ["sqlite"])
            # A folder open beside a named file takes nothing from it.
            self.assertEqual(names(skills.select(AUTO, "developer", "Add a column", [store_file, "tests/"], repo)[0]), ["sqlite"])
            # A file found by its name is a guess: it proves no technology.
            for request, cards in (("Fix the migration rollback", []), ("Fix postgres migration rollback", []), ("Fix the SQLite migration rollback", ["sqlite"])):
                located = search.locate(repo, ["src/"], request)
                self.assertEqual(located, [store_file])
                with self.subTest(request):
                    self.assertEqual(names(skills.select(AUTO, "developer", request, ["src/"], repo, located=located)[0]), cards)

    def test_every_example_of_the_audits_holds_together(self):
        """One table: a rule that repairs one of them must not break another one."""
        for request, path, expected in (
                ("Rename a label", "src/loginHandler.ts", ["security"]), ("Rename a label", "src/logIn.ts", ["security"]),
                ("Rename a label", "LogInForm.tsx", ["security", "web_ui"]), ("Rename a label", "src/userLogin.ts", ["security"]),
                ("Rename a label", "src/user_login.py", ["security"]), ("Rename a label", "authservice.py", ["security"]),
                ("Rename a label", "src/auth_token.py", ["security"]), ("Rename a label", "certificate/authority.py", ["security"]),
                ("Read the auth_token", "a.py", ["security"]), ("Add CSRF protection to the form", "forms.py", ["security"]),
                ("Verify the authenticity of incoming callbacks", "handlers.py", ["security"]), ("Allow access without authentication", "a.py", ["security"]), ("Do not store passwords in clear", "a.py", ["security"]),
                ("Fix the crash when the list is empty", "authors.py", ["diagnosis", "limits"]), ("Rename a label", "src/authorList.ts", []),
                ("Do not password-protect the export. Fix the crash when the result is empty", "report.py", ["diagnosis", "limits"]),
                ("Speed up the export for at least 500 rows. Do not encrypt it.", "export.py", ["diagnosis", "limits"]),
                ("Don\u2019t change the login", "a.py", ["security"]), ("Document the password reset", "docs/reset.md", [])):
            with self.subTest(request, path=path), patch.object(search, "mentions", return_value=set()):
                self.assertEqual(names(skills.select(AUTO, "developer", request, [path], ".")[0]), expected)

    def test_the_security_card_keeps_the_words_of_the_light_audit_and_does_not_widen_them(self):
        for word in skills.SECURITY.split("|"):
            with self.subTest(word):
                self.assertIn("security", names(skills.select(AUTO, "reviewer", "Change the " + word, ["a.py"], ".")[0]))
        self.assertEqual(capabilities.topics("Add CSRF protection to the form", ["forms.py", "src/loginHandler.ts"]), [])

    def test_wrong_settings_are_refused_before_the_work(self):
        for policy in (dict(skills=True), dict(skills="all"), dict(skills="required"), dict(skills=["qt"])):
            with self.subTest(policy), self.assertRaises((ValueError, TypeError)):
                validation.freeze(json.dumps(policy))

    def test_the_removed_ecc_option_is_only_accepted_off(self):
        validation.freeze(json.dumps(dict(skills="auto", ecc="off")))
        for value in ("auto", "required", True):
            with self.subTest(value), self.assertRaisesRegex(ValueError, "ecc is removed.*skills"):
                validation.freeze(json.dumps(dict(ecc=value)))


class Lot(WorkflowCase):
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
        self.assertEqual(advisory, skills.HEADER + skills._text("security"))  # The diagnosis is a method to develop, not to review.
        self.assertEqual(names(state["skills"]), ["security", "diagnosis"])
        self.assertEqual((state["review_skills"]["role"], names(state["review_skills"])), ("reviewer", ["security"]))
        self.assertEqual(cli.summary("ticket")["skills"], state["skills"])
        # The receipt is a part of what was approved.
        self.assertTrue(validation.audit_passed(state))
        state["review_skills"] = dict(state["review_skills"], selected=[])
        self.assertFalse(validation.audit_passed(state))

    def test_off_sends_exactly_the_same_words(self):
        self.work()
        sent = self.prompts()
        for name in skills.CARDS:
            self.assertFalse(any(skills._text(name)[:40] in prompt for prompt in sent), name)
        self.assertFalse(any(skills.HEADER in prompt or "advisory" in prompt for prompt in sent))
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

    def test_a_lot_keeps_its_first_choice_even_none(self):
        """The findings of a correction hold other words, and a card can change or vanish: the session goes on as it began."""
        execute, prompts = engine.execute.side_effect, []

        def observed(agent, prompt, mode, *args, **kwargs):
            if mode == "implement":
                prompts.append(prompt)
                self.assertEqual(store.progress("ticket").get("session"), "observed" if len(prompts) > 1 else None)
                store.progress("ticket", session="observed")
            return execute(agent, prompt, mode, *args, **kwargs)
        self.defects, self.answers, self.ASK = ["The timeout of the login crashes"], ["yes", "yes "], "write answer"
        with patch.object(engine, "execute", side_effect=observed):
            state = self.work(skills="auto")
        self.assertEqual(len(prompts), 2)
        self.assertFalse(any(skills.HEADER in prompt for prompt in prompts))
        self.assertEqual(state["skills"]["mode"], "NOT_APPLICABLE")

    def test_a_paid_development_is_recovered_without_its_card(self):
        """The direct route asks again for the same work after a stop that came between the call and its checks."""
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(dict(self.policy, skills="auto"))
        ask = dict(acceptance_commands=self.policy["commands"], session_id="host")
        execute = engine.execute.side_effect

        def paid(*args, **kwargs):
            result = execute(*args, **kwargs)
            store.progress("ticket", attempt_metrics=dict(usage={}, duration=1.0))  # As the real one: the answer is complete.
            return result
        with patch.object(engine, "execute", side_effect=paid), patch.object(
                engine, "judge_call", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            engine.implement("claude", self.ASK, self.repo, None, "ticket", **ask)
        with tempfile.TemporaryDirectory() as empty, patch.object(skills, "FOLDER", Path(empty)):
            text, valid = engine.implement("claude", self.ASK, self.repo, None, "ticket", **ask)
        self.assertTrue(valid, text)
        self.assertEqual(self.calls, ["implement"])
        self.assertEqual(names(store.progress("ticket")["skills"]), ["security", "diagnosis"])

    def test_a_paid_verdict_is_used_without_its_card(self):
        execute = engine.execute.side_effect

        def stopped(agent, prompt, mode, *args, **kwargs):
            result = execute(agent, prompt, mode, *args, **kwargs)
            if mode == "research":
                kwargs["keep"](result[1])  # As the real one does before it returns.
                reading.start()  # The verdict is saved, then the engine stops.
            return result
        reading = patch.object(c, "read_audit", side_effect=KeyboardInterrupt)
        with patch.object(engine, "execute", side_effect=stopped), self.assertRaises(KeyboardInterrupt):
            self.work(skills="auto")
        reading.stop()
        self.assertTrue(store.progress("ticket")["answer"])
        with tempfile.TemporaryDirectory() as empty, patch.object(skills, "FOLDER", Path(empty)):
            state = self.work(skills="auto")
        self.assertEqual(self.calls, ["implement", "research"])
        self.assertEqual(names(state["review_skills"]), ["security"])

    def test_a_large_change_and_its_users_count_for_the_reviewer(self):
        state = dict(tree="t", base="b", worktree=self.repo)
        change = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -0,0 +1 @@\n+x = %s\n"
        for evidence, diff in ((dict(files=["a.py"]), change % "subprocess.run(a)"), (dict(uses={"b.py": ["b.py:3: subprocess.run(x())"]}), change % 1)):
            with self.subTest(evidence):
                store.progress("ticket", review_cards=None)
                receipt, text = c.review_cards("ticket", state, AUTO, "Add a button", ["a.py"], evidence, tools.changed_lines(diff))
                self.assertEqual(names(receipt), ["security"])
                self.assertIn(skills._text("security"), text)

    def test_a_changed_file_with_an_accent_counts_too(self):
        repo = seed_repository(Path(self.repo, "accent"), "main", {"cr\u00e9er.py": "x = 1\n", "\u00e9t\u00e9.py": "y = 1\n"})
        Path(repo, "cr\u00e9er.py").write_text("x = eval(a)\n", encoding="utf-8")
        Path(repo, "\u00e9t\u00e9.py").write_text("y = 2\n", encoding="utf-8")
        diff = process.git(repo, "diff")
        receipt, _ = c.review_cards("ticket", dict(tree="t", base="b", worktree=repo), AUTO, "Add a button", ["cr\u00e9er.py"], {}, tools.changed_lines(diff))
        self.assertEqual(names(receipt), ["security"])

    def test_a_change_too_long_for_the_prompt_is_read_once_and_not_sent(self):
        with patch.object(c, "MAX_AUDIT_DIFF", 10), patch.object(process, "git", side_effect=process.git) as git:
            self.work(skills="auto")
        sent = json.loads(self.prompts()[1].split("\n", 1)[1])
        self.assertTrue(sent["files"])
        self.assertFalse({"diff", "changed_lines"} & set(sent))
        self.assertEqual([call.args for call in git.call_args_list if "-U0" in call.args], [])

    def test_the_diff_is_analysed_once_and_the_cards_change_no_evidence(self):
        """When the change is too long with its context, its lines alone are read, for the cards only."""
        text, git = "--- a/a.py\n+++ b/a.py\n@@ -0,0 +1 @@\n+x = eval(a)\n", process.git
        for full, short, cards in ((text, None, ["security"]), (None, text, ["security"]), (None, None, [])):
            def diff(*args, **kwargs):
                if "-M" not in args and "-U0" not in args:
                    return git(*args, **kwargs)
                answer = full if "-M" in args else short
                if answer is None:
                    raise process.TooLong("")
                return answer
            with self.subTest(full=bool(full), short=bool(short)), patch.object(process, "git", side_effect=diff) as run, patch.object(
                    tools, "changed_lines", wraps=tools.changed_lines) as parse:
                store.progress("ticket", review_cards=None)
                for resumed in (False, True):  # Once chosen for this tree, nothing is read again for the cards.
                    parse.reset_mock()
                    evidence = c.change_evidence(self.repo, self.base, self.base, ["a.py"], dict(self.policy, **AUTO), "codex")
                    changed = evidence.pop("changed_lines")
                    state = dict(tree=self.base, base=self.base, worktree=self.repo, review_cards=store.progress("ticket").get("review_cards"))
                    receipt, _ = c.review_cards("ticket", state, AUTO, "Add a button", ["a.py"], evidence, changed)
                    self.assertEqual(names(receipt), cards)
                    self.assertEqual([call.args for call in parse.call_args_list if call.args[0]],
                                     [(text,)] if full or short and not resumed else [])
                    self.assertEqual(sum("-U0" in call.args for call in run.call_args_list), 0 if full else 1)
                self.assertEqual(evidence, c.change_evidence(self.repo, self.base, self.base, ["a.py"], self.policy, "codex"))

    def test_a_change_without_any_line_is_not_an_unknown_one(self):
        """An image, a rename or an empty file has no changed line: Git already said all, and it is not asked again."""
        repo = seed_repository(Path(self.repo, "lines"), "main", {"old.py": "x = 1\n"})
        Path(repo, "icon.png").write_bytes(b"\x89PNG\x00\x01")
        process.git(repo, "add", "-A")
        base = process.git(repo, "write-tree").strip()
        for change in (lambda: Path(repo, "icon.png").write_bytes(b"\x89PNG\x00\x02"), lambda: Path(repo, "old.py").rename(Path(repo, "new.py")),
                       lambda: Path(repo, "empty.py").touch()):
            change()
            process.git(repo, "add", "-A")
            tree = process.git(repo, "write-tree").strip()
            files = process.git(repo, "diff", "--name-only", base, tree).split()
            with self.subTest(files), patch.object(process, "git", side_effect=process.git) as run:
                store.progress("ticket", review_cards=None)
                evidence = c.change_evidence(repo, base, tree, files, dict(self.policy, **AUTO), "codex")
                changed = evidence.pop("changed_lines")
                self.assertIsNotNone(changed)
                c.review_cards("ticket", dict(tree=tree, base=base, worktree=repo), AUTO, "Rename a label", files, evidence, changed)
                self.assertEqual([call.args for call in run.call_args_list if "-U0" in call.args], [])
            base = tree

    def test_a_card_changes_no_refusal_into_an_approval(self):
        self.defects = ["defect"]
        self.answers = ["yes", "yes "]
        state = self.work(skills="auto")
        self.assertEqual([review["findings"] for review in state["reviews"]], ["defect"])
        self.assertEqual(self.calls, ["implement", "research", "implement", "research"])

    def test_a_missing_card_does_not_stop_the_work(self):
        with tempfile.TemporaryDirectory() as empty, patch.object(skills, "FOLDER", Path(empty)):
            state = self.work(skills="auto")
        self.assertEqual((state["delivery"], state["skills"]["mode"], state["review_skills"]["mode"]), ("COMMITTED", "UNAVAILABLE", "UNAVAILABLE"))

    def test_a_task_of_the_version_with_ecc_keeps_its_verdict_and_its_receipts(self):
        with patch.object(c, "deliver", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.work()  # Audited, then stopped before the delivery.
        state = store.progress("ticket")
        receipt = dict(mode="ADVISORY", selected=["security"])  # What an ECC receipt was: names alone.
        old = {name: value for name, value in state.items() if name != "review_skills"} | dict(ecc_review=receipt, audit=dict(state["audit"]))
        old["audit"]["proof"] = workspace.fingerprint([workspace.fingerprint([
            old["workflow"], old["base"], old["tree"], old.get("index", 0), old["environment"], old["validation"],
            old.get("checks", []), old.get("authors"), old.get("ecc"), old["ecc_review"]]),
            {name: value for name, value in old["audit"].items() if name != "proof"}])  # As the previous version wrote it.
        self.assertTrue(store.swap(("ticket", state, old)))
        self.assertEqual(cli.summary("ticket")["review_skills"], receipt)
        paid = list(self.calls)
        self.assertEqual(self.work()["delivery"], "COMMITTED")
        self.assertEqual(self.calls, paid)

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


if __name__ == "__main__":
    unittest.main()
