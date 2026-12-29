"""Deterministic local checks. Only trusted host configuration supplies argv."""
from fnmatch import fnmatchcase
from itertools import zip_longest
import json
import os
import posixpath
from pathlib import Path
import re
import subprocess
import time

from . import capabilities, library_docs, metrics, process, routing, settings, tools, workspace

SHORT_PLAN_FILES = 3
MAX_SOURCES = 12000
MAX_RELATED = 20
MAX_WORDS = 20  # Names of modules searched at once.
MAX_USES = 4000
MAX_LINE = 160
MAX_SHOWN = 3  # Lines shown of each file.
MAX_NAMING = 1_000_000  # Characters read to see whether a file names a module. After them, it is only a lead.


def inside(root, folder, name):
    """A regular file of the project, reached without any link. Anything else is not read."""
    path = Path(os.path.normpath(folder / name))
    return path if (path.is_relative_to(root) and ".git" not in path.relative_to(root).parts
                    and path.is_file() and path.resolve() == path) else None


def folder_rules(root, folder, private):
    """Rules that this folder gives to either agent. For Codex an override replaces the usual file."""
    def shared(name):
        path = inside(root, folder, name)
        return path if path and not private(path) else None
    agents = shared("AGENTS.override.md") or shared("AGENTS.md")
    found = [agents] if agents else []
    for name in ("CLAUDE.md", ".claude/CLAUDE.md"):
        path = shared(name)
        if path and not (agents and path.read_bytes() == agents.read_bytes()):
            found.append(path)
    return found


def imports(root, path):
    """Files that a CLAUDE.md includes: the name of each, its path in the project if any, and whether it can be read."""
    text = re.sub(r"(?ms)^[ \t]*(```|~~~).*?^[ \t]*\1|`[^`\n]*`", "", path.read_bytes().decode("utf-8"))
    found = []
    for name in re.findall(r"(?<!\S)@([^\s@]*[^\s@.,;:!?)])", text):
        target = None if name.startswith("~") or Path(name).anchor else Path(os.path.normpath(path.parent / name))
        target = target if target and target.is_relative_to(root) else None
        readable = target is not None and inside(root, path.parent, name) is not None
        if readable or "/" in name or name.endswith(".md"):  # Otherwise an ordinary mention.
            found.append((name, target, readable))
    return found


@metrics.span("rules")
def rules_for(root, data, paths, ignored=()):
    """Name every rule that applies to these paths, each once: declared, scoped by a pattern, or beside them.

    A file that Git ignores belongs to this computer: no agent receives it, or what only it imports.
    """
    root = Path(root).resolve()
    ignored = {name.casefold() for name in ignored}

    def private(path):
        name = path.relative_to(root).as_posix().casefold()
        return name in ignored or name.startswith(tuple(folder for folder in ignored if folder.endswith("/")))
    found = {}

    def declare(rule, label):
        path = (root / rule).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Rule outside repository")
        if path != Path(os.path.normpath(root / rule)):
            raise ValueError("Rule reached through a link: " + rule)
        if private(path):
            raise ValueError("Rule ignored by Git: " + rule)
        found.setdefault(path, (rule, label))
    for rule in data.get("rules", []):
        declare(rule, rule)
    for pattern, rule in data.get("scoped_rules", {}).items():
        literal = re.split(r"[*?\[]", pattern)[0]
        if any(fnmatchcase(p.replace("\\", "/"), pattern) or (
                p.endswith("/") and (literal.startswith(p) or p.startswith(literal))) for p in paths):
            declare(rule, "%s (for %s)" % (rule, pattern))
    folders = [p for p in paths if p.endswith("/")]
    # Any file below an open folder can change, so every rule below it can apply.
    below = [name for name in process.git(str(root), "ls-files", "-z", "--", *folders).split("\0")
             if Path(name).name in ("AGENTS.md", "AGENTS.override.md", "CLAUDE.md")] if folders else []
    parents, expanded = set(), set()
    for candidate in [".", *paths, *below]:
        path = (root / candidate).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Candidate outside repository")
        parent = path if path.is_dir() else path.parent
        while parent.is_relative_to(root) and parent not in parents:
            parents.add(parent)
            queue = folder_rules(root, parent, private)
            for rule in queue:  # Imports join the queue. A cycle ends, since each file is expanded once.
                found.setdefault(rule, (rule.relative_to(root).as_posix(),) * 2)
                if rule not in expanded and not rule.name.startswith("AGENTS"):
                    expanded.add(rule)
                    queue.extend(target for _, target, readable in imports(root, rule) if readable and not private(target))
            parent = parent.parent
    return found


