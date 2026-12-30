"""Where to look: the files of a request, the uses of a change. Text searches that spare readings to the agents, never a proof."""
from itertools import zip_longest
import json
import os
from pathlib import Path
import re
import subprocess

from . import metrics, process, tools, workspace

SHORT_PLAN_FILES = 3
MAX_SOURCES = 12000
MAX_RELATED = 20
MAX_WORDS = 20  # Names of modules searched at once.
MAX_USES = 4000
MAX_LINE = 160
MAX_SHOWN = 3  # Lines shown of each file.
MAX_NAMING = 1_000_000  # Characters read to see whether a file names a module. After them, it is only a lead.


class Incomplete(RuntimeError):
    """A reading hint could not be computed whole. The work goes on without it."""


@metrics.span("git")
def mentions(root, words, *paths):
    """Tracked files that contain one of these words."""
    return set(filter(None, grep(root, words, "-l", *paths).split("\0")))


def grep(root, words, form, *paths):
    """Search whole words in the tracked files of this checkout. Reading them is faster than reading the Git index.

    A search that is cut or too long raises Incomplete: a part of the answer would look like the whole.
    """
    if not words:
        return ""
    try:
        code, output, error = process.run_local(["git", "-C", str(root), "grep", "--no-color", "--no-column", form, "-I", "-z", "-w", "-F", *(
            part for word in sorted(words) for part in ("-e", word)), "--", *paths], None, 30, None, None, separate=True)
    except (subprocess.TimeoutExpired, process.NotLaunched) as exc:  # Windows refuses a command with too many words.
        raise Incomplete("text search not done") from exc
    if output.startswith("...[earlier output truncated]"):
        raise Incomplete("too many results")
    if code not in (0, 1) or error.strip() and code:  # 1 alone means that nothing was found.
        raise Incomplete("text search failed")
    return output


@metrics.span("context")
def locate(root, paths, objective):
    """Find the few files that a request without a path is about, from the names that it uses. No call.

    A file name counts, and so does a word written like code. An ordinary word proves nothing. This never
    changes what may be written: it only tells whether the request is narrow. When too many files use a name,
    those that define it are the answer. Too many files, or a name without a known definition, is no answer.
    """
    folders = [p for p in paths if p.endswith("/")]
    if not folders:
        return []
    names = set(re.findall(r"[^\W\d]\w{2,}", objective)) - tools.UNSPECIFIC
    code = {name for name in names if re.search(r"\w_\w|[a-z][A-Z]", name)
            or re.search(r"`%s`|\b%s\(" % (name, name), objective)}
    tracked = process.git(str(root), "ls-files", "-z", "--", *folders).split("\0")
    named = {name for name in tracked if Path(name).stem in names}
    try:
        using = mentions(root, code, *folders)
    except Incomplete:
        return []
    if len(named | using) > SHORT_PLAN_FILES >= len(named):
        paths = {os.path.abspath(os.path.join(root, name)): name for name in using}
        outlines = tools.definitions([path for path, name in paths.items() if sendable(name)])
        defined = [(name, paths.get(path)) for path, items in outlines.items() for name, _, _ in items]
        if code <= {name for name, _ in defined} and paths.keys() <= outlines.keys():  # A missing file could define it too.
            using = {path for name, path in defined if name in code}
    found = named | using
    return sorted(found) if len(found) <= SHORT_PLAN_FILES else []


@metrics.span("context")
def related(root, files, changed, graph=None):
    """The tracked files that may use these ones, and whether a search was cut. changed holds what the reviewer already gets.

    Git finds those that name a module, and graph, the content of a fresh one, the linked ones. This is a reading hint, never a proof. It costs no call.
    """
    words = {tools.module(name) for name in files} | ({Path(name).stem for name in files} - {"__init__", "index"})
    found, linked, cut = set(), set(), len(words) > MAX_WORDS
    try:
        found = mentions(root, sorted(words)[:MAX_WORDS])
    except Incomplete:
        cut = True
    try:
        data, asked = json.loads(graph or b'{"nodes": []}'), set(files)
        source = {node.get("id"): str(node.get("source_file") or "").replace("\\", "/") for node in data["nodes"]}
        for link in data.get("links") or data.get("edges") or ():
            ends = {source.get(link.get("source")), source.get(link.get("target"))}
            if ends & asked:
                linked |= ends
    except (ValueError, KeyError, TypeError, AttributeError):  # Another form of graph: the text search is enough.
        cut = True
    kinds = {Path(name).suffix for name in files}  # A caller is written like the changed file: documents come last.
    sides = [sorted(side - {*changed, "", None}, key=lambda name: (Path(name).suffix not in kinds, name)) for side in (linked, found)]
    # One of each in turn: no search takes all the places.
    return list(dict.fromkeys(name for pair in zip_longest(*sides) for name in pair if name)), cut


def alike(one, other):
    """Whether these two files can be written in the same language."""
    kinds = {Path(one).suffix, Path(other).suffix}
    return len(kinds) == 1 or any(kinds <= family for family in tools.FAMILIES)


