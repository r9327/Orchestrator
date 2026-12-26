import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src import capabilities, validation


class ContextTests(unittest.TestCase):
    def test_shared_ancestors_and_alias_rules_read_once(self):
        with tempfile.TemporaryDirectory() as repo:
            root = Path(repo).resolve()
            (root / "src").mkdir()
            (root / "AGENTS.md").write_bytes(b"mandatory\r\nexact")
            (root / "src/AGENTS.md").write_text("local")
            policy = json.dumps(dict(paths=[f"src/file{i}.foo" for i in range(100)],
                                     rules=["./AGENTS.md", "src/../AGENTS.md"]))
            reads, probes = [], []
            read, is_file = Path.read_bytes, Path.is_file

            def observed_read(path):
                reads.append(path)
                return read(path)

            def observed_probe(path):
                probes.append(path)
                return is_file(path)

            with patch.object(Path, "read_bytes", observed_read), patch.object(Path, "is_file", observed_probe):
                text = validation.context(repo, policy, "base")
            self.assertEqual(len(reads), 2)
            self.assertEqual(len(probes), 2)
            self.assertEqual(text.count("mandatory\r\nexact"), 1)
            self.assertIn("local", text)
            (root / "AGENTS.md").write_bytes(b"changed")
            self.assertIn("changed", validation.context(repo, policy, "base"))
            self.assertNotIn("mandatory", validation.context(repo, policy, "base"))

    def test_skill_inventory_ignores_unrelated_settings(self):
        with tempfile.TemporaryDirectory() as repo:
            root = Path(repo)
            skill = root / ".agents/skills/report"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("guide")
            with patch.object(Path, "home", return_value=root), \
                    patch.object(capabilities, "read_config", side_effect=AssertionError):
                self.assertEqual(capabilities.inventory(root, "codex", {"skill:report": {}}),
                                 {"skill:report": "INSTALLED"})

    def test_claude_mcp_inventory_does_not_read_plugin_settings(self):
        with tempfile.TemporaryDirectory() as repo:
            root = Path(repo)
            (root / ".mcp.json").write_text('{"mcpServers":{"reader":{"command":"hidden"}}}')
            original = capabilities.read_config
            seen = []

            def read(path):
                seen.append(path)
                return original(path)

            with patch.object(Path, "home", return_value=root), patch.object(capabilities, "read_config", read):
                self.assertEqual(capabilities.inventory(root, "claude", {"mcp:reader": {}}),
                                 {"mcp:reader": "CONFIGURED"})
            self.assertEqual([p.name for p in seen], [".claude.json", ".mcp.json"])

    def test_planning_policy_rejects_ambiguous_contracts(self):
        for criteria in ([], "accept", [""], [None], ["ok", " "]):
            with self.subTest(criteria=criteria), self.assertRaises(ValueError):
                validation.freeze(json.dumps(dict(criteria=criteria)))
        for planning in (None, "short", False):
            with self.subTest(planning=planning), self.assertRaises(ValueError):
                validation.freeze(json.dumps(dict(planning=planning)))
        self.assertEqual(validation.freeze(json.dumps(dict(criteria=["Exact outcome"], planning="auto"))), [])