def check_rules(root, data, files):
    """Refuse a change of a file that the rules of this scope include, even a missing one: it would become a rule."""
    root = Path(root).resolve()
    rules = rules_for(root, data, data.get("paths", []), workspace.ignored_files(str(root)))
    protected = {*rules, *(target for rule in rules if not rule.name.startswith("AGENTS")
                           for _, target, _ in imports(root, rule) if target)}
    changed = {path.relative_to(root).as_posix().casefold() for path in protected} & {name.casefold() for name in files}
    if changed:
        raise RuntimeError("Protected project rule changed: " + ", ".join(sorted(changed)))


def untrusted(root):
    """Whether Codex ignores the rules of this folder: the user marked it, or its main repository, as untrusted.

    Codex looks at these two folders only, whatever the case of their names.
    """
    marked = capabilities.read_config(capabilities.codex_config()).get("untrusted")
    if not marked:
        return False
    _, shared = workspace.checkout_of(root)
    folders = [os.path.realpath(root)] + ([shared.parent] if shared else [])
    return bool({os.path.normcase(os.path.normpath(path.removeprefix("\\\\?\\"))) for path in marked}
                & {os.path.normcase(os.path.normpath(path)) for path in folders})


def with_rules(task, root, agent):
    """The task of a direct consultation, after the rules that Codex would not load here by itself."""
    if agent != "codex" or not untrusted(root):
        return task
    top, _ = workspace.checkout_of(root)
    if not top:  # Outside a repository, Codex would read this one file. A CLAUDE.md there can be a personal one.
        root = Path(root).resolve()
        path = inside(root, root, "AGENTS.override.md") or inside(root, root, "AGENTS.md")
        return path.read_bytes().decode("utf-8") + "\n\n" + task if path else task
    return context(top, dict(paths=[os.path.relpath(root, top).replace("\\", "/")])) + "\n\n" + task


def preloaded(root, agent):
    """The root rules, when this CLI surely puts them whole in its own context. Claude gives no such certainty."""
    rules = Path(root, "AGENTS.md")
    whole = (agent == "codex" and rules.is_file() and rules.stat().st_size <= settings.CODEX_RULES
             and all("project_doc_max_bytes=%d" % settings.CODEX_RULES in args for args in settings.AGENTS[agent]["args"].values())
             and not os.path.lexists(Path(root, "AGENTS.override.md"))
             and not untrusted(root))
    return {"AGENTS.md"} if whole else set()


def other_criteria(data, objective):
    """Approved criteria that are not already a line of the objective."""
    return [item for item in data.get("criteria") or [] if item != objective and item not in objective.split("\n")]


@metrics.span("context")
def context(root, data, located=(), agent=None, objective=""):
    """Give the agent its scope and rules. located names the files that the request is about, when it is known.

    Their rules are then sent in full, and the other ones of an open folder are named: none is ever left out.
    What the objective says or the CLI of this agent loads is not repeated.
    """
    paths = data.get("paths", [])
    private = workspace.ignored_files(root)  # Asked for each message: the user can change it at any time.
    rules = near = rules_for(root, data, paths, private)
    sections = ["Scope " + json.dumps(paths, ensure_ascii=False)]
    criteria = other_criteria(data, objective)
    if criteria:
        sections.append("Acceptance criteria " + json.dumps(criteria, ensure_ascii=False))
    if located and any(p.endswith("/") for p in paths):
        near = rules_for(root, data, [*located, *(p for p in paths if not p.endswith("/"))], private)
        sections.append("Files that define or use the names of this request: " + json.dumps(list(located)))
    known = preloaded(root, agent)
    sections.extend(name + "\n" + path.read_bytes().decode("utf-8") for path, (name, _) in near.items() if name not in known)
    unread = sorted({name for path in near if not path.name.startswith("AGENTS") for name, target, _ in imports(
        Path(root).resolve(), path) if target not in rules})
    if unread:
        sections.append("Rule imports that were not read, since they are missing, linked, ignored or outside the project: "
                        + ", ".join(unread))
    others = [label for path, (_, label) in rules.items() if path not in near]
    if others:
        sections.append("Mandatory rules of the rest of the scope. Read a rule before you edit a file that it governs: "
                        + "; ".join(others))
    return "\n".join(sections)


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


