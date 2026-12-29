"""The one SQLite database: task state, call budget and usage records."""
from collections import Counter
import contextlib
import hashlib
import json
import os
import re
import sqlite3
import time
import uuid

from . import metrics, settings

USAGE_DB = os.path.join(settings.DATA_ROOT, "agent-orchestrator", "usage.sqlite3")


def resolve_task_id(value=None):
    if value is None or value == "":
        return "task-{}-{}".format(time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()), uuid.uuid4().hex[:8])
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", value):
        raise ValueError("task_id must be 1-128 letters, numbers, dots, underscores, colons, or hyphens")
    return value


def required_task_id(args):
    """Requires a stable task ID so repeated agent runs share one hard budget."""
    if not isinstance(args, dict) or not isinstance(args.get("task_id"), str) or not args["task_id"].strip():
        raise ValueError("task_id is required for agent calls; reuse the same value across one task")
    return resolve_task_id(args["task_id"])


def required_session_id(args):
    """Requires the stable caller-supplied identifier for the current chat."""
    if not isinstance(args, dict) or not isinstance(args.get("session_id"), str) or not args["session_id"].strip():
        raise ValueError("session_id is required; create one identifier for this chat and reuse it for all agent calls")
    return resolve_task_id(args["session_id"])


@contextlib.contextmanager
def open_db():
    """A SQLite connection that is always closed at the end of the block."""
    with metrics.span("sqlite"), contextlib.closing(sqlite3.connect(USAGE_DB, timeout=10)) as database:
        yield database


