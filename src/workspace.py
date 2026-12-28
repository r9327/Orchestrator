"""Git checkouts of a task: lock, scope, trees, and what a validation of them depends on."""
import contextlib
from dataclasses import dataclass
import functools
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from . import metrics, process, settings

MAX_OUTSIDE_FILES = 5000
MAX_OUTSIDE_BYTES = 64 * 1024 * 1024


def checkout_of(path):
    """The checkout that holds this path, and its Git folder shared by all worktrees. No Git process: this is asked often."""
    path = Path(path).resolve()
    for top in (path, *path.parents):
        entry = top / ".git"
        if entry.is_file():  # A linked worktree, or a submodule, names its own Git folder here.
            entry = Path(top, entry.read_text(encoding="utf-8").removeprefix("gitdir:").strip())
        if entry.is_dir():
            shared = entry / "commondir"
            return top, Path(entry, shared.read_text(encoding="utf-8").strip() if shared.is_file() else "").resolve()
    return None, None


def top_folder(path):
    top, _ = checkout_of(path)
    if not top:
        raise RuntimeError("Not a Git checkout: " + str(path))
    return str(top)


@contextlib.contextmanager
def developer_lock(root):
    # The file stays in place. Removing it could split contenders across two inodes.
    with open(checkout_of(root)[1] / "orchestrator.lock", "a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Developer lock unavailable for this repository: another run, or an agent that it "
                               "left behind, still works there. Wait for its end, or stop it, then resume") from exc
        if os.name == "nt":
            yield
            return
        token = process.LOCK_FILE.set(handle.fileno())
        try:
            yield
        finally:
            process.LOCK_FILE.reset(token)
            fcntl.flock(handle, fcntl.LOCK_UN)  # A child that inherited the file cannot keep it after a normal end.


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


def check_paths(paths, policy):
    protected = {arg.replace("\\", "/").removeprefix("./").casefold()
                 for argv in settings.approved_commands(policy)
                 for arg in argv}
    protected.update(os.path.normpath(p).replace("\\", "/").casefold()
                     for p in [*policy.get("rules", []), *policy.get("scoped_rules", {}).values()])
    for path in paths:
        parts = path.casefold().split("/")
        if (set(parts) & {".github", ".ssh", "node_modules", ".venv", "__pycache__", "dist", "build", ".claude", ".codex"}
                or parts[-1].startswith((".env", "conftest.", "credentials", "id_rsa"))
                or parts[-1].endswith((".pem", ".key", ".pfx", ".pyc"))
                or path.casefold() in protected
                or parts[-1] in {"agents.md", "agents.override.md", "claude.md", "pytest.ini", "pyproject.toml", ".gitattributes", ".gitignore"}):
            raise RuntimeError("Protected validation path, secret or artifact changed")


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

    def entries(self):
        """For each file that differs from the commit: its entry there, its entry in the index, its mode in the folder."""
        found = {}
        for line in self.changes:
            if line[0] == "1":
                fields = line.split(" ", 8)
                found[fields[8]] = git_entry(fields[3], fields[6]), git_entry(fields[4], fields[7]), fields[5]
        for line in self.changes:
            if line[0] == "?":
                found[line[2:]] = *found.get(line[2:], (None, None))[:2], None
        return found

    def holds(self, commit, tree):
        """Whether HEAD is this commit, and index and folder exactly this tree. Git compared them with HEAD already."""
        return (self.head == commit and all(line[0] == "1" and line[3] == "." for line in self.changes) and
                {name: index for name, (_, index, _) in self.entries().items()}
                == {name: new for name, (_, new) in changed_entries(self.root, self.head, tree).items()})


def observe(run_git, root, branch, ignored=False):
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
    return _changed_entries(str(checkout_of(root)[1]), base, tree)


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


def folder_entries(root, modes):
    """Mode and object of these files as they are in the folder. A mode that the system does not keep is None."""
    found, regular = {}, []
    for name, mode in modes.items():
        path = os.path.join(root, name)
        if os.path.islink(path):
            target = os.fsencode(os.readlink(path).replace(os.sep, "/"))
            found[name] = "120000", hashlib.sha1(b"blob %d\0" % len(target) + target).hexdigest()
        elif os.path.isfile(path):
            regular.append(name)
            found[name] = mode or (None if os.name == "nt" else "100755" if os.stat(path).st_mode & 0o100 else "100644")
        else:
            found[name] = ("folder", None) if os.path.lexists(path) else None
    objects = process.git(root, "hash-object", "--", *regular).split() if regular else []
    return dict(found, **{name: (found[name], content) for name, content in zip(regular, objects, strict=True)})


