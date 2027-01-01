"""The command line: options, dry run, status, version and messages."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from fixtures import NO_CREDITS
from src import capabilities, cli, engine, process, routing, settings, store


class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.enterContext(patch.dict(os.environ, {"CODEX_HOME": str(self.root / ".codex")}))
        self.enterContext(patch.object(Path, "home", return_value=self.root))

    def test_inventory(self):
        folder = self.root / ".codex"
        folder.mkdir()
        (folder / "config.toml").write_text('[mcp_servers.reader]\ncommand="hidden"\n[plugins.example]\nenabled=false')
        skill = self.root / ".agents/skills/report"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("example")
        needs = {"mcp:reader": {}, "plugin:example": {}, "skill:report": {},
                 "tool:git": {"required": True}, "tool:missing-test": {},
                 "tool:dialog": {"interactive": True}, "tool:forbidden": {"allowed": False}}
        policy = dict(capabilities=dict(codex=needs))
        found = capabilities.manifest(self.root, ["codex"], policy)["codex"]
        self.assertEqual(list(found.values()), ["CONFIGURED", "DISABLED", "INSTALLED",
                                                "AVAILABLE", "MISSING", "INCOMPATIBLE", "DENIED"])
        self.assertNotIn("hidden", json.dumps(found))
        needs["mcp:reader"]["required"] = True
        with self.assertRaises(RuntimeError):
            capabilities.manifest(self.root, ["codex"], policy)
        self.assertEqual(capabilities.inventory(self.root, "claude", {}), {})

    def test_the_version_is_the_latest_one_of_the_changelog(self):
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown), self.assertRaises(SystemExit) as ended:
            cli.main(["--version"])
        root = Path(__file__).resolve().parents[1]
        latest = next(line for line in (root / "CHANGELOG.md").read_text(encoding="utf-8").splitlines() if line.startswith("## [0"))
        self.assertEqual((ended.exception.code, shown.getvalue()), (0, "Orchestrator {}\n".format(cli.VERSION)))
        self.assertIn("[{}]".format(cli.VERSION), latest)
        self.assertIn("| {}.x | Yes |".format(cli.VERSION.rpartition(".")[0]), (root / "SECURITY.md").read_text(encoding="utf-8"))

    def test_dry(self):
        repo = self.root / "example folder"
        subprocess.run(["git", "init", "-q", "-b", "work/demo", str(repo)], check=True)
        process.git(str(repo), "-c", "user.name=Test", "-c", "user.email=t@example.org",
                       "commit", "--allow-empty", "-m", "seed")
        policy = dict(repo=str(repo), branch="work/demo", commands=[[sys.executable, "--version"]],
                      paths=["app.py"])
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(policy)
        def snapshot():
            return {p: p.read_bytes() for p in repo.rglob("*") if p.is_file()}
        before = snapshot()
        args = ["--repo", str(repo), "--branch", "work/demo", "--dry-run"]
        with patch.object(engine, "execute") as execute, patch.object(routing, "preflight") as probe, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(args), 0)
            self.assertEqual(json.loads(out.getvalue())["authentication"], "NOT_RUN")
            execute.assert_not_called()
            probe.assert_not_called()
        self.assertEqual(before, snapshot())
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["--branch", "main", *args[:2], "--dry-run"]), 3)

    def test_native_process_loop(self):
        repo = self.root / "isolated"
        subprocess.run(["git", "init", "-q", "-b", "work/demo", str(repo)], check=True)
        process.git(str(repo), "-c", "user.name=Test", "-c", "user.email=t@example.org",
                   "commit", "--allow-empty", "-m", "seed")
        policy = dict(repo=str(repo), branch="work/demo", paths=["answer"],
                      commands=[[sys.executable, "-c", "assert open('answer').read() == 'yes'"]])
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(policy)
        self.enterContext(patch.object(settings, "HOME", str(self.root)))
        self.enterContext(patch.object(store, "USAGE_DB", str(self.root / "usage.db")))
        self.enterContext(patch.object(routing, "preflight", return_value="ready"))
        self.enterContext(patch.object(engine, "sandbox_starts", return_value=None))
        self.enterContext(patch.object(routing.quota_sources, "read_codex", return_value=("account", [NO_CREDITS], ())))
        def fixture(agent, prompt, mode, *_):
            if mode == "research":
                from src.validation import AUDIT_AREAS
                result = "Write answer"
                if prompt.startswith("Read-only technical audit"):
                    result = json.dumps(dict(tree=json.loads(prompt.split("\n", 1)[1])["tree"],
                        status="PASS", findings="", evidence={k: "answer test confirms " + k for k in AUDIT_AREAS}))
                payload = json.dumps(dict(type="item.completed", item=dict(type="agent_message", text=result)))
                code = f"print({payload!r});print('{{\"type\":\"turn.completed\"}}')"
            else:
                code = ("open('answer','w').write('yes');"
                        """print('{"type":"result","subtype":"success","session_id":"fixture","result":"ok"}')""")
            return [sys.executable, "-c", code, "--", prompt]
        args = ["--repo", str(repo), "--branch", "work/demo", "--prompt", "write answer"]
        with patch.object(engine, "cli_command", side_effect=fixture) as calls, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(args), 0)
            last = json.loads(out.getvalue().splitlines()[-1])
            self.assertEqual(last["status"]["delivery"], "STAGED")
            self.assertEqual(cli.main(["--status", last["task"]]), 0)
            self.assertEqual(cli.main([*args, "--resume", last["task"]]), 0)
            self.assertEqual(calls.call_count, 3)
            self.assertEqual((repo / "answer").read_text(), "yes")