IMPORTS, PACKAGES = re.compile(r"(?m)^\s*(?:from|import)\b[^\n;(]*"), re.compile(r"(?:\w*[ \t]*\.[ \t]*)+(?=\w)")


def named_in(stems, name, text):
    """Whether the text of this file names one of these modules: a path in quotes in JavaScript, else a word, without the packages before it."""
    if Path(name).suffix in tools.FAMILIES[1]:
        return any(tools.named_by(path) in stems for path in re.findall(r"(?=['\"`]([^'\"`\n]+)['\"`])", text))
    text = IMPORTS.sub(lambda line: PACKAGES.sub("", line[0]), re.sub(r"\\\r?\n", " ", text))
    return bool(re.search(r"(?<!\w)(?:%s)(?!\w)" % "|".join(map(re.escape, stems)), text))


def alike(one, other):
    """Whether these two files can be written in the same language."""
    kinds = {Path(one).suffix, Path(other).suffix}
    return len(kinds) == 1 or any(kinds <= family for family in tools.FAMILIES)


def search_uses(root, changed, files, found, leads, texts, unsure, unread, renamed=False):
    """Add to found the lines that hold these names, and to leads the files to read. Give the other names that files give to them.

    unread receives the files whose renamings could not be read.
    unsure holds the (file, name) that may be of something else: their users are only leads.
    found holds {file: (rank, {line number: [text, whether it also names the module, {(definition, whether it is called)}]})}.
    """
    lines, others, renames, given_names, confirmed = {}, {}, {}, set(), set()

    def text_of(name):
        if name not in texts:
            try:
                with open(Path(root, name), encoding="utf-8", errors="replace") as source:
                    texts[name] = source.read(MAX_NAMING)
            except OSError:  # Git could read it, not this process: it stays a lead.
                texts[name] = ""
                unread.add(name)
        return texts[name]

    hidden = {}
    for entry in grep(root, set().union(*changed.values()), "-n").split("\n"):
        name, _, rest = entry.partition("\0")
        number, _, text = rest.partition("\0")
        if rest and not number.isdigit():
            raise Incomplete("unknown answer of the text search")
        if text and name not in hidden:
            hidden[name] = not sendable(name)
        if text and hidden[name]:  # It is named, and nothing of it is read.
            leads.update({name: False} if name not in files else {})
        elif text:
            lines.setdefault(name, []).append((int(number), text.strip()))
    parsed = tools.FAMILIES[0] | tools.FAMILIES[1]
    if not renamed:  # "as" has other uses: only the imports and the exports count.
        given = re.compile(r"(?<![\w$])(?:%s)(?:\\|#[^\n]*(?:\n|$)|%s)+as\b" % ("|".join(map(re.escape, sorted(set().union(*changed.values())))) or "(?!)", tools.BLANK))
        scripts = [name for name in lines if Path(name).suffix in parsed]
        asked = [name for name in scripts if len(text_of(name)) == MAX_NAMING or given.search(text_of(name))]
        renames = tools.renamings(root, asked) if asked else {}
        unread.update(set(asked) - renames.keys())
    for origin, names in changed.items():
        if not names:
            continue
        path = Path(origin)
        edge = r"[\w$]" if path.suffix in tools.FAMILIES[1] else r"\w"  # There, total$ is another name than total.
        word = "(?<!%s)(?:%s)(?!%s)" % (edge, "|".join(map(re.escape, sorted(names))), edge)
        dubious = {one for one in names if (origin, one) in unsure}
        used, handed = re.compile(word), re.compile(word + r"(?!\s*[(.\[=:])")  # Named without being called: imported.
        other = re.compile("(" + word + r")\s+as\s+([\w$]+)")
        held = {name: hits for name, found_lines in lines.items() if (
            hits := [(number, text, match.start()) for number, text in found_lines if (match := used.search(text))])}

        def seen(text):
            return {((origin, one), called) for called, part in ((False, text), (True, handed.sub("", text))) for one in used.findall(part) if one not in dubious}

        named = [tools.module(origin), path.stem] if renamed else None
        if not renamed and path.suffix in tools.IMPORTED_BY_NAME and path.stem not in tools.UNSPECIFIC:
            named = [path.stem, *(tools.module(name) for name, hits in held.items() if named_in([path.stem], name, text_of(name))
                                  and any(handed.search(text) for _, text, _ in hits))]
        for name, hits in held.items():
            code, near = alike(name, origin), not named or name == origin or named_in(named, name, text_of(name))
            pairs = renames.get(name, ()) if path.suffix in parsed else (
                (match[1], match[2], "") for _, text, _ in hits for match in other.finditer(text))
            if pairs := [(alias, source) for one, alias, source in pairs if one in names and alias not in names] if code else ():
                others.setdefault(name, set()).update(alias for alias, _ in pairs)
                # A file can take two definitions of the same name from two modules: each declaration says which one.
                given_names.update((name, alias) for alias, _ in pairs)
                confirmed.update((name, alias) for alias, source in pairs if (tools.same_module(origin, name, source) if source else name == origin))
            if name in files:  # The reviewer has it: only the names that it gives count.
                continue
            sure = [hit for hit in hits if near and not dubious.issuperset(used.findall(hit[1]))]
            if code and (not near or any(dubious.intersection(used.findall(text)) for _, text, _ in hits)):
                # A name of one or two letters is common: it says less, unless it is imported or read from a module.
                leads[name] = min(leads.get(name, True), not any(
                    len(one) > 2 or re.search(r"\b(?:import|export|require)\b|\.%s(?!\w)|^\W*%s\W*$" % ((re.escape(one),) * 2), text)
                    for _, text, _ in hits for one in used.findall(text)))
            if not sure:
                continue
            rank, kept = found.get(name, ((True, True), {}))
            for number, text, start in sure:
                exact = bool(named and named_in(named, name, text))
                rank = min(rank, (not code, not exact))
                line = kept.setdefault(number, [text[max(0, start - MAX_LINE // 2):][:MAX_LINE], exact, set()])
                line[1:] = line[1] or exact, line[2] | seen(line[0])
                if seen(text) - line[2]:
                    leads[name] = False
            found[name] = rank, kept
    unsure.update(given_names - confirmed)  # One changed module that surely gives the name is enough.
    return others


@metrics.span("context")
def uses(root, changed, files):
    """{file: ["line: text"]} of the lines outside these files that use a changed definition, the leads, and whether a search was cut.

    A text search: an indirect use is not there. Where a file is imported by its name, only the files that hold this
    name count, or the one of a file that hands the definition over. The other files of the same language that hold the
    word are only leads. A second search follows the other names that these files give to a definition, once. The surest
    files and lines come first. A file can be both: another definition, or a call that its first MAX_SHOWN lines do not hold.
    """
    found, leads, texts, unsure, unread, cut = {}, {}, {}, set(), set(), any(tools.UNNAMED in names for names in changed.values())
    others = search_uses(root, {name: names - {tools.UNNAMED} for name, names in changed.items()}, files, found, leads, texts, unsure, unread)
    # The users of a default export choose its name: the reviewer is told to look for them.
    for aliases in (names for name, names in others.items() if Path(name).suffix in tools.FAMILIES[1]):
        cut = cut or "default" in aliases
        aliases.discard("default")
    try:
        if others:
            search_uses(root, others, files, found, leads, texts, unsure, unread, renamed=True)
    except Incomplete:
        cut = True
        leads.update(dict.fromkeys(others.keys() - set(files), False))
    cut = cut or bool(unread)
    answer = {}
    for name, (_, kept) in sorted(found.items(), key=lambda item: (item[1][0], item[0])):
        numbers = sorted(kept, key=lambda number: (not kept[number][1], number))
        if len(numbers) > MAX_SHOWN:
            first = {}  # The first call of each definition, or its first mention when nothing calls it.
            for called in (True, False):
                for number in numbers:
                    for one in {one for one, kind in kept[number][2] if kind == called} - first.keys():
                        first[one] = number
            first = sorted(set(first.values()))
            numbers = list(dict.fromkeys(first + numbers))
            if len(first) > MAX_SHOWN:
                leads[name] = False
        answer[name] = ["%d: %s" % (number, kept[number][0]) for number in numbers]
    return answer, sorted(leads, key=lambda name: (leads[name], name)), cut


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


def preflight(root, checks, tree, previous=None, request=None, cancel=None, prior=()):
    results = []
    key = None
    for check in selected(checks, [], "before"):
        if check["name"] == "Graphify":
            key = graph_key(root, tree, checks, previous)
            if key and previous == key and all(
                    any(r["name"] == n and r["status"] == "PASS" for r in [*prior, *results])
                    for n in check.get("needs", ())):
                results.append(dict(name="Graphify", status="PASS", required=True, reused=True))
                continue
        def execute():
            return run(root, [check], [], "before", request, cancel, [*prior, *results])
        if check["name"] == "Graphify":
            results.append(build_graph(root, execute))
            key = graph_key(root, tree, checks) if results[-1]["status"] == "PASS" else None
            if not key and results[-1]["status"] == "PASS":
                results[-1]["status"] = "FAIL"
        else:
            results.extend(execute())
        if not passed(results):
            break
    return results, key


def check_lots(data):
    """batch_paths gives each batch its own part of the approved paths. pipeline also states that the batches
    do not depend on each other, so they must not share any file."""
    lots, paths = data.get("batch_paths"), data.get("paths") or []
    if lots is None:
        if data.get("pipeline"):
            raise ValueError("pipeline requires batch_paths")
        return
    if (not isinstance(lots, list) or len(lots) != len(data.get("batches", [""]))
            or not all(isinstance(lot, list) and lot and all(isinstance(path, str) for path in lot) for lot in lots)):
        raise ValueError("batch_paths must list the paths of each batch")
    if not all(workspace.in_scope(path, paths) for lot in lots for path in lot):
        raise ValueError("batch_paths must stay inside the approved paths")
    if data.get("pipeline"):
        if not data.get("commit"):
            raise ValueError("pipeline requires authorized local commits")
        # Two spellings can name one file: a disk of Windows or macOS ignores the case.
        lots = [[posixpath.normpath(path).casefold() + "/" * path.endswith("/") for path in lot] for lot in lots]
        for index, lot in enumerate(lots):
            for other in lots[index + 1:]:
                if any(workspace.in_scope(path, other) for path in lot) or any(workspace.in_scope(path, lot) for path in other):
                    raise ValueError("The batches of a pipeline overlap: keep them sequential")


def freeze(policy):
    data = json.loads(policy)
    scoped = data.get("scoped_rules", {})
    if not isinstance(scoped, dict) or any(
            not isinstance(glob, str) or not glob or not isinstance(rule, str) or not rule
            or Path(rule).anchor or ".." in Path(rule).parts for glob, rule in scoped.items()):
        raise ValueError("Expected scoped_rules mapping globs to relative rule files")
    criteria = data.get("criteria")
    if criteria is not None and (not isinstance(criteria, list) or not criteria
                                 or not all(isinstance(item, str) and item.strip() for item in criteria)):
        raise ValueError("Expected nonempty acceptance criteria")
    if data.get("planning", "auto") not in ("auto", "full"):
        raise ValueError("Expected planning auto or full")
    for key in ("complex", "critical", "escalate", "light_audit", "pipeline"):
        if type(data.get(key, False)) is not bool:
            raise ValueError(key + " must be true or false")
    check_lots(data)
    batches = data.get("batches")
    library_docs.check(data.get("docs", []), len(batches) if isinstance(batches, list) else 1)
    efforts = data.get("efforts", [])
    if not isinstance(efforts, list) or set(map(str, efforts)) - set(settings.EFFORTS):
        raise ValueError("efforts must be a list among " + ", ".join(settings.EFFORTS))
    if data.get("profile") is not None and data["profile"] not in settings.PROFILES:
        raise ValueError("unknown model profile: " + str(data["profile"]))
    checks = data.get("checks", [])
    seen = {}
    commands = {tuple(argv) for argv in data.get("commands", [])}
    for check in checks:
        settings.validate_acceptance([check["argv"]])
        settings.validate_acceptance_timeout(check.get("timeout"))
        if check.get("cwd", ".") == "." and tuple(check["argv"]) in commands:
            raise ValueError("Duplicate mandatory command in supplemental checks")
        needs = set(check.get("needs", ()))
        if (check["name"] in seen or check["stage"] not in ("before", "always", "target", "final")
                or type(check.get("required", True)) is not bool or not needs.issubset(seen)):
            raise ValueError("Invalid check or dependency order: " + str(check["name"]))
        if check["stage"] == "before" and any(seen[name] != "before" for name in needs):
            raise ValueError("A before check cannot need a later one: " + check["name"])
        seen[check["name"]] = check["stage"]
    if data.get("refresh_graph") and not any(
            c["name"] == "Graphify" and c["stage"] == "before" for c in checks):
        raise ValueError("refresh_graph requires a Graphify before check")
    return checks


def selected(checks, files, stage):
    targets = [c for c in checks if c["stage"] == "target"]
    def matches(check, path):
        return any(fnmatchcase(path, pattern) for pattern in check.get("paths", []))
    broad = stage == "final" or not files or any(
        path.endswith((".toml", ".ini", ".yaml", ".yml", ".lock", ".json", ".cfg"))
        or Path(path).name.startswith(("requirements", "setup.", "conftest"))
        or not any(matches(c, path) for c in targets) for path in files)
    def chosen(check):
        kind = check["stage"]
        if stage == "before" or kind == "before":
            return stage == kind
        return kind == "always" or broad or (kind == "target" and any(matches(check, p) for p in files))
    names = {c["name"] for c in checks if chosen(c)}
    # Dependencies come first in an approved profile, so one reverse pass closes the selection.
    for check in reversed(checks):
        if check["name"] in names:
            names.update(check.get("needs", ()))
    return [c for c in checks if c["name"] in names and (c["stage"] == "before") == (stage == "before")]


def run(root, checks, files, stage, request=None, cancel=None, prior=()):
    results = []
    statuses = {r["name"]: r["status"] for r in prior}
    chosen = selected(checks, files, stage)
    environment = workspace.tree_environment(root, [check["argv"] for check in chosen])
    for check in chosen:
        start = time.monotonic()
        cwd = (Path(root) / check.get("cwd", ".")).resolve()
        name = check["name"]
        status, code, output, proven = "NOT_RUN", None, "", True
        if (cwd.is_relative_to(Path(root).resolve()) and cwd.is_dir()
                and all(statuses.get(n) == "PASS" for n in check.get("needs", ()))
                and not (cancel and cancel.is_set())):
            try:
                with metrics.span("graphify" if name == "Graphify" else "tests"):
                    code, output, _ = process.run_local(check["argv"], str(cwd),
                        check.get("timeout", 900), request, cancel, env=environment)
                status = "FAIL" if code else "PASS"
                proven = code or not process.hollow(output)
                if not code and check.get("json"):
                    status = "FAIL"
                    payload = json.loads(output)
                    if isinstance(payload, dict) and payload.get("status") in (
                            ("READY", "PASS") if name == "plan" else ("PASS",)):
                        status = "PASS"
            except subprocess.TimeoutExpired as exc:
                status, output = "TIMEOUT", (exc.output or b"").decode("utf-8", errors="replace")
            except (OSError, ValueError) as exc:
                output = (output + "\n" + str(exc)).lstrip()  # A report that is not JSON still says what it found.
        statuses[name] = status
        results.append(dict(name=name, status=status, exit_code=code,
                            required=check.get("required", True), output="" if status == "PASS" else settings.masked(output),
                            seconds=round(time.monotonic() - start, 3), **({} if proven else {"no_test": True}),
                            # The part that was cut can hold another finding: this output equals no other.
                            **({"found": workspace.fingerprint([output, time.time_ns() if output.startswith("...[earlier output truncated]") else 0])[:12]} if status == "FAIL" else {})))
    return results


def passed(results):
    return all(r["status"] == "PASS" for r in results if r["required"])


def build_graph(root, execute):
    """Accept a graph only if the approved generator wrote it during this run.

    A generator that succeeds without touching an older graph proves nothing about this tree.
    It gets one full run without that graph, then the result stays UNVERIFIED.
    """
    graph = Path(root, "graphify-out", "graph.json")

    def stamp():
        if graph.is_file():
            stat = graph.stat()
            return stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size, stat.st_ino
    before = stamp()
    [result] = execute()
    if result["status"] != "PASS" or not before or stamp() != before:
        return result
    aside = graph.with_name("graph.json.previous")
    graph.replace(aside)
    try:
        [result] = execute()
    finally:
        if graph.exists():
            aside.unlink()
        else:
            aside.replace(graph)
            result.update(status="UNVERIFIED", output="The generator did not write a graph for this tree")
    return result


def graph_sources(root, tree, patterns):
    """Without declared paths the whole tree matters. Otherwise only the matching files do."""
    if not patterns:
        return tree
    return [entry for entry in process.git(root, "ls-tree", "-r", "-z", tree).split("\0")
            if any(fnmatchcase(entry.partition("\t")[2], pattern) for pattern in patterns)]


def graph_state(root, tree, checks):
    """The key of the graph on the disk, made of its sources, its generator and itself, and its content. (None, b"") without any."""
    graph = Path(root, "graphify-out", "graph.json")
    import hashlib
    try:
        raw = b"" if graph.is_symlink() or not graph.is_file() else graph.read_bytes()
    except OSError:  # Held or replaced by another program: the text search goes on without it.
        raw = b""
    if not raw:
        return None, b""
    generator = [c for c in checks if c["name"] == "Graphify"]
    sources = graph_sources(root, tree, [p for c in generator for p in c.get("paths", [])])
    return workspace.fingerprint([sources, generator, hashlib.sha256(raw).hexdigest(),
                                  workspace.tools_key([c["argv"] for c in generator], root)]), raw


def graph_key(root, tree, checks, previous=None):
    """Only reuse graph output when nothing of its state changed. previous is a key already verified."""
    key, raw = graph_state(root, tree, checks)
    try:
        return key if key == previous or json.loads(raw).get("nodes") else None
    except (ValueError, AttributeError):
        return None


AUDIT_AREAS = ("objective", "compliance", "regressions", "dead_code", "duplication",
               "complexity", "performance")


def contributors(state):
    """Providers whose work is in the delivery, earlier lots included. Unknown provenance counts as all of them."""
    lots = [*state.get("history", ()), *([state] if "agent" in state else [])]
    authors = [lot.get("authors") for lot in lots]
    return list(routing.AGENTS) if None in authors else sorted({name for names in authors for name in names})


def valid_observations(observations):
    if not isinstance(observations, dict) or set(observations) != set(AUDIT_AREAS):
        return False
    facts = {v.strip() for v in observations.values() if isinstance(v, str)}
    return len(facts) == len(AUDIT_AREAS) and all(12 <= len(f) <= 800 for f in facts)


def audit_passed(state):
    """The one decision that approves a tree. Nobody approves a delivery that they helped to write."""
    receipt = state.get("audit") or {}
    return (receipt.get("reviewer") not in contributors(state)
            and valid_observations(receipt.get("evidence")) and state.get("tree")
            and receipt.get("tree") == state["tree"]
            and receipt.get("proof") == receipt_proof(state, receipt)
            and receipt.get("status") == "PASS" and bool(receipt.get("reviewer")))


def receipt_proof(state, receipt):
    """Bind the verdict to the reviewer that was really called and to what it reported."""
    return workspace.fingerprint([audit_key(state), {k: v for k, v in receipt.items() if k != "proof"}])


def audit_key(state):
    return workspace.fingerprint([
        state["workflow"], state["base"], state["tree"], state.get("index", 0), state["environment"],
        state["validation"], state.get("checks", []), state.get("authors"), state.get("ecc"), state.get("ecc_review")])
