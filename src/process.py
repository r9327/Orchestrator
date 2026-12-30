"""Child processes: launch, bounded output, cancellation and cleanup of whole process trees."""
from collections import deque
import contextlib
import contextvars
import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time

from . import metrics, settings

MAX_RAW_OUTPUT = 2 * 1024 * 1024
SHUTDOWN_GRACE_SECONDS = 5.0
MAX_ACCEPTANCE_OUTPUT = 8000
MAX_FAILURE = 4000  # What a developer gets of the failed checks. With 1500, five failures of unittest showed one cause.
# A runner can succeed without any test: an empty folder, a wrong filter, or every test skipped.
NO_TEST = re.compile(r"^(?:(?:\t<!--|\S*)[ \t]*pass 0(?: -->)?$|[ \t]*0 passing\b|[ \t]*\d+ skipped$|Ran 0 tests\b|test result: ok\. 0 passed|collected 0 items\b|No tests? (?:(?:files? )?found|ran)\b"
                     r"|[ \t]*Tests:?[ \t]+\d+ (?:skipped|todo)\b(?!.* passed)"
                     r"|.*\[no test files\]|ok[ \t].*\[no tests to run\]|=*[ \t]*\d+ skipped(?:, \d+ (?:deselected|warnings?))* in [\d.]+s"
                     r"|Ran (\d+) tests? in .*\s+OK \(skipped=\1\)|(\d+) tests found, \2 run, \2 skipped,"
                     r"|[ \t]*\"expected\": 0,\s+\"skipped\": \d+,\s+\"unexpected\": 0,\s+\"flaky\": 0$)", re.MULTILINE | re.IGNORECASE)
TESTED = re.compile(r"^(?:(?:\t<!--|\S*)[ \t]*pass [1-9]\d*(?: -->)?$|ok[ \t]+(?!\d+[ \t])\S+[ \t]+[\d.(][^\[\n]*$|[ \t]*[1-9]\d* (?:passing \(|flaky$)"
                    r"|(?:=*[ \t]*|test result: ok\. |[ \t]*Tests:?[ \t]+)(?:\d+ \w+(?:, | \| ))*[1-9]\d* passed\b"
                    r"|Ran (?!0 )(\d+) tests? in .*\s+OK(?! \(skipped=\1\))|\d+ tests found, (?!0 )(\d+) run, (?!\2 )\d+ skipped,)", re.MULTILINE)
ACTIVE_CHILD_GROUPS = set()
ACTIVE_CHILDREN_BY_REQUEST = {}
MCP_REQUESTS = {}
MCP_STATE_LOCK = threading.RLock()
LOCK_FILE = contextvars.ContextVar("lock_file", default=None)  # The open repository lock of this work, outside Windows.


def redacted(text, most=800):
    """A diagnostic without credentials."""
    text = re.sub(r"://[^/\s]+@", "://***@", text)
    return re.sub(r"\b(?:sk-|gh[pousr]_|github_pat_|eyJ)[\w.-]{8,}|(?i:bearer\s+)\S+", "***", text)[:most]


def hollow(text):
    """Whether a runner that succeeded says that it ran no test. Colours and the ends of Windows lines are not words."""
    text = re.sub(r"\x1b\[[\d;]*m|\r(?=\n)", "", text)
    return bool(NO_TEST.search(text) and not TESTED.search(text))


def excerpt(text, limit):
    """The start and the end of a long text: a cause comes first in some reports and last in others."""
    text, cut = text.strip(), "\n...\n"
    if len(text) <= limit:
        return text
    kept = max(0, limit - len(cut))
    start = min(kept // 2, 1000)
    return text[:start] + cut + text[len(text) - kept + start:] if kept else ""


class NotLaunched(OSError):
    """The process could not be started."""


class UnreadOutput(RuntimeError):
    """The output could not be interpreted, so nothing it says can be trusted."""


CANCELLED = "Cancelled before agent launch."
# Git gives them to its hooks and aliases. A program started from one of them would work in that repository.
REPOSITORY = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
              "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX")