@metrics.span("context")
def uses(root, changed, files):
    """{file: ["line: text"]} of the lines outside these files that name a changed definition, the leads, and whether the search is incomplete.

    A text search, not a resolver: an indirect use is not there. Where a file is imported by its name, a file that never writes
    this name is only a lead, like one with more lines than it shows. A definition that is renamed, or given without its name,
    can have users that no word finds: the reviewer is then told to look for them.
    """
    found, leads, texts, incomplete = {}, set(), {}, any(tools.UNNAMED in names for names in changed.values())
    changed = {origin: names - {tools.UNNAMED} for origin, names in changed.items()}
    lines = {}
    for entry in grep(root, set().union(*changed.values()), "-n").split("\n"):
        name, _, rest = entry.partition("\0")
        number, _, text = rest.partition("\0")
        if rest and not number.isdigit():
            raise Incomplete("unknown answer of the text search")
        if text:
            lines.setdefault(name, []).append((int(number), text.strip()))

    def text_of(name):
        if name not in texts:
            texts[name] = ""
            if not sendable(name):
                return ""
            try:
                with open(Path(root, name), encoding="utf-8", errors="replace") as source:
                    texts[name] = source.read(MAX_NAMING)
            except OSError:  # Git could read it, not this process: it stays a lead.
                pass
        return texts[name]

    for origin, names in changed.items():
        if not names:
            continue
        word = re.compile(r"(?<![\w$])(?:%s)(?![\w$])" % "|".join(map(re.escape, sorted(names))))
        renamed = re.compile(word.pattern + r"\s+as\s")
        held = {name: hits for name, some in lines.items() if (
            hits := [(number, text, match.start()) for number, text in some if (match := word.search(text))])}
        modules = {tools.module(origin), Path(origin).stem} - tools.UNSPECIFIC
        by_name = Path(origin).suffix in tools.IMPORTED_BY_NAME and modules

        def names_module(text):
            return bool(re.search(r"(?<!\w)(?:%s)(?!\w)" % "|".join(map(re.escape, modules)), text))
        if by_name:  # A package often gives the definitions of its files: its name then counts too.
            modules |= {tools.module(name) for name in held if tools.module(name) != Path(name).stem and names_module(text_of(name))}
        for name, hits in held.items():
            code = alike(name, origin)
            if code and renamed.search(text_of(name)):
                incomplete = True
                leads.add(name)
            if name in files:  # The reviewer has it.
                continue
            if not sendable(name) or by_name and not names_module(text_of(name)):
                leads |= {name} if code or not sendable(name) else set()
                continue
            rank, kept = found.setdefault(name, [not code, {}])
            found[name][0] = min(rank, not code)
            for number, text, start in hits:  # The calls first, then the imports.
                part = text[max(0, start - MAX_LINE // 2):][:MAX_LINE]
                kept[text.startswith(("import ", "from ")), number] = "%d: %s" % (number, part)
                if len(word.findall(part)) < len(word.findall(text)):
                    leads.add(name)
    leads |= {name for name, (_, kept) in found.items() if len(kept) > MAX_SHOWN}
    answer = {name: [kept[number] for number in sorted(kept)] for name, (_, kept) in sorted(found.items(), key=lambda item: (item[1][0], item[0]))}
    return answer, sorted(leads - set(files)), incomplete


def sendable(name):
    """Whether the text of this file can be sent: a name that could hold a secret is given, never its text."""
    try:
        workspace.check_paths([name], {})
    except RuntimeError:
        return False
    return True


def sources(root, names, rules=()):
    """Text of at most MAX_RELATED small files, the smallest first among neighbours, so that a reviewer need not open them one by one.

    Only the approved rules and the regular files of the validated tree are sent: never an untracked file,
    a link, a name that could hold a secret, nor a file that is not plain text. A rule is sent whatever its size.
    """
    root, names = Path(root).resolve(), [name for name in names if not Path(name).is_absolute() and ".." not in Path(name).parts]

    left, places = MAX_SOURCES, MAX_RELATED

    def size_of(name):
        try:
            return os.path.getsize(root / name)
        except OSError:  # Removed or replaced since the search: it does not fit.
            return MAX_SOURCES + 1

    def fits(name):
        path = (root / name).resolve()
        return path.is_relative_to(root) and path.is_file() and (name in rules or (
            path == root / name and size_of(name) <= left and sendable(name)))

    def text_of(name):
        try:
            return (root / name).read_bytes().decode("utf-8")
        except (OSError, ValueError):  # It stays named: the reviewer can open it.
            return None

    found = {name: text for name in rules if fits(name) and (text := text_of(name)) is not None}
    for start in range(0, len(names), MAX_RELATED):  # A file that is not sent takes the place of no other.
        some = [name for name in names[start:start + MAX_RELATED] if name not in found and fits(name)]
        entries = process.git(str(root), "--literal-pathspecs", "ls-files", "-s", "-z", "--", *some).split("\0") if some else []
        tracked = [name for mode, _, name in (entry.partition("\t") for entry in entries) if mode.startswith("100")]
        for size, name in sorted((size_of(name), name) for name in tracked):
            if places and size <= left and (text := text_of(name)) is not None:
                found[name] = text
                left, places = left - size, places - 1
        if not places or not left:
            break
    return found
