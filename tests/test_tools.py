"""Optional local tools: they make the context smaller and exact, and nothing depends on them."""
import ast
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from src import controller as c, metrics, process, settings, tools, validation, workspace
from fixtures import seed_repository
import test_audit_cost
import test_lot3


def outline(name, args, timeout=20):
    """What ast-grep answers, from the Python parser: the CI has no tool."""
    def item(node):
        return dict(symbolType="any", name=node.name, range=dict(start=dict(line=node.lineno - 1), end=dict(line=node.end_lineno - 1)))
    if args[0] == "run":
        def entry(path, text, start):
            return dict(file=path.replace("\\", "/"), text=text, range=dict(byteOffset=dict(start=start, end=start + len(text))))
        found = []
        for path in args[4:]:
            text = re.sub(r"/\*[\s\S]*?\*/|(?m:^//.*)", "", Path(path).read_text(encoding="utf-8"))
            for match in re.finditer(r"\b(?:import|export)\s*{([^{}]*)}(?:\s*from\s*'[^']*')?", text):
                found.append(entry(path, match[0], match.start()))
                found += [entry(path, one[0], match.start() + one.start()) for one in re.finditer(r"'[^']*'", match[0])]
                found += [entry(path, one[0], match.start(1) + one.start()) for one in re.finditer(r"[\w$][^,]*[\w$]", match[1])]
        return json.dumps(found)
    kinds, found = (ast.FunctionDef, ast.ClassDef), []
    for path in args[args.index("structure") + 1:]:
        if path.endswith(".md"):
            found.append(dict(path=path, language="Markdown", items=[dict(name="Title", range=dict(start=dict(line=0), end=dict(line=9)))]))
        elif path.endswith(".py"):
            body = ast.parse(Path(path).read_text(encoding="utf-8")).body
            found.append(dict(path=path.replace("\\", "/"), language="Python", items=[
                dict(item(node), members=[item(child) for child in getattr(node, "body", ()) if isinstance(child, kinds)])
                for node in body if isinstance(node, kinds)]))
    return json.dumps(found)


class Program(unittest.TestCase):
    def test_a_tool_can_be_turned_off_or_named(self):
        with patch.dict(settings.TOOLS, {"ast-grep": False}):
            self.assertIsNone(tools.program("ast-grep"))
            self.assertEqual(tools.describe()["ast-grep"], "DISABLED")
        with patch.dict(settings.TOOLS, {"ast-grep": sys.executable}):
            self.assertEqual(os.path.normcase(tools.program("ast-grep")), os.path.normcase(sys.executable))
            self.assertEqual(tools.describe()["ast-grep"], "AVAILABLE")

    @unittest.skipUnless(os.name == "nt", "PATHEXT")
    def test_a_script_does_not_hide_the_program(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("one/ast-grep.cmd", "two/ast-grep.exe"):
                Path(folder, name).parent.mkdir()
                Path(folder, name).write_text("")
            with patch.object(tools, "FOLDER", folder), patch.dict(os.environ, PATH=os.pathsep.join([folder + "/one", folder + "/two"])):
                self.assertTrue(tools.program("ast-grep").endswith("ast-grep.exe"))

    def test_the_repository_cannot_supply_a_tool_nor_a_script_replace_it(self):
        for found in (None, ".\\ast-grep.EXE", os.path.abspath("ast-grep.cmd")):
            with patch.dict(settings.TOOLS, clear=True), patch.object(tools.shutil, "which", return_value=found):
                self.assertIsNone(tools.program("ast-grep"))
                self.assertEqual(tools.describe()["ast-grep"], "ABSENT")

    def test_settings_are_checked(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory()), "config.json")
        self.assertEqual(settings.load_tools(str(path)), {})
        for value, valid in (({"rtk": False}, True), ({"rtk": "C:/rtk.exe"}, True), ({"rtk": 1}, False), ({"rtk": ""}, False), ([], False)):
            path.write_text(json.dumps(dict(tools=value)))
            if valid:
                self.assertEqual(settings.load_tools(str(path)), value)
            else:
                self.assertRaises(ValueError, settings.load_tools, str(path))

    def test_the_folder_of_the_orchestrator_comes_before_the_path(self):
        with patch.dict(settings.TOOLS, clear=True), patch.object(
                tools.shutil, "which", side_effect=lambda name, path=None: os.path.join(path or os.path.abspath("path"), name)):
            self.assertEqual(tools.program("ast-grep"), os.path.join(tools.FOLDER, "ast-grep" + ".exe" * (os.name == "nt")))

    def test_a_failure_is_no_answer_and_stays_visible(self):
        with patch.object(tools, "program", return_value=sys.executable):
            self.assertEqual(tools.run("ast-grep", ["-c", "print(1)"]).strip(), "1")
            for answer in ((2, "partial", "error"), (0, "...[earlier output truncated]\n[]", ""), OSError("gone"),
                           subprocess.TimeoutExpired("x", 1)):
                metrics.start()
                with patch.object(process, "run_local", side_effect=[answer]):
                    self.assertIsNone(tools.run("ast-grep", []))
                self.assertIn("ast-grep failed", metrics.report()["spans"])

    def test_a_tool_never_runs_inside_the_repository(self):
        with patch.object(tools, "program", return_value=sys.executable), \
                patch.object(process, "run_local", return_value=(0, "", "")) as launched:
            tools.run("ast-grep", [])
        self.assertEqual(launched.call_args.args[1], os.path.dirname(sys.executable))


class Secrets(unittest.TestCase):
    def setUp(self):
        self.repo = seed_repository(Path(self.enterContext(tempfile.TemporaryDirectory())) / "repo", "work", {
            "old.py": "KEY = 'former'\na = 1\n"})
        self.enterContext(patch.object(tools, "program", return_value=os.path.abspath("gitleaks.exe")))

    def scan(self, answer):
        """The files that the tool can read, by name, and what the engine makes of its answer."""
        seen = {}

        def run(name, args):
            folder = Path(args[-1]).parent
            seen.update({path.relative_to(folder).as_posix(): path.read_text(encoding="utf-8") for path in Path(args[-1]).rglob("*") if path.is_file()})
            seen["args"] = args
            return answer(folder) if callable(answer) else answer
        with patch.object(tools, "run", side_effect=run):
            return tools.secrets(self.repo, "HEAD^", "HEAD"), seen

    def commit(self, **files):
        for name, text in files.items():
            Path(self.repo, name.replace("_", ".")).write_text(text, encoding="utf-8")
        process.git(self.repo, "add", "-A")
        process.git(self.repo, "commit", "-qm", "change")

    def test_only_the_added_lines_are_read_at_their_own_numbers(self):
        self.commit(old_py="KEY = 'former'\na = 1\nTOKEN = 'new'\n", **{"é_py": "b = 2\n", "_gitleaks_toml": "[allowlist]\n"})
        found, seen = self.scan(lambda folder: json.dumps([dict(
            File=str(folder / "change" / "old.py"), StartLine=3, RuleID="generic-api-key", Secret="REDACTED")]))
        self.assertEqual(found, ["old.py:3 generic-api-key"])
        self.assertEqual(seen["change/old.py"], "\n\nTOKEN = 'new'")
        self.assertEqual(seen["change/é.py"], "b = 2")
        self.assertNotIn(".gitleaks.toml", seen)  # The change does not bring its own rules.
        self.assertIn("--ignore-gitleaks-allow", seen["args"])
        self.assertIn("--redact", seen["args"])

    def test_the_git_settings_of_the_user_hide_nothing(self):
        for setting, value in (("diff.noprefix", "true"), ("color.diff", "always"), ("diff.mnemonicPrefix", "true")):
            process.git(self.repo, "config", setting, value)
        self.commit(old_py="KEY = 'former'\na = 1\nTOKEN = 'new'\n")
        self.assertEqual(self.scan("[]")[1]["change/old.py"], "\n\nTOKEN = 'new'")

    def test_a_moved_file_adds_no_secret(self):
        process.git(self.repo, "config", "diff.renames", "false")
        process.git(self.repo, "mv", "old.py", "new.py")
        self.commit()
        self.assertEqual([name for name in self.scan("[]")[1] if name != "args"], [])

    def test_a_proof_does_not_outlive_the_program_nor_its_rules(self):
        with tempfile.TemporaryDirectory() as folder:
            binary = Path(folder, "gitleaks.exe")
            binary.write_text("1")
            with patch.object(tools, "program", return_value=None):
                keys = [workspace.environment_key(self.repo, '{"commands": []}')]
            with patch.object(tools, "program", return_value=str(binary)):
                keys.append(workspace.environment_key(self.repo, '{"commands": []}'))
                Path(folder, "gitleaks.toml").write_text("[extend]")
                keys.append(workspace.environment_key(self.repo, '{"commands": []}'))
                self.assertEqual(workspace.environment_key(self.repo, '{"commands": []}'), keys[-1])
                before = os.stat(Path(folder, "gitleaks.toml"))
                Path(folder, "gitleaks.toml").write_text("[Extend]")  # A copy can keep the size and the date.
                os.utime(Path(folder, "gitleaks.toml"), ns=(before.st_atime_ns, before.st_mtime_ns))
                keys.append(workspace.environment_key(self.repo, '{"commands": []}'))
        self.assertEqual(len(set(keys)), 4)

    def test_the_attributes_of_the_repository_hide_nothing(self):
        self.commit(_gitattributes="* -diff\n")
        self.commit(old_py="TOKEN = 'new'\n")
        self.assertEqual(self.scan("[]")[1]["change/old.py"], "TOKEN = 'new'")
        hidden = Path(self.repo).parent / "attributes"
        hidden.write_text("* -diff\n")
        process.git(self.repo, "config", "core.attributesFile", str(hidden))
        self.assertEqual(self.scan("[]")[1]["change/old.py"], "TOKEN = 'new'")
        Path(self.repo, ".git/info").mkdir(exist_ok=True)
        Path(self.repo, ".git/info/attributes").write_text("* -diff\n")
        self.assertIsNone(self.scan("[]")[0])  # Git obeys this one: the search failed, it did not find nothing.

    def test_a_real_binary_is_left_out(self):
        Path(self.repo, "logo.png").write_bytes(b"\x89PNG\0\0")
        self.commit(old_py="a = 2\n")
        found, seen = self.scan("[]")
        self.assertEqual((found, "change/logo.png" in seen), ([], False))

    def test_a_text_that_windows_wrote_in_utf_16_is_read(self):
        for encoding in ("utf-16-le", "utf-16-be"):
            Path(self.repo, "deploy.ps1").write_bytes(("\ufeff$token = 'new'\r\n").encode(encoding))
            self.commit(old_py=encoding)
            self.assertIn("$token = 'new'", self.scan("[]")[1]["change/deploy.ps1"])

    def test_a_large_change_is_searched_whole(self):
        self.commit(old_py="x = '%s'\n" % ("0123456789" * 10) * 25000 + "TOKEN = 'new'\n")
        found, seen = self.scan("[]")
        self.assertEqual(found, [])
        self.assertTrue(seen["change/old.py"].endswith("TOKEN = 'new'"))

    def test_a_proof_does_not_outlive_the_rules_that_others_extend(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "gitleaks.exe").write_text("1")
            shared = Path(folder, "shared.toml")
            for written in (str(shared), "shared.toml"):
                Path(folder, "gitleaks.toml").write_text("[extend]\npath = %s\n" % json.dumps(written))
                shared.write_text("a = 1")
                with patch.object(tools, "program", return_value=str(Path(folder, "gitleaks.exe"))):
                    before = tools.judge()
                    shared.write_text("a = 2")
                    self.assertNotEqual(tools.judge(), before)

    def test_a_gate_inside_the_repository_judges_nothing(self):
        self.commit(old_py="a = 2\n")
        with patch.object(tools, "program", return_value=str(Path(self.repo, "bin", "gitleaks.exe"))):
            self.assertIsNone(self.scan("[]")[0])
        other = Path(self.repo).parent / "linked"
        process.git(self.repo, "worktree", "add", "--detach", str(other))
        with patch.object(tools, "program", return_value=str(other / "bin" / "gitleaks.exe")):
            self.assertIsNone(self.scan("[]")[0])

    def test_the_rules_never_come_from_the_environment(self):
        self.commit(old_py="a = 2\n")
        args = self.scan("[]")[1]["args"]
        self.assertTrue(args[args.index("--config") + 1].endswith("rules.toml"))

    def test_a_failure_is_not_an_absence_of_secret(self):
        self.commit(old_py="a = 2\n")
        self.assertEqual(self.scan("[]")[0], [])
        metrics.start()
        for answer in (None, "", "not json", "{}"):
            self.assertIsNone(self.scan(answer)[0])
        self.assertIn("gitleaks failed", metrics.report()["spans"])
        with patch.object(tools, "program", return_value=None):
            self.assertEqual(self.scan("[{}]"), ([], {}))

    def test_an_absent_gate_that_the_settings_ask_for_is_a_failure(self):
        self.commit(old_py="a = 2\n")
        for asked, found in ((None, []), (False, []), (True, None), ("D:/absent/gitleaks.exe", None)):
            with self.subTest(asked), patch.object(tools, "program", return_value=None), \
                    patch.dict(settings.TOOLS, {} if asked is None else {"gitleaks": asked}):
                self.assertEqual((self.scan("[]")[0], tools.judge()), (found, None if found == [] else True))