def run_local(argv, cwd, timeout, request_id, cancel_event, separate=False, env=None, observe=None, text=None):
    """Run one command. text is what it reads on its standard input, which is empty otherwise."""
    if cancel_event and cancel_event.is_set():
        return 130, CANCELLED, ""
    env = dict(os.environ if env is None else env)
    env.pop("ORCHESTRATOR_POLICY", None)
    for variable in REPOSITORY:
        if variable in env and env[variable] == os.environ.get(variable):  # Inherited, not chosen by the caller.
            del env[variable]
    for agent, (variable, _) in settings.FOLDERS.items():
        if env.get(variable):
            env[variable] = settings.profile_folder(agent, env)
    # git replace shows other objects, here only. Agents and checks must see the ones that are captured and delivered.
    env.update(GIT_NO_REPLACE_OBJECTS="1", NO_COLOR="1", ORCHESTRATOR_CHILD="1", ECC_HOOKS_ENABLED="false",
               ECC_SKIP_LLM_SUMMARY="1", ECC_SKIP_OBSERVE="1")
    try:
        with contextlib.nullcontext(subprocess.DEVNULL) if text is None else tempfile.TemporaryFile() as source:
            if text is not None:  # A file, unlike a pipe, never blocks on a child that does not read.
                source.write(text.encode("utf-8"))
                source.seek(0)
            proc = launch(argv, cwd, env, request_id, separate, source)
    except OSError as exc:
        raise NotLaunched(str(exc)) from exc
    unread = []

    def watch(chunk):
        if unread:
            return  # Keep reading, so that a full pipe never blocks the child.
        try:
            stop = observe(chunk)
        except Exception as exc:
            unread.append(exc)
            stop = True
        if stop:
            signal_child_group(proc.pid, KILL_SIGNAL)

    readers = []
    for stream in (proc.stdout, proc.stderr):
        if stream:
            collect, result_text = read_bounded_stream(stream, observe=watch if observe else None)
            thread = threading.Thread(target=collect, daemon=True)
            thread.start()
            readers.append((thread, stream, result_text))
    try:
        if cancel_event and cancel_event.is_set():
            return 130, "", "Cancelled"
        code = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        exc.output = readers[0][2]().encode("utf-8")
        raise
    finally:
        signal_child_group(proc.pid, KILL_SIGNAL)
        proc.wait()
        for thread, stream, _ in readers:
            drain_reader(thread, proc.pid)
            if not thread.is_alive():
                stream.close()
        unregister_child(request_id, proc.pid)
    if cancel_event and cancel_event.is_set():
        return 130, "", "Cancelled"
    if unread:
        raise UnreadOutput("The agent output could not be read: " + type(unread[0]).__name__) from unread[0]
    return code, readers[0][2](), readers[1][2]() if separate else ""


def run_acceptance_commands(workdir, commands, timeout, request_id=None, cancel_event=None, env=None):
    """Run the approved commands in order in workdir, until the first failure.

    Return (records, passed, output). The records suit the call journal: argv, exit code and duration, without any
    output. no_test marks a success that ran no test: it proves nothing, whatever the exit code says.
    output is all that the failed command said, or an excerpt of each one that passed, for the host. The commands after
    a failure are recorded as skipped: running them would cost time for a refused work, but the journal must show the
    whole check.
    """
    records, output, passed = [], "", bool(commands)
    for argv in commands:
        record = dict(argv=list(argv), exit_code=None, duration_seconds=0.0, timed_out=False, skipped=not passed)
        records.append(record)
        if not passed:
            continue
        started = time.monotonic()
        try:
            with metrics.span("tests"):
                code, text, _ = run_local(argv, workdir, timeout, request_id, cancel_event, env=env)
        except subprocess.TimeoutExpired as exc:
            code, text = 124, (exc.output or b"").decode("utf-8", errors="replace")
            record["timed_out"] = True
        except OSError as exc:
            code, text = 127, "{}: {}".format(argv[0], exc)
        text = settings.masked(text)
        record.update(exit_code=code, duration_seconds=round(time.monotonic() - started, 3))
        passed = code == 0
        title = "$ " + excerpt(" ".join(argv), 200)  # A long command must not take the place of its first cause.
        if passed:
            output += "{}\n{}\n".format(title, excerpt(text, MAX_ACCEPTANCE_OUTPUT))
        else:  # What passed before does not explain a failure.
            output = "{} ({})\n{}".format(title, "timeout" if record["timed_out"] else "exit code %d" % code, text)
        if passed and hollow(text):
            record["no_test"] = True
    return records, passed, output if records and not passed else excerpt(output, MAX_ACCEPTANCE_OUTPUT)


def register_child(request_id, pid):
    with MCP_STATE_LOCK:
        ACTIVE_CHILD_GROUPS.add(pid)
        if request_id is not None:
            ACTIVE_CHILDREN_BY_REQUEST.setdefault(request_id, set()).add(pid)


def unregister_child(request_id, pid):
    with MCP_STATE_LOCK:
        ACTIVE_CHILD_GROUPS.discard(pid)
        job = WINDOWS_JOBS.pop(pid, None)
        if job:
            metrics.child(*job.usage())
            job.close()
        children = ACTIVE_CHILDREN_BY_REQUEST.get(request_id, set())
        children.discard(pid)
        if not children:
            ACTIVE_CHILDREN_BY_REQUEST.pop(request_id, None)

KILL_SIGNAL = getattr(signal, "SIGKILL", 9)
WINDOWS_JOBS = {}


