"""The rules of a project that an agent receives, and those that are never read."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fixtures import seed_repository
from src import capabilities, process, validation, workspace


class ContextTests(unittest.TestCase):
    def test_shared_ancestors_and_alias_rules_read_once(self):
        with tempfile.TemporaryDirectory() as repo:
            root = Path(repo).resolve()
            process.git(repo, "init", "-q")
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
                text = validation.context(repo, json.loads(policy))
            self.assertEqual(len(reads), 2)
            self.assertLessEqual(len(probes), 2 * 6)  # Once for each folder, not for each of the 100 files.
            self.assertEqual(text.count("mandatory\r\nexact"), 1)
            self.assertIn("local", text)
            (root / "AGENTS.md").write_bytes(b"changed")
            self.assertIn("changed", validation.context(repo, json.loads(policy)))
            self.assertNotIn("mandatory", validation.context(repo, json.loads(policy)))

    def rules(self, files, paths=("src/a.py",), links=(), declared=(), raw=()):
        """The text that an agent gets for a project made of these files."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve() / "project"
            for name, text in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
            for name in raw:
                (root / name).write_bytes(raw[name])
            for name, target in links:
                (root / name).symlink_to(target)
            process.git(str(root), "init", "-q")
            process.git(str(root), "add", ".")
            return validation.context(str(root), dict(paths=list(paths), rules=list(declared)))

    def test_rules_of_both_agents_reach_the_agent(self):
        text = self.rules({"AGENTS.md": "root rule", "CLAUDE.md": "claude rule", "src/CLAUDE.md": "near rule",
                           "docs/CLAUDE.md": "other rule"})
        for rule in ("root rule", "claude rule", "near rule"):
            self.assertEqual(text.count(rule), 1, rule)
        self.assertNotIn("other rule", text)
        self.assertIn("deep rule", self.rules({"src/deep/CLAUDE.md": "deep rule"}, ["src/"]))

    def test_an_override_replaces_the_rules_beside_it(self):
        text = self.rules({"AGENTS.md": "usual rule", "AGENTS.override.md": "special rule", "src/AGENTS.md": "near rule"})
        self.assertNotIn("usual rule", text)
        self.assertIn("special rule", text)
        self.assertIn("near rule", text)

    def test_the_same_text_is_sent_once(self):
        self.assertEqual(self.rules({"AGENTS.md": "one rule", "CLAUDE.md": "one rule"}).count("one rule"), 1)

    def test_imports_are_followed_inside_the_project_only(self):
        text = self.rules({"CLAUDE.md": "See @docs/style.md, `@docs/example.md`, @~/private.md and @../out.md\n"
                                        "```\n@docs/fenced.md\n```\nAsk @someone about @missing.md\n",
                           "docs/style.md": "style rule @more.md", "docs/more.md": "more rule @style.md",
                           "docs/example.md": "example", "docs/fenced.md": "fenced"})
        self.assertEqual([text.count(rule) for rule in ("style rule", "more rule")], [1, 1])
        self.assertNotIn("docs/example.md\n", text)
        [unread] = [line for line in text.splitlines() if line.startswith("Rule imports that were not read")]
        for name in ("~/private.md", "../out.md", "missing.md"):
            self.assertIn(name, unread)
        self.assertNotIn("someone", unread)

    def test_a_link_is_named_and_never_followed(self):
        with tempfile.TemporaryDirectory() as folder:
            secret = Path(folder, "secret.md")
            secret.write_text("private text")
            try:
                text = self.rules({"CLAUDE.md": "@notes.md"}, links=[("notes.md", secret), ("AGENTS.md", secret)])
            except OSError:
                self.skipTest("This account cannot create links")
        self.assertNotIn("private text", text)
        self.assertIn("notes.md", text)

    def test_an_ignored_file_is_never_sent(self):
        files = {".gitignore": "private.md", "private.md": "local secret", "CLAUDE.md": "See @private.md"}
        text = self.rules(files)
        self.assertNotIn("local secret", text)
        self.assertIn("not read, since they are missing, linked, ignored or outside the project: private.md", text)
        with self.assertRaisesRegex(ValueError, "ignored"):
            self.rules(files, declared=["private.md"])
        try:
            self.rules({"a.md": "x"}, links=[("b.md", "a.md")])
        except OSError:
            self.skipTest("Links need a privilege on this Windows")
        with self.assertRaisesRegex(ValueError, "link"):
            self.rules(files, links=[("rule.md", "private.md")], declared=["rule.md"])

    def test_a_private_rule_reaches_nothing_and_the_answer_is_never_old(self):
        text = self.rules({".gitignore": "private.md\nbinary.md", "CLAUDE.md": "@private.md @binary.md", "private.md": "@second.md",
                           "second.md": "only for me"}, raw={"binary.md": b"\xff\xfe"})
        self.assertNotIn("only for me", text)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(seed_repository(folder, "work/demo", {"CLAUDE.md": "@local.md"}))
            (root / "local.md").write_text("local text")
            self.assertIn("local text", validation.context(str(root), {}))
            with open(root / ".git/info/exclude", "a") as exclude:
                exclude.write("\nlocal.md\n")
            self.assertNotIn("local text", validation.context(str(root), {}))

    def test_a_private_rule_neither_hides_nor_breaks_a_shared_one(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(seed_repository(folder, "work/demo", {
                ".gitignore": "AGENTS.override.md\nCLAUDE.md", "AGENTS.md": "shared rule", "a.py": "x"}))
            (root / "AGENTS.override.md").write_text("only for me")
            (root / "CLAUDE.md").write_bytes(b"\xff\xfe")
            text = validation.context(str(root), dict(paths=["a.py"]))
            self.assertIn("shared rule", text)
            self.assertNotIn("only for me", text)
            validation.check_rules(root, dict(paths=["a.py"]), ["a.py"])
            with self.assertRaisesRegex(RuntimeError, "rule"):
                validation.check_rules(root, dict(paths=["a.py"]), ["AGENTS.md"])

    def test_the_files_that_a_rule_imports_are_rules(self):
        """Changed, deleted or created, they would change what the next agent must obey."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(seed_repository(folder, "work/demo", {
                "CLAUDE.md": "Follow @docs/style.md and @docs/later.md", "docs/style.md": "See @deep.md",
                "docs/deep.md": "x", "docs/free.md": "y"}))
            policy = dict(paths=["docs/"])
            for name in ("docs/style.md", "docs/deep.md", "docs/later.md"):
                with self.subTest(name), self.assertRaisesRegex(RuntimeError, "rule"):
                    validation.check_rules(root, policy, ["docs/free.md", name])
            validation.check_rules(root, policy, ["docs/free.md"])
            (root / "docs/style.md").unlink()
            with self.assertRaisesRegex(RuntimeError, "rule"):
                validation.check_rules(root, policy, ["docs/style.md"])

    def test_no_agent_can_change_the_rules_or_its_own_settings(self):
        for path in ("CLAUDE.md", "src/AGENTS.override.md", ".claude/settings.json", ".codex/config.toml"):
            with self.subTest(path), self.assertRaisesRegex(RuntimeError, "Protected"):
                workspace.check_paths([path], {})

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
