"""Git checkouts of a task: lock, scope, trees, and what a validation of them depends on."""
import contextlib
from dataclasses import dataclass
import functools
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from . import metrics, process, settings, tools

MAX_OUTSIDE_FILES = 5000
MAX_OUTSIDE_BYTES = 64 * 1024 * 1024


def git_folder(top):
    """The Git folder of this checkout, or None. A linked worktree, or a submodule, names its own in a file."""
    entry = Path(top, ".git")
    if entry.is_file():
        entry = Path(top, entry.read_text(encoding="utf-8").removeprefix("gitdir:").strip())
    return entry if entry.is_dir() else None


def checkout_of(path):
    """The checkout that holds this path, and its Git folder shared by all worktrees. No Git process: this is asked often."""
    path = Path(path).resolve()
    for top in (path, *path.parents):
        entry = git_folder(top)
        if entry:
            shared = entry / "commondir"
            return top, Path(entry, shared.read_text(encoding="utf-8").strip() if shared.is_file() else "").resolve()
    return None, None


def _checkout(path):
    top, shared = checkout_of(path)
    if not top or not shared:
        raise RuntimeError("Not a Git checkout: " + str(path))
    return top, shared


def top_folder(path):
    return str(_checkout(path)[0])


def shared_folder(path):
    return _checkout(path)[1]