def unknown_changes(checkout, old, new, files):
    """Name what a stopped update cannot explain, in the index or in the folder.

    It leaves each file as in old or, for these files, as in new: same mode, same content or both absent.
    """
    conflicts = [line for line in checkout.changes if line[0] not in "1?"]
    if conflicts:
        return conflicts  # This update makes none.
    seen = checkout.entries()
    before, after = (changed_entries(checkout.root, checkout.head, tree) for tree in (old, new))
    folder = folder_entries(checkout.root, {name: mode if mode != "000000" else None for name, (_, _, mode) in seen.items()})

    def known(name, here, entry):
        allowed = [found[name][1] if name in found else here for found in ((before, after) if name in files else (before,))]
        return entry in allowed or entry and entry[0] is None and entry[1] in [found[1] for found in allowed if found]

    def explained(name):
        here = seen[name][0] if name in seen else before[name][0]
        return all(known(name, here, entry) for entry in ((seen[name][1], folder[name]) if name in seen else (here,)))
    return sorted(name for name in {*seen, *before} if not explained(name))


def integrate_tree(root, branch, base, tree, interrupted=False):
    """Caller owns developer_lock. Update only a clean authorized working branch, or complete an interrupted update."""
    if not branch.startswith(settings.WORK_BRANCHES):
        raise RuntimeError("Protected branch")
    files, before = changed_files(root, base, tree), observe(process.git, root, branch, ignored=True)
    check_ignored(before.ignored, files)
    if (before.head if interrupted else before.clean()) != base:
        raise RuntimeError("Integration requires unchanged HEAD")
    unknown = unknown_changes(before, base, tree, files) if interrupted else []
    if unknown:
        raise RuntimeError("Files changed since the integration was interrupted. Nothing was overwritten: " + ", ".join(unknown))
    print("Applying validated Git tree", file=sys.stderr)
    if interrupted:
        process.git(root, "read-tree", "--reset", "-u", tree)
    else:
        # A restored or touched file has another date but the same content. Without this, Git refuses to replace it.
        process.git(root, "update-index", "-q", "--refresh")
        process.git(root, "read-tree", "-m", "-u", base, tree)
    after = observe(process.git, root, branch)
    if not after.holds(base, tree):
        raise RuntimeError("Integrated tree differs from validated tree")


