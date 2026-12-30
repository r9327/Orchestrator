"""Each fact reaches a provider once, and an unchanged Git object is read once."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from src import cli_events, controller as c, engine, process, settings, store, validation, workspace
import test_audit_cost


class Review(test_audit_cost.Audit):
    def test_the_review_holds_only_what_it_needs(self):
        self.go()
        [(_, prompt, evidence)] = self.reviews()
        self.assertEqual(set(evidence), {"tree", "criteria", "tests", "diff", "whole_files"})
        self.assertEqual([set(test) for test in evidence["tests"]], [{"argv", "exit_code", "version"}])
        for absent in ("unread", "checks_before_work", "sources holds"):
            self.assertNotIn(absent, prompt.split("\n", 1)[0])

    def test_only_files_without_text_are_left_to_read(self):
        self.add(big_py="answer " * 3000, small_py="answer")
        self.go()
        [(_, prompt, evidence)] = self.reviews()
        self.assertEqual((list(evidence["sources"]), evidence["unread"]), (["small.py"], ["big.py"]))
        self.assertIn("unread", prompt.split("\n", 1)[0])

    def test_the_reviewer_knows_whether_the_diff_is_complete(self):
        said = "The diff shows the changed files whole"
        self.assertIn(said, c.audit_prompt(dict(tree="t", diff="d", whole_files=True)))
        self.assertNotIn(said, c.audit_prompt(dict(tree="t", diff="d")))

    def test_a_diff_without_the_text_of_a_file_is_not_called_complete(self):
        def whole():
            process.git(self.repo, "add", "-A")
            tree = process.git(self.repo, "write-tree").strip()
            files = workspace.changed_files(self.repo, self.base, tree)
            return c.change_evidence(self.repo, self.base, tree, files, self.policy, "codex").get("whole_files")
        Path(self.repo, "answer").write_text("text")
        self.assertTrue(whole())
        Path(self.repo, "logo.png").write_bytes(b"\0\1")
        self.assertIsNone(whole())

    def test_the_diff_is_the_one_of_the_validated_tree(self):
        Path(self.repo, "answer").write_text("validated")
        process.git(self.repo, "add", "answer")
        tree = process.git(self.repo, "write-tree").strip()
        Path(self.repo, "answer").write_text("later")
        process.git(self.repo, "add", "answer")
        diff = c.change_evidence(self.repo, self.base, tree, ["answer"], self.policy, "codex")["diff"]
        self.assertIn("+validated", diff)
        self.assertNotIn("later", diff)

    def test_accents_are_not_escaped(self):
        self.assertIn("arrondir à l'unité", c.audit_prompt(dict(tree="t", criteria="arrondir à l'unité")))

    def test_the_contract_is_short(self):
        # The contract is sent with each review. It took 1927 characters before.
        contract = c.audit_prompt(dict(tree="t" * 40, diff="", sources={"a": "b"})).split("\n", 1)[0]
        self.assertLess(len(contract), 1700)


class Context(test_audit_cost.Audit):
    def developer(self):
        return next(call.args[1] for call in engine.execute.call_args_list if call.args[2] == "implement")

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
            return validation.context(self.repo, dict(paths=["src/a.py"]), agent=agent)
        self.assertIn("exact test rule", text("claude"))
        self.assertNotIn("exact test rule", text("codex"))
        self.assertIn("near rule", text("codex"))
        # An import can be an example, or a link to a private file: it does not prove what Claude loads.
        self.add(CLAUDE_md="```\n@AGENTS.md\n```\n")
        self.assertIn("exact test rule", text("claude"))
        Path(self.repo, "AGENTS.override.md").write_text("other rule")  # Codex reads it instead of AGENTS.md.
        self.assertIn("other rule", text("codex"))
        Path(self.repo, "AGENTS.override.md").unlink()
        self.add(AGENTS_md="long rule " * 4000)  # 40 KB: the default limit of Codex would cut it.
        self.assertNotIn("long rule", text("codex"))
        self.add(AGENTS_md="long rule " * 110000)  # Over the limit set for the call.
        self.assertIn("long rule", text("codex"))

    def test_the_rules_are_sent_when_the_arguments_of_codex_do_not_set_the_limit(self):
        self.assertEqual(validation.preloaded(self.repo, "codex"), {"AGENTS.md"})
        custom = dict(settings.AGENTS["codex"], args=dict(settings.AGENTS["codex"]["args"], research=["exec", "--json"]))
        with patch.dict(settings.AGENTS, codex=custom):
            self.assertEqual(validation.preloaded(self.repo, "codex"), set())

    def test_the_rules_are_sent_when_codex_ignores_the_ones_of_a_project(self):
        """Codex gives no rule of a project marked untrusted, and does not say it."""
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()  # A long name: TEMP can be a short one.
        with patch.dict(os.environ, CODEX_HOME=str(home)):
            tree = str(home / "tree")
            process.git(self.repo, "worktree", "add", tree)
            Path(tree, "sub").mkdir()

            def ignored(path, folder, level="untrusted"):
                Path(home, "config.toml").write_text("[projects.%s]\ntrust_level = '%s'\n" % (json.dumps(str(path)), level))
                sent = "exact test rule" in validation.with_rules("task", folder, "codex")
                self.assertTrue(validation.with_rules("task", folder, "codex").endswith("task"))
                self.assertEqual(validation.with_rules("task", folder, "claude"), "task")
                self.assertEqual(sent, validation.untrusted(folder))
                return sent
            # What the real Codex 0.179.0 did in each case, against a local listener.
            for path, folder, expected in ((self.repo, self.repo, True), (self.repo, tree, True), (tree, tree, True),
                                           (self.repo.upper() if os.name == "nt" else self.repo, tree, True),
                                           (self.repo, os.path.join(tree, "sub"), True),
                                           (os.path.join(tree, "sub"), os.path.join(tree, "sub"), True),
                                           (tree, os.path.join(tree, "sub"), False), (home, tree, False), (home / "other", tree, False)):
                self.assertEqual(ignored(path, folder), expected, (path, folder))
            Path(home, "AGENTS.md").write_text("exact test rule")
            Path(home, ".claude").mkdir()
            Path(home, ".claude/CLAUDE.md").write_text("personal rule")
            self.assertTrue(ignored(home, home))  # A consultation can run outside any repository.
            self.assertNotIn("personal rule", validation.with_rules("task", home, "codex"))
            self.assertFalse(ignored(self.repo, self.repo, "trusted"))
            self.assertEqual(validation.preloaded(self.repo, "codex"), {"AGENTS.md"})
            ignored(self.repo, self.repo)
            self.assertEqual(validation.preloaded(tree, "codex"), set())

    def test_a_direct_call_to_codex_gets_the_rules_that_it_would_ignore(self):
        from src import agent_orchestrator
        ids = dict(cwd=self.repo, task="What is this?", task_id="direct", session_id="chat")
        with patch.object(validation, "untrusted", return_value=True), patch.object(settings, "HOME", os.path.realpath(self.repo)), patch.object(
                settings, "available_agents", return_value=settings.AGENTS), patch.object(engine, "launch_refusal", return_value=None), patch.object(
                engine, "execute", return_value=(0, "done", False, {}, True)) as execute:
            agent_orchestrator.call_tool("delegate_agent", dict(ids, agent="codex", mode="research"))
            agent_orchestrator.call_tool("consult_agents", dict(ids, agents=["codex", "claude"]))
            sent = [(call.args[0], "exact test rule" in call.args[1]) for call in execute.call_args_list]
            self.assertEqual(sorted(sent), [("claude", False), ("codex", True), ("codex", True)])
            Path(self.repo, "AGENTS.md").write_bytes(b"r\xe8gle")  # Not UTF-8: Codex alone is not asked, and nothing is reserved for it.
            for failure in ({}, dict(side_effect=subprocess.TimeoutExpired("git", 30))):
                execute.reset_mock()
                with patch.object(workspace, "ignored_files", **failure or dict(wraps=workspace.ignored_files)):
                    report = agent_orchestrator.call_tool("consult_agents", dict(ids, task_id="other%d" % len(failure), agents=["codex", "claude"]))
                self.assertEqual([call.args[0] for call in execute.call_args_list], ["claude"])
                self.assertIn("rules could not be read", report["content"][0]["text"])
                self.assertIn("1/4", agent_orchestrator.session_budget_line("other%d" % len(failure)))

    def test_the_planner_still_gets_the_rules_that_the_developer_loads(self):
        store.progress("ticket", identity="i")
        c.plan("ticket", dict(lead="claude", worker="codex", mode="pair"), "write answer")(self.repo, [])
        [call] = engine.execute.call_args_list
        self.assertEqual((call.args[0], call.args[1].count("exact test rule")), ("claude", 1))


class Criteria(test_audit_cost.Audit):
    def test_a_short_criterion_is_not_lost_inside_another_word(self):
        policy = json.dumps(dict(self.policy, criteria=["no", "Exact line"]))
        text = validation.context(self.repo, json.loads(policy), objective="Write notes\nExact line")
        self.assertIn('Acceptance criteria ["no"]', text)
        self.assertEqual(validation.other_criteria(dict(criteria=None), "x"), [])

    def test_a_finding_that_quotes_a_criterion_does_not_remove_it(self):
        with patch.object(engine, "implement", return_value=("", True)) as implement, \
                patch.object(store, "progress", return_value=dict(tree="new")):
            c.develop(self.repo, "ticket", self.policy, dict(feedback="Audit", findings="Broken:\nExact line\nFix it"), dict(
                worker="claude", lead="codex", mode="pair", phases=dict(implement="correction")), "Write notes", "", False)
        prompt = implement.call_args.args[1]
        self.assertIn("Exact line", prompt)
        self.assertEqual(validation.other_criteria(dict(criteria=["Exact line"]), prompt), ["Exact line"])

    def test_the_audit_contract_still_refuses_unproven_claims(self):
        self.assertIn("Reject unproven claims.", c.audit_prompt(dict(tree="t", criteria="x")))


class Counters(unittest.TestCase):
    def test_a_malformed_nested_counter_keeps_the_flat_one(self):
        self.assertEqual(cli_events.normalized_usage(dict(cached_input_tokens=5, cache=dict(read="x", write=7))),
                         dict(cached_input_tokens=5, cache_write_tokens=7))
        self.assertEqual(cli_events.normalized_usage(dict(cached_input_tokens=5, cache=dict(read=9))), dict(cached_input_tokens=9))


class Git(test_audit_cost.Audit):
    def commands(self):
        with patch.object(process, "run_local", wraps=process.run_local) as run:
            self.go()
        return [call.args[0][call.args[0].index("-C") + 2:] for call in run.call_args_list if call.args[0][0] == "git"]

    def test_an_unchanged_object_is_read_once(self):
        self.sync(criteria=["write answer"])
        commands = self.commands()
        # The objects are the same in the worktree and in the checkout that receives the change.
        self.assertEqual(sum(args[:3] == ["diff", "--raw", "--no-abbrev"] for args in commands), 1)
        # Three of them read the marks that would hide an edit from the reviewer, once for each new index.
        # Two others make Git read the content of every file at the capture, instead of trusting its size and date.
        self.assertLessEqual(len(commands), 34)

    def test_a_checkout_holds_a_tree_only_when_index_and_folder_are_exactly_this_tree(self):
        git = process.git
        for name in ("changed", "removed", "script"):
            Path(self.repo, name).write_text("old\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "files")
        Path(self.repo, "changed").write_text("new\n")
        Path(self.repo, "added").write_text("new\n")
        git(self.repo, "rm", "-q", "removed")
        git(self.repo, "add", "-A")
        git(self.repo, "update-index", "--chmod=+x", "script")
        tree, seen = git(self.repo, "write-tree").strip(), lambda: workspace.observe(git, self.repo, "work/demo")
        git(self.repo, "checkout-index", "-f", "script")
        def holds(expected):
            return seen().holds(seen().head, expected)
        self.assertTrue(holds(tree))
        self.assertFalse(seen().holds(seen().head, seen().head))
        for undo, *change in (
                (["update-index", "--chmod=+x", "script"], "update-index", "--chmod=-x", "script"),  # Same bytes.
                (["add", "added"], "rm", "-q", "--cached", "added"),
                (["rm", "-q", "--cached", "removed"], "reset", "-q", "--", "removed")):
            git(self.repo, *change)
            self.assertFalse(holds(tree), change)
            git(self.repo, *undo)
            self.assertTrue(holds(tree), undo)
        for name in ("changed", "other"):  # Not staged, then unknown to Git.
            Path(self.repo, name).write_text("later")
            self.assertFalse(holds(tree))
            Path(self.repo, name).write_text("new\n") if name == "changed" else Path(self.repo, name).unlink()
        git(self.repo, "commit", "-qm", "delivered")
        self.assertTrue(holds(tree))


if __name__ == "__main__":
    unittest.main()