@contextlib.contextmanager
def file_lock(path, refusal):
    """Hold this file until the end of the work, or of the program. It stays in place: removing it could split contenders."""
    with open(path, "a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError(refusal) from exc
        try:
            yield handle.fileno()
        finally:
            if os.name != "nt":
                fcntl.flock(handle, fcntl.LOCK_UN)  # A child that inherited the file cannot keep it after a normal end.


@contextlib.contextmanager
def developer_lock(root):
    with file_lock(shared_folder(root) / "orchestrator.lock", "Developer lock unavailable for this repository: another run, "
                   "or an agent that it left behind, still works there. Wait for its end, or stop it, then resume") as number:
        # Outside Windows, an agent that outlives this program keeps the lock.
        token = process.LOCK_FILE.set(None if os.name == "nt" else number)
        try:
            yield
        finally:
            process.LOCK_FILE.reset(token)


def approved_policy(root, commands):
    raw = os.environ.get("ORCHESTRATOR_POLICY", "")
    policy = json.loads(raw) if raw else {}
    if (not isinstance(policy, dict) or not policy.get("repo") or
            not os.path.samefile(root, policy["repo"]) or
            settings.validate_acceptance(policy.get("commands")) != commands):
        raise ValueError("Implementation requires matching host-approved commands")
    if policy.get("independent", True) is not True:
        raise ValueError("The independent review cannot be turned off: remove \"independent\" from the policy")
    branch = policy.get("branch", "")
    if not branch.startswith(settings.WORK_BRANCHES):
        raise ValueError("Expected an authorized working branch")
    return branch, raw


PROTECTED_FOLDERS = (".github", ".ssh", "node_modules", ".venv", "__pycache__", "dist", "build", ".claude", ".codex")
PROTECTED_STARTS = (".env", "conftest.", "credentials", "id_rsa", "id_ed25519", "id_ecdsa")
PROTECTED_ENDS = (".pem", ".key", ".pfx", ".p12", ".pyc")
PROTECTED_NAMES = ("agents.md", "agents.override.md", "claude.md", "pytest.ini", "pyproject.toml", ".gitattributes", ".gitignore",
                   ".gitmodules", ".netrc", ".npmrc", ".pypirc", ".git-credentials")


def named_files(policy):
    """What the approved commands, checks and rules name. Some of these words are not files."""
    names = [arg.replace("\\", "/").removeprefix("./") for argv in settings.approved_commands(policy) for arg in argv]
    names.extend(os.path.normpath(os.path.join(check["cwd"], arg)).replace("\\", "/")
                 for check in policy.get("checks", []) if check.get("cwd") for arg in check["argv"])
    names.extend(os.path.normpath(p).replace("\\", "/")
                 for p in [*policy.get("rules", []), *policy.get("scoped_rules", {}).values()])
    return names


def protected_paths(paths, policy):
    named, found = {name.casefold() for name in named_files(policy)}, []
    for path in paths:
        parts = path.casefold().split("/")
        if (set(parts) & set(PROTECTED_FOLDERS) or parts[-1].startswith(PROTECTED_STARTS) or parts[-1].endswith(PROTECTED_ENDS)
                or path.casefold() in named or parts[-1] in PROTECTED_NAMES):
            found.append(path)
    return found


def check_paths(paths, policy):
    for path in protected_paths(paths, policy):
        raise RuntimeError("Protected validation path, secret or artifact changed: " + path)


def scope_paths(policy, objective):
    """Restrict the task to the files that the objective names inside the approved perimeter.

    The perimeter lists exact files and folders ending with a slash. An objective that names no file
    keeps the whole perimeter, which is already approved, and never more. Only the text decides, so a
    resumed task gets the same scope.
    """
    perimeter = policy.get("perimeter")
    if (not isinstance(perimeter, list) or not perimeter or policy.get("paths")
            or not all(isinstance(p, str) and re.fullmatch(r"(?!/)[^\\:*?\[\]]+", p)
                       and not {"", ".", ".."} & set(p.removesuffix("/").split("/")) for p in perimeter)):
        raise ValueError("perimeter must list files or folders such as \"src/\", without wildcards, and replaces paths")
    folders = tuple(p for p in perimeter if p.endswith("/"))
    found, outside = set(), set()
    for word in re.findall(r"""[^\s"'`<>()\[\]{},;«»]+""", objective):
        if "://" in word:
            continue
        name = re.sub(r"(:\d+)*[.:!?]*$", "", word).replace("\\", "/").removeprefix("./")
        parts = name.split("/")
        if name in perimeter and name not in folders:
            found.add(name)
        elif "." in parts[-1] and len(parts) > 1:
            clean = not {"", ".", ".."} & set(parts)
            (found if clean and name.startswith(folders) else outside).add(name)
    if outside:
        raise ValueError("Outside the approved perimeter: {}. Remove it from the objective, or add it to \"perimeter\" "
                         "in the policy after review. No agents were started.".format(", ".join(sorted(outside))))
    check_paths(found, policy)
    return sorted(found or perimeter)


def in_scope(path, paths):
    """Paths are exact files, or approved folders ending with a slash."""
    return path in paths or path.startswith(tuple(p for p in paths if p.endswith("/")))


def is_test(path):
    parts = path.casefold().split("/")
    return "test" in parts or "tests" in parts or parts[-1].startswith("test_") or parts[-1].endswith("_test.py")


def editable_tests(root, base, policy):
    """The existing tests that the policy lets a developer edit: a folder is not enough, each one is named exactly."""
    named = []
    for path in policy.get("paths") or ():
        if is_test(path) and not path.endswith("/"):
            with contextlib.suppress(RuntimeError):  # A test that a command names stays protected.
                check_paths([path], policy)
                named.append(path)
    known = process.git(root, "ls-tree", "-r", "--name-only", "-z", base, "--", *named).split("\0") if named else ()
    return [path for path in named if path in known]


def check_ignored(ignored, paths):
    for item in ignored:
        name = os.path.normcase(item)
        for path in paths:
            if path.endswith("/"):
                continue  # Build output is normal inside a folder, and ignored files never enter the tree.
            candidate = os.path.normcase(path)
            if (candidate == name or name.startswith(candidate + os.sep)
                    or candidate.startswith(name + os.sep)):
                raise RuntimeError("Ignored file conflicts with requested change")


@dataclass(frozen=True)
class Checkout:
    """What one Git command saw of a checkout at once. Several commands could describe a state that never existed."""
    root: str
    head: str
    changes: list  # Lines of git status, without the ignored files.
    ignored: list | None  # None when it was not asked.

    def clean(self):
        """The commit, when nothing differs from it."""
        if self.changes:
            raise RuntimeError("Expected a clean checkout")
        return self.head

    def holds(self, commit, tree):
        """Whether HEAD is this commit, and index and folder exactly this tree. Git compared them with HEAD already."""
        if self.head != commit or not all(line[0] == "1" and line[3] == "." for line in self.changes):
            return False
        fields = [line.split(" ", 8) for line in self.changes]
        return {name: git_entry(mode, content) for *_, mode, _, _, content, name in fields} == {
            name: after for name, (_, after) in changed_entries(self.root, commit, tree).items()}


def index_entries(root):
    """Name each file of the Git index, and whether Git is told to ignore its edits."""
    index = Path(git_folder(root) or root, "index")
    return _index_entries(root, file_digest(index)) if index.is_file() else {}


@functools.lru_cache(maxsize=8)
def _index_entries(root, digest):
    # The same index gives the same answer, so Git is asked again only after a change.
    return {line[2:]: line[0] == "S" or line[0].islower()
            for line in process.git(root, "ls-files", "-v", "-z").split("\0")[:-1]}


def hidden_files(root):
    """Files marked assume-unchanged or skip-worktree. With one of them, git status describes another folder."""
    return [name for name, hidden in index_entries(root).items() if hidden]


def observe(run_git, root, branch, ignored=False):
    """The only reading of a checkout that a decision can use. It refuses the one that Git cannot describe."""
    hidden = hidden_files(root)
    if hidden:
        raise Unprovable("Git ignores the edits of files marked assume-unchanged or skip-worktree, so nothing proves what the "
                         "checks would read. Remove these marks with git update-index, or turn off the sparse checkout, "
                         "then resume: " + ", ".join(hidden[:5]) + (", ..." if len(hidden) > 5 else ""))
    lines = run_git(root, "status", "--porcelain=v2", "--branch", "-z", "--no-renames", "--untracked-files=all",
                    *(["--ignored"] if ignored else [])).split("\0")
    if len(lines) < 2 or not lines[0].startswith("# branch.oid ") or lines[1] != "# branch.head " + branch:
        raise RuntimeError("Unexpected branch: expected " + branch)
    head = lines[0].removeprefix("# branch.oid ")
    if head == "(initial)":
        raise RuntimeError("Expected a checkout with a commit")
    return Checkout(root, head, [line for line in lines[2:] if line and line[0] not in "#!"],
                    [line[2:] for line in lines[2:] if line.startswith("! ")] if ignored else None)


def git_entry(mode, content):
    """Mode and object of a file for Git. None: absent."""
    return None if mode == "000000" else (mode, content)


def changed_entries(root, base, tree):
    """The entries before and after of each file that differs between two Git objects."""
    return _changed_entries(str(shared_folder(root)), base, tree)


@functools.lru_cache(maxsize=32)
def _changed_entries(repository, base, tree):
    # Objects never change, so one reading is enough for all the worktrees.
    fields = process.git(repository, "diff", "--raw", "--no-abbrev", "--no-renames", "-z", base, tree, "--").split("\0")
    found = {}
    for line, name in zip(fields[::2], fields[1::2]):
        before, after, old, new, _ = line[1:].split(" ")
        found[name] = git_entry(before, old), git_entry(after, new)
    return found


def changed_files(root, base, tree):
    return list(changed_entries(root, base, tree))


def unknown_changes(root, old, new, files):
    """Name what a stopped update cannot explain, in the index or in the folder.

    It leaves each file as in old or, for these files, as in new: same mode, same content or both absent.
    """
    def folder_tree(start):
        # Another index records the folder. A mode that Windows does not keep is the one of the tree it starts from.
        with tempfile.TemporaryDirectory() as folder:
            env = dict(os.environ, GIT_INDEX_FILE=os.path.join(folder, "index"))
            process.git(root, "read-tree", start, env=env)
            process.git(root, "add", "-A", "--", ".", env=env)
            return process.git(root, "write-tree", env=env).strip()
    index, unknown = process.git(root, "write-tree").strip(), set()
    # The new index does not know a file to delete, so Git can ignore it, even edited. Only its absence shows the update,
    # or the updated file that took its place: where the case is ignored, the old name of a renamed file still finds it.
    entries, left = changed_entries(root, old, new), {}
    arrived = {name.casefold(): name for name, (_, after) in entries.items() if after}
    for name, (_, after) in entries.items():
        path, twin = Path(root, name), arrived.get(name.casefold())
        if not after and (path.is_file() or path.is_symlink()):
            same = twin and os.path.lexists(Path(root, twin)) and os.path.samestat(path.lstat(), Path(root, twin).lstat())
            left[name] = twin if same else name
    for seen_from_old, seen_from_new, present in ((index, index, {}), (folder_tree(old), folder_tree(new), left)):
        waiting = set(changed_files(root, new, seen_from_new))
        updated = set(files) - waiting - {name for name, found in present.items() if found == name or found in waiting}
        unknown |= set(changed_files(root, old, seen_from_old)) - updated
    return sorted(unknown)


def complete_update(root, base, tree):
    """Finish a stopped update. An index of what the folder holds now lets Git refuse to replace a later edit."""
    entries = changed_entries(root, base, tree)
    moved = {name.casefold(): name for name, (_, after) in entries.items() if not after}
    # Where the case is ignored, both names of a renamed file find it. The old one is enough, and Git then moves it.
    twins = {name: moved[name.casefold()] for name, (before, _) in entries.items() if not before and name.casefold() in moved
             and os.path.lexists(Path(root, moved[name.casefold()]))}
    allowed = {name: {entry[1] for entry in found if entry} for name, found in entries.items()}
    for name, old in twins.items():
        allowed[old] |= allowed[name]
    with tempfile.TemporaryDirectory() as folder:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(folder, "index"))
        process.git(root, "read-tree", base, env=env)
        names = [name for name in entries if name not in twins]
        there = {name for name in names if os.path.lexists(Path(root, name)) and (
            os.path.islink(Path(root, name)) or not os.path.isdir(Path(root, name)))}
        for options, chosen in ((["--force-remove"], [name for name in names if name not in there]),
                                (["--add", "--replace"], [name for name in names if name in there])):
            for start in range(0, len(chosen), 50):  # A command of Windows has a limited length.
                process.git(root, "update-index", *options, "--", *chosen[start:start + 50], env=env)
        written = process.git(root, "write-tree", env=env).strip()
        edited = [name for name, (_, now) in changed_entries(root, base, written).items() if now and now[1] not in allowed[name]]
        if edited:
            raise RuntimeError(EDITED + ", ".join(edited))
        # Git accepts a missing file here as in an ordinary integration: a stopped update leaves the same state, and no content is lost.
        process.git(root, "read-tree", "-m", "-u", written, tree, env=env)
    process.git(root, "read-tree", tree)
    process.git(root, "update-index", "-q", "--refresh")


