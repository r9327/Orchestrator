"""Each fact reaches a provider once, and an unchanged Git object is read once."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from src import controller as c, validation
import test_audit_cost

b = c.bridge


class Review(test_audit_cost.Audit):
    def test_the_review_holds_only_what_it_needs(self):
        self.go()
        [(_, prompt, evidence)] = self.reviews()
        self.assertEqual(set(evidence), {"tree", "criteria", "tests", "diff"})
        self.assertEqual([set(test) for test in evidence["tests"]], [{"argv", "exit_code", "version"}])
        for absent in ("unread", "checks_before_work", "sources holds"):
            self.assertNotIn(absent, prompt.split("\n", 1)[0])

    def test_only_files_without_text_are_left_to_read(self):
        self.add(big_py="answer " * 3000, small_py="answer")
        self.go()
        [(_, prompt, evidence)] = self.reviews()
        self.assertEqual((list(evidence["sources"]), evidence["unread"]), (["small.py"], ["big.py"]))
        self.assertIn("unread", prompt.split("\n", 1)[0])

    def test_accents_are_not_escaped(self):
        self.assertIn("arrondir à l'unité", c.audit_prompt(dict(tree="t", criteria="arrondir à l'unité")))

    def test_the_contract_is_short(self):
        # The contract is sent with each review. It took 1927 characters before.
        contract = c.audit_prompt(dict(tree="t" * 40, diff="", sources={"a": "b"})).split("\n", 1)[0]
        self.assertLess(len(contract), 1700)


class Context(test_audit_cost.Audit):
    def developer(self):
        return next(call.args[1] for call in b.execute.call_args_list if call.args[2] == "implement")

    def test_the_developer_gets_each_fact_once(self):
        self.sync(criteria=["write answer"])
        self.go()
        prompt = self.developer()
        self.assertEqual([prompt.count(text) for text in ("write answer", "exact test rule", self.base)], [1, 1, 0])

    def test_other_criteria_are_kept(self):
        self.sync(criteria=["une seule ligne écrite"])
        self.go()
        self.assertIn("une seule ligne écrite", self.developer())

    def test_rules_loaded_by_the_cli_are_not_sent_again(self):
        self.add(src__AGENTS_md="near rule")
        def text(agent):
            return validation.context(self.repo, json.dumps(dict(paths=["src/a.py"])), agent=agent)
        self.assertIn("exact test rule", text("claude"))
        self.assertNotIn("exact test rule", text("codex"))
        self.assertIn("near rule", text("codex"))
        self.add(CLAUDE_md="Voir aussi\n@AGENTS.md\n")
        self.assertNotIn("exact test rule", text("claude"))
        self.add(AGENTS_md="long rule " * 4000)  # Codex cuts a longer file.
        self.assertIn("long rule", text("codex"))

    def test_the_planner_still_gets_the_rules_that_the_developer_loads(self):
        b.progress("ticket", identity="i")
        c.plan("ticket", dict(lead="claude", worker="codex", mode="pair"), "write answer")(self.repo, [])
        [call] = b.execute.call_args_list
        self.assertEqual((call.args[0], call.args[1].count("exact test rule")), ("claude", 1))


class Criteria(test_audit_cost.Audit):
    def test_a_short_criterion_is_not_lost_inside_another_word(self):
        policy = json.dumps(dict(self.policy, criteria=["no", "Exact line"]))
        text = validation.context(self.repo, policy, objective="Write notes\nExact line")
        self.assertIn('Acceptance criteria ["no"]', text)
        self.assertEqual(validation.other_criteria(dict(criteria=None), "x"), [])

    def test_the_audit_contract_still_refuses_unproven_claims(self):
        self.assertIn("Reject unproven claims.", c.audit_prompt(dict(tree="t", criteria="x")))


class Counters(unittest.TestCase):
    def test_a_malformed_nested_counter_keeps_the_flat_one(self):
        self.assertEqual(b.normalized_usage(dict(cached_input_tokens=5, cache=dict(read="x", write=7))),
                         dict(cached_input_tokens=5, cache_write_tokens=7))
        self.assertEqual(b.normalized_usage(dict(cached_input_tokens=5, cache=dict(read=9))), dict(cached_input_tokens=9))


class Git(test_audit_cost.Audit):
    def commands(self):
        with patch.object(b, "run_local", wraps=b.run_local) as run:
            self.go()
        return [call.args[0][3:] for call in run.call_args_list if call.args[0][0] == "git"]

    def test_an_unchanged_object_is_read_once(self):
        self.sync(criteria=["write answer"])
        commands = self.commands()
        # Once in the worktree, once in the checkout that receives the change.
        self.assertEqual(sum(args[:3] == ["diff", "--no-renames", "--name-only"] for args in commands), 2)
        # One tree for each new state: after the edit, seen clean in the worktree, then in the checkout.
        self.assertEqual(sum(args[0] == "write-tree" for args in commands), 3)
        self.assertLessEqual(len(commands), 38)

    def test_every_observation_still_reads_the_checkout(self):
        self.go()
        state = b.progress("ticket")
        Path(self.repo, "answer").write_text("changed")
        self.assertIsNone(b.staged_tree(b.git, self.repo, "work/demo")[1])
        b.git(self.repo, "add", "answer")
        self.assertNotEqual(b.staged_tree(b.git, self.repo, "work/demo")[1], state["tree"])


if __name__ == "__main__":
    unittest.main()
