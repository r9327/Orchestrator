"""Exercise the actual executable path."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from src import cli_events, process, settings


class EntryTests(unittest.TestCase):
    def test_require_complete_cli_output(self):
        for agent in ("claude", "codex"):
            for payload in ("", "not-json", "{}"):
                self.assertNotEqual(cli_events.agent_exit_status(agent, 0, cli_events.json_events(payload)), 0)

    def test_the_command_refuses_a_paid_environment_before_any_call(self):
        """The real program, from its own folder: the start of the launcher."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            repo = str(root / "repo")
            subprocess.run(["git", "init", "-q", "-b", "work/demo", repo], check=True)
            process.git(repo, "-c", "user.name=Test", "-c", "user.email=t@example.org",
                        "commit", "--allow-empty", "-m", "seed")
            policy = dict(repo=repo, branch="work/demo", paths=["answer"], commit=True, commands=[[sys.executable, "--version"]])
            env = dict({name: value for name, value in os.environ.items() if name not in settings.BILLING}, HOME=str(root), USERPROFILE=str(root),
                       XDG_DATA_HOME=tmp, XDG_CONFIG_HOME=tmp, ANTHROPIC_API_KEY="fixture", ORCHESTRATOR_POLICY=json.dumps(policy))
            ran = subprocess.run([sys.executable, "-m", "src.cli", "--prompt", "Write answer", "--repo", repo], env=env,
                                 capture_output=True, text=True, timeout=60)
        self.assertEqual(ran.returncode, 3, ran.stderr)
        self.assertIn("outside the subscription: paid access in the environment (ANTHROPIC_API_KEY)", ran.stderr)

    def test_catalog_cache(self):
        from src import capabilities
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "settings.json")
            path.write_text('{"mcpServers":{"reader":{"command":"private-value"}}}')
            cached = capabilities.read_config(path)
            self.assertTrue(cached["mcpServers"]["reader"])
            self.assertNotIn("private-value", str(cached))
            self.assertIs(cached, capabilities.read_config(path))
            path.write_text('{"mcpServers":{"reader":{"enabled":false}}}')
            self.assertFalse(capabilities.read_config(path)["mcpServers"]["reader"])