EDITED = "Files changed since the integration was interrupted. Nothing was overwritten: "


def integrate_tree(root, branch, base, tree, interrupted=False):
    """Caller owns developer_lock. Update only a clean authorized working branch, or complete an interrupted update."""
    if not branch.startswith(settings.WORK_BRANCHES):
        raise RuntimeError("Protected branch")
    files, before = changed_files(root, base, tree), observe(process.git, root, branch, ignored=True)
    check_ignored(before.ignored, files)
    if (before.head if interrupted else before.clean()) != base:
        raise RuntimeError("Integration requires unchanged HEAD")
    unknown = unknown_changes(root, base, tree, files) if interrupted else []
    if unknown:
        raise RuntimeError(EDITED + ", ".join(unknown))
    print("Applying validated Git tree", file=sys.stderr)
    if interrupted:
        complete_update(root, base, tree)
    else:
        # A restored or touched file has another date but the same content. Without this, Git refuses to replace it.
        process.git(root, "update-index", "-q", "--refresh")
        process.git(root, "read-tree", "-m", "-u", base, tree)
    after = observe(process.git, root, branch)
    if not after.holds(base, tree):
        raise RuntimeError("Integrated tree differs from validated tree")


def snapshot(run_git, worktree, base, branch, named=()):
    """Stage what the developer left, and return its tree. A tree already known is compared with Checkout.holds.

    named are the approved paths: an existing test can be edited when it is one of them, never deleted or renamed.
    """
    # An index read again from its own tree knows no date and has no mark, so Git reads the content of every file.
    run_git(worktree, "read-tree", run_git(worktree, "write-tree").strip())
    run_git(worktree, "add", "-A", "--", ".")
    checkout = observe(run_git, worktree, branch)
    if checkout.head != base:
        raise RuntimeError("Developer moved HEAD")
    paths = []
    for line in checkout.changes:
        if not line.startswith("1 "):
            raise RuntimeError("Unexpected Git status")
        path, kind = line.split(" ", 8)[-1], line[2:4]
        if is_test(path) and "A" not in kind and not (path in named and set(kind) <= {"M", "."}):
            raise RuntimeError("Existing validation changed: {}. An existing test can be edited only when paths names it exactly, never "
                               "deleted or renamed. Restore it in {}, then resume".format(path, worktree))
        paths.append(path)
    check_paths(paths, settings.trusted_policy())
    tree = run_git(worktree, "write-tree").strip()
    check_kinds(worktree, changed_entries(worktree, base, tree))
    return tree