def snapshot(run_git, worktree, base, branch):
    """Stage what the developer left, and return its tree. A tree already known is compared with Checkout.holds."""
    checkout = observe(run_git, worktree, branch)
    if checkout.head != base:
        raise RuntimeError("Developer moved HEAD")
    dirty = False
    paths = []
    for line in checkout.changes:
        if line.startswith("? "):
            path, kind = line[2:], "A"
        elif line.startswith("1 "):
            path, kind = line.split(" ", 8)[-1], line[2:4]
        else:
            raise RuntimeError("Unmerged or unexpected Git status")
        dirty |= line.startswith("? ") or kind[-1] != "."
        parts = path.casefold().split("/")
        if ("test" in parts or "tests" in parts or parts[-1].startswith("test_")
                or parts[-1].endswith("_test.py")) and "A" not in kind:
            raise RuntimeError("Existing validation changed")
        paths.append(path)
    check_paths(paths, settings.trusted_policy())
    if dirty:
        run_git(worktree, "add", "-A", "--", ".")
    return run_git(worktree, "write-tree").strip()


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def file_digest(path):
    with open(path, "rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


class Unprovable(RuntimeError):
    """The checks would read another checkout. Nothing is wrong with the work, which is kept."""


# What an interpreter really imports from, with the packages that the finder of setuptools redirects.
# The current folder leaves the path first: a json.py of the project would answer instead of the library.
IMPORTS = ("import sys; sys.path = [path for path in sys.path if path]; import json; print(json.dumps([sys.flags.ignore_environment, sys.prefix, sys.path, {name: str(path) "
           "for finder in sys.meta_path for name, path in getattr(sys.modules.get(getattr(finder, '__module__', '')), "
           "'MAPPING', {}).items()}]))")


def interpreter(argv):
    """The Python that runs this command, with its own options. None: another program, or a launcher that hides it."""
    path = Path(shutil.which(argv[0]) or argv[0])
    if re.match(r"(python[\d.]*|pyw?)(\.exe)?$", path.name.lower()):
        options = []
        for arg in argv[1:]:
            if options and options[-1] in ("-X", "-W"):
                options.append(arg)
            elif not arg.startswith("-") or arg == "-":
                break
            elif re.match(r"-[A-Za-z]*[mc]$", arg):  # The program follows: "-m unittest", or "-Im unittest".
                options.extend([arg[:-1]] if len(arg) > 2 else [])
                break
            else:
                options.append(arg)
        return (argv[0], *options)
    if path.parent.name.lower() == "scripts":  # Where pip writes the programs of a Python of Windows.
        return next(((str(python),) for python in (path.parent / "python.exe", path.parent.parent / "python.exe")
                     if python.is_file()), None)
    if path.is_file():
        with open(path, "rb") as script:
            first = script.readline(300)
        if first.startswith(b"#!") and b"python" in first:
            return tuple(os.fsdecode(first[2:]).split())
    return None


def modules(folder):
    """What Python can import by name from this folder."""
    return {path.stem if path.is_file() else path.name for path in folder.iterdir()
            if path.suffix == ".py" or (path / "__init__.py").is_file()} if folder.is_dir() else set()


def editable_folders(folder, commands):
    """The folders of this tree to import from, since these commands would read them in another checkout of it."""
    found, (here, shared) = [], checkout_of(folder)
    for python in dict.fromkeys(filter(None, map(interpreter, commands if shared else ()))):
        try:
            code, output, _ = process.run_local([*python, "-c", IMPORTS], folder, 20, None, None, separate=True)
            closed, prefix, paths, packages = json.loads(output.splitlines()[-1])
        except (OSError, subprocess.TimeoutExpired, ValueError, IndexError):
            continue  # The command itself will say why.
        for name, path in [*((None, path) for path in paths), *packages.items()]:
            source = Path(path).resolve()
            top, common = checkout_of(source) if os.path.isabs(path) and not source.is_relative_to(Path(prefix).resolve()) else (None, None)
            if not common or common != shared or top == here:
                continue
            parts = tuple(name.split(".")) if name else ()
            origin = source.parents[len(parts) - 1] if parts else source
            mine = here / origin.relative_to(top)
            lost = ({name} if not mine.joinpath(*parts).exists() else set()) if name else modules(origin) - modules(mine)
            if lost and not name:  # Only what the project delivers: a file that Git ignores stays in its checkout.
                lost = {Path(entry).parts[0].removesuffix(".py") for entry in process.git(
                    str(origin), "ls-files", "-z").split("\0") if entry} & lost
            if closed or lost or source.parts[len(source.parts) - len(parts):] != parts:
                raise Unprovable("The editable install of this Python makes the checks read {}{}. Nothing they say proves this "
                                 "work. Install the project without --editable for {}, then resume".format(
                                     source, " for " + ", ".join(sorted(lost)) if lost else "", " ".join(python)))
            found.append(str(mine))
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


def python_packages(binary):
    """List the packages installed beside an interpreter, without reading their code. None: not an interpreter."""
    prefix = Path(binary).parent
    folders = [folder for folder in (
        prefix / "Lib/site-packages", prefix.parent / "Lib/site-packages",
        *prefix.parent.glob("lib/python*/*-packages")) if folder.is_dir()]
    if not folders or not re.match(r"python[\d.]*(\.exe)?$", Path(binary).name.lower()):
        return None
    found = []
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
    if os.path.realpath(shutil.which(name) or name) == os.path.realpath(sys.executable):
        return "Python " + sys.version.split()[0]
    try:
        code, output, _ = process.run_local([name, "--version"], cwd, 10, None, None)
    except (OSError, subprocess.TimeoutExpired):
        return "UNKNOWN"
    return output.strip()[:80] if not code and output.strip() else "UNKNOWN"


def tools_key(commands, packages=None):
    """Fingerprint approved executables, their Python packages and the outside files they name."""
    found = []
    for argv in commands:
        path = shutil.which(argv[0])
        if path:
            stat = os.stat(path)
            found.append([os.path.realpath(path), stat.st_size, stat.st_mtime_ns, (packages or python_packages)(path)])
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
    if any((packages or python_packages)(shutil.which(argv[0]) or argv[0]) is None for argv in commands):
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
    if (state["environment"] != now["environment"] or "outside" not in state or state["outside"] != now["outside"]
            or (now["outside"] is None and not checked)):
        raise StaleProof("Validation environment changed or cannot be proven")


def environment_key(policy, packages=None):
    return fingerprint([sys.version, sys.executable, os.name, {k: v for k, v in os.environ.items() if k not in ("_", "SHLVL", "OLDPWD")},
                        tools_key(settings.approved_commands(json.loads(policy)), packages)])


@metrics.span("fingerprints")
def proof_inputs(worktree, policy, ignored=None):
    """Everything outside the Git tree that a validation depends on. ignored: these files, when Git just named them."""
    packages = functools.cache(python_packages)
    return dict(environment=environment_key(policy, packages), outside=outside_key(worktree, policy, packages, ignored))


def validation_key(root, worktree, base, tree, policy, task, profile, timeout, environment, outside):
    return outside and fingerprint([root, worktree, base, tree, policy, task, profile, timeout,
                                    environment, outside])


def cleanup_locked(root, state):
    if state.get("phase") != "integrated" or state["root"] != root:
        raise ValueError("Not integrated")
    path = state["worktree"]
    if not os.path.exists(path):
        return
    delivered, tree = process.git(root, "rev-parse", "HEAD", "HEAD^{tree}").split()
    checkout = observe(process.git, path, state["branch"], ignored=True)
    if tree != state["tree"] or checkout.ignored or not checkout.holds(checkout.head, tree):
        raise RuntimeError("Preserving worktree until committed and clean")
    if checkout.head == state["base"]:
        process.git(path, "switch", "--detach", delivered)
    process.git(root, "worktree", "remove", path)
