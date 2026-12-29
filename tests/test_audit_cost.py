"""The reviewer gets what it would read anyway, and an effort that fits the change."""
import json
import shutil
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from src import controller as c, engine, process, settings, validation, workspace
import test_lot2


class Audit(test_lot2.Repository):
    def add(self, **files):
        for name, text in files.items():
            path = Path(self.repo, name.replace("__", "/").replace("_py", ".py").replace("_md", ".md"))
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, encoding="utf-8")
        process.git(self.repo, "add", ".")
        process.git(self.repo, "commit", "-m", "files")

    def reviews(self):
        """Phase, prompt and evidence of each review."""
        return [(call.kwargs["phase"], call.args[1], json.loads(call.args[1].split("\n", 1)[1]))
                for call in engine.execute.call_args_list if call.args[2] == "research" and not call.args[1].startswith("Plan")]


class Sources(Audit):
    def test_small_files_are_supplied_whole_once(self):
        Path(self.repo, "answer").write_text("\n".join(map(str, range(40))) + "\n")
        self.add(caller_py="open('answer')  # caller")
        self.go()
        [(_, prompt, evidence)] = self.reviews()
        self.assertEqual(evidence["sources"], {"caller.py": "open('answer')  # caller"})
        self.assertIn("-20\n", evidence["diff"])
        self.assertIn("do not read them again", prompt)

    def test_unchanged_lines_far_from_the_change_are_visible(self):
        self.policy["commands"] = [[sys.executable, "-c", "assert 'yes' in open('answer').read()"]]
        self.sync()
        text = "first line\n" + "x\n" * 30
        self.add(answer=text)
        self.answers = [text + "yes"]
        self.go()
        self.assertIn(" first line", self.reviews()[0][2]["diff"])

    def test_sources_are_bounded_and_the_smallest_come_first(self):
        self.add(a_py="answer " * 3000, b_py="answer = 1")
        self.go()
        evidence = self.reviews()[0][2]
        self.assertEqual(list(evidence["sources"]), ["b.py"])
        self.assertEqual(evidence["unread"], ["a.py"])

    def test_a_rule_is_sent_whole_beyond_the_size_of_the_other_files(self):
        self.add(AGENTS_md="long rule " * 1300, small_py="answer")
        found = validation.sources(self.repo, ["small.py"], ["AGENTS.md"])
        self.assertEqual({name: len(text) for name, text in found.items()}, {"small.py": 6, "AGENTS.md": 13000})

    def test_secret_and_binary_files_are_never_sent(self):
        Path(self.repo, "blob.bin").write_bytes(b"\xff\x00answer")
        self.add(credentials_py="answer = 'hidden'", ok_py="answer")
        found = validation.sources(self.repo, ["blob.bin", "credentials.py", "ok.py", "../outside", "missing"])
        self.assertEqual(found, {"ok.py": "answer"})

    def test_untracked_and_linked_files_are_never_sent(self):
        self.add(real_py="answer")
        Path(self.repo, "local.py").write_text("answer = 'untracked'")
        Path(self.repo, ".env").write_text("answer = 'hidden'")
        # The index says link even where Windows forbids to create one.
        blob = process.git(self.repo, "hash-object", "-w", ".env").strip()
        process.git(self.repo, "update-index", "--add", "--cacheinfo", "120000," + blob + ",alias.py")
        Path(self.repo, "alias.py").write_text("answer = 'hidden'")
        self.assertEqual(validation.sources(self.repo, ["local.py", "alias.py", ".env", "real.py"]), {"real.py": "answer"})

    def test_the_reviewer_learns_which_files_helped_the_tests_but_are_not_delivered(self):
        """Git ignores them, so neither the diff nor the tree shows that the tests could need them."""
        self.add(**{".gitignore": "local.cfg\n__pycache__/\n.pytest_cache/\n"})
        write = "import os; from pathlib import Path; [os.makedirs(n, exist_ok=True) for n in ('__pycache__', '.pytest_cache')]; "
        for name in ("local.cfg", "__pycache__/a.pyc", ".pytest_cache/last"):
            write += "Path(%r).write_text('x'); " % name
        self.policy["commands"] = [[sys.executable, "-c", write]]
        self.sync()
        self.go()
        [(_, prompt, evidence)] = self.reviews()
        self.assertEqual(evidence["not_delivered"], ["local.cfg"])
        self.assertIn("not_delivered", prompt.split("\n", 1)[0])

    def test_a_cut_list_says_how_many_files_are_missing(self):
        self.add(**{".gitignore": "*.cfg\n"})
        self.policy["commands"] = [[sys.executable, "-c", "for i in range(33): open('%02d.cfg' % i, 'w').close()"]]
        self.sync()
        self.go()
        names = self.reviews()[0][2]["not_delivered"]
        self.assertEqual((len(names), names[-1]), (31, "and 3 more"))

    def test_rules_that_the_cli_does_not_load_are_supplied(self):
        self.policy["rules"] = ["contract.md"]
        self.sync()
        self.add(contract_md="keep it short")
        self.go()
        evidence = self.reviews()[0][2]
        self.assertEqual(evidence["rules"], ["contract.md"])
        self.assertEqual(evidence["sources"], {"contract.md": "keep it short"})  # Codex loads AGENTS.md itself.

    def test_criteria_equal_to_the_objective_are_sent_once(self):
        self.sync(criteria=["write answer"])
        self.go()
        evidence = self.reviews()[0][2]
        self.assertEqual((evidence["criteria"], "acceptance_criteria" in evidence), ("write answer", False))