def leaves(worktree, name, written=lambda place: False):
    """Whether following this link goes out of the worktree at any step, even to come back: the delivery is elsewhere.

    written tells the files that are links for Git. Without core.symlinks, as usual on Windows, each one holds its target.
    """
    top = place = Path(worktree)
    steps, links = list(reversed(Path(name).parts)), 0
    while steps:
        step = steps.pop()
        if step == "..":
            if place == top:
                return True
            place = place.parent
            continue
        place /= step
        try:
            target = Path(os.readlink(place))
        except (OSError, ValueError):
            if not place.is_file() or not written(place):
                continue  # Not a link, or nothing there.
            target = Path(place.read_text(encoding="utf-8", errors="replace"))
        links += 1
        if target.anchor or links > 40:  # Absolute, as every junction of Windows, or a loop: Linux gives up after 40 links.
            return True
        place = place.parent
        steps.extend(reversed(target.parts))
    return False


def check_kinds(worktree, entries):
    """Refuse what the checks can read here, but that the tree does not deliver."""
    kinds = {name: after[0] for name, (_, after) in entries.items() if after}
    nested = [name for name, mode in kinds.items() if mode == "160000"]
    if nested:
        raise RuntimeError("The work holds another Git repository, whose files would not be delivered: " + ", ".join(nested))

    @functools.cache
    def written(place):
        # Windows opens a file under another case or a short name. The capture recorded its name on the disk, except for the
        # case of ASCII letters, where Git keeps the name that it knew.
        name = Path(os.path.realpath(place)).relative_to(os.path.realpath(worktree)).as_posix()
        exact = ":(literal,icase)" if os.name == "nt" else ":(literal)"
        return any(entry.startswith("120000 ") for entry in process.git(worktree, "ls-files", "-s", "-z", "--", exact + name).split("\0"))

    away = [name for name, mode in kinds.items() if mode == "120000" and leaves(worktree, name, written)]
    if away:
        raise RuntimeError("A link leads outside the work: " + ", ".join(away))


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def file_digest(path):
    with open(path, "rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


class Unprovable(RuntimeError):
    """The checks would read another checkout, or one cannot run. Nothing is wrong with the work, which is kept."""


# What an interpreter really imports from: its path, what the finder of setuptools redirects, and the settings of any
# other finder, in itself, its class or its module. The current folder leaves the path first: a json.py of the project
# would answer instead of the library.
IMPORTS = """import sys
sys.path = [path for path in sys.path if path]
import json
known, others = [], []
for finder in sys.meta_path:
    beside = getattr(sys.modules.get(getattr(finder, "__module__", "")), "__dict__", {})
    if "MAPPING" in beside:
        known += [(name, str(path)) for name, path in beside["MAPPING"].items()]
        known += [(name, str(path)) for name, paths in beside.get("NAMESPACES", {}).items() for path in paths]
    else:
        for settings in (getattr(finder, "__dict__", {}), type(finder).__dict__, beside):
            others += [repr(value) for name, value in settings.items() if name != "__builtins__"]
print(json.dumps([sys.flags.ignore_environment, sys.prefix, sys.path, known, " ".join(others)]))"""


PYTHONS = r"(?:python|pypy|graalpy)"


def python_options(args):
    """The options before the program, and the script. None only when Python surely prints its version or its help.

    An option that is not known here is kept: Python itself then accepts or refuses it.
    """
    options, rest = [], iter(args)
    for arg in rest:
        if arg == "--" or arg == "-" or not arg.startswith("-"):
            return options, next(rest, None) if arg == "--" else arg if arg != "-" else None
        # Letters can share one dash, and the last one can hold its value: "-Im unittest", "-munittest", "-Xutf8".
        [(letters, last, value)] = re.findall(r"^-([bBdEhiIOPqRsStuvVx?]*)([cmWX]?)(.*)", arg, re.DOTALL)
        if value and not last:  # A long option, or "-V:3.12" and "-3.12", which choose a Python for the launcher of Windows.
            if arg in ("--version", "--help", "--help-all", "--help-env", "--help-xoptions"):
                return None
            options.extend([arg, *itertools.islice(rest, arg == "--check-hash-based-pycs")])
        elif set(letters) & set("Vh?"):
            return None
        elif last and last in "cm":  # The program follows.
            return options + (["-" + letters] if letters else []), None
        else:
            options.extend([arg, *itertools.islice(rest, bool(last) and not value)])
    return options, None


def interpreter(argv, folder):
    """The Python that runs this command with its own options, and the first line of its script when it can name another one.

    None: it imports nothing, or it is another program, or one that hides its Python.
    """
    path = program(argv[0], folder)
    if re.match(r"(" + PYTHONS + r"w?[\d.]*t?(_d)?|pyw?)(\.exe)?$", path.name.lower()):
        found = python_options(argv[1:])
        if not found:
            return None
        options, script = found
        return (argv[0], *options), first_line(script, folder) if script else b""
    # The programs of a Python of Windows, such as those of conda, or those of a folder that can be moved.
    beside = next((((str(python),), b"") for python in (path.parent / "python.exe", path.parent.parent / "python.exe")
                   if path.parent.name.lower() == "scripts" and python.is_file()), None)
    if path.is_absolute() and path.is_file() and path.stat().st_size < 1_000_000:  # pip, pipx and uv write small programs.
        content = path.read_bytes()
        # Their .exe holds the first line that their script has elsewhere. A long path is given to a shell instead.
        found = re.search(rb"(?:#!|'''exec' )([^\r\n]*" + PYTHONS.encode() + rb"[^\r\n]*)", content if content.startswith(b"MZ") else
                          b"\n".join(content.split(b"\n", 2)[:2]) if content.startswith(b"#!") else b"")
        if found:
            words = os.fsdecode(found[1]).partition(' "$0"')[0]
            python = tuple(quoted or word for quoted, word in re.findall(r'"([^"]+)"|(\S+)', words)), b""
            if os.path.isabs(python[0][0]) or not beside:
                return python
    return beside


def program(name, folder):
    """The file that this name starts for a command that runs in this folder."""
    places = None
    if os.name != "nt":  # Windows uses the folder of the controller: see process.launch.
        places = os.pathsep.join(os.path.join(folder, place) for place in os.get_exec_path())
        name = os.path.join(folder, name) if os.path.dirname(name) else name
    found = shutil.which(name, path=places) or os.path.dirname(name) and name
    # Not absolute: it is nowhere, so there is no file to read. A ".." stays, since a link before it leads elsewhere.
    return Path(found).absolute() if found else Path(name)


def first_line(script, folder):
    """The line that names a Python for the launcher of Windows, which reads it the same way from any other folder."""
    try:
        with open(os.path.join(folder, script), "rb") as source:
            line = source.readline(300).rstrip()
    except OSError:
        return b""  # The command cannot read it either, and will say why.
    if not re.match(b"(\xef\xbb\xbf)?#!", line):
        return b""
    # A relative path starts from the folder of the script. The launcher only sees that folder before a "\\".
    place = os.fsencode(os.path.join(folder, script[:script.rfind("\\") + 1]))
    return re.sub(rb'#!\s*(?:"(?=[^"]*[\\/])|(?=[^\s"]*[\\/]))(?![\\/]|[A-Za-z]:)([^\s"]*)',
                  lambda found: b'#!"' + place + found[1] + (b"" if b'"' in found[0] else b'"'), line, count=1)


def imports(python, first, folder):
    """What this Python answers to IMPORTS. The launcher of Windows obeys the first line of a script, so it gets the same."""
    with tempfile.TemporaryDirectory() as place:
        script = os.path.join(place, "imports.py")
        if first:
            Path(script).write_bytes(first + b"\n" + IMPORTS.encode())
        try:
            code, output, _ = process.run_local([*python, *([script] if first else ["-c", IMPORTS])], folder, 20,
                                                separate=True)
            closed, prefix, paths, packages, others = json.loads(output.splitlines()[-1])
        except (subprocess.TimeoutExpired, ValueError, IndexError) as exc:
            raise unanswered(python) from exc
    return closed, prefix, paths, packages, others


def lost_modules(origin, mine):
    """Tracked modules below this folder that Python would still read there, since nothing in mine answers for them.

    A folder without __init__.py is completed by the same one of the other checkout, or replaced by it.
    """
    found = set()
    for entry in process.git(str(origin), "ls-files", "-z", "--", "*.py").split("\0")[:-1] if origin.is_dir() else ():
        path = Path(entry)
        parts = path.parts[:-1] if path.name == "__init__.py" else path.with_suffix("").parts
        if not Path(mine, path).is_file() and not any(
                step.with_name(step.name + ".py").is_file() or Path(step, "__init__.py").is_file()
                for step in (Path(mine, *parts[:size]) for size in range(1, len(parts) + 1))):
            found.add(".".join(parts))
    return found


def answers(place):
    """Whether Python finds something to import there: a folder, or a module named without its suffix, even compiled."""
    return place.is_dir() or any(file.suffix in (".py", ".pyd", ".so") for file in place.parent.glob(place.name + ".*"))


def shown(path):
    """A path as it can be found in a text, whatever the separators and the case."""
    return re.sub(r"[\\/]+", "/", str(path)).casefold()


def unanswered(python):
    return Unprovable("{} did not say where it imports from, so its checks prove nothing. Correct it, then "
                      "resume".format(" ".join(python)))


def unredirected(source, python, names=()):
    return Unprovable("The editable install of this Python makes the checks read {}{}. Nothing they say proves this "
                      "work. Install the project without --editable for {}, then resume".format(
                          source, " for " + ", ".join(sorted(names)) if names else "", " ".join(python)))


def editable_folders(folder, commands):
    """The folders of this tree to import from, since these commands would read them in another checkout of it."""
    found, (here, shared) = [], checkout_of(folder)
    if not here or not shared:
        return []
    for python, first in dict.fromkeys(filter(None, (interpreter(argv, folder) for argv in commands))):
        try:
            closed, prefix, paths, packages, others = imports(python, first, folder)
        except process.NotLaunched as exc:
            if any(python[0] == argv[0] for argv in commands):
                continue  # The command cannot start either, and will say why.
            raise unanswered(python) from exc
        # Such a finder answers before the path, or completes it. Only its settings tell which checkout it reads.
        if shown(shared.parent) + "/" in shown(others).replace(shown(prefix), ""):
            raise unredirected(shared.parent, python)
        for name, path in [*((None, path) for path in paths), *packages]:
            source = Path(path).resolve()
            top, common = checkout_of(source) if os.path.isabs(path) and not source.is_relative_to(Path(prefix).resolve()) else (None, None)
            if not top or common != shared or top == here:
                continue
            parts = tuple(name.split(".")) if name else ()
            moved = source.parts[len(source.parts) - len(parts):] != parts
            # The finder of setuptools completes a redirected package itself, even when it has its own __init__.py.
            mine = here / source.relative_to(top)
            lost = set() if closed or moved else {".".join(filter(None, (name, module))) for module in lost_modules(source, mine)}
            if closed or moved or lost or answers(source) and not answers(mine):
                raise unredirected(source, python, lost)
            found.append(str(here / Path(*source.parts[:len(source.parts) - len(parts)]).relative_to(top)))
    return list(dict.fromkeys(found))


def tree_environment(folder, commands):
    """The variables that make Python import the checked files first, or None when nothing asks for it.

    An editable install writes the path of the main checkout for every program that uses this Python. Without
    this, the checks of a worktree would test, and approve, the code of another folder.
    """
    paths = editable_folders(folder, commands)
    if any(os.path.exists(os.path.join(folder, name)) for name in ("pyproject.toml", "setup.py")):
        source = os.path.join(folder, "src")
        paths.append(source if os.path.isdir(source) else folder)
    if not paths:
        return None
    return dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, [*dict.fromkeys(paths), os.environ.get("PYTHONPATH")])))


