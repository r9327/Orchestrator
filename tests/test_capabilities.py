"""The declared tools of each agent."""
from pathlib import Path
from unittest.mock import patch

from fixtures import WorkflowCase
from src import capabilities, controller as c, engine, process


class Capabilities(WorkflowCase):
    """The selected agent must have its required capabilities, not only a configured name."""

    def setUp(self):
        super().setUp()
        self.agents = []
        self.present = {"tool": True}
        execute = engine.execute.side_effect
        def record(agent, prompt, mode, cwd, *args, **kwargs):
            self.agents.append((agent, "audit" if "technical audit" in prompt else mode))
            result = execute(agent, prompt, mode, cwd, *args, **kwargs)
            self.after(agent, mode)
            return result
        self.after = lambda agent, mode: None
        self.enterContext(patch.object(engine, "execute", side_effect=record))
        which = capabilities.shutil.which
        self.enterContext(patch.object(capabilities.shutil, "which", side_effect=lambda name, *a, **k: (
            "/tool" if self.present["tool"] else None) if name == "lot2-tool" else which(name, *a, **k)))

    def need(self, agent, name="tool:lot2-tool", **extra):
        self.sync(capabilities={agent: {name: {"required": True}}}, **extra)

    def test_agent_without_the_capability_gets_no_role(self):
        self.present["tool"] = False
        self.need("codex")
        with self.assertRaisesRegex(c.Blocked, "codex tool:lot2-tool"):
            self.go()
        self.assertEqual(self.agents, [])

    def test_configured_name_is_not_enough(self):
        Path(self.repo, ".mcp.json").write_text('{"mcpServers": {"reader": {"command": "x"}}}')
        process.git(self.repo, "add", ".")
        process.git(self.repo, "commit", "-m", "configure")
        self.need("claude", "mcp:reader")
        with self.assertRaisesRegex(c.Blocked, "claude mcp:reader"):
            self.go()
        self.assertEqual(self.agents, [])

    def test_loss_before_the_audit_keeps_the_lot_then_resumes(self):
        self.need("codex")
        self.after = lambda agent, mode: self.present.update(tool=mode != "implement")
        with self.assertRaisesRegex(c.Blocked, "Independent review required; .*codex tool:lot2-tool"):
            self.go()
        self.assertEqual(self.agents, [("codex", "research"), ("claude", "implement")])
        self.present["tool"] = True
        self.assertEqual(self.go()["audit"]["reviewer"], "codex")
        self.assertEqual(self.agents[2:], [("codex", "audit")])
