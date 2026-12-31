"""Prompt-only CLI runs with simulated providers, real Git and project checks."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_routing import NO_CREDITS
from src import cli, controller, engine, process, routing, settings, store, validation


class ProjectTests(unittest.TestCase):
    def test_python(self):
        self.project("value.py", "answer = 42", [sys.executable, "-B", "-c",
                     "import value; assert value.answer == 42"], "Add authentication constant 42")

    @unittest.skipUnless(shutil.which("node"), "JavaScript fixture requires Node")
    def test_javascript(self):
        self.project("value.js", "module.exports = 42", ["node", "-e",
                     "require('assert').strictEqual(require('./value.js'), 42)"], "Export 42")

    def test_python_bounded(self):
        self.project("value.py", "answer = 42", [sys.executable, "-B", "-c",
                     "import value; assert value.answer == 42"], "Add authentication constant 42", bounded=True)

    @unittest.skipUnless(shutil.which("node"), "JavaScript fixture requires Node")
    def test_javascript_bounded(self):
        self.project("value.js", "module.exports = 42", ["node", "-e",
                     "require('assert').strictEqual(require('./value.js'), 42)"], "Export 42", bounded=True)

    def test_unknown_stack(self):
        self.project("value.xyzzy", "answer: 42", ["git", "grep", "--cached", "^answer: 42$"],
                     "Set the answer to 42")

    def project(self, target, content, command, objective, bounded=False):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        repo = str(home / "project")
        branch = "work/example"
        subprocess.run(["git", "init", "-q", "-b", branch, repo], check=True)
        Path(repo, "AGENTS.md").write_text("Mandatory convention")
        Path(repo, "python.md").write_text("Python convention")
        Path(repo, "js.md").write_text("JavaScript convention")
        process.git(repo, "add", ".")
        process.git(repo, "-c", "user.name=Test", "-c", "user.email=t@example.org",
                   "-c", "commit.gpgsign=false", "commit", "-qm", "seed")
        policy = dict(repo=repo, branch=branch, paths=[target], commands=[command], skills="auto",
                      scoped_rules={"*.py": "python.md", "*.js": "js.md"},
                      checks=[dict(name="optional", stage="before", required=False,
                                   argv=["missing-project-tool-123"])])
        if bounded:
            policy["criteria"] = ["Export the constant 42 and satisfy the approved assertion"]
        self.enterContext(patch.dict(os.environ, ORCHESTRATOR_POLICY=json.dumps(policy)))
        self.enterContext(patch.object(settings, "HOME", str(home)))
        self.enterContext(patch.object(store, "USAGE_DB", str(home / "usage.db")))
        self.enterContext(patch.object(routing, "preflight", return_value="ready"))
        self.enterContext(patch.object(routing.quota_sources, "read_codex", return_value=("account", [NO_CREDITS], ())))

        def provider(agent, prompt, mode, cwd, *args, **kwargs):
            if kwargs.get("reserve"):
                store.reserve_agent_calls(kwargs.get("task_id") or args[2], [agent])
            result = "Implement the requested constant"
            if mode == "implement":
                self.assertNotEqual(cwd, repo)
                Path(cwd, target).write_text(content + "\n", newline="\n")
            elif prompt.startswith("Read-only technical audit"):
                evidence = json.loads(prompt.split("\n", 1)[1])
                self.assertEqual([(t["argv"], t["exit_code"]) for t in evidence["tests"]], [(command, 0)])
                if "authentication" in objective:
                    self.assertIn("Security of this change", evidence["advisory"])
                else:
                    self.assertNotIn("advisory", evidence)
                result = json.dumps(dict(tree=evidence["tree"], status="PASS", findings="",
                    evidence={area: target + " checked for " + area for area in validation.AUDIT_AREAS}))
            return 0, result, False, {}, True

        with patch.object(engine, "execute", side_effect=provider) as calls, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["--prompt", objective]), 0)
        state = json.loads(out.getvalue().splitlines()[-1])["status"]
        self.assertEqual([call.args[0] for call in calls.call_args_list],
                         ["claude", "codex"] if bounded else ["codex", "claude", "codex"])
        for call in calls.call_args_list[:1 if bounded else 2]:
            prompt = call.args[1]
            self.assertEqual("Mandatory convention" in prompt, call.args[0] != "codex")  # Codex loads the root rules.
            self.assertEqual("Python convention" in prompt, target.endswith(".py"))
            self.assertEqual("JavaScript convention" in prompt, target.endswith(".js"))
        if "authentication" in objective:
            self.assertIn("security", [card["name"] for card in state["review_skills"]["selected"]])
        self.assertEqual(state["checks"][0]["status"], "NOT_RUN")
        self.assertEqual(state["delivery"], "STAGED")
        self.assertEqual(process.git(repo, "branch", "--show-current").strip(), branch)
        self.assertEqual(process.git(repo, "show", ":" + target).strip(), content)

    def test_two_prompts_with_one_approved_repository_profile(self):
        import test_controller as fixture

        case = fixture.ControllerTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.policy["paths"].append("other.txt")
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(case.policy)
        provider = engine.execute.side_effect

        def second(agent, prompt, mode, cwd, *args, **kwargs):
            if mode != "implement":
                code, text, *rest = provider(agent, prompt, mode, cwd, *args, **kwargs)
                return code, text.replace("answer checked", "other.txt checked"), *rest
            self.assertIn("Add the second file", prompt)
            fixture.record_launch(agent, args, kwargs)
            Path(cwd, "other.txt").write_text("second", encoding="utf-8")
            return 0, "done", False, {}, True

        first = controller.run(case.repo, "first", "Create the answer")
        with patch.object(engine, "execute", side_effect=second):
            result = controller.run(case.repo, "second", "Add the second file")
        self.assertNotEqual(first["sha"], result["sha"])
        self.assertTrue(validation.audit_passed(result))
        self.assertEqual(Path(case.repo, "answer").read_text(), "yes")
        self.assertEqual(Path(case.repo, "other.txt").read_text(), "second")