def content_key(path):
    """The fingerprint of a program, or None: it can run without being readable, and an update can remove it."""
    try:
        return file_digest(path)
    except OSError:
        return None


def python_packages(binary):
    """The content of an interpreter and the packages installed beside it, without reading their code. None: not a known interpreter."""
    prefix = Path(binary).parent
    folders = [folder for folder in (
        prefix / "Lib/site-packages", prefix.parent / "Lib/site-packages",
        *prefix.parent.glob("lib/python*/*-packages")) if folder.is_dir()]
    if not folders or not re.match(r"python[\d.]*(\.exe)?$", Path(binary).name.lower()):
        return None
    content = content_key(binary)
    if not content:
        return None
    found: list = [content]  # Read once for both keys of a proof, so that an update between them cannot leave it out.
    for folder in folders:
        for entry in sorted(folder.iterdir()):
            record = entry / "RECORD" if entry.is_dir() else entry
            stat = record.stat() if record.is_file() else None
            found.append([str(entry), stat and [stat.st_size, stat.st_mtime_ns]])
    return found


def tool_version(name, cwd):
    """Version of the interpreter that runs a test. An unknown program is not started just to ask."""
    if not re.fullmatch(r"(python[\d.]*|node)(\.exe)?", Path(name).name.lower()):
        return "UNKNOWN"
    if os.path.realpath(program(name, cwd)) == os.path.realpath(sys.executable):
        return "Python " + sys.version.split()[0]
    try:
        code, output, _ = process.run_local([name, "--version"], cwd, 10)
    except (OSError, subprocess.TimeoutExpired):
        return "UNKNOWN"
    return output.strip()[:80] if not code and output.strip() else "UNKNOWN"