def launch(argv, cwd, env, request_id, separate=False, stdin=subprocess.DEVNULL):
    options = dict(cwd=cwd, env=env, stdin=stdin,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE if separate else subprocess.STDOUT)
    if os.name == "nt":
        from .windows_job import Job
        binary = shutil.which(argv[0])
        if not binary:
            raise FileNotFoundError(argv[0])
        if binary.lower().endswith((".cmd", ".bat", ".ps1")):
            raise OSError("Use a native executable instead of a shell wrapper: " + binary)
        job = Job([binary, *argv[1:]], **options)
        proc = job.proc
        WINDOWS_JOBS[proc.pid] = job
    else:
        # A child that outlives a killed controller still holds its lock, so nobody works beside it.
        lock = LOCK_FILE.get()
        proc = subprocess.Popen(argv, start_new_session=True, pass_fds=() if lock is None else (lock,), **options)
    register_child(request_id, proc.pid)
    return proc


def signal_child_group(pid, signum):
    if os.name == "nt":
        with MCP_STATE_LOCK:  # A handle closed meanwhile could already name something else.
            job = WINDOWS_JOBS.get(pid)
            if job:
                job.stop()
        return
    try:
        os.killpg(pid, signum)
    except OSError:
        pass


def escalate_child_group(pid):
    with MCP_STATE_LOCK:
        active = pid in ACTIVE_CHILD_GROUPS
    if active:
        signal_child_group(pid, KILL_SIGNAL)


def cancel_request(request_id):
    with MCP_STATE_LOCK:
        cancel_event = MCP_REQUESTS.get(request_id)
        if cancel_event is None:
            return False
        cancel_event.set()
        pids = list(ACTIVE_CHILDREN_BY_REQUEST.get(request_id, ()))
    for pid in pids:
        signal_child_group(pid, signal.SIGTERM)
        escalation = threading.Timer(5, escalate_child_group, args=(pid,))
        escalation.daemon = True
        escalation.start()
    return True


def read_bounded_stream(stream, max_bytes=MAX_RAW_OUTPUT, observe=None):
    """Read a stream into a ring buffer, so that an endless output cannot use up the memory."""
    chunks = deque()
    total, truncated = 0, False
    lock = threading.Lock()
    # read() waits for a full block, so an event would only be seen long after it was written.
    read = getattr(stream, "read1", stream.read)

    def collect():
        nonlocal total, truncated
        try:
            while chunk := read(65536):
                if observe:
                    observe(chunk)
                with lock:
                    chunks.append(chunk)
                    total += len(chunk)
                    while total > max_bytes:
                        truncated = True
                        head = chunks.popleft()
                        rest = head[total - max_bytes:]
                        total -= len(head) - len(rest)
                        if rest:
                            chunks.appendleft(rest)
        except OSError:
            pass

    def text():
        with lock:
            return ("...[earlier output truncated]\n" if truncated else "") + b"".join(chunks).decode("utf-8", errors="replace")

    return collect, text


def drain_reader(reader, pid):
    """Wait for the end of the output, and stop the descendants that keep it open."""
    reader.join(timeout=1)
    if reader.is_alive():
        signal_child_group(pid, signal.SIGTERM)
        reader.join(timeout=1)
        if reader.is_alive():
            signal_child_group(pid, KILL_SIGNAL)
            reader.join(timeout=0.5)


# The settings of a user change how Git writes what the engine reads.
PLAIN = [part for setting in ("core.fsmonitor=false", "core.quotePath=false", "color.diff=false", "diff.noprefix=false", "diff.mnemonicPrefix=false",
                              "diff.srcPrefix=a/", "diff.dstPrefix=b/") for part in ("-c", setting)]


class TooLong(RuntimeError):
    """An answer of Git was cut: a part of it would look like the whole."""


@metrics.span("git")
def git(path, *args, request_id=None, cancel_event=None, env=None):
    # Reading a checkout must not write in it, and a file monitor could answer in place of the folder.
    code, stdout, stderr = run_local(["git", "--no-optional-locks", *PLAIN, "-C", path, *args], None, 30,
                                     request_id, cancel_event, env=env, separate=True)
    if not code and stdout.startswith("...[earlier output truncated]"):
        raise TooLong("git {} exceeded the output limit".format(args[0]))
    if code:
        raise RuntimeError("git {} failed: {}".format(args[0], (stderr or stdout[:200]).strip()))
    return stdout


def stop_active_children(grace_seconds=SHUTDOWN_GRACE_SECONDS):
    """Stop the running process groups, first gently, then by force."""
    with MCP_STATE_LOCK:
        for event in MCP_REQUESTS.values():
            event.set()
        signalled = set()
    deadline = time.monotonic() + grace_seconds
    while True:
        with MCP_STATE_LOCK:
            current = set(ACTIVE_CHILD_GROUPS)
        if not current:
            return
        for pid in current - signalled:
            signal_child_group(pid, signal.SIGTERM)
            signalled.add(pid)
        if time.monotonic() >= deadline:
            break
        time.sleep(0.05)
    with MCP_STATE_LOCK:
        remaining = list(ACTIVE_CHILD_GROUPS)
    for pid in remaining:
        signal_child_group(pid, KILL_SIGNAL)