class Definitions(unittest.TestCase):
    def test_lines_of_a_diff(self):
        diff = "\n".join((
            "diff --git a/a.py b/a.py", "--- a/a.py", "+++ b/a.py", "@@ -1,3 +1,3 @@ def f():", " x", "--- a/looks.py", "+++ b/like.py", " y",
            "@@ -9 +9,2 @@", "-old", "\\ No newline at end of file", "+new", "+more",
            "diff --git a/gone.py b/gone.py", "deleted file mode 100644", "--- a/gone.py", "+++ /dev/null", "@@ -1,2 +0,0 @@", "-a", "-b",
            "diff --git a/old.py b/new.py", "--- a/old.py", "+++ b/new.py", "@@ -5 +5 @@", "-a", "+b",
            "diff --git \"a/\\303\\251.py\" \"b/\\303\\251.py\"", "--- \"a/\\303\\251.py\"", "+++ \"b/\\303\\251.py\"", "@@ -1 +1 @@", "-a", "+b", ""))
        self.assertEqual(tools.changed_lines(diff), {
            "a.py": ({2: "-- a/looks.py", 9: "old"}, {2: "++ b/like.py", 9: "new", 10: "more"}), "gone.py": ({1: "a", 2: "b"}, {}),
            "old.py": ({5: "a"}, {}), "new.py": ({}, {5: "b"})})

    def test_an_answer_that_is_not_understood_is_no_answer(self):
        for answer in (None, "not json", "{}", '[{"path": 1}]', '[{"path": "a", "language": "Python", "items": [{}]}]', "[1]"):
            with patch.object(tools, "run", return_value=answer):
                self.assertEqual(tools.definitions([__file__]), {}, answer)

    def test_too_many_or_missing_files_start_nothing(self):
        with patch.object(tools, "run") as started:
            metrics.start()
            with patch.object(tools, "program", return_value="ast-grep"):
                self.assertEqual(tools.definitions([__file__] * (tools.MAX_PARSED + 1)), {})
            self.assertIn("ast-grep skipped", metrics.report()["spans"])
            metrics.start()
            with patch.object(tools, "program", return_value=None):
                self.assertEqual(tools.definitions([__file__] * (tools.MAX_PARSED + 1)), {})
            self.assertNotIn("ast-grep skipped", metrics.report()["spans"])
            self.assertEqual(tools.definitions(["missing.py"]), {})
        started.assert_not_called()

    @unittest.skipUnless(tools.program("ast-grep"), "ast-grep is not installed")
    def test_the_installed_tool_reads_the_lists_of_names(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, text in {
                    "a.ts": "const no = /[/*]/\nexport { rate as gross, kept /* rate as lost */, type/* a */ Rate as Fee } from './rates'\n/* API */\n",
                    "e.ts": "import { rate } from './rates'\nexport { rate as old } from './legacy' /* once from './rates' */\n"
                            "export { rate as own, rate$ as live, type as kind, type as$ as Public }\n",
                    "b.tsx": "const text = `export { rate as fake } from './rates'`\nconst one = rate as Money\n",
                    "c.js": "import'./it//s';import all, {\n  rate /* as told */ as\n    flat,\n} from'./rates' with { type: 'json' }\n", "d.vue": "", "f.js": "export { rate as gross }\nimport { rate as gross } from './legacy.js'\n",
                    "g.ts": "import * as rate from './legacy'\nimport fee, { tax } from './x'\nexport { rate as net, fee as cost, tax as vat }\n"}.items():
                Path(folder, name).write_text(text)
            self.assertEqual(tools.renamings(folder, ["a.ts", "b.tsx", "c.js", "d.vue", "e.ts"]), {
                "a.ts": {("rate", "gross", "./rates"), ("Rate", "Fee", "./rates")}, "b.tsx": set(), "c.js": {("rate", "flat", "./rates")},
                "e.ts": {("rate", "old", "./legacy"), ("rate", "own", "./rates"), ("rate$", "live", ""), ("type", "kind", ""), ("as$", "Public", "")}})
            self.assertEqual(tools.renamings(folder, ["b.tsx"]), {"b.tsx": set()})
            self.assertEqual(tools.renamings(folder, ["g.ts"]), {"g.ts": {("rate", "net", "./legacy"), ("fee", "cost", "./x"), ("tax", "vat", "./x")}})
            self.assertEqual(tools.renamings(folder, ["f.js"]), {"f.js": {("rate", "gross", ""), ("rate", "gross", "./legacy.js")}})

    @unittest.skipUnless(tools.program("ast-grep"), "ast-grep is not installed")
    def test_the_installed_tool_keeps_its_contract(self):
        found = tools.definitions([__file__])[os.path.normpath(__file__)]
        self.assertLessEqual({"outline", "Definitions", "test_lines_of_a_diff"}, {name for name, _, _ in found})


class Uses(test_audit_cost.Audit):
    """The reviewer gets the exact callers of what changed, instead of files that share a word."""

    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(tools, "run", side_effect=outline))

    def change(self, **files):
        """Evidence of a change from the commit of these files, with the real base folder."""
        base = process.git(self.repo, "rev-parse", "HEAD").strip()
        before = str(Path(self.repo).parent / "before")
        process.git(self.repo, "worktree", "add", "-q", "--detach", before, base)
        for name, text in files.items():
            path = Path(self.repo, name.replace("_py", ".py").replace("_md", ".md"))
            path.unlink() if text is None else path.write_text(text)
        process.git(self.repo, "add", "-A")
        tree = process.git(self.repo, "write-tree").strip()
        changed = process.git(self.repo, "diff", "--name-only", "--no-renames", base, tree).split()
        return c.change_evidence(self.repo, base, tree, changed, self.policy, "codex", before=before)

    def test_only_the_users_of_the_changed_definition_are_shown(self):
        self.add(prices_py="def total(): return 1\ndef other(): return 2\n", shop_py="import prices\nx = 1\nprices.total()\n",
                 far_py="import prices\nprices.other()\n", word_py="total = 'no link'\n", alias_py="import prices as p\np.total()\n",
                 notes_md="prices: call total\n")
        evidence = self.change(prices_py="def total(): return 3\ndef other(): return 2\n")
        self.assertEqual(evidence["uses"], {"shop.py": ["3: prices.total()"], "alias.py": ["2: p.total()"],
                                            "notes.md": ["1: prices: call total"]})
        self.assertNotIn("sources", evidence)
        self.assertEqual(evidence["unread"], ["word.py"])  # The word without the module: a lead, not a use.

    def test_removed_and_renamed_definitions_still_have_users(self):
        self.add(prices_py="def total(): return 1\n", tax_py="def rate(): return 1\n", shop_py="import prices, tax\nprices.total(); tax.rate()\n")
        evidence = self.change(prices_py="def amount(): return 1\n", tax_py=None)
        self.assertEqual(evidence["uses"], {"shop.py": ["2: prices.total(); tax.rate()"]})

    def test_a_method_does_not_name_its_class(self):
        self.add(shapes_py="class Box:\n    def area(self):\n        return 1\n    def side(self):\n        return 1\n",
                 use_py="from shapes import Box\nBox().side()\n", area_py="from shapes import Box\nBox().area()\n")
        evidence = self.change(shapes_py="class Box:\n    def area(self):\n        return 2\n    def side(self):\n        return 1\n")
        self.assertEqual(evidence["uses"], {"area.py": ["2: Box().area()"]})

    def test_a_secret_is_named_and_never_shown(self):
        self.add(prices_py="def total(): return 1\n", credentials_py="import prices\nprices.total('hidden')\n")
        evidence = self.change(prices_py="def total(): return 2\n")
        self.assertEqual(evidence["unread"], ["credentials.py"])
        self.assertNotIn("hidden", json.dumps(evidence))
        Path(self.repo, "credentials.ts").write_text("import { rate as localRate } from './rates'\n")
        process.git(self.repo, "add", ".")
        with patch.object(tools, "renamings", side_effect=AssertionError("read")), \
                patch.object(validation, "open", side_effect=AssertionError("read"), create=True):
            self.assertEqual(validation.uses(self.repo, {"rates.ts": {"localRate"}}, ["rates.ts"])[:2], ({}, ["credentials.ts"]))

    def test_lines_are_bounded_and_the_rest_is_named(self):
        self.add(prices_py="def total(): return 1\n", many_py="import prices\n" + "prices.total()\n" * 9, wide_py="import prices\nprices.total()\n")
        with patch.object(validation, "MAX_USES", 80):
            evidence = self.change(prices_py="def total(): return 2\n")
        self.assertEqual(evidence["uses"], {"many.py": ["2: prices.total()", "3: prices.total()", "4: prices.total()", "and 6 more lines"]})
        self.assertEqual(evidence["unread"], ["wide.py"])

    def test_a_language_that_imports_folders_keeps_every_user(self):
        for name, text in (("a.go", "func Total() {}"), ("b.go", "x := shop.Total()")):
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        self.assertEqual(validation.uses(self.repo, {"a.go": {"Total"}}, ["a.go"]), ({"b.go": ["1: x := shop.Total()"]}, [], False))

    def test_a_use_far_in_a_long_line_is_shown(self):
        self.add(a_py="x", b_py="import a; " + "y = 1; " * 100 + "a.total() # end")
        [[line]] = validation.uses(self.repo, {"a.py": {"total"}}, ["a.py"])[0].values()
        self.assertIn("a.total()", line)
        self.assertLessEqual(len(line), validation.MAX_LINE + 5)

    def test_a_call_cut_out_of_a_long_line_leaves_a_lead(self):
        self.add(prices_py="def total(): return 1\ndef rate(): return 1\n", shop_py="import prices\nprices.total('" + "x" * 200 + "'); prices.rate()\n")
        evidence = self.change(prices_py="def total(): return 2\ndef rate(): return 2\n")
        self.assertEqual((list(evidence["uses"]), evidence["unread"]), (["shop.py"], ["shop.py"]))
        self.add(edge_py="import prices\nprices.total('" + "x" * 131 + "'); prices.rate()\n")
        shown, leads, _ = validation.uses(self.repo, {"prices.py": {"total", "rate"}}, ["prices.py"])
        self.assertTrue(shown["edge.py"][0].endswith("prices.rate"), shown["edge.py"][0][-20:])
        self.assertIn("edge.py", leads)

    def test_an_incomplete_search_is_no_answer_and_stops_nothing(self):
        self.add(prices_py="def total(): return 1\n", shop_py="import prices\nprices.total()\n")
        real = process.run_local
        for failure in (subprocess.TimeoutExpired("git", 30), process.NotLaunched("The filename or extension is too long"), (0, "...[earlier output truncated]\nrong.py\x001\0total()\n", "")):
            def search(argv, *args, **kwargs):
                if "grep" not in argv:
                    return real(argv, *args, **kwargs)
                if isinstance(failure, tuple):
                    return failure
                raise failure
            with self.subTest(failure), patch.object(process, "run_local", side_effect=search):
                self.assertRaises(validation.Incomplete, validation.uses, self.repo, {"prices.py": {"total"}}, [])
                self.assertEqual(validation.locate(self.repo, ["src/"], "Corrige `total`"), [])
                evidence = c.change_evidence(self.repo, "HEAD", "HEAD", ["prices.py"], self.policy, "codex")
                self.assertEqual(set(evidence), {"whole_files", "incomplete_search"})
                self.assertIn("look for them yourself", c.audit_prompt(dict(evidence, tree="t")))

    def test_a_huge_file_is_not_read_whole(self):
        self.add(prices_py="def total(): return 1\n", big_py="x = 1\n" * 50 + "import prices\nprices.total()\n")
        with patch.object(validation, "MAX_NAMING", 60):
            evidence = self.change(prices_py="def total(): return 2\n")
        self.assertEqual((evidence.get("uses"), evidence["unread"]), (None, ["big.py"]))

    def test_a_refused_search_is_not_an_empty_one(self):
        self.add(prices_py="def total(): return 1\n")
        process.git(self.repo, "config", "grep.threads", "many")
        with self.assertRaises(validation.Incomplete):
            validation.grep(self.repo, {"total"}, "-n")

    def test_a_coloured_git_is_read_as_well(self):
        self.add(prices_py="def total(): return 1\n", shop_py="import prices\nprices.total()\n")
        for setting, value in (("color.grep", "always"), ("grep.column", "true")):
            process.git(self.repo, "config", setting, value)
        self.assertEqual(self.change(prices_py="def total(): return 2\n")["uses"], {"shop.py": ["2: prices.total()"]})

    def test_a_change_outside_the_definitions_keeps_the_text_search(self):
        self.add(prices_py="LIMIT = 1\ndef total(): return 1\n", shop_py="import prices\nprices.LIMIT\n")
        self.assertEqual(list(self.change(prices_py="LIMIT = 2\ndef total(): return 1\n")["sources"]), ["shop.py"])

    def test_a_change_inside_and_outside_the_definitions_keeps_both(self):
        self.add(prices_py="import os\nLIMIT = 1\ndef total(): return 1\n", shop_py="import prices\nprices.LIMIT\n",
                 cart_py="import prices\nprices.total()\n")
        evidence = self.change(prices_py="import re\nLIMIT = 2\ndef total(): return 2\n")
        self.assertEqual((list(evidence["uses"]), list(evidence["sources"])), (["cart.py"], ["shop.py"]))

    def test_a_changed_import_can_change_what_the_users_get(self):
        self.add(old_py="def total(): return 1\n", new_py="def total(): return 2\n", api_py="from old import total\n", shop_py="from api import total\ntotal()\n")
        self.assertEqual(list(self.change(api_py="from new import total\n")["sources"]), ["shop.py"])

    def test_a_user_of_both_kinds_of_change_stays_a_lead(self):
        self.add(prices_py="LIMIT = 1\ndef total(): return 1\n", shop_py="import prices\nprices.total()\nprices.LIMIT\n")
        evidence = self.change(prices_py="LIMIT = 2\ndef total(): return 2\n")
        self.assertEqual((evidence["uses"], evidence["unread"]), ({"shop.py": ["2: prices.total()"]}, ["shop.py"]))

    def test_a_blank_line_alone_calls_nobody(self):
        self.add(prices_py="def rate(): return 1\ndef total(): return 1\n", shop_py="import prices\nprices.other\n")
        self.assertEqual(set(self.change(prices_py="def rate(): return 1\n\ndef total(): return 1\n")), {"diff", "whole_files"})

    def test_a_blank_line_in_a_value_can_change_it(self):
        self.add(prices_py='NOTE = """\na\nb\n"""\ndef total(): return 1\n', shop_py="from prices import NOTE\n")
        self.assertEqual(list(self.change(prices_py='NOTE = """\na\n\nb\n"""\ndef total(): return 1\n')["sources"]), ["shop.py"])

    def test_a_blank_line_after_a_definition_can_be_in_a_value(self):
        items = [("helper", 1, 1), ("later", 6, 6)]
        for text, blank in (("function helper() {} register(`\n\ntext`)\n\n\nlater", set()), ("helper\n\n\n\n\nlater\n\n", {2, 3, 4, 5, 7, 8})):
            path = Path(self.repo, "gaps.ts")
            path.write_text(text)
            self.assertEqual(tools.separators(path, items), blank)

    def test_a_closing_mark_can_change_a_value(self):
        self.add(prices_py="LIMIT = (\n1\n)\ndef total(): return 1\n", shop_py="from prices import LIMIT\n")
        self.assertEqual(list(self.change(prices_py="LIMIT = (\n1\n,)\ndef total(): return 1\n")["sources"]), ["shop.py"])

    def test_a_definition_that_is_exported_again_is_followed(self):
        self.add(prices_py="def total(): return 1\n", api_py="from prices import total\n", shop_py="from api import total\ntotal()\n",
                 other_py="total = 1\n")
        evidence = self.change(prices_py="def total(): return 2\n")
        self.assertEqual(evidence["uses"], {"api.py": ["1: from prices import total"], "shop.py": ["1: from api import total", "2: total()"]})
        self.assertEqual(evidence["unread"], ["other.py"])

    def test_an_import_on_several_lines_is_followed_too(self):
        self.add(prices_py="def total(): return 1\n", api_py="from prices import (\n    total,\n)\n", shop_py="from api import total\ntotal()\n")
        self.assertEqual(set(self.change(prices_py="def total(): return 2\n")["uses"]), {"api.py", "shop.py"})

    def test_the_users_of_a_moved_file_name_the_old_one(self):
        body = "def total():\n    return 1\n" + "".join("def f%d():\n    return %d\n" % (i, i) for i in range(9))
        self.add(prices_py=body, shop_py="import prices\nprices.total()\n")
        evidence = self.change(prices_py=None, amounts_py=body.replace("return 1\n", "return 2\n", 1))
        self.assertIn("rename from", evidence["diff"])
        self.assertEqual(evidence["uses"], {"shop.py": ["1: import prices", "2: prices.total()"]})

    def test_a_definition_imported_under_another_name_is_followed(self):
        self.add(prices_py="def total(): return 1\n", shop_py="from prices import total as t\nx = 1\nt()\n")
        self.assertEqual(self.change(prices_py="def total(): return 2\n")["uses"], {"shop.py": ["1: from prices import total as t", "3: t()"]})

    def test_an_alias_is_followed_from_a_package_and_across_kinds_of_files(self):
        Path(self.repo, "prices").mkdir()
        for name, text in {"prices/__init__.py": "def total(): return 1\n", "shop.py": "from prices import total as t\nt()\n",
                           "rates.ts": "export function rate() {}\n", "view.tsx": "import { rate as $r } from './rates'\n$r()\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        self.assertEqual(validation.uses(self.repo, {"prices/__init__.py": {"total"}, "rates.ts": {"rate"}}, [])[0] | {
            "prices/__init__.py": None, "rates.ts": None}, {
            "shop.py": ["1: from prices import total as t", "2: t()"], "prices/__init__.py": None, "rates.ts": None,
            "view.tsx": ["1: import { rate as $r } from './rates'", "2: $r()"]})

    def test_a_definition_exported_under_another_name_is_followed(self):
        self.add(prices_py="def total(): return 1\n", api_py="from prices import total as amount\n", shop_py="from api import amount\namount()\n",
                 other_py="amount = 1\n")
        self.assertEqual(self.change(prices_py="def total(): return 2\n")["uses"], {
            "api.py": ["1: from prices import total as amount"], "shop.py": ["1: from api import amount", "2: amount()"]})

    def test_a_second_search_that_is_cut_is_said(self):
        self.add(prices_py="def total(): return 1\n", shop_py="from prices import total as t\nt()\n")
        real = validation.grep
        def cut(root, words, *args):
            if words == {"t"}:
                raise validation.Incomplete("too many results")
            return real(root, words, *args)
        with patch.object(validation, "grep", side_effect=cut):
            evidence = self.change(prices_py="def total(): return 2\n")
        self.assertEqual((evidence["uses"], evidence["unread"], evidence["incomplete_search"]), (
            {"shop.py": ["1: from prices import total as t"]}, ["shop.py"], True))

    def test_an_import_by_a_configured_path_stays_a_lead(self):
        for name, text in {"rates.ts": "export function rate() {}\n", "view.tsx": "import { rate as r } from '@billing/current'\nr()\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        self.assertEqual(validation.uses(self.repo, {"rates.ts": {"rate"}}, ["rates.ts"]), ({}, ["view.tsx"], False))

    def test_a_confirmed_use_does_not_hide_an_uncertain_one(self):
        for name, text in {"prices.ts": "export function total() {}\n", "rates.ts": "export function rate() {}\n",
                           "view.tsx": "import { total } from './prices'\nimport { rate as r } from '@billing/current'\ntotal(r())\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        shown, leads, _ = validation.uses(self.repo, {"prices.ts": {"total"}, "rates.ts": {"rate"}}, ["prices.ts", "rates.ts"])
        self.assertEqual((list(shown), leads), (["view.tsx"], ["view.tsx"]))

    def test_an_export_imported_by_a_configured_path_stays_a_lead(self):
        for name, text in {"rates.ts": "export function rate() {}\n", "api.ts": "export { rate as dailyRate } from './rates'\n",
                           "view.tsx": "import {\n  dailyRate, // rounded\n} from '@billing/current'\ndailyRate()\n",
                           "space.tsx": "import * as billing from '@billing/current'\nbilling.dailyRate()\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        self.assertEqual(validation.uses(self.repo, {"rates.ts": {"rate"}}, ["rates.ts"]), (
            {"api.ts": ["1: export { rate as dailyRate } from './rates'"]}, ["space.tsx", "view.tsx"], False))

    def test_a_changed_file_that_renames_its_own_export_is_followed(self):
        for name, text in {"rates.ts": "function rate() {}\nexport { rate as dailyRate, rate as id }\n",
                           "view.tsx": "import { dailyRate } from './rates'\ndailyRate()\n",
                           "short.cts": "import {\n  id,\n} from '@billing/current'\nid()\n",
                           "space.ts": "import * as billing from '@billing/current'\nbilling.id()\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        self.assertEqual(validation.uses(self.repo, {"rates.ts": {"rate"}}, ["rates.ts"]), (
            {"view.tsx": ["1: import { dailyRate } from './rates'", "2: dailyRate()"]}, ["short.cts", "space.ts"], False))

    def test_the_users_of_an_uncertain_export_stay_leads(self):
        for name, text in {"rates.ts": "export function rate() {}\n", "api.ts": "export { rate as dailyRate } from '@billing/current'\n",
                           "view.tsx": "import { dailyRate } from './api'\ndailyRate()\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        self.assertEqual(validation.uses(self.repo, {"rates.ts": {"rate"}}, ["rates.ts"]), ({}, ["api.ts", "view.tsx"], False))

    def test_a_sure_use_does_not_make_an_export_sure(self):
        for name, text in {"prices.ts": "export function total() {}\n", "rates.ts": "export function rate() {}\n",
                           "api.ts": "import { total } from './prices'\nexport { rate as dailyRate } from '@billing/current'\ntotal()\n",
                           "view.tsx": "import { dailyRate } from './api'\ndailyRate()\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        shown, leads, _ = validation.uses(self.repo, {"prices.ts": {"total"}, "rates.ts": {"rate"}}, ["prices.ts", "rates.ts"])
        self.assertEqual((list(shown), leads), (["api.ts"], ["api.ts", "view.tsx"]))
        Path(self.repo, "api.ts").write_text("export { total as grandTotal } from './prices'\nexport { rate as dailyRate } from '@billing/current'\n")
        Path(self.repo, "view.tsx").write_text("import {\n  grandTotal,\n  dailyRate\n} from './api'\ngrandTotal()\ndailyRate()\n")
        shown, leads, _ = validation.uses(self.repo, {"prices.ts": {"total"}, "rates.ts": {"rate"}}, ["prices.ts", "rates.ts"])
        self.assertEqual((shown["view.tsx"], leads), (["2: grandTotal,", "5: grandTotal()"], ["api.ts", "view.tsx"]))
        # On one line with a sure name, the uncertain one takes no place.
        Path(self.repo, "view.tsx").write_text("import { grandTotal, dailyRate } from './api'\nimport { one, two } from './prices'\n"
                                               "grandTotal()\none()\ntwo()\n")
        shown, leads, _ = validation.uses(self.repo, {"prices.ts": {"total", "one", "two"}, "rates.ts": {"rate"}}, ["prices.ts", "rates.ts"])
        self.assertEqual((shown["view.tsx"][:3], leads), (["3: grandTotal()", "4: one()", "5: two()"], ["api.ts", "view.tsx"]))

    def test_a_common_short_name_does_not_hide_its_import(self):
        for name, text in {"rates.ts": "export function rate() {}\n", "api.ts": "export { rate as id } from './rates'\n",
                           "view.tsx": "import * as billing from '@billing/current'\nconst key = billing.id\n",
                           "wide.tsx": "import {\n  id,\n} from '@billing/current'\n", "a.ts": "type A = { id: string }\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        self.assertEqual(validation.uses(self.repo, {"rates.ts": {"rate"}}, ["rates.ts"])[1], ["view.tsx", "wide.tsx", "a.ts"])

    def test_a_changed_constructor_names_its_class(self):
        self.add(shapes_py="class Box:\n    def __init__(self):\n        self.x = 1\n", use_py="from shapes import Box\nBox()\n")
        evidence = self.change(shapes_py="class Box:\n    def __init__(self, size):\n        self.x = 1\n")
        self.assertEqual(evidence["uses"], {"use.py": ["1: from shapes import Box", "2: Box()"]})

    def test_a_default_export_has_no_name_for_its_users(self):
        line = dict(start=dict(line=0), end=dict(line=0))
        for text, loose in (("export default function total() {}", True), ("function total() {} module.exports = total", True),
                            ("function total() {} export { total as default }", True), ("function total() {} export default (total)", True),
                            ("function total() {}\nexport = total;", True), ("function total() {}\nexport default memo(total)", True),
                            ("function total() {}\nexport default preferred /* ours */ ?? total;", True),
                            ("function total() {}\nexport default preferred /* ours */\n  ?? total;", True),
                            ("export function total() {}\nexport default other;\n\nexport const one = 1", False),
                            ("function total() {}\nexport default preferred\n  ?? total;", True),
                            ("function total() {}\nexport /* public */ default total;", True),
                            ("function total() {}\nexport /* public\nAPI */ default total;", True),
                            ("function total() {}\nexport // public API\n  default total;", True),
                            ("export function total() {}\nfunction other() {}\nexport { other as default };", False),
                            ("function total() {} module.exports = { total }", False), ("export function total() {}", False),
                            ("export function total() {}; export default other", True),
                            ("export function total() {}\nexport default other; // Required by the router", False),
                            ("export function total() {}\nexport default other; /* Used by the router */", False),
                            ("export function total() {}; export default function View() {}", False)):
            Path(self.repo, "prices.ts").write_text(text)
            answer = json.dumps([dict(path=str(Path(self.repo, "prices.ts")), language="TypeScript", items=[dict(name="total", range=line)])])
            with self.subTest(text), patch.object(tools, "run", side_effect=[answer]):
                found, explained = tools.changed_definitions("+++ b/prices.ts\n@@ -0,0 +1 @@\n+" + text + "\n", None, self.repo)
                self.assertEqual((found, explained), ({"prices.ts": {"total", tools.UNNAMED}}, set()) if loose else ({"prices.ts": {"total"}}, {"prices.ts"}))

    def test_the_user_of_a_default_export_reaches_the_reviewer(self):
        old, new = "function total() { return 1 }\nexport { total as default }\n", "function total() { return 2 }\nexport { total as default }\n"
        for name, text in (("prices.ts", old), ("shop.ts", "import calculate from './prices'\ncalculate()\n")):
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        before = process.git(self.repo, "write-tree").strip()
        Path(self.repo, "prices.ts").write_text(new)
        process.git(self.repo, "add", ".")
        line = dict(start=dict(line=0), end=dict(line=0))
        def answer(name, args, timeout=20):
            return outline(name, args) if args[0] == "run" else json.dumps([
                dict(path=path, language="TypeScript", items=[dict(name="total", range=line)]) for path in args[args.index("structure") + 1:]])
        with patch.object(tools, "run", side_effect=answer):
            evidence = c.change_evidence(self.repo, before, process.git(self.repo, "write-tree").strip(), ["prices.ts"], self.policy, "codex",
                                         before=self.repo)
        self.assertEqual((list(evidence["sources"]), evidence["incomplete_search"]), (["shop.ts"], True))

    def test_an_ordinary_method_does_not_name_its_class(self):
        for name in ("initialize", "__repr__"):
            body = "class Box:\n    def %s(self):\n        self.x = " % name
            self.add(shapes_py=body + "1\n", use_py="from shapes import Box\nBox()\n# %s\n" % name[0])
            self.assertEqual(tools.changed_definitions("+++ b/shapes.py\n@@ -3 +3 @@\n-        self.x = 1\n+        self.x = 2\n", None, self.repo)[0],
                             {"shapes.py": {name}})

    def test_the_settings_of_git_do_not_change_what_is_read(self):
        name = "prix_\u00e9t\u00e9.py"
        Path(self.repo, name).write_text("def total(): return 1\n")
        self.add(shop_py="import prix_\u00e9t\u00e9\nprix_\u00e9t\u00e9.total()\n")
        for setting in ("diff.noprefix", "diff.mnemonicPrefix", "core.quotePath"):
            process.git(self.repo, "config", setting, "true")
        self.assertEqual(self.change(**{name: "def total(): return 2\n"})["uses"], {"shop.py": ["2: prix_\u00e9t\u00e9.total()"]})

    def test_a_protected_file_takes_no_place(self):
        with patch.object(validation, "MAX_USES", 100):
            self.assertEqual(c.shown_uses({"dist/a.js": ["1: " + "x" * 900], "b.js": ["1: a()"]}), ({"b.js": ["1: a()"]}, ["dist/a.js"]))

    def test_the_changed_files_come_after_the_other_users(self):
        for name in ("a_one", "a_two", "z_view"):
            self.add(**{name + "_py": "X = 1\nimport a_one\n" + "x = 1\n" * (3000 if name != "z_view" else 0)})
        self.add(b_large_py="import a_one\n" + "x = 1\n" * 3000)
        self.add(dist__a_py="import a_one\n", build__b_py="import a_one\n")
        with patch.object(validation, "MAX_RELATED", 1):
            evidence = self.change(a_one_py="X = 2\nimport a_one\n" + "x = 1\n" * 3000, a_two_py="X = 2\nimport a_one\n" + "x = 1\n" * 3000)
        self.assertEqual((list(evidence["sources"]), evidence["unread"][1:]), (["z_view.py"], ["and 4 more"]))

    def test_a_file_that_cannot_be_read_takes_no_place(self):
        self.add(main_py="LIMIT = 1\n", z_view_py="from main import LIMIT\n")
        Path(self.repo, "a_old.py").write_bytes(b"from main import LIMIT  # \xe9\n")
        process.git(self.repo, "add", ".")
        process.git(self.repo, "commit", "-qm", "old")
        with patch.object(validation, "MAX_RELATED", 1):
            self.assertEqual(list(self.change(main_py="LIMIT = 2\n")["sources"]), ["z_view.py"])

    def test_a_file_held_by_another_program_stops_nothing(self):
        self.add(main_py="LIMIT = 1\n", held_py="from main import LIMIT\n", view_py="from main import LIMIT\n")
        real = Path.read_bytes
        def read(path):
            if path.name == "held.py":
                raise PermissionError(13, "held")
            return real(path)
        with patch.object(Path, "read_bytes", read):
            evidence = self.change(main_py="LIMIT = 2\n")
        self.assertEqual((list(evidence["sources"]), evidence["unread"]), (["view.py"], ["held.py"]))

    def test_a_file_removed_during_the_preparation_stops_nothing(self):
        self.add(gone_py="x = 1\n", kept_py="x = 2\n")
        real = os.path.getsize
        def size(path):
            if Path(path).name == "gone.py":
                raise FileNotFoundError(2, "gone")
            return real(path)
        with patch.object(os.path, "getsize", size):
            self.assertEqual(list(validation.sources(self.repo, ["gone.py", "kept.py"], [])), ["kept.py"])

    def test_a_file_too_large_for_what_is_left_takes_no_place(self):
        self.add(a_py="a" * 40, b_py="b" * 40, c_py="c" * 10)
        with patch.object(validation, "MAX_SOURCES", 60), patch.object(validation, "MAX_RELATED", 2):
            self.assertEqual(list(validation.sources(self.repo, ["a.py", "b.py", "c.py"])), ["a.py", "c.py"])
        with patch.object(validation, "MAX_USES", 30):
            self.assertEqual(c.shown_uses({"a.js": ["1: a()"], "b.js": ["1: " + "b" * 40], "c.js": ["1: c()"]}),
                             ({"a.js": ["1: a()"], "c.js": ["1: c()"]}, ["b.js"]))

    def test_a_lead_without_any_line_comes_first(self):
        self.add(prices_py="def total(): return 1\n", rates_py="LIMIT = 1\n", a_both_py="import prices, rates\nprices.total()\nrates.LIMIT\n",
                 z_view_py="import rates\nrates.LIMIT\n" + "x = 1\n" * 3000)
        self.assertEqual(self.change(prices_py="def total(): return 2\n", rates_py="LIMIT = 2\n")["unread"], ["z_view.py", "a_both.py"])

    def test_a_default_export_is_told_not_followed(self):
        self.add(encode_py="def default(): pass\n", use_py="import encode\nencode.default()\n")
        for name, text in {"prices.ts": "export function total() {}\n", "api.ts": "export { total as default } from './prices'\n",
                           "shop.ts": "import calculate from './api'\ncalculate()\n",
                           "old.ts": "import './rates'\n// export { rate as former } from './rates'\nexport function former() {}\n",
                           "now.ts": "export { rate /* taxed */ as taxed } from './rates'\n", "rates.ts": "export function rate() {}\n",
                           "end.ts": "import { former } from './old'\nimport { taxed } from './now'\nformer(taxed())\n",
                           "typed.ts": "import { rate } from './rates'\nexport const amount = rate as Money\nexport const all = [rate as Money, 0]\n",
                           "split.ts": "/* Public\n*/ export /* API */ {\n  /* {stable} */ rate\n    as gross,\n  kept /* rate as lost */,\n} from './rates'\n",
                           "flat.ts": "import'./it//s';export{rate as flat}from'./rates'\n", "level.ts": "import { flat } from './flat'\n",
                           "lost.ts": "import { lost } from './split'\n",
                           "paid.ts": "import { gross } from './split'\n",
                           "money.ts": "import { Money } from './typed'\n",
                           "last.ts": "import { former } from './old'\nformer()\n",
                           "money.py": "def cost(): pass\n", "till.py": "from money import cost as default\ndefault()\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        for changed, found, cut in (({"prices.ts": {"total"}}, {"api.ts": ["1: export { total as default } from './prices'"]}, True),
                                    ({"api.ts": {tools.UNNAMED}}, {}, True), ({"encode.py": {"default"}}, {"use.py": ["2: encode.default()"]}, False),
                                    ({"money.py": {"cost"}}, {"till.py": ["1: from money import cost as default", "2: default()"]}, False),
                                    ({"rates.ts": {"rate"}}, {"now.ts": ["1: export { rate /* taxed */ as taxed } from './rates'"],
                                                              "old.ts": ["2: // export { rate as former } from './rates'"],
                                                              "end.ts": ["2: import { taxed } from './now'", "3: former(taxed())"],
                                                              "typed.ts": ["1: import { rate } from './rates'", "2: export const amount = rate as Money",
                                                                           "3: export const all = [rate as Money, 0]"],
                                                              "split.ts": ["3: /* {stable} */ rate", "4: as gross,", "5: kept /* rate as lost */,"],
                                                              "flat.ts": ["1: import'./it//s';export{rate as flat}from'./rates'"],
                                                              "level.ts": ["1: import { flat } from './flat'"], "paid.ts": ["1: import { gross } from './split'"]}, False)):
            with self.subTest(changed):
                shown, _, incomplete = validation.uses(self.repo, changed, list(changed))
                self.assertEqual((shown, incomplete), (found, cut))

    def test_a_renaming_that_cannot_be_read_is_told(self):
        for name, text in {"rates.ts": "export function rate() {}\n", "api.ts": "export { rate as gross } from './rates'\n",
                           "shop.vue": "<script>\nimport { rate as cost } from './rates'\n</script>\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", "api.ts", "rates.ts")
        with patch.object(tools, "run", return_value=None):
            shown, _, incomplete = validation.uses(self.repo, {"rates.ts": {"rate"}}, ["rates.ts"])
        self.assertEqual((list(shown), incomplete), (["api.ts"], True))
        self.assertFalse(validation.uses(self.repo, {"rates.ts": {"rate"}}, ["rates.ts"])[2])
        process.git(self.repo, "add", ".")
        self.assertTrue(validation.uses(self.repo, {"rates.ts": {"rate"}}, ["rates.ts"])[2])

    def test_a_renaming_from_another_module_stays_a_lead(self):
        for name, text in {"rates.ts": "export function rate() {}\n", "legacy.ts": "export function rate() {}\n",
                           "api.ts": "import { rate } from './rates'\nexport { rate as gross } from './legacy'\nexport { rate as net }\n",
                           "old.ts": "import { gross } from './api'\ngross()\n", "new.ts": "import { net } from './api'\nnet()\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        shown, leads, _ = validation.uses(self.repo, {"rates.ts": {"rate"}}, ["rates.ts"])
        self.assertEqual((sorted(shown), leads), (["api.ts", "new.ts"], ["api.ts", "legacy.ts", "old.ts"]))
        shown, leads, _ = validation.uses(self.repo, {name: {"rate"} for name in ("legacy.ts", "rates.ts")}, ["legacy.ts", "rates.ts"])
        self.assertEqual((sorted(shown), leads), (["api.ts", "new.ts", "old.ts"], []))
        self.add(rates_py="", legacy_py="", api_py="from rates import rate  # once rate as cost\nfrom legacy import (\n    rate as sum,\n)\nfrom .rates import rate as net\n",
                 old_py="import api\napi.sum()\n", new_py="import api\napi.net()\n", cost_py="import api\napi.cost()\n")
        shown, leads, _ = validation.uses(self.repo, {"rates.py": {"rate"}}, ["rates.py"])
        self.assertEqual([name for name in shown if name.endswith(".py")], ["api.py", "new.py"])
        self.assertEqual([name for name in leads if name.endswith(".py")], ["api.py", "old.py"])
        with patch.object(validation, "MAX_NAMING", 40):  # The end of a huge file is read by the tool alone.
            Path(self.repo, "api.ts").write_text("//" + "x" * 60 + "\nexport { rate as net } from './rates'\n")
            self.assertIn("new.ts", validation.uses(self.repo, {"rates.ts": {"rate"}}, ["rates.ts"])[0])

    def test_a_module_that_names_the_changed_one_confirms_nothing(self):
        for name, text in {"rates.ts": "export function rate() {}\n", "tax-rates.ts": "import { currency } from './rates'\nfunction rate() {}\nexport { rate }\n",
                           "api.ts": "export { rate as gross } from './tax-rates'\n", "shop.ts": "import { gross } from './api'\ngross()\n",
                           "billing.py": "from legacy import rate as net\nfrom money import (\n    rate  # public\n    as cost,\n)\n",
                           "till.py": "import billing\nbilling.net()\n", "desk.py": "import billing\nbilling.cost()\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        shown, leads, _ = validation.uses(self.repo, {"rates.ts": {"rate"}}, ["rates.ts"])
        self.assertEqual(("shop.ts" in shown, "shop.ts" in leads), (False, True))
        shown, leads, _ = validation.uses(self.repo, {"money/__init__.py": {"rate"}}, [])
        self.assertEqual(("till.py" in shown, "till.py" in leads, "desk.py" in shown), (False, True, True))

    def test_a_line_of_comment_marks_is_read_at_once(self):
        marks = "/" * 5000 + "\n" + "/* a */ " * 500 + "\n"  # In memory only: an antivirus can hold a file of blocks for seconds.
        self.add(use_py="from rates import (\n    rate  " + "#" * 5000 + "\n" + " " * 5000 + ",\n)\nrate()\n", rates_py="def rate(): pass\n")
        Path(self.repo, "use.ts").write_text("import { rate } from './rates'\nrate" + " \n" * 5000 + ";rate " + "/" * 5000 + "\nexport " + "/" * 5000 + "\n")
        process.git(self.repo, "add", ".")
        started = time.monotonic()
        validation.uses(self.repo, {"rates.py": {"rate"}, "rates.ts": {"rate"}}, [])
        self.assertFalse(tools.gives("export" + " \n" * 5000 + "rate" + " " * 5000 + "as" + " " * 5000 + ";", {"rate"}))
        self.assertFalse(tools.gives("export " + marks + " const rate " + marks, {"rate"}))
        self.assertFalse(tools.gives("// one line of prose\n" * 20000 + "export function rate() {}\n", {"rate"}))
        self.assertIsNone(tools.RENAMED.match("type " + marks))
        self.assertLess(time.monotonic() - started, 5)

    def test_a_module_is_named_by_its_whole_name_without_a_renaming(self):
        self.add(far_py="GLOB = '/*'\nfrom rates import (\n    rate" + "  # a long reason\n" * 40 + "    as gross,\n)\n", end_py="import far\nfar.gross()\n")
        for name, text in {"other.ts": "import { rate } from './tax-rates'\nrate()\n", "shop.ts": "import { rate } from './rates'\nrate()\n",
                           "dot.ts": "import { rate } from './rates.service'\nrate()\n", "js.ts": "import { rate } from './rates.js'\nrate()\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        shown, leads, _ = validation.uses(self.repo, {"rates.ts": {"rate"}, "rates.py": {"rate"}}, [])
        self.assertEqual((sorted(shown), "other.ts" in leads, "dot.ts" in leads), (["end.py", "far.py", "js.ts", "shop.ts"], True, True))

    def test_a_module_is_not_named_by_a_part_of_a_longer_path(self):
        for name, texts in {
                "a.ts": (["'./rates'", '"./rates.js"', "'./rates/index'", "'../rates/index.js'", "'./rates/'", "'../rates/tax/rates'", "it's from './rates'"],
                         ["'./rates.service'", "'./rates/helpers'", "'./rates.service/helpers'", "'./tax-rates'", "'./rates/$helpers'", "'./rates/fee table'",
                          "'./new rates'", "'socket.rates'", "'./tax.rates.js'", "rates.total()"]),
                "a.py": (["import rates", "from billing.rates import rate", "from .rates import rate", "from . import rates", "import billing.rates as r", "import os.path, billing.rates", "rates.total()"],
                         ["from rates.helpers import rate", "from rates.helpers \\\n    import rate", "from rates . helpers import rate",
                          "from rates \\\n    . helpers import rate", "import rates.helpers as helpers", "import os, rates.helpers as helpers"])}.items():
            for given, some in zip((True, False), texts):
                for text in some:
                    with self.subTest(text):
                        self.assertEqual(validation.named_in(["rates"], name, text), given)

    def test_a_changed_file_held_after_its_reading_is_told(self):
        Path(self.repo, "rates.ts").write_text("export function rate() {}\n")
        read = json.dumps([dict(path=os.path.join(self.repo, "rates.ts"), language="TypeScript", items=[
            dict(name="rate", range=dict(start=dict(line=0), end=dict(line=0)))])])
        diff = "--- a/rates.ts\n+++ b/rates.ts\n@@ -1 +1 @@\n-export function rate() { }\n+export function rate() {}\n"
        with patch.object(tools, "run", return_value=read), patch.object(tools, "open", side_effect=PermissionError(13, "held"), create=True):
            self.assertEqual(tools.changed_definitions(diff, None, self.repo), ({"rates.ts": {"rate", tools.UNNAMED}}, set()))
            self.assertEqual(tools.separators("rates.ts", [("rate", 1, 1)]) & {2, 3}, set())

    def test_a_name_imported_then_given_keeps_its_module(self):
        for name, text in {"rates.ts": "export function rate() {}\n", "legacy.ts": "export function rate() {}\n",
                           "api.ts": "import { currency } from './rates'\nimport { rate } from './legacy'\nexport { rate as net }\n",
                           "good.ts": "import { rate } from './rates'\nexport { rate as gross }\n",
                           "old.ts": "import { net } from './api'\nnet()\n", "new.ts": "import { gross } from './good'\ngross()\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        shown, leads, cut = validation.uses(self.repo, {"rates.ts": {"rate"}}, ["rates.ts"])
        self.assertEqual(("old.ts" in shown, "old.ts" in leads, "new.ts" in shown, cut), (False, True, True, False))
        for held in ("good.ts", "new.ts"):  # In the first search, then in the second.
            def read(path, *args, **kwargs):
                if Path(path).name == held:
                    raise PermissionError(13, "held")
                return open(path, *args, **kwargs)
            with self.subTest(held), patch.object(validation, "open", side_effect=read, create=True):
                _, leads, cut = validation.uses(self.repo, {"rates.ts": {"rate"}}, ["rates.ts"])
                self.assertEqual((held in leads, cut), (True, True))

    def test_a_name_of_the_package_itself_is_followed(self):
        for name, text in {"pkg/__init__.py": "def rate(): pass\n", "pkg/shop.py": "from . import rate as net\nnet()\n",
                           "pkg/deep/till.py": "from .. import rate as cost\ncost()\n", "pkg/deep/desk.py": "from . import rate as fee\nfee()\n"}.items():
            Path(self.repo, name).parent.mkdir(parents=True, exist_ok=True)
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        shown, _, _ = validation.uses(self.repo, {"pkg/__init__.py": {"rate"}}, [])
        self.assertEqual({name: len(lines) for name, lines in shown.items()}, {"pkg/__init__.py": 1, "pkg/shop.py": 2, "pkg/deep/till.py": 2, "pkg/deep/desk.py": 1})

    def test_a_package_named_main_is_not_its_parent(self):
        for name, text in {"pkg/__init__.py": "def rate(): pass\n", "pkg/main/__init__.py": "def rate(): pass\n",
                           "pkg/main/views.py": "from . import rate as net\nnet()\n", "shop.py": "from pkg.main import rate as fee\nfee()\n"}.items():
            Path(self.repo, name).parent.mkdir(parents=True, exist_ok=True)
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        for changed, lines in (("pkg/main/__init__.py", 2), ("pkg/__init__.py", 1)):
            with self.subTest(changed):
                shown, _, _ = validation.uses(self.repo, {changed: {"rate"}}, [])
                self.assertEqual((len(shown["pkg/main/views.py"]), len(shown["shop.py"])), (lines, lines))

    def test_an_alias_whose_module_is_not_read_stays_a_lead(self):
        for name, text in {"billing/Rates.kt": "class Rates\nfun rate() = 1\n",
                           "Shop.kt": "import billing.Rates\nimport legacy.rate as net\nfun total() = net()\n", "Till.kt": "import x.net\nfun pay() = net()\n"}.items():
            Path(self.repo, name).parent.mkdir(parents=True, exist_ok=True)
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        shown, leads, _ = validation.uses(self.repo, {"billing/Rates.kt": {"rate"}}, ["billing/Rates.kt"])
        self.assertEqual((shown, leads), ({"Shop.kt": ["2: import legacy.rate as net"]}, ["Shop.kt", "Till.kt"]))

    def test_a_graph_held_by_another_program_is_absent(self):
        Path(self.repo, "graphify-out").mkdir()
        Path(self.repo, "graphify-out", "graph.json").write_text("{}")
        for step in ("read_bytes", "is_file"):
            with self.subTest(step), patch.object(Path, step, side_effect=PermissionError(13, "held")):
                self.assertEqual(validation.graph_state(self.repo, "HEAD", []), (None, b""))

    def test_only_a_default_export_gives_without_a_name(self):
        for text, given in (("export { rate as default$ }", False), ("export { rate as default }", True), ("export { fee as default }", False),
                            ("export { rate // old\n as default }", True), ("export default$(rate)", False), ("export default rate;", True)):
            with self.subTest(text):
                self.assertEqual(tools.gives(text, {"rate"}), given)

    def test_a_definition_given_under_another_name_is_the_one_of_its_file(self):
        for name, text in {"rates.ts": "export function rate() {}\nexport { rate as fee }\n", "shop.ts": "import { net } from './api'\nnet()\n",
                           "api.ts": "import { currency } from './rates'\nfunction rate() {}\nexport { rate as net }\n", "till.ts": "import { fee } from './rates'\nfee()\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        shown, leads, _ = validation.uses(self.repo, {"rates.ts": {"rate"}}, ["rates.ts"])
        self.assertEqual(("shop.ts" in shown, "shop.ts" in leads, "till.ts" in shown), (False, True, True))

    def test_a_module_is_named_by_its_whole_name(self):
        for source, name in (("./tax-rates", "tax-rates"), ("./rates", "rates"), ("../rates.js", "rates"), ("./rates.service", "rates.service"),
                             ("./rates/index.js", "rates"), ("./index", "index"), ("../index", "index"), (".", "index"), ("./rates.mjs?v=1#eu", "rates"), ("socket.io", "socket.io"), ("@billing/current", "current")):
            with self.subTest(source):
                self.assertEqual(tools.named_by(source), name)

    def test_a_declaration_names_one_file(self):
        for origin, name, source, same in (
                ("pkg/index.ts", "pkg/shop.ts", "./index", True), ("pkg/index.js", "pkg/shop.ts", "./index.js", True), ("pkg/index.ts", "pkg/shop.ts", ".", True),
                ("pkg/index.ts", "pkg/deep/shop.ts", "..", True), ("other/index.ts", "pkg/shop.ts", "./index", False), ("index.ts", "shop.ts", "./index", True),
                ("index.ts", "shop.ts", ".", True), ("pkg/index.ts", "shop.ts", "./pkg", True),
                ("rates.js", "shop.js", "./rates/index.js", False), ("rates/index.js", "shop.js", "./rates.js", False), ("rates.mjs", "shop.js", "./rates.cjs", False),
                ("rates.mts", "shop.ts", "./rates.mjs", True),
                ("rates.ts", "shop.ts", "./rates/", False), ("rates.ts", "shop.ts", "./rates.js/", False), ("rates/index.ts", "shop.ts", "./rates/", True), ("rates.js", "shop.js", "./rates.js?raw#eu", True), ("view.tsx", "shop.ts", "./view.js", True), ("view.tsx", "shop.ts", "./view.jsx", True),
                ("search/index/index.ts", "search/shop.ts", "./index", True), ("search/index.ts", "search/shop.ts", "./index", True), ("a/rates.ts", "b/shop.ts", "./rates", False),
                ("a/rates.ts", "b/shop.ts", "../a/rates.js", True), ("a/rates.ts", "b/shop.ts", "@a/rates", True), ("io.ts", "shop.ts", "socket.io", False),
                ("rates.service.ts", "shop.ts", "./rates.service", True), ("pkg/index/__init__.py", "shop.py", "pkg/index", True),
                ("pkg/__init__.py", "shop.py", "pkg/index", False), ("pkg/index.py", "pkg/shop.py", "./__init__", False), ("pkg/index.py", "shop.py", "pkg/index", True),
                ("pkg/__init__.py", "pkg/shop.py", "./__init__", True), ("src/pkg/rates.py", "tests/shop.py", "pkg/rates", True)):
            with self.subTest(origin=origin, name=name, source=source):
                self.assertEqual(tools.same_module(origin, name, source), same)

    def test_an_entry_point_that_hands_a_definition_over_is_named_by_its_file(self):
        Path(self.repo, "src").mkdir(exist_ok=True)
        for name, text in {"src/prices.ts": "export function total() {}\nexport function total$() {}\n",
                           "src/main.ts": "export { total as calculate } from './prices'\n",
                           "src/shop.ts": "import { calculate } from './main'\ncalculate()\n",
                           "src/live.ts": "import { total$ } from './prices'\ntotal$()\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        found, leads, _ = validation.uses(self.repo, {"src/prices.ts": {"total"}}, ["src/prices.ts"])
        self.assertEqual((found, leads), ({"src/main.ts": ["1: export { total as calculate } from './prices'"],
                                          "src/shop.ts": ["1: import { calculate } from './main'", "2: calculate()"]}, []))

    def test_files_too_large_for_what_is_left_are_not_read(self):
        names = ["m%02d.py" % number for number in range(50)]
        self.add(**{name.replace(".", "_"): "x" * 40 for name in names})
        with patch.object(validation, "MAX_SOURCES", 60), patch.object(process, "git", wraps=process.git) as git:
            self.assertEqual(list(validation.sources(self.repo, names)), names[:1])
        self.assertEqual(git.call_count, 1)
        with patch.object(validation, "MAX_SOURCES", 60), patch.object(Path, "read_bytes", return_value=b"x" * 40) as read:
            validation.sources(self.repo, names)
        self.assertEqual(read.call_count, 1)

    def test_a_file_already_shown_takes_no_place_of_a_whole_one(self):
        self.add(prices_py="def total(): return 1\n", rates_py="LIMIT = 1\n", a_both_py="import prices, rates\nprices.total()\nrates.LIMIT\n",
                 z_view_py="import rates\nrates.LIMIT\n")
        with patch.object(validation, "MAX_RELATED", 1):
            evidence = self.change(prices_py="def total(): return 2\n", rates_py="LIMIT = 2\n")
        self.assertEqual((list(evidence["uses"]), list(evidence["sources"]), evidence["unread"]), (["a_both.py"], ["z_view.py"], ["a_both.py"]))

    def test_a_diff_too_long_to_send_hides_no_use(self):
        body = "".join("x%d = %d\n" % (i, i) for i in range(700))
        self.add(prices_py="def total(): return 1\n", shop_py="import prices\nprices.total()\n" + body)
        evidence = self.change(prices_py="def total(): return 2\n", shop_py="import prices\nprices.total()\n" + body.replace(" = ", " =  "))
        self.assertIn("files", evidence)
        self.assertEqual(evidence["uses"]["shop.py"], ["2: prices.total()"])

    def test_without_the_tool_a_changed_user_stays_a_lead(self):
        long = "x = 1\n" * 3000
        self.add(prices_py="def total(): return 1\n", shop_py="import prices\nprices.total()\n" + long)
        with patch.object(tools, "run", return_value=None):
            evidence = self.change(prices_py="def total(): return 2\n", shop_py="import prices\nprices.total()\n" + long + "y = 1\n")
        self.assertEqual(evidence["unread"], ["shop.py"])

    def test_two_changed_modules_of_the_same_name_stay_leads(self):
        for name in ("legacy", "feature"):
            Path(self.repo, name).mkdir()
        Path(self.repo, "legacy/service.py").write_text("LIMIT = 1\n")
        Path(self.repo, "feature/service.py").write_text("from legacy.service import LIMIT\n")
        process.git(self.repo, "add", ".")
        self.assertEqual(validation.related(self.repo, ["legacy/service.py", "feature/service.py"], []), (["feature/service.py"], False))

    def test_a_use_that_a_partial_diff_does_not_show_is_given(self):
        long = "x = 1\n" * 3000
        self.add(prices_py="def total(): return 1\n", shop_py="import prices\nprices.total()\n" + long + "def other(): return 1\n")
        evidence = self.change(prices_py="def total(): return 2\n", shop_py="import prices\nprices.total()\n" + long + "def other(): return 2\n")
        self.assertNotIn("whole_files", evidence)
        self.assertIn("2: prices.total()", evidence["uses"]["shop.py"])

    def test_a_definition_that_no_shown_line_holds_leaves_a_lead(self):
        self.add(prices_py="".join("def %s(): return 1\n" % name for name in ("one", "two", "three", "hook")),
                 shop_py="from prices import *\none()\ntwo()\nthree()\nregister(hook)\n")
        evidence = self.change(prices_py="".join("def %s(): return 2\n" % name for name in ("one", "two", "three", "hook")))
        self.assertEqual((evidence["uses"]["shop.py"][:3], evidence["unread"]), (["2: one()", "3: two()", "4: three()"], ["shop.py"]))

    def test_leads_left_out_are_counted(self):
        self.add(main_py="LIMIT = 1\n", **{"user%02d_py" % i: "from main import LIMIT\n" + "#" * 3000 for i in range(30)})
        evidence = self.change(main_py="LIMIT = 2\n")
        self.assertTrue(evidence["sources"])
        self.assertEqual(evidence["unread"][20:], ["and %d more" % (30 - 20 - len(evidence["sources"]))])

    def test_a_call_of_each_definition_is_among_the_lines_shown(self):
        self.add(prices_py="def total(): return 1\ndef rate(): return 1\n",
                 shop_py="from prices import total\nfrom prices import rate\n" + "total()\n" * 3 + "rate()\n")
        evidence = self.change(prices_py="def total(): return 2\ndef rate(): return 2\n")
        self.assertEqual(evidence["uses"], {"shop.py": ["3: total()", "6: rate()", "1: from prices import total", "and 3 more lines"]})

    def test_the_users_of_a_package_are_found_by_its_folder(self):
        Path(self.repo, "ui").mkdir()
        for name, text in {"ui/__init__.py": "LIMIT = 1\n", "shop.py": "from ui import LIMIT\n"}.items():
            Path(self.repo, name).write_text(text)
        process.git(self.repo, "add", ".")
        self.assertEqual(validation.related(self.repo, ["ui/__init__.py"], ["ui/__init__.py"]), (["shop.py"], False))
        self.add(test_app_py="from main import app\n")
        self.assertEqual(validation.related(self.repo, ["src/main.py"], ["src/main.py"])[0], ["test_app.py"])
        self.assertTrue(validation.related(self.repo, ["module%d.py" % i for i in range(21)], [])[1])

    def test_the_graph_of_this_tree_is_used(self, key="current"):
        self.policy["checks"] = [dict(name="Graphify", stage="before", argv=[sys.executable, "-c", "pass"])]
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)
        with patch.object(validation, "preflight", return_value=([], key)), patch.object(validation, "graph_state", return_value=("current", b"{}")), \
                patch.object(c, "change_evidence", return_value={}) as change:
            self.go()
        self.assertEqual(change.call_args.kwargs["graph"], b"{}" if key == "current" else None)

    def test_a_graph_of_an_earlier_tree_is_not_used(self):
        self.test_the_graph_of_this_tree_is_used("former")

    def test_a_change_that_git_cannot_show_whole_is_still_reviewed(self, failure=process.TooLong("git diff exceeded the output limit")):
        self.add(prices_py="LIMIT = 1\n", shop_py="from prices import LIMIT\n")
        real = process.git
        def cut(path, *args, **kwargs):
            if args[0] == "diff" and "--no-ext-diff" in args:
                raise failure
            return real(path, *args, **kwargs)
        with patch.object(process, "git", side_effect=cut):
            evidence = self.change(prices_py=None)
        self.assertEqual((evidence["files"], list(evidence["sources"]), evidence["incomplete_search"]), (["prices.py"], ["shop.py"], True))

    def test_a_change_that_git_shows_too_late_is_still_reviewed(self):
        self.test_a_change_that_git_cannot_show_whole_is_still_reviewed(subprocess.TimeoutExpired("git", 30))

    def test_a_constant_removed_during_a_move_keeps_the_text_search(self):
        body = "".join("def f%d():\n    return %d\n" % (i, i) for i in range(9))
        self.add(prices_py="LIMIT = 1\n" + body, shop_py="import prices as p\np.LIMIT\n")
        evidence = self.change(prices_py=None, amounts_py=body)
        self.assertIn("rename from", evidence["diff"])
        self.assertIn("shop.py", evidence["unread"])

    def test_a_file_moved_without_any_other_change_breaks_its_importers(self):
        self.add(prices_py="LIMIT = 1\ndef total(): return 1\n", shop_py="import prices\nprices.total()\n", other_py="x = 1\n",
                 cart_py="from prices import LIMIT\n", alias_py="import prices as p\np.total()\n")
        process.git(self.repo, "config", "diff.renames", "false")
        evidence = self.change(prices_py=None, amounts_py="LIMIT = 1\ndef total(): return 1\n")
        self.assertNotIn("\n@@", evidence["diff"])
        self.assertEqual(evidence["uses"], {"alias.py": ["1: import prices as p", "2: p.total()"],
                                            "cart.py": ["1: from prices import LIMIT"], "shop.py": ["1: import prices", "2: prices.total()"]})

    def test_a_side_that_the_tool_did_not_read_keeps_the_text_search(self):
        self.add(prices_py="def old(): return 1\ndef total(): return 1\n", shop_py="import prices\nprices.old()\n")
        def half(name, args, timeout=20):
            return json.dumps([entry for entry in json.loads(outline(name, args)) if "/before/" not in entry["path"]])
        with patch.object(tools, "run", side_effect=half):
            evidence = self.change(prices_py="def new(): return 1\ndef total(): return 1\n")
        self.assertEqual((list(evidence["sources"]), evidence["incomplete_search"]), (["shop.py"], True))
        diff = "--- a/prices.py\n+++ b/prices.py\n@@ -1 +1 @@\n-LIMIT = 1\n+LIMIT = 2\n"
        for tool, names in (("ast-grep", {tools.UNNAMED}), (None, set())):  # A tool that failed is told, one that is absent never was asked.
            with self.subTest(tool), patch.object(tools, "run", return_value=None), patch.object(tools, "program", return_value=tool):
                found, explained = tools.changed_definitions(diff, self.repo, self.repo)
                self.assertEqual((found.get("prices.py", set()), explained), (names, set()))

    def test_a_file_that_no_tool_understands_keeps_the_text_search(self):
        self.add(caller_py="open('answer')")
        self.go()
        evidence = self.reviews()[0][2]
        self.assertEqual(evidence["sources"], {"caller.py": "open('answer')"})
        self.assertNotIn("uses", evidence)

    def test_without_the_tool_the_evidence_is_the_former_one(self):
        self.add(prices_py="def total(): return 1\n", shop_py="import prices\nprices.total()\n")
        with patch.object(tools, "run", return_value=None):
            evidence = self.change(prices_py="def total(): return 2\n")
        self.assertEqual(list(evidence["sources"]), ["shop.py"])
        self.assertNotIn("uses", evidence)

    def test_the_prompt_says_what_the_lines_are_worth(self):
        said = "can show namesakes and miss renamed or indirect uses"
        self.assertIn(said, c.audit_prompt(dict(tree="t", uses={"a": ["1: b"]})))
        self.assertNotIn(said, c.audit_prompt(dict(tree="t")))


@test_lot3.only_own_tests
class Locate(test_lot3.NaturalScope):
    """A name that many files use is located by its definition: no separate planning call."""

    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(tools, "run", side_effect=outline))
        users = {name: "from src.prices import total_price\ntotal_price()" for name in ("one", "two", "three")}
        self.sources(prices="def total_price(): pass", **users)

    def test_the_definition_locates_a_widely_used_name(self):
        self.assertEqual(validation.locate(self.repo, ["src/"], "Corrige total_price"), ["src/prices.py"])
        self.target = "src/prices.py"
        code, out, err = self.cli("Corrige l'arrondi de total_price", criteria=["done"], commit=False)
        self.assertEqual((code, out[0]["budget_needed"]["minimum"], out[0]["paths"]), (0, 2, ["setup.cfg", "src/"]), err)

    def test_an_unknown_or_ambiguous_definition_keeps_the_plan(self):
        self.assertEqual(validation.locate(self.repo, ["src/"], "Corrige total_price et `pass`"), [])
        self.sources(**{name: "def total_price(): pass" for name in ("one", "two", "three")})
        self.assertEqual(validation.locate(self.repo, ["src/"], "Corrige total_price"), [])
        with patch.object(tools, "run", return_value=None):
            self.assertEqual(validation.locate(self.repo, ["src/"], "Corrige total_price"), [])

    def test_a_protected_file_is_not_parsed_to_locate(self):
        process.git(self.repo, "mv", "src/three.py", "src/credentials.py")
        with patch.object(tools, "run", side_effect=outline) as run:
            self.assertEqual(validation.locate(self.repo, ["src/"], "Corrige total_price"), [])
        self.assertTrue(run.called)
        self.assertNotIn("credentials", str(run.call_args_list))

    def test_a_partial_answer_does_not_locate(self):
        """Even when the missing file is of another language: it can hold a second definition."""
        process.git(self.repo, "mv", "src/three.py", "src/three.js")
        def partial(name, args, timeout=20):
            return json.dumps([entry for entry in json.loads(outline(name, args)) if "three" not in entry["path"]])
        with patch.object(tools, "run", side_effect=partial):
            self.assertEqual(validation.locate(self.repo, ["src/"], "Corrige total_price"), [])


if __name__ == "__main__":
    unittest.main()