def tools_key(commands, folder, packages=None):
    """Fingerprint the programs of commands that run in this folder, their Python packages and the outside files they name."""
    found = []
    for argv in commands:
        path = program(argv[0], folder)
        if path.is_absolute() and path.is_file():
            found.append([os.path.realpath(path), content_key(path), (packages or python_packages)(path)])
        else:
            found.append(None)
        found.extend([arg, file_digest(arg)] for arg in argv[1:] if os.path.isabs(arg) and os.path.isfile(arg))
    return fingerprint(found)


def ignored_files(worktree):
    return process.git(worktree, "ls-files", "--others", "--ignored", "--exclude-standard", "-z").split("\0")[:-1]


def outside_key(worktree, policy, packages=None, ignored=None):
    """Fingerprint what the tests can read outside the Git tree: ignored files and named paths.

    None means that it cannot be proven: too much content, or a tool whose own dependencies are
    unknown. The tests must then run again before reuse. The machine is never scanned.
    """
    data = json.loads(policy)
    commands = settings.approved_commands(data)
    if any((packages or python_packages)(program(argv[0], worktree)) is None for argv in commands):
        return None
    names = [os.path.join(worktree, name) for name in (ignored_files(worktree) if ignored is None else ignored)]
    inside = os.path.join(os.path.realpath(worktree), "")
    for argv in commands:
        for arg in argv[1:]:
            path = os.path.join(worktree, arg.split("=", 1)[1] if arg.startswith("-") and "=" in arg else arg)
            if not os.path.exists(path):
                continue
            path = os.path.realpath(path)
            if os.path.join(path, "").startswith(inside):
                continue
            if os.path.isfile(path):
                names.append(path)
            elif os.path.isdir(path):
                for folder, folders, files in os.walk(path):
                    folders[:] = [name for name in folders if name not in (".git", "__pycache__")]
                    names.extend(os.path.join(folder, name) for name in files)
                    if len(names) > MAX_OUTSIDE_FILES:
                        return None
    names = sorted({name for name in names if "__pycache__" not in Path(name).parts})
    if len(names) > MAX_OUTSIDE_FILES or not all(os.path.isfile(name) and not os.path.islink(name) for name in names):
        return None
    if sum(map(os.path.getsize, names)) > MAX_OUTSIDE_BYTES:
        return None
    return fingerprint([[name, file_digest(name)] for name in names])


