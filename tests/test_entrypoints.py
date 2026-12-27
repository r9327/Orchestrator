"""Exercise the actual executable paths, including the plugin import context."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from src import agent_orchestrator as bridge


class EntryTests(unittest.TestCase):
    def test_require_complete_cli_output(self):
        for agent in ("claude", "codex"):
            for payload in ("", "not-json", "{}"):
                self.assertNotEqual(bridge.agent_exit_status(agent, 0, bridge.json_events(payload)), 0)

    def test_implementation_entrypoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            repo = str(root / "repo")
            subprocess.run(["git", "init", "-q", "-b", "work/demo", repo], check=True)
            bridge.git(repo, "-c", "user.name=Test", "-c", "user.email=t@example.org",
                       "commit", "--allow-empty", "-m", "seed")
            commands = [[sys.executable, "--version"]]
            policy = dict(repo=repo, branch="work/demo", commands=commands)
            env = dict(os.environ, HOME=str(root), USERPROFILE=str(root), XDG_DATA_HOME=tmp,
                       XDG_CONFIG_HOME=tmp, ANTHROPIC_API_KEY="fixture",
                       ORCHESTRATOR_POLICY=json.dumps(policy))
            for i, script in enumerate(("scripts/codex_plugin_mcp.py", "src/agent_orchestrator.py")):
                args = dict(agent="claude", task="check", mode="implement", task_id=f"task{i}",
                            session_id="test", cwd=repo, acceptance_commands=commands)
                request = dict(jsonrpc="2.0", id=1, method="tools/call",
                               params=dict(name="delegate_agent", arguments=args))
                with subprocess.Popen([sys.executable, script], env=env, stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, text=True) as process:
                    process.stdin.write(json.dumps(request) + "\n")
                    process.stdin.flush()
                    response = json.loads(process.stdout.readline())["result"]
                    process.stdin.close()
                    process.wait(timeout=10)
                self.assertTrue(response["isError"])
                self.assertIn("Subscription preflight: billing", response["content"][0]["text"])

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