class Versions(Audit):
    def test_the_evidence_names_the_version_that_ran_the_tests(self):
        self.go()
        [test] = self.reviews()[0][2]["tests"]
        self.assertEqual(test["version"], "Python " + sys.version.split()[0])

    def test_an_unknown_tool_is_never_started_to_ask(self):
        with patch.object(process, "run_local") as run:
            self.assertEqual(workspace.tool_version("./run-all-tests", self.repo), "UNKNOWN")
            run.assert_not_called()

    def test_another_interpreter_is_asked_and_a_failure_stays_unknown(self):
        with patch.object(shutil, "which", return_value="other/python3"):
            for answer, expected in (((0, "Python 3.11.8\n", ""), "Python 3.11.8"), ((1, "no", ""), "UNKNOWN"),
                                     (OSError("gone"), "UNKNOWN")):
                with patch.object(process, "run_local", side_effect=[answer]):
                    self.assertEqual(workspace.tool_version("python3", self.repo), expected)


class Contract(unittest.TestCase):
    def test_a_defect_of_an_undeclared_version_is_not_a_finding(self):
        # A real review refused a correct change over a bug of Python 3.11.8. The project ran on 3.15.
        text = c.audit_prompt(dict(tree="t"))
        self.assertIn("a defect seen only on another version is not a finding unless the repo declares support", text)


class Depth(Audit):
    def setUp(self):
        super().setUp()
        self.sync(light_audit=True)
        self.enterContext(patch.object(settings, "MAX_SESSION_AGENT_CALLS", 6))

    def phases(self):
        return [phase for phase, _, _ in self.reviews()]

    def test_small_change_gets_a_light_review(self):
        self.go()
        self.assertEqual(self.phases(), ["light_audit"])
        self.assertEqual(settings.model_options("codex", "economical", phase="light_audit")[0], ("gpt-6.2-sol", "low"))

    def test_light_review_must_be_authorized(self):
        self.sync(light_audit=False)
        self.go()
        self.assertEqual(self.phases(), ["audit"])

    def test_a_refusal_is_reviewed_again_at_the_normal_effort(self):
        self.answers, self.defects = ["yes", "yes\n"], ["answer has no final newline"]
        self.go()
        self.assertEqual(self.phases(), ["light_audit", "audit"])

    def test_an_unusable_light_answer_is_repaired_at_the_normal_effort(self):
        execute, spoiled = engine.execute.side_effect, []

        def broken(agent, prompt, mode, *args, **kwargs):
            result = execute(agent, prompt, mode, *args, **kwargs)
            if kwargs.get("phase") == "light_audit":
                spoiled.append(1)
                return 0, "no verdict", False, {}, True
            return result
        with patch.object(engine, "execute", side_effect=broken) as run:
            c.run(self.repo, "ticket", "write answer")
            phases = [call.kwargs["phase"] for call in run.call_args_list if call.args[2] == "research"]
        self.assertEqual((phases, spoiled), (["plan", "light_audit", "audit"], [1]))

    def test_risk_keeps_the_normal_review(self):
        state = dict(worktree=self.repo, base=self.base)
        policy = dict(self.policy, light_audit=True)
        Path(self.repo, "answer").write_text("yes\n")
        process.git(self.repo, "add", ".")
        self.assertEqual(c.audit_phase(policy, state, "write answer"), "light_audit")
        for change in (dict(complex=True), dict(publish={}), dict(batches=["a", "b"])):
            self.assertEqual(c.audit_phase(dict(policy, **change), state, "write answer"), "audit", change)
        self.assertEqual(c.audit_phase(dict(policy, critical=True), state, "x"), "critical_audit")
        for objective in ("fix the login token", "corriger la sécurité", "refactor the SQL query"):
            self.assertEqual(c.audit_phase(policy, state, objective), "audit", objective)
        for saved in (dict(corrected="Failed checks: x"), dict(audit_refused=dict(tree="t"))):
            self.assertEqual(c.audit_phase(policy, dict(state, **saved), "write answer"), "audit", saved)
        Path(self.repo, "answer").write_text("yes\n" * (c.LIGHT_AUDIT_LINES + 1))
        process.git(self.repo, "add", ".")
        self.assertEqual(c.audit_phase(policy, state, "write answer"), "audit")
        Path(self.repo, "answer").write_bytes(b"\x00\x01")
        process.git(self.repo, "add", ".")
        self.assertEqual(c.audit_phase(policy, state, "write answer"), "audit")

    def test_own_profile_without_this_phase_keeps_its_audit(self):
        phases = {"audit": {"codex": [["mine", ""]]}}
        with patch.dict(settings.PROFILES, mine=dict(phases=phases)):
            self.assertEqual(c.audit_phase(dict(self.policy, light_audit=True, profile="mine"),
                                           dict(worktree=self.repo, base=self.base), "write answer"), "audit")

    def test_invalid_value_is_refused(self):
        with self.assertRaisesRegex(ValueError, "light_audit"):
            validation.freeze(json.dumps(dict(self.policy, light_audit="yes")))


if __name__ == "__main__":
    unittest.main()
