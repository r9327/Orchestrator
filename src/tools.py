"""Optional local programs that spare work to the agents. Without them the engine does the same work, less precisely.

The engine runs them, so no agent installs or loads one. Their output is data: it gives no right and approves nothing.
"""
import ast
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib
import warnings

from . import metrics, process, settings

NAMES = ("ast-grep", "gitleaks")
FOLDER = os.path.join(settings.DATA_ROOT, "agent-orchestrator", "tools")  # Installed for the engine alone.
MAX_PARSED = 80  # Files parsed at once: more would not be a precise question, nor fit in a Windows command.
# Files that import each other by name, by family.
FAMILIES = ({".py"}, {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts", ".vue"}, {".java", ".kt"}, {".rb"}, {".php"})
IMPORTED_BY_NAME = set().union(*FAMILIES)
UNSPECIFIC = {"__init__", "index", "main"}  # File names that say nothing about their content.
RENAME = re.compile(r"(?m)^rename from (.+)\nrename to (.+)$")
# Methods that the users of a class call without writing their name.
IMPLICIT = re.compile(r"\.py __(?:init|new)__|\.php __construct|\.rb initialize|\.\w+ constructor")
UNNAMED = "*"
# Each comment has one way to match: with two, a line of slashes would take minutes.
BLANK = r"\s|//[^\n]*(?:\n|$)|/\*(?:(?!\*/)[\s\S])*\*/"
SPACE = "(?:" + BLANK + ")+"
# What a JavaScript module gives without a name: its users choose one, so that no search of a word finds them.
DEFAULT = re.compile(r"\b(?:export" + SPACE + r"default(?![\w$])|(?:export|module\.exports)\s*=(?!\s*\{))(.*)|(?:(?<![\w$])([\w$]+)[ \t]+)?\bas" + SPACE + r"default(?![\w$])")
NAMED = re.compile(r"\s*(?:(?:async\s+)?function\s*\*?\s*([\w$]+)|(?:abstract\s+)?class\s+([\w$]+)|([\w$]+)\s*;)")
RENAMED = re.compile(r"(?:type" + SPACE + r"(?!as(?![\w$])))?([\w$]+)(?![\w$])[\s\S]*?\bas\b[\s\S]*?([\w$]+)$")
LISTS = "import_statement, export_statement:has(export_clause), import_specifier, export_specifier, import_statement > string, export_statement > string, import_clause > identifier, namespace_import > identifier"
HUNK = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def program(name):
    """Path of a tool: the configured one, else the one of FOLDER or of the PATH. None when it is absent or turned off."""
    chosen = settings.TOOLS.get(name, True)
    file = name + ".exe" * (os.name == "nt")  # A script of the same name, earlier in the PATH, must not hide it.
    found = shutil.which(chosen) if isinstance(chosen, str) else chosen and (shutil.which(file, path=FOLDER) or shutil.which(file))
    # Windows also looks in the current folder, which can be the repository.
    return found if found and os.path.isabs(found) and not found.lower().endswith((".cmd", ".bat", ".ps1")) else None


def describe():
    """State of each tool, without starting any."""
    return {name: "DISABLED" if settings.TOOLS.get(name) is False else "AVAILABLE" if program(name) else "ABSENT" for name in NAMES}


def run(name, args, timeout=20):
    """Output of a tool, or None: the caller then uses its own means. A failure stays visible in the costs of the run."""
    binary = program(name)
    if not binary:
        return None
    try:
        with metrics.span(name):  # Started beside its binary: a settings file of the repository is not read.
            code, output, _ = process.run_local([binary, *args], os.path.dirname(binary), timeout, None, None, separate=True)
        if (not code or code == 1 and name == "ast-grep" and output.strip() == "[]") and not output.startswith("...[earlier output truncated]"):  # 1: nothing found.
            return output
    except (OSError, subprocess.TimeoutExpired):
        pass
    with metrics.span(name + " failed"):
        return None


def definitions(paths):
    """{path: [(name, first line, last line)]} of these absolute paths. A file that is not understood is absent."""
    paths = [path for path in paths if os.path.isfile(path)]
    if len(paths) > MAX_PARSED and program("ast-grep"):
        with metrics.span("ast-grep skipped"):
            return {}
    if not 0 < len(paths) <= MAX_PARSED:
        return {}
    output = run("ast-grep", ["outline", "--json=compact", "--items", "structure", *paths])
    found = {}
    try:
        for entry in json.loads(output or "[]"):
            items = () if entry["language"] == "Markdown" else entry["items"]  # Its titles are not used elsewhere.
            found[os.path.normpath(entry["path"])] = [
                (item["name"], item["range"]["start"]["line"] + 1, item["range"]["end"]["line"] + 1)
                for top in items for item in (top, *top.get("members", ()))]
    except (ValueError, KeyError, TypeError, AttributeError):
        with metrics.span("ast-grep failed"):
            return {}
    return found


def renamings(root, names):
    """{file: {(name, other name, module it comes from or "")}} of the imports and exports of these Python and JavaScript files.

    A file that is not understood is absent."""
    paths = {os.path.abspath(os.path.join(root, name)): name for name in names if not name.endswith((".py", ".vue"))}
    found = {}
    for name in (name for name in names if name.endswith(".py")):
        try:
            with warnings.catch_warnings(action="ignore"):
                nodes = ast.walk(ast.parse(Path(root, name).read_bytes()))
        except (OSError, ValueError, SyntaxError, RecursionError, MemoryError):
            continue
        found[name] = {(one.name, one.asname, "./" * bool(node.level) + "../" * (node.level - 1) + (node.module or "__init__").replace(".", "/"))
                       for node in nodes if isinstance(node, ast.ImportFrom) for one in node.names if one.asname}
    output = run("ast-grep", ["run", "--kind", LISTS, "--json=compact", *paths]) if 0 < len(paths) <= MAX_PARSED else None
    if output is None:
        return found
    try:
        entries = [(entry["file"], entry["range"]["byteOffset"], entry["text"]) for entry in json.loads(output)]
        declarations, end = [], (None, 0)
        for file, place, text in sorted(entries, key=lambda entry: (entry[0], entry[1]["start"], -entry[1]["end"])):
            if file != end[0] or place["start"] >= end[1]:
                end = file, place["end"]
                declarations.append([paths[os.path.normpath(file)], [], "", text.startswith("import")])
            elif text[0] in "'\"":
                declarations[-1][2] = text[1:-1]
            else:
                match = RENAMED.match(text)
                declarations[-1][1].append(match.groups() if match else (text.split()[-1],) * 2)
        read = {name: set() for name in paths.values()}
        given = {(name, here): source for name, pairs, source, imported in declarations if imported for _, here in pairs}
        for name, pairs, source, _ in declarations:  # A name can be imported by a declaration and given by another.
            read[name].update((one, other, source or given.get((name, one), "")) for one, other in pairs if one != other)
    except (ValueError, KeyError, TypeError):
        with metrics.span("ast-grep failed"):
            return found
    return {**found, **read}


def bare(path, entry):
    """A path without its extension, nor the name of the file that stands for its folder."""
    path = path[:-len(Path(path).suffix)] if Path(path).suffix in IMPORTED_BY_NAME else path
    return re.sub(r"(^|/)%s$" % entry, "", path.rstrip("/"))


def named_by(path):
    """The word by which a path in quotes names a JavaScript module."""
    word = bare(re.split("[?#]", path)[0], "index").rpartition("/")[2]
    return word if word.strip(".") else "index"


def same_module(origin, name, source):
    """Whether the module that a declaration of this file names is this changed file: by its place when it is relative, else by its last word."""
    entry = "__init__" if origin.endswith(".py") else "index"
    if not source.startswith("."):
        return bare(source, entry).rpartition("/")[2] == bare(origin, entry).rpartition("/")[2]
    stem, kind = os.path.splitext(origin)
    folder, _, last = stem.rpartition("/")
    source = re.split("[?#]", source)[0]  # A bundler reads what follows, not the disk.
    names = set() if source.endswith("/") else {origin, stem}  # Only a folder is written with a slash.
    names |= {folder or "."} if last == entry else set()
    if "ts" in kind and not source.endswith("/"):  # TypeScript imports the file that it will give.
        names |= {stem + kind.replace("ts", "js"), stem + kind.replace("ts", "js").rstrip("x")}
    return os.path.normpath(os.path.join(os.path.dirname(name), source)).replace("\\", "/") in names


def module(name):
    """The word that imports a file: its name, or its folder for the file that stands for it."""
    path = Path(name)
    return path.parent.name if path.stem in UNSPECIFIC and path.parent.name else path.stem


def changed_lines(diff):
    """{file: ({removed line: text}, {added line: text})} of a Git diff, each under the name of its side. A quoted name is left out."""
    found, sides, old, new, left = {}, (), 0, 0, [0, 0]
    names = [None, None]
    for line in diff.split("\n"):
        if left[0] > 0 or left[1] > 0:  # Inside a hunk, whatever a line looks like.
            mark = line[:1]
            if mark in ("-", "+"):
                side = mark == "+"
                sides[side][new if side else old] = line[1:]
            if mark != "+" and mark != "\\":
                old, left[0] = old + 1, left[0] - 1
            if mark != "-" and mark != "\\":
                new, left[1] = new + 1, left[1] - 1
        elif line.startswith(("--- a/", "+++ b/", "--- /dev/null", "+++ /dev/null")):
            names[line[0] == "+"] = line[6:].rstrip("\t") if line[4:6] in ("a/", "b/") else None
        elif line.startswith("diff --git "):
            names = [None, None]
        elif match := HUNK.match(line):
            old, count, new, added = (int(value or 1) for value in match.groups())
            left = [count, added]
            sides = [found.setdefault(name, ({}, {}))[side] for side, name in enumerate(names)]
    found.pop(None, None)
    return found


def gives(text, names):
    """Whether a JavaScript module may give one of these definitions without its name. In doubt, as without a semicolon or beside a comment, it does."""
    for match in DEFAULT.finditer(text):
        named = match if match[2] else NAMED.match(match[1] or "")
        if not named or named[named.lastindex] in names:
            return True
    return False


def text_of(path):
    """None when another program holds the file since the tool read it."""
    try:
        with open(path, encoding="utf-8", errors="replace") as source:
            return source.read()
    except OSError:
        return None


def separators(path, items):
    """The blank lines that only stand between two definitions, or at an end of the file: elsewhere, one can be a part of a value."""
    texts = (text_of(path) or "").split("\n")
    starts, ends = {item[1] for item in items} | {len(texts) + 1}, {item[2] for item in items} | {0}
    found, before = set(), 0
    for number in range(1, len(texts) + 2):
        if number > len(texts) or texts[number - 1].strip():
            if before in ends and number in starts:
                found.update(range(before + 1, number))
            before = number
    return found


def changed_definitions(diff, before, after):
    """{file: names} that the change adds, edits or removes, and the files that these names explain whole.

    before and after are folders with both versions. A file is not explained when it also changed outside its
    definitions, or when no tool understands one side of it. A document is, without any name: nothing uses its titles.
    """
    lines, found, moved = changed_lines(diff), {}, set()
    for old, new in RENAME.findall(diff):  # Its users name its module, then all that it defines.
        if Path(old).suffix in IMPORTED_BY_NAME:
            found[old], found[new] = {module(old)}, set()
            lines.setdefault(old, ({}, {}))[0][0] = ""  # The former version is read even without any removed line.
            moved.add(old)
    paths = {os.path.abspath(os.path.join(folder, name)): (name, touched[side])
             for name, touched in lines.items() for side, folder in enumerate((before, after)) if folder and touched[side]}
    known = definitions(paths)
    if known.keys() - paths.keys():
        return {}, set()
    loose = {name for name, touched in lines.items() for side, folder in enumerate((before, after)) if touched[side] and (
        not folder or os.path.abspath(os.path.join(folder, name)) not in known)}
    for path in paths.keys() - known.keys() if known or program("ast-grep") else ():  # What it held is not known. Without the tool, nothing was asked.
        if Path(path).suffix in IMPORTED_BY_NAME:
            found.setdefault(paths[path][0], set()).add(UNNAMED)
    for path, items in known.items():
        name, touched = paths[path]
        document = name.lower().endswith((".md", ".mdx", ".markdown"))
        names, gaps = found.setdefault(name, set()), None
        if name in moved:
            names.update(item[0] for item in items)
        for line, text in touched.items():
            around = sorted((item for item in items if item[1] <= line <= item[2]), key=lambda item: item[2] - item[1])
            if around:  # The innermost one: a changed method does not name its class, unless its users only write this one.
                names.update(item[0] for item in around[:1 + bool(IMPLICIT.fullmatch(Path(name).suffix + " " + around[0][0]))])
            elif not document and line:
                loose |= {name} if text.strip() or line not in (gaps := separators(path, items) if gaps is None else gaps) else set()
        if names and Path(name).suffix in FAMILIES[1]:
            text = text_of(path)
            if text is None or gives(text, names):
                loose.add(name)
                names.add(UNNAMED)
    return found, found.keys() - loose


# A repository or its user can hide a text from the diffs. These settings read the attributes of nothing.
NO_ATTRIBUTES = ("--attr-source=4b825dc642cb6eb9a060e54bf8d69288fbee4904", "-c", "core.attributesFile=")
RULES = "[extend]\nuseDefault = true\n"


def unguarded():
    """Whether config.json asks for Gitleaks, by true or a path, and it is absent: it was a gate, not a help."""
    return bool(settings.TOOLS.get("gitleaks")) and not program("gitleaks")


def judge():
    """What decides of a secret besides the change: a saved proof does not outlive it."""
    binary = program("gitleaks")
    if not binary:
        return unguarded() or None
    found, paths = [], [binary, os.path.join(os.path.dirname(binary), "gitleaks.toml")]
    for path in paths:
        if os.path.isfile(path):
            with open(path, "rb") as source:
                found.append([path, hashlib.file_digest(source, "sha256").hexdigest()])
            if path != binary:  # Rules can extend those of another file.
                with contextlib.suppress(ValueError, AttributeError), open(path, encoding="utf-8") as source:
                    extended = tomllib.loads(source.read()).get("extend", {}).get("path")
                    if isinstance(extended, str):  # Gitleaks runs beside its program.
                        extended = os.path.join(os.path.dirname(binary), extended)
                        paths += [extended] * (extended not in paths)
    return found


def added_texts(root, base, tree, folder):
    """{file: text} of what a change adds, each line at its own number. A text that Git does not show is an error."""
    whole, wide = os.path.join(folder, "diff"), {}  # In a file, because a large change exceeds the output limit.
    process.git(root, *NO_ATTRIBUTES, "diff", "--no-ext-diff", "--no-textconv", "-M", "-U0", "--output=" + whole, base, tree)
    with open(whole, encoding="utf-8", errors="replace", newline="") as source:
        diff = source.read()
    lines = changed_lines(diff)
    if "\n@@ " in diff and not lines:
        raise ValueError("unknown diff")
    for name in re.findall(r"(?m)^Binary files .* and b/(.*) differ$", diff):
        with open(os.path.join(root, name), "rb") as source:
            start = source.read(8000)
            if start[:2] in (b"\xff\xfe", b"\xfe\xff"):  # Windows writes such texts. Git cannot tell their lines, so all count.
                wide[name] = (start + source.read()).decode("utf-16", errors="replace")
            elif b"\0" not in start:  # How Git recognises a binary file.
                raise ValueError("hidden text")
    return wide | {name: "\n".join(added.get(number, "") for number in range(1, max(added) + 1)) for name, (_, added) in lines.items() if added}


def secrets(root, base, tree):
    """The rule, file and line of each secret that a change adds, never its value.

    Gitleaks only reads the added lines, in a private copy. So a former secret does not stop another work, and the
    change cannot bring the rules that judge it: they are those of gitleaks.toml beside the program, else the usual ones.
    None is a failure: nothing was read.
    """
    binary = program("gitleaks")
    if not binary:
        return None if unguarded() else []
    try:
        with tempfile.TemporaryDirectory() as folder:
            change, rules = os.path.join(folder, "change"), os.path.join(os.path.dirname(binary), "gitleaks.toml")
            for line in process.git(root, "worktree", "list", "--porcelain").splitlines():
                name, _, checkout = line.partition(" ")  # A delivered change could bring its rules in any of them.
                if name == "worktree" and Path(binary).resolve().is_relative_to(Path(checkout).resolve()):
                    raise ValueError("a gate inside the repository")
            os.mkdir(change)
            for name, text in added_texts(root, base, tree, folder).items():
                path = os.path.join(change, name)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8", newline="\n") as target:
                    target.write(text)
            if not os.path.isfile(rules):  # Always named: Gitleaks would else read the ones of its environment.
                rules = os.path.join(folder, "rules.toml")
                with open(rules, "w", encoding="utf-8") as target:
                    target.write(RULES)
            output = run("gitleaks", ["dir", "--no-banner", "--redact", "--ignore-gitleaks-allow", "--gitleaks-ignore-path", folder,
                                      "--exit-code", "0", "--log-level", "error", "--report-format", "json", "--report-path", "-",
                                      "--config", rules, change])
            if output is None:  # Already counted.
                return None
            report = json.loads(output)
            if not isinstance(report, list):
                raise ValueError("unknown report")
            return sorted({"%s:%d %s" % (os.path.relpath(item["File"], change).replace(os.sep, "/"), item["StartLine"], item["RuleID"])
                           for item in report})
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        with metrics.span("gitleaks failed"):
            return None
