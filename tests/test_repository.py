"""The rules of this repository that a program can check. A failure says what to do: no document repeats it."""
import ast
import graphlib
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

from src import skills

ROOT = Path(__file__).resolve().parents[1]
FILES = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True,
                       check=True, encoding="utf-8").stdout.split("\0")[:-1]
FILES = [name for name in FILES if (ROOT / name).is_file()]
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]")
FRENCH = re.compile("[\u00e0\u00e2\u00e7\u00e8\u00e9\u00ea\u00eb\u00ee\u00ef\u00f4\u00f9\u00fb\u0153]", re.I)
LOCAL_ONLY = re.compile(r"(?:^|/)(?:graphify-out|\.claude|\.codex|\.cursor|\.agents)/|(?:^|/)(?:\.?mcp\.json|SKILL\.md|\.cursorrules)$")


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def imported(tree):
    """Each module that this code imports, even inside a function: (relative, name)."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from ((False, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            yield from ((node.level > 0, name) for name in ([node.module] if node.module else [alias.name for alias in node.names]))


def anchor(heading):
    """The address that GitHub gives to a heading."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading.lstrip("#").strip().lower())
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


class Code(unittest.TestCase):
    def test_the_engine_has_no_import_cycle_and_no_dependency(self):
        graph = {}
        for path in (ROOT / "src").glob("*.py"):
            found = list(imported(ast.parse(path.read_text(encoding="utf-8"))))
            graph[path.stem] = {name for relative, name in found if relative}
            outside = {name.partition(".")[0] for relative, name in found if not relative} - set(sys.stdlib_module_names)
            self.assertFalse(outside, path.name + ": the engine needs the standard library alone")
        try:
            graphlib.TopologicalSorter(graph).prepare()
        except graphlib.CycleError as exc:
            self.fail("Import cycle in src/, move the shared part down: " + " -> ".join(exc.args[1]))

    def test_a_test_module_never_imports_another_one(self):
        for path in (ROOT / "tests").glob("test_*.py"):
            names = {name for _, name in imported(ast.parse(path.read_text(encoding="utf-8")))}
            self.assertFalse({name for name in names if name.startswith("test_")}, path.name + ": put what is shared in fixtures.py")

    def test_every_definition_of_the_engine_is_used(self):
        """A name used only by its own test is dead code: remove both."""
        used = set()
        for name in FILES:
            if name.startswith(("src/", "scripts/")) and name.endswith(".py"):
                for node in ast.walk(ast.parse(read(name))):
                    used.add(getattr(node, "id", None) or getattr(node, "attr", None))
                    used.update(alias.name for alias in getattr(node, "names", ()) if isinstance(alias, ast.alias))
        for path in (ROOT / "src").glob("*.py"):
            for node in ast.parse(path.read_text(encoding="utf-8")).body:
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                    self.assertTrue(node.name in used, "%s: nothing uses %s" % (path.name, node.name))

    def test_the_protected_files_are_decided_in_one_place(self):
        """In a trial, six of nine corrections written by an AI restated this rule elsewhere. The prompt of the developer only lists it."""
        for path in (ROOT / "src").glob("*.py"):
            names = [node.attr for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
                     if isinstance(node, ast.Attribute) and node.attr.startswith("PROTECTED_")]
            self.assertEqual(len(names), len(set(names)) if path.name == "engine.py" else 0,
                             path.name + ": ask workspace.protected_paths, do not match PROTECTED_* again")

    def test_code_and_changelog_are_in_english(self):
        """The guides are in French. Strings are data: a request can be in any language."""
        for name in FILES:
            if name.startswith("src/") and name.endswith(".py"):
                tree = ast.parse(read(name))
                notes = [ast.get_docstring(node) or "" for node in ast.walk(tree)
                         if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef))]
                notes.extend(line.partition(" # ")[2] or line for line in read(name).splitlines() if re.search(r"^\s*#| {2}# ", line))
                self.assertIsNone(FRENCH.search("\n".join(notes)), name + ": write comments in English")
        self.assertIsNone(FRENCH.search(read("CHANGELOG.md")), "CHANGELOG.md is in English")


class Files(unittest.TestCase):
    def test_no_emoji_in_any_file(self):
        for name in FILES:
            found = EMOJI.search((ROOT / name).read_bytes().decode("utf-8", "replace"))
            self.assertIsNone(found, name)

    def test_no_generated_graph_and_no_setting_of_an_agent_is_committed(self):
        self.assertEqual([name for name in FILES if LOCAL_ONLY.search(name)], [])

    def test_every_local_link_of_a_document_leads_somewhere(self):
        for name in FILES:
            if not name.endswith(".md"):
                continue
            for target in re.findall(r"\]\(([^)\s]+)\)", read(name)):
                if re.match(r"[a-z]+:", target):
                    continue
                path, _, part = target.partition("#")
                file = (ROOT / name).parent / path if path else ROOT / name
                with self.subTest(name, link=target):
                    self.assertTrue(file.exists(), "missing file")
                    if part and file.suffix == ".md":
                        lines = file.read_text(encoding="utf-8").splitlines()
                        self.assertIn(part, {anchor(line) for line in lines if line.startswith("#")}, "missing heading")

    def test_the_workflows_run_on_windows_with_pinned_actions_and_no_write_access(self):
        for name in FILES:
            if name.startswith(".github/workflows/"):
                text = read(name)
                self.assertNotRegex(text, r"(?i)ubuntu|macos", "Windows is the only certified platform")
                self.assertRegex(text, r"(?m)^permissions:\n  contents: read$")
                self.assertNotRegex(text, r":\s*write\b")
                for action in re.findall(r"uses:\s*(\S+)", text):
                    self.assertRegex(action, r"@[0-9a-f]{40}$", "pin the action to a commit")


class Cards(unittest.TestCase):
    def test_every_card_has_a_request_that_needs_it_and_a_close_one_that_does_not(self):
        cases = json.loads(read("tests/skill_cases.json"))
        for name, card in skills.CARDS.items():
            with self.subTest(name):
                self.assertTrue(any(name in case["cards"] for case in cases), "add a positive case to skill_cases.json")
                self.assertTrue(any(name not in case["cards"] and case["role"] in card.roles and (
                    re.search(r"(?<!\w)(?:%s)(?!\w)" % card.asks, case["request"], re.I)
                    or card.files and any(re.search(card.files, file, re.I) for file in case["files"])) for case in cases),
                    "add a close negative case to skill_cases.json")


if __name__ == "__main__":
    unittest.main()