class StaleProof(RuntimeError):
    """The saved validation no longer proves the tree. Run the local checks again, never a provider."""


def require_proof(state, policy, checked=False, ignored=None):
    """Refuse a saved validation whose inputs changed, or cannot be proven unless just checked."""
    now = proof_inputs(state["worktree"], policy, ignored)
    if (state["environment"] != now["environment"] or "outside" not in state
            or (not checked if state["outside"] is None else state["outside"] != now["outside"])):
        raise StaleProof("Validation environment changed or cannot be proven")


def environment_key(worktree, policy, packages=None):
    return fingerprint([sys.version, sys.executable, os.name, {k: v for k, v in os.environ.items() if k not in ("_", "SHLVL", "OLDPWD")},
                        tools_key(settings.approved_commands(json.loads(policy)), worktree, packages), tools.judge()])


@metrics.span("fingerprints")
def proof_inputs(worktree, policy, ignored=None):
    """Everything outside the Git tree that a validation depends on. ignored: these files, when Git just named them."""
    packages = functools.cache(python_packages)
    return dict(environment=environment_key(worktree, policy, packages), outside=outside_key(worktree, policy, packages, ignored))


def validation_key(root, worktree, base, tree, policy, task, profile, timeout, environment, outside):
    return outside and fingerprint([root, worktree, base, tree, policy, task, profile, timeout,
                                    environment, outside])


def cleanup_locked(root, state, delivered, tree):
    if state.get("phase") != "integrated" or state["root"] != root:
        raise ValueError("Not integrated")
    path = state["worktree"]
    if not os.path.exists(path):
        return
    checkout = observe(process.git, path, state["branch"], ignored=True)
    if tree != state["tree"] or checkout.ignored or not checkout.holds(checkout.head, tree):
        raise RuntimeError("Preserving worktree until committed and clean")
    if checkout.head == state["base"]:
        process.git(path, "switch", "--detach", delivered)
    process.git(root, "worktree", "remove", path)