@contextlib.contextmanager
def transaction():
    """One atomic write, private to the user. Reading never takes this lock."""
    os.makedirs(os.path.dirname(USAGE_DB), mode=0o700, exist_ok=True)
    try:  # Private from its first byte. An existing file is not opened: closing it would drop the POSIX locks.
        os.close(os.open(USAGE_DB, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        pass
    with open_db() as database, database:
        database.execute("BEGIN IMMEDIATE")
        yield database
    os.chmod(USAGE_DB, 0o600)


def task_file(task_id):
    """The file that the only controller of this task holds. Its name suits any system, even one that ignores the case."""
    os.makedirs(os.path.dirname(USAGE_DB), mode=0o700, exist_ok=True)
    return "{}.{}.lock".format(USAGE_DB, hashlib.sha256(task_id.encode()).hexdigest()[:32])


def has_table(database, name):
    return database.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def select(table, query, values=()):
    """The rows of one table. None before anything created it. Reading creates nothing."""
    if not os.path.isfile(USAGE_DB):
        return []
    with open_db() as database:
        return database.execute(query, values).fetchall() if has_table(database, table) else []


def owner(task_id):
    """A lot written ahead has its own state, but the task pays for its calls. Users cannot write this sign."""
    return task_id.partition("#")[0]


def reserve_agent_calls(task_id, agents):
    """Atomically reserves CLI-call slots per task_id, including parallel consultations."""
    _agent_budget(task_id, agents, reserve=True)


def ensure_agent_budget(task_id, agents):
    """Check that the planned roles fit the existing task budget."""
    _agent_budget(task_id, agents, reserve=False)


def release_agent_call(task_id, agent):
    """Return the slot of a call whose process never started. A launched call is never refunded."""
    with transaction() as database:
        calls, counts = _slots(database, task_id)
        counts[agent] -= 1
        database.execute("UPDATE task_agent_budgets SET calls_reserved=?, agents_json=? WHERE task_id=?",
                         (calls - 1, json.dumps(+counts, sort_keys=True), owner(task_id)))


def _slots(database, task_id):
    """Calls reserved for a task, and their count per agent. Older records only list the names."""
    row = has_table(database, "task_agent_budgets") and database.execute(
        "SELECT calls_reserved, agents_json FROM task_agent_budgets WHERE task_id = ?", (owner(task_id),)).fetchone()
    return (row[0], Counter(json.loads(row[1]))) if row else (0, Counter())


def used_slots(task_id):
    if not os.path.isfile(USAGE_DB):
        return 0, Counter()
    with open_db() as database:
        return _slots(database, task_id)


def _agent_budget(task_id, agents, *, reserve):
    with transaction() if reserve else contextlib.nullcontext() as database:
        calls, names = _slots(database, task_id) if reserve else used_slots(task_id)
        if calls + len(agents) > settings.MAX_SESSION_AGENT_CALLS:
            raise ValueError("task {!r} has used {}/{} agent calls; this request needs {} more. No agents were started. "
                             "Raise max_task_calls to {} in {} to continue.".format(
                task_id, calls, settings.MAX_SESSION_AGENT_CALLS, len(agents), calls + len(agents), settings.CONFIG_PATH))
        combined = names + Counter(agents)
        if len(combined) > settings.MAX_SESSION_PEERS:
            raise ValueError("task {!r} already involves {} distinct peer agents; the limit is {}. No agents were started.".format(
                task_id, len(names), settings.MAX_SESSION_PEERS))
        if reserve:
            database.execute("""CREATE TABLE IF NOT EXISTS task_agent_budgets (
                task_id TEXT PRIMARY KEY, calls_reserved INTEGER NOT NULL, agents_json TEXT NOT NULL)""")
            database.execute("INSERT OR REPLACE INTO task_agent_budgets(task_id, calls_reserved, agents_json) VALUES (?, ?, ?)",
                             (owner(task_id), calls + len(agents), json.dumps(combined, sort_keys=True)))


USAGE_FIELDS = ("input_tokens", "output_tokens", "cached_input_tokens", "cache_write_tokens", "reasoning_tokens", "total_tokens")
USAGE_COLUMNS = {
    **dict.fromkeys(("task_id", "agent", "model", "mode", "created_at"), "TEXT NOT NULL"),
    "exit_code": "INTEGER NOT NULL", "timed_out": "INTEGER NOT NULL", "duration_seconds": "REAL NOT NULL",
    "usage_reported": "INTEGER NOT NULL", **dict.fromkeys(USAGE_FIELDS, "INTEGER"),
    **dict.fromkeys(("session_id", "profile", "base_commit", "diff_hash", "acceptance_status", "acceptance_json",
                     "verdict", "attempt_id", "details_json"), "TEXT"),
}


def ensure_usage_columns(database):
    """Create the call journal, or add the columns that a database of an earlier version lacks."""
    database.execute("CREATE TABLE IF NOT EXISTS agent_calls (id INTEGER PRIMARY KEY AUTOINCREMENT, {})".format(
        ", ".join(map(" ".join, USAGE_COLUMNS.items()))))
    existing = {row[1] for row in database.execute("PRAGMA table_info(agent_calls)")}
    for name in USAGE_COLUMNS.keys() - existing:
        database.execute("ALTER TABLE agent_calls ADD COLUMN {} {}".format(name, USAGE_COLUMNS[name]))
    database.execute("CREATE INDEX IF NOT EXISTS idx_agent_calls_task_id ON agent_calls(task_id)")
    database.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_agent_calls_attempt ON agent_calls(attempt_id)")


def store_usage(task_id, agent, model, mode, exit_code, timed_out, duration, usage,
                session_id=None, profile=None, base_commit=None, diff_hash=None,
                acceptance_status=None, acceptance=None, verdict=None, attempt_id=None, details=None):
    """Keep the facts of one call and the counters that the CLI reported, never the text of the task.

    The outcome stands beside the cost: the approved checks (commands and codes, without their output), the hash of
    the diff and the verdict of the host. A cost alone says nothing about quality.
    """
    record = dict(
        task_id=owner(task_id), agent=agent, model=model, mode=mode, created_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        exit_code=int(exit_code), timed_out=int(timed_out), duration_seconds=round(duration, 3),
        usage_reported=int(bool(usage)), **{field: (usage or {}).get(field) for field in USAGE_FIELDS},
        session_id=session_id, profile=profile, base_commit=base_commit, diff_hash=diff_hash,
        acceptance_status=acceptance_status, acceptance_json=None if acceptance is None else json.dumps(acceptance),
        verdict=verdict, attempt_id=attempt_id, details_json=json.dumps(details) if details else None)
    with transaction() as database:
        ensure_usage_columns(database)
        database.execute("""INSERT INTO agent_calls ({}) VALUES (:{})
            ON CONFLICT(attempt_id) DO UPDATE SET diff_hash=excluded.diff_hash,
            acceptance_status=excluded.acceptance_status, acceptance_json=excluded.acceptance_json""".format(
                ", ".join(record), ", :".join(record)), record)


def save_run(task_id, costs):
    """Keep the local costs of one run. A run that was killed leaves no row."""
    with transaction() as database:
        database.execute("CREATE TABLE IF NOT EXISTS runs (task_id TEXT NOT NULL, data TEXT NOT NULL)")
        database.execute("INSERT INTO runs VALUES (?, ?)", (task_id, json.dumps(costs)))


def saved_state(database, task_id):
    """The state of a task inside a transaction that the caller already holds. Elsewhere, use progress."""
    row = has_table(database, "progress") and database.execute(
        "SELECT state FROM progress WHERE task_id=?", (task_id,)).fetchone()
    try:
        state = json.loads(row[0]) if row else {}
    except (ValueError, TypeError, RecursionError):
        state = None
    if not isinstance(state, dict):
        raise RuntimeError("The saved state of task {!r} is damaged. It was kept unchanged".format(task_id))
    return state


def progress(task_id, attempt=None, **changes):
    """Read the state of a task, or update it atomically. Only an update takes the write lock.

    attempt names the attempt that reports a result. A late one cannot overwrite its successor.
    """
    if not changes:
        if not os.path.isfile(USAGE_DB):
            return {}
        with open_db() as db:
            return saved_state(db, task_id)
    with transaction() as db:
        db.execute("CREATE TABLE IF NOT EXISTS progress(task_id TEXT PRIMARY KEY, state TEXT NOT NULL)")
        state = saved_state(db, task_id)
        if attempt and state.get("attempt_id") != attempt:
            raise RuntimeError("Task {!r} moved on to another attempt. This late result was not saved".format(task_id))
        state.update(changes)
        db.execute("INSERT OR REPLACE INTO progress VALUES (?,?)", (task_id, json.dumps(state)))
        return state


def swap(*changes):
    """Replace several states at once, each given as (task, expected, new). False: one of them moved, nothing changed."""
    with transaction() as db:
        for task_id, expected, state in changes:
            if db.execute("UPDATE progress SET state=? WHERE task_id=? AND state=?", (
                    json.dumps(state), task_id, json.dumps(expected))).rowcount != 1:
                db.rollback()
                return False
        return True
