#!/usr/bin/env python3
"""Локальный stdio-мост MCP для контролируемой передачи задач кодовым CLI."""
from collections import Counter, deque
import concurrent.futures
import contextlib
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import uuid

if __name__ == "__main__":
    # Direct script and plugin share the same module and cancellation registry.
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from src.agent_orchestrator import main
    sys.exit(main())

HOME = os.path.realpath(os.path.expanduser("~"))
MAX_TASK = 20000
MAX_OUTPUT = 18000
MAX_RAW_OUTPUT = 2 * 1024 * 1024
DELEGATE_TIMEOUT = 7200
CONSULT_TIMEOUT = 7200
SHUTDOWN_GRACE_SECONDS = 5.0
MAX_CONSULTANTS = 3
ACCEPTANCE_TIMEOUT = 900
MAX_ACCEPTANCE_COMMANDS = 5
MAX_ACCEPTANCE_ARGV = 32
MAX_ACCEPTANCE_OUTPUT = 8000
MAX_OUTSIDE_FILES = 5000
MAX_OUTSIDE_BYTES = 64 * 1024 * 1024
OUTCOME_VERDICTS = ("accepted", "rejected", "needs_rework")
DEFAULT_MAX_SESSION_CALLS = 4
DEFAULT_MAX_SESSION_PEERS = 3
MAX_SESSION_AGENT_CALLS = DEFAULT_MAX_SESSION_CALLS
MAX_SESSION_PEERS = DEFAULT_MAX_SESSION_PEERS
ACTIVE_CHILD_GROUPS = set()
ACTIVE_CHILDREN_BY_REQUEST = {}
MCP_REQUESTS = {}
MCP_STATE_LOCK = threading.RLock()
MCP_STDOUT_LOCK = threading.Lock()

# Optional extensions stay installed, but a delegated call does not load them. The personal
# settings are never written. Override "args" in config.json to load more.
# {personal_mcp_off} turns off each MCP server of the personal Codex settings for this call only.
CODEX_MINIMAL = [part for setting in (
    "agents.enabled=false", "skills.include_instructions=false", "skills.bundled.enabled=false",
    "features.plugins=false", "features.apps=false", "features.memories=false", "features.hooks=false",
    "features.image_generation=false", "features.goals=false", "features.fast_mode=false",
    'service_tier="default"') for part in ("-c", setting)] + ["{personal_mcp_off}"]
CLAUDE_MINIMAL = ["--strict-mcp-config", "--setting-sources", "project,local", "--disable-slash-commands", "--no-chrome",
                  "--settings", '{"fastMode":false,"enableArtifact":false,"autoMemoryEnabled":false}',
                  "--disallowedTools", "Agent"]
EFFORTS = ("low", "medium", "high", "xhigh", "max")
FREE_EFFORTS = ("low", "medium")  # A higher one needs "efforts" in the trusted policy.

# Preferences, not verified capabilities: the first usable choice of a phase wins, in this order.
ECONOMICAL = {
    "description": "Least costly adequate model and effort for each phase",
    "phases": {
        "plan": {"codex": [["gpt-6.2-sol", "medium"]], "claude": [["sonnet", "medium"]]},
        "implement": {"codex": [["gpt-6.2-sol", "medium"]], "claude": [["sonnet", "medium"]]},
        "complex": {"codex": [["gpt-6.2-sol", "medium"]], "claude": [["opus", "medium"]]},
        "correction": {"codex": [["gpt-6.2-sol", "low"]], "claude": [["sonnet", "low"]]},
        "escalation": {"codex": [["gpt-6.2-sol", "medium"]], "claude": [["opus", "medium"]]},
        "audit": {"codex": [["gpt-6.2-sol", "medium"]], "claude": [["sonnet", "medium"]]},
        "critical_audit": {"codex": [["gpt-6.3-astra", "low"], ["gpt-6.2-sol", "high"]], "claude": [["opus", "medium"]]},
    },
}

DEFAULT_AGENTS = {
    "codex": {
        "env": "CODEX_BIN", "command": "codex", "label": "Codex CLI",
        "model_args": ["--model", "{model}"], "effort_args": ["-c", 'model_reasoning_effort="{effort}"'],
        "args": {
            "research": ["exec", "--ephemeral", "--sandbox", "read-only", "--skip-git-repo-check", *CODEX_MINIMAL, "--json"],
            "implement": ["exec", "--ephemeral", "--sandbox", "workspace-write", "--skip-git-repo-check", *CODEX_MINIMAL, "--json"],
        },
        "task_args": {"research": ["--", "{task}"], "implement": ["--", "{task}"]},
    },
    "agy": {
        "env": "AGY_BIN", "command": "agy", "label": "Antigravity CLI",
        "model_args": ["--model", "{model}"],
        "args": {
            "research": ["--mode", "plan", "--output-format", "json"],
            "implement": ["--mode", "accept-edits", "--output-format", "json"],
        },
        "task_args": {"research": ["--print={task}"], "implement": ["--print={task}"]},
    },
    "claude": {
        "env": "CLAUDE_BIN", "command": "claude", "label": "Claude Code",
        "model_args": ["--model", "{model}"], "effort_args": ["--effort", "{effort}"],
        "args": {
            "research": [*CLAUDE_MINIMAL, "--permission-mode", "plan", "--print", "--output-format", "stream-json", "--verbose"],
            "implement": [*CLAUDE_MINIMAL, "--permission-mode", "acceptEdits", "--print", "--output-format", "stream-json", "--verbose"],
        },
        "task_args": {"research": ["--", "{task}"], "implement": ["--", "{task}"]},
    },
    "opencode": {
        "env": "OPENCODE_BIN", "command": "opencode", "label": "OpenCode",
        "model_args": ["--model", "{model}"],
        "args": {
            # The shared OpenCode server can keep the project root from the
            # lead session and ignore subprocess cwd. A private server makes
            # each delegated call honor its isolated worktree.
            "research": ["run", "--standalone", "--format", "json", "--agent", "plan"],
            "implement": ["run", "--standalone", "--format", "json", "--agent", "build", "--auto"],
        },
        "task_args": {"research": ["--", "{task}"], "implement": ["--", "{task}"]},
    },
}

CONFIG_ROOT = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
CONFIG_PATH = os.path.join(CONFIG_ROOT, "agent-orchestrator", "config.json")
DATA_ROOT = os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share")
USAGE_DB = os.path.join(DATA_ROOT, "agent-orchestrator", "usage.sqlite3")

def load_config(path=CONFIG_PATH):
    """Загружает настройки пользователей, не требуя их для штатного запуска."""
    settings = {
        "agents": {},
        "profiles": {"native": {"description": "Use each CLI's configured default model", "models": {}},
                     "economical": ECONOMICAL},
        "default_profile": "native",
        "max_session_calls": DEFAULT_MAX_SESSION_CALLS,
        "max_session_peers": DEFAULT_MAX_SESSION_PEERS,
    }
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as source:
            user_settings = json.load(source)
        if not isinstance(user_settings, dict):
            raise ValueError("{} must contain a JSON object".format(path))
        if not isinstance(user_settings.get("agents", {}), dict):
            raise ValueError("config 'agents' must be an object")
        if not isinstance(user_settings.get("profiles", {}), dict):
            raise ValueError("config 'profiles' must be an object")
        settings["agents"].update(user_settings.get("agents", {}))
        settings["profiles"].update(user_settings.get("profiles", {}))
        settings["default_profile"] = user_settings.get("default_profile", "native")
        if "max_task_calls" in user_settings:
            settings["max_session_calls"] = user_settings["max_task_calls"]
        elif "max_session_calls" in user_settings:
            settings["max_session_calls"] = user_settings["max_session_calls"]
        if "max_task_peers" in user_settings:
            settings["max_session_peers"] = user_settings["max_task_peers"]
        elif "max_session_peers" in user_settings:
            settings["max_session_peers"] = user_settings["max_session_peers"]

    for limit_key in ("max_session_calls", "max_session_peers"):
        limit_val = settings[limit_key]
        if not isinstance(limit_val, int) or isinstance(limit_val, bool) or limit_val < 1:
            raise ValueError("config {!r} must be a positive integer".format(limit_key))

    agents = copy.deepcopy(DEFAULT_AGENTS)
    for name, override in settings["agents"].items():
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", name):
            raise ValueError("invalid agent name {!r}; use lowercase letters, numbers, '_' or '-'".format(name))
        if not isinstance(override, dict):
            raise ValueError("agent {!r} settings must be an object".format(name))
        if override.get("enabled", True) is False:
            agents.pop(name, None)
            continue
        spec = copy.deepcopy(agents.get(name, {}))
        for key, value in override.items():
            if key == "enabled":
                continue
            if key in ("args", "task_args") and isinstance(value, dict):
                spec.setdefault(key, {}).update(value)
            else:
                spec[key] = value
        for key in ("command", "label", "args", "task_args"):
            if key not in spec:
                raise ValueError("agent {!r} needs {!r} in config".format(name, key))
        if not isinstance(spec["command"], str) or not spec["command"].strip():
            raise ValueError("agent {!r} command must be a non-empty string".format(name))
        if "env" in spec and not isinstance(spec["env"], str):
            raise ValueError("agent {!r} env must be a string".format(name))
        for mode in ("research", "implement"):
            if (not isinstance(spec["args"].get(mode), list)
                    or not all(isinstance(value, str) for value in spec["args"][mode])
                    or not isinstance(spec["task_args"].get(mode), list)
                    or not all(isinstance(value, str) for value in spec["task_args"][mode])):
                raise ValueError("agent {!r} needs args and task_args for {} mode".format(name, mode))
        if "preferred_model" in spec and not isinstance(spec["preferred_model"], str):
            raise ValueError("agent {!r} preferred_model must be a string".format(name))
        preferred_models = spec.get("preferred_models", {})
        if not isinstance(preferred_models, dict) or set(preferred_models) - {"research", "implement"}:
            raise ValueError("agent {!r} preferred_models may contain research and implement only".format(name))
        if any(not isinstance(model, str) for model in preferred_models.values()):
            raise ValueError("agent {!r} preferred_models must contain strings".format(name))
        for key in ("model_args", "effort_args"):
            if key in spec and (not isinstance(spec[key], list) or not all(isinstance(value, str) for value in spec[key])):
                raise ValueError("agent {!r} {} must be a list of strings".format(name, key))
        if (spec.get("preferred_model") or any(preferred_models.values())) and not spec.get("model_args"):
            raise ValueError("agent {!r} needs model_args to use preferred models".format(name))
        if not isinstance(spec["label"], str):
            raise ValueError("agent {!r} label must be a string".format(name))
        if "parser" in spec and spec["parser"] not in ("codex", "claude", "agy", "opencode", "plain"):
            raise ValueError("agent {!r} parser must be one of codex, claude, agy, opencode, plain".format(name))
        agents[name] = spec

    profiles = settings["profiles"]
    if not profiles or any(not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", name) for name in profiles):
        raise ValueError("profile names must use lowercase letters, numbers, '_' or '-'")
    for name, profile in profiles.items():
        if not isinstance(profile, dict) or not isinstance(profile.get("models", {}), dict):
            raise ValueError("profile {!r} must contain a models object".format(name))
        unknown = set(profile.get("models", {})) - set(agents)
        if unknown:
            raise ValueError("profile {!r} refers to unknown agents: {}".format(name, ", ".join(sorted(unknown))))
        if any(not isinstance(model, str) for model in profile.get("models", {}).values()):
            raise ValueError("profile {!r} model names must be strings".format(name))
        for agent, model in profile.get("models", {}).items():
            if model and not agents[agent].get("model_args"):
                raise ValueError("agent {!r} needs model_args to use a profile model".format(agent))
        check_phases(name, profile.get("phases", {}), agents)
    if settings["default_profile"] not in profiles:
        raise ValueError("default_profile must name a profile in config")
    return agents, profiles, settings["default_profile"], settings["max_session_calls"], settings["max_session_peers"]


def check_phases(name, phases, agents):
    """A phase lists, for each agent, its approved [model, effort] choices in order of preference."""
    if not isinstance(phases, dict) or set(phases) - set(ECONOMICAL["phases"]):
        raise ValueError("profile {!r} phases must be among: {}".format(name, ", ".join(ECONOMICAL["phases"])))
    for phase, choices in phases.items():
        for agent, options in choices.items() if isinstance(choices, dict) else [(None, None)]:
            if name == "economical" and agent not in agents:
                continue  # A disabled built-in agent.
            if agent not in agents or not isinstance(options, list) or not options or not all(
                    isinstance(option, list) and len(option) == 2 and isinstance(option[0], str)
                    and option[1] in ("", *EFFORTS) for option in options):
                raise ValueError("profile {!r} phase {!r} must map known agents to lists of [model, effort]".format(name, phase))
            spec = agents[agent]
            if any(model and not spec.get("model_args") or effort and not spec.get("effort_args") for model, effort in options):
                raise ValueError("agent {!r} needs model_args and effort_args for phase {!r}".format(agent, phase))


AGENTS, PROFILES, DEFAULT_PROFILE, MAX_SESSION_AGENT_CALLS, MAX_SESSION_PEERS = load_config()

# The host that loaded this MCP server is the orchestrator. Excluding it avoids
# recursive calls while leaving every other installed CLI available.
ORCHESTRATOR = os.environ.get("AGENT_ORCHESTRATOR_HOST", "generic").strip().lower() or "generic"

def available_agents():
    return {name: spec for name, spec in AGENTS.items() if name != ORCHESTRATOR}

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

def open_db(path=None):
    """Открывает SQLite-соединение с гарантированным закрытием после выхода из контекста."""
    return contextlib.closing(sqlite3.connect(path or USAGE_DB, timeout=10))


def reserve_agent_calls(task_id, agents, path=None):
    """Atomically reserves CLI-call slots per task_id, including parallel consultations."""
    _agent_budget(task_id, agents, reserve=True, path=path)


def ensure_agent_budget(task_id, agents):
    """Check that the planned roles fit the existing task budget."""
    _agent_budget(task_id, agents, reserve=False)


def release_agent_call(task_id, agent):
    """Return the slot of a call whose process never started. A launched call is never refunded."""
    with open_db() as database, database:
        database.execute("BEGIN IMMEDIATE")
        calls, names = database.execute("SELECT calls_reserved, agents_json FROM task_agent_budgets WHERE task_id = ?",
                                        (task_id,)).fetchone()
        counts = _slot_counts(names)
        counts[agent] -= 1
        database.execute("UPDATE task_agent_budgets SET calls_reserved=?, agents_json=? WHERE task_id=?",
                         (calls - 1, json.dumps(+counts, sort_keys=True), task_id))


def _slot_counts(text):
    """Slots per agent. Older records only list the names."""
    return Counter(json.loads(text))


def _agent_budget(task_id, agents, *, reserve, path=None):
    path = path or USAGE_DB
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open_db(path) as database, database:
        database.execute("""CREATE TABLE IF NOT EXISTS task_agent_budgets (
            task_id TEXT PRIMARY KEY,
            calls_reserved INTEGER NOT NULL,
            agents_json TEXT NOT NULL
        )""")
        database.execute("BEGIN IMMEDIATE")
        row = database.execute("SELECT calls_reserved, agents_json FROM task_agent_budgets WHERE task_id = ?",
                               (task_id,)).fetchone()
        if row:
            calls_reserved, agent_names = row[0], _slot_counts(row[1])
        else:
            calls_reserved, agent_names = 0, Counter()
        if calls_reserved + len(agents) > MAX_SESSION_AGENT_CALLS:
            raise ValueError("task {!r} has used {}/{} agent calls; this request needs {} more. No agents were started. "
                             "Raise max_task_calls to {} in {} to continue.".format(
                task_id, calls_reserved, MAX_SESSION_AGENT_CALLS, len(agents), calls_reserved + len(agents), CONFIG_PATH))
        combined_agents = agent_names + Counter(agents)
        if len(combined_agents) > MAX_SESSION_PEERS:
            raise ValueError("task {!r} already involves {} distinct peer agents; the limit is {}. No agents were started.".format(
                task_id, len(agent_names), MAX_SESSION_PEERS))
        if not reserve:
            return
        database.execute("""INSERT INTO task_agent_budgets(task_id, calls_reserved, agents_json) VALUES (?, ?, ?)
            ON CONFLICT(task_id) DO UPDATE SET calls_reserved=excluded.calls_reserved, agents_json=excluded.agents_json""",
            (task_id, calls_reserved + len(agents), json.dumps(combined_agents, sort_keys=True)))
        database.commit()
    os.chmod(path, 0o600)

USAGE_EXTRA_COLUMNS = {
    "session_id": "TEXT",
    "profile": "TEXT",
    "base_commit": "TEXT",
    "diff_hash": "TEXT",
    "acceptance_status": "TEXT",
    "acceptance_json": "TEXT",
    "verdict": "TEXT",
    "attempt_id": "TEXT",
    "details_json": "TEXT",
}


def ensure_usage_columns(database):
    """Создаёт журнал вызовов и добавляет колонки исходов в существующие базы.

    Колонки добавляются по одной только если их ещё нет: журнал пишется потоком
    долгих вызовов, и миграция обязана быть идемпотентной на старых базах.
    """
    database.execute("""CREATE TABLE IF NOT EXISTS agent_calls (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id TEXT NOT NULL,
        agent TEXT NOT NULL,
        model TEXT NOT NULL,
        mode TEXT NOT NULL,
        created_at TEXT NOT NULL,
        exit_code INTEGER NOT NULL,
        timed_out INTEGER NOT NULL,
        duration_seconds REAL NOT NULL,
        usage_reported INTEGER NOT NULL,
        input_tokens INTEGER,
        output_tokens INTEGER,
        cached_input_tokens INTEGER,
        cache_write_tokens INTEGER,
        reasoning_tokens INTEGER,
        total_tokens INTEGER,
        session_id TEXT,
        profile TEXT,
        base_commit TEXT,
        diff_hash TEXT,
        acceptance_status TEXT,
        acceptance_json TEXT,
        verdict TEXT
    )""")
    existing = {row[1] for row in database.execute("PRAGMA table_info(agent_calls)")}
    for name, declaration in USAGE_EXTRA_COLUMNS.items():
        if name not in existing:
            database.execute("ALTER TABLE agent_calls ADD COLUMN {} {}".format(name, declaration))
    database.execute("CREATE INDEX IF NOT EXISTS idx_agent_calls_task_id ON agent_calls(task_id)")
    database.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_agent_calls_attempt ON agent_calls(attempt_id)")


def store_usage(task_id, agent, model, mode, exit_code, timed_out, duration, usage, path=None,
                session_id=None, profile=None, base_commit=None, diff_hash=None,
                acceptance_status=None, acceptance=None, verdict=None, attempt_id=None, details=None):
    """Сохраняет только метаданные вызова и сообщённые CLI счётчики; текст задачи не сохраняется.

    Рядом с затратами пишутся исходы: машинная приёмка (команды и их коды, без
    вывода команд), хэш diff и вердикт ведущего. Без исходов журнал умел
    оптимизировать только дешёвость и не мог ничего сказать о качестве.
    Возвращает id записанной строки.
    """
    path = path or USAGE_DB
    os.makedirs(os.path.dirname(path), exist_ok=True)
    values = usage or {}
    with open_db(path) as database, database:
        database.execute("BEGIN IMMEDIATE")
        ensure_usage_columns(database)
        cursor = database.execute("""INSERT INTO agent_calls (
            task_id, agent, model, mode, created_at, exit_code, timed_out, duration_seconds,
            usage_reported, input_tokens, output_tokens, cached_input_tokens,
            cache_write_tokens, reasoning_tokens, total_tokens,
            session_id, profile, base_commit, diff_hash, acceptance_status, acceptance_json, verdict, attempt_id, details_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(attempt_id) DO UPDATE SET diff_hash=excluded.diff_hash,
            acceptance_status=excluded.acceptance_status, acceptance_json=excluded.acceptance_json""", (
            task_id, agent, model, mode, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            int(exit_code), int(timed_out), round(duration, 3), int(bool(usage)),
            values.get("input_tokens"), values.get("output_tokens"),
            values.get("cached_input_tokens"), values.get("cache_write_tokens"),
            values.get("reasoning_tokens"), values.get("total_tokens"),
            session_id, profile, base_commit, diff_hash, acceptance_status,
            json.dumps(acceptance) if acceptance is not None else None, verdict, attempt_id,
            json.dumps(details) if details else None,
        ))
        row_id = (database.execute("SELECT id FROM agent_calls WHERE attempt_id=?", (attempt_id,)).fetchone()[0]
                  if attempt_id is not None else cursor.lastrowid)
    os.chmod(path, 0o600)
    return row_id


def record_outcome(args, path=None):
    """Записывает вердикт ведущего по последней реализации задачи.

    Вердикт ставит ведущий после проверки diff и интеграции; мост не может
    узнать его сам, но обязан хранить, иначе исходы неотличимы от попыток.
    """
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    task_id = required_task_id(args)
    verdict = args.get("verdict")
    if verdict not in OUTCOME_VERDICTS:
        raise ValueError("verdict must be one of: {}".format(", ".join(OUTCOME_VERDICTS)))
    session_id = resolve_task_id(args["session_id"]) if args.get("session_id") else None
    path = path or USAGE_DB
    if not os.path.isfile(path):
        raise ValueError("No usage records found for task_id {}".format(task_id))
    with open_db(path) as database, database:
        database.execute("BEGIN IMMEDIATE")
        ensure_usage_columns(database)
        row = database.execute(
            "SELECT id, session_id, exit_code, timed_out, acceptance_status FROM agent_calls WHERE task_id = ? AND mode = 'implement' ORDER BY id DESC LIMIT 1",
            (task_id,)).fetchone()
        if not row:
            raise ValueError("No implementation call found for task_id {}".format(task_id))
        if session_id and row[1] and row[1] != session_id:
            raise ValueError("session_id does not match the session recorded for task_id {}".format(task_id))
        if verdict == "accepted" and (row[2] != 0 or row[3] or row[4] != "passed"):
            raise ValueError("accepted requires a successful implementation and passed acceptance checks")
        if verdict == "accepted":
            if not database.execute("SELECT 1 FROM sqlite_master WHERE name='progress'").fetchone():
                raise ValueError("Missing validation receipt")
            saved = database.execute("SELECT state FROM progress WHERE task_id=?", (task_id,)).fetchone()
            state = json.loads(saved[0]) if saved else {}
            digest = database.execute("SELECT diff_hash FROM agent_calls WHERE id=?", (row[0],)).fetchone()[0]
            if not digest or digest != state.get("diff_hash") or state.get("phase") not in ("validated", "integrated"):
                raise ValueError("Stale validation receipt")
        database.execute("UPDATE agent_calls SET verdict = ? WHERE id = ?", (verdict, row[0]))
    os.chmod(path, 0o600)
    return "Outcome recorded for task_id {}: verdict {}.".format(task_id, verdict)


def outcome_summary(rows):
    """Сворачивает приёмку и вердикты строк в одну строку; пусто, если исходов нет."""
    parts = []
    statuses = [row["acceptance_status"] for row in rows if row["acceptance_status"]]
    run = [status for status in statuses if status in ("passed", "failed")]
    if run:
        parts.append("acceptance passed {}/{} run".format(run.count("passed"), len(run)))
    if statuses.count("not_run"):
        parts.append("acceptance not_run {}".format(statuses.count("not_run")))
    if statuses.count("skipped"):
        parts.append("acceptance skipped {}".format(statuses.count("skipped")))
    verdicts = {}
    for row in rows:
        if row["verdict"]:
            verdicts[row["verdict"]] = verdicts.get(row["verdict"], 0) + 1
    if verdicts:
        parts.append("verdicts " + ", ".join(
            "{}={}".format(name, verdicts[name]) for name in OUTCOME_VERDICTS if name in verdicts))
    return "; ".join(parts)

def agent_binary(agent):
    """Находит CLI по переопределению или в текущем PATH."""
    spec = AGENTS[agent]
    env_name = spec.get("env", "AGENT_ORCHESTRATOR_BIN_" + agent.upper().replace("-", "_"))
    binary = os.environ.get(env_name) or (spec["command"] if os.path.isfile(spec["command"]) else shutil.which(spec["command"]))
    if not binary or not os.path.isfile(binary):
        raise RuntimeError("{} CLI not found; install it or set {}".format(agent, env_name))
    return binary

def agent_model(agent, profile=None, mode=None):
    profile = profile or DEFAULT_PROFILE
    if profile not in PROFILES:
        raise ValueError("unknown model profile: {}".format(profile))
    return (PROFILES[profile].get("models", {}).get(agent)
            or AGENTS[agent].get("preferred_models", {}).get(mode, "")
            or AGENTS[agent].get("preferred_model", ""))

def trusted_policy():
    """The frozen host policy, or an empty one for a direct research call."""
    return json.loads(os.environ.get("ORCHESTRATOR_POLICY") or "{}")


def approved_commands(policy):
    return policy.get("commands", []) + [check["argv"] for check in policy.get("checks", [])]


def model_options(agent, profile=None, mode=None, phase=None):
    """Approved (model, effort) choices of one phase, best first. The policy must authorize a high effort."""
    phases = PROFILES.get(profile or DEFAULT_PROFILE, {}).get("phases", {})
    phase = phase or ("plan" if mode == "research" else mode)
    options = phases.get(phase, {}).get(agent)
    if not options:
        return [(agent_model(agent, profile, mode) if profile else agent_model(agent, mode=mode), "")]
    allowed = trusted_policy().get("efforts", FREE_EFFORTS)
    usable = [(model, effort) for model, effort in options if not effort or effort in allowed]
    if not usable:
        raise ValueError("Phase {} of {} needs effort {}, which \"efforts\" does not authorize. No agents were started.".format(
            phase, agent, options[0][1]))
    return usable


def work_profile(policy):
    """The approved profile, else the operator's own preferences, else the economical one."""
    own = DEFAULT_PROFILE != "native" or any(
        spec.get("preferred_model") or spec.get("preferred_models") for spec in AGENTS.values())
    return policy.get("profile") or (DEFAULT_PROFILE if own else "economical")


def profile_schema():
    return {"type": "string", "enum": sorted(PROFILES), "default": DEFAULT_PROFILE,
            "description": "Model profile; omitted means {}.".format(DEFAULT_PROFILE)}

def tool(name, description, properties, required):
    return {"name": name, "description": description, "inputSchema": {"type": "object", "properties": properties, "required": required}}

def session_limit_phrase():
    if (MAX_SESSION_AGENT_CALLS, MAX_SESSION_PEERS) == (DEFAULT_MAX_SESSION_CALLS, DEFAULT_MAX_SESSION_PEERS):
        return "четыре запуска агента и не более трёх разных помощников"
    return "{} запусков агента и не более {} разных помощников".format(MAX_SESSION_AGENT_CALLS, MAX_SESSION_PEERS)


def tools_for_host():
    agents = available_agents()
    names = list(agents)
    profile = profile_schema()
    limit_phrase = session_limit_phrase()
    tools = [
        tool("agent_catalog", "Show available coding agents, preferred models, and model profiles.", {}, []),
        tool("usage_report", "Read locally stored token usage and outcomes by task and agent. Pass task_id to group usage for one task, or session_id to inspect the per-chat agent-call budget.",
             {"task_id": {"type": "string", "description": "Optional task group identifier; omitted lists recent task groups."},
              "session_id": {"type": "string", "description": "Optional chat identifier; shows reserved calls out of the session budget."},
              "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20}}, []),
        tool("record_outcome", "Запиши вердикт по последней реализации для task_id после проверки diff и интеграции: accepted, rejected или needs_rework. Вызов не запускает агентов и не расходует бюджет.",
             {"task_id": {"type": "string", "description": "Задача, чья последняя реализация получила вердикт."},
              "verdict": {"type": "string", "enum": list(OUTCOME_VERDICTS)},
              "session_id": {"type": "string", "description": "Необязательно: идентификатор чата, если он записан для этой задачи."}},
             ["task_id", "verdict"]),
    ]
    if len(names) >= 2:
        tools.append(tool(
            "consult_agents",
            "Используй экономно: обычно достаточно одного исполнителя, а ведущий сам проверяет изменения и проверки. Запускай двух или трёх агентов параллельно, только если независимые мнения могут изменить важное или неопределённое решение; это заменяет отдельный исследовательский вызов. Жёсткий лимит на одну задачу (task_id) общий с delegate_agent: {}. Повторяй один task_id в рамках одной задачи и создавай новый task_id для следующей задачи в чате; session_id используется для идентификации чата. Превышение лимита отклоняется до запуска агентов. Не повторяй вызов без сбоя или конкретного замечания.".format(limit_phrase),
            {"agents": {"type": "array", "items": {"type": "string", "enum": names}, "minItems": 2, "maxItems": min(MAX_CONSULTANTS, len(names))}, "task": {"type": "string"}, "cwd": {"type": "string"}, "profile": profile, "task_id": {"type": "string", "description": "Обязательный постоянный идентификатор одной задачи. Лимит на задачу: {}.".format(limit_phrase)}, "session_id": {"type": "string", "description": "Обязательный идентификатор чата."}},
            ["agents", "task", "cwd", "task_id", "session_id"]))
    if names:
        tools.append(tool(
            "delegate_agent",
            "Передай одному установленному агенту ограниченную задачу. Обычно достаточно одного исполнителя: ведущий сам проверяет изменения и запускает проверки. Режим research используй для одного независимого мнения или проверки, если этого требует риск. Добавляй помощника только ради отдельного нерешённого вопроса; повторяй вызов лишь после сбоя или конкретного замечания. Жёсткий лимит на одну задачу (task_id) общий с consult_agents: {}. Повторяй один task_id в рамках одной задачи и создавай новый task_id для следующей задачи в чате. Превышение лимита отклоняется до запуска. Режим implement создаёт отдельную ветку и рабочую копию Git, возвращает diff и не объединяет и не отправляет изменения. Для implement обязательны acceptance_commands до делегирования: мост сам запустит их в рабочей копии после работы исполнителя и запишет результат; провал приёмки помечает вызов ошибкой. После проверки diff запиши вердикт через record_outcome.".format(limit_phrase),
            {"agent": {"type": "string", "enum": names}, "task": {"type": "string"}, "cwd": {"type": "string"}, "mode": {"type": "string", "enum": ["research", "implement"]}, "profile": profile, "task_id": {"type": "string", "description": "Обязательный постоянный идентификатор одной задачи. Лимит на задачу: {}.".format(limit_phrase)}, "session_id": {"type": "string", "description": "Обязательный идентификатор чата."}, "acceptance_commands": {"type": "array", "items": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": MAX_ACCEPTANCE_ARGV}, "maxItems": MAX_ACCEPTANCE_COMMANDS, "description": "Обязательно для implement: массивы argv без оболочки, например [[\"python3\", \"-m\", \"unittest\", \"discover\", \"-s\", \"tests\"]]. Мост запускает их по порядку в корне рабочей копии и останавливается на первой неудаче."}, "acceptance_timeout": {"type": "integer", "minimum": 1, "maximum": 3600, "default": ACCEPTANCE_TIMEOUT, "description": "Тайм-аут одной команды приёмки в секундах."}},
            ["agent", "task", "cwd", "mode", "task_id", "session_id"]))
    return tools


def rpc_error(msg_id, code, message, data=None):
    err = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    write_packet({"jsonrpc": "2.0", "id": msg_id, "error": err})

def write_packet(packet):
    with MCP_STDOUT_LOCK:
        sys.stdout.write(json.dumps(packet, ensure_ascii=False) + "\n")
        sys.stdout.flush()

def result(msg_id, value):
    write_packet({"jsonrpc": "2.0", "id": msg_id, "result": value})

def text_result(text, is_error=False):
    return {"content": [{"type": "text", "text": text}], "isError": is_error}

def validate_args(args, task_required=True):
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    task = args.get("task", "")
    if task_required and (not isinstance(task, str) or not task.strip() or len(task) > MAX_TASK):
        raise ValueError("task must be a non-empty string of at most 20,000 characters")
    raw_path = args.get("cwd")
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError("cwd must be a non-empty path")
    path = os.path.realpath(os.path.expanduser(raw_path))
    roots = [HOME]
    extra = os.environ.get("ORCHESTRATOR_REPO")
    if extra and os.path.isabs(extra) and os.path.isdir(extra):
        roots.append(os.path.realpath(extra))
    if not any(os.path.normcase(path) == os.path.normcase(root) or
               os.path.normcase(path).startswith(os.path.normcase(root + os.sep)) for root in roots):
        raise ValueError("cwd must be inside the home folder")
    if not os.path.isdir(path):
        raise ValueError("cwd must be an existing folder")
    return task, path


def validate_acceptance(value):
    """Проверяет команды приёмки: список argv-массивов, без оболочки.

    Команды задаёт ведущий до делегирования, а исполняет мост. argv вместо
    строки исключает трактовку метасимволов оболочки и одинаково работает
    на разных платформах; ведущий при этом не может подменить проверку
    после того, как увидел diff.
    """
    if value is None:
        return []
    if not isinstance(value, list) or not value or len(value) > MAX_ACCEPTANCE_COMMANDS:
        raise ValueError("acceptance_commands must be a list of at most {} commands".format(MAX_ACCEPTANCE_COMMANDS))
    commands = []
    for command in value:
        if (not isinstance(command, (list, tuple)) or not command or len(command) > MAX_ACCEPTANCE_ARGV
                or any(not isinstance(part, str) or not part or len(part) > 500 for part in command)):
            raise ValueError("each acceptance command must be an argv list of 1-{} non-empty strings".format(MAX_ACCEPTANCE_ARGV))
        commands.append(list(command))
    return commands


def validate_acceptance_timeout(value):
    if value is None:
        return ACCEPTANCE_TIMEOUT
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 3600:
        raise ValueError("acceptance_timeout must be an integer from 1 to 3600")
    return value


class NotLaunched(OSError):
    """The process could not be started."""


CANCELLED = "Cancelled before agent launch."


def run_local(argv, cwd, timeout, request_id, cancel_event, separate=False, env=None, observe=None):
    if cancel_event and cancel_event.is_set():
        return 130, CANCELLED, ""
    env = (env or os.environ).copy()
    env.pop("ORCHESTRATOR_POLICY", None)
    for variable in ("CODEX_HOME", "CLAUDE_CONFIG_DIR"):
        if env.get(variable):
            env[variable] = os.path.realpath(os.path.expanduser(env[variable]))
    env.update(NO_COLOR="1", ORCHESTRATOR_CHILD="1", ECC_HOOKS_ENABLED="false",
               ECC_SKIP_LLM_SUMMARY="1", ECC_SKIP_OBSERVE="1")
    try:
        proc = launch(argv, cwd, env, request_id, separate)
    except OSError as exc:
        raise NotLaunched(str(exc)) from exc
    def watch(chunk):
        if observe(chunk):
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
        if proc.stdin:
            proc.stdin.close()
        unregister_child(request_id, proc.pid)
    if cancel_event and cancel_event.is_set():
        return 130, "", "Cancelled"
    return code, readers[0][2](), readers[1][2]() if separate else ""


def run_acceptance_commands(workdir, commands, timeout, request_id=None, cancel_event=None):
    """Запускает команды приёмки по порядку в workdir до первой неудачи.

    Возвращает (records, passed, output): records годны для журнала исходов
    (argv, exit code, длительность — без вывода), output — хвост для ответа
    ведущему. Пропущенные после сбоя команды помечаются skipped, а не
    запускаются: дорогой прогон тестов ради уже проваленной приёмки ни к
    чему, но состав проверки в журнале должен остаться полным.
    """
    records = []
    outputs = []
    stopped = False
    for argv in commands:
        if stopped:
            records.append({"argv": list(argv), "exit_code": None, "duration_seconds": 0.0,
                            "timed_out": False, "skipped": True})
            continue
        started = time.monotonic()
        timed_out = False
        try:
            exit_code, output, _ = run_local(argv, workdir, timeout, request_id, cancel_event)
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            exit_code = 124
            output = (exc.output or b"").decode("utf-8", errors="replace") if isinstance(exc.output, (bytes, bytearray)) else ""
        except OSError as exc:
            exit_code = 127
            output = "{}: {}".format(argv[0], exc)
        records.append({"argv": list(argv), "exit_code": exit_code,
                        "duration_seconds": round(time.monotonic() - started, 3),
                        "timed_out": timed_out, "skipped": False})
        outputs.append("$ {}\n{}".format(" ".join(argv), output))
        if exit_code != 0:
            stopped = True
    passed = bool(records) and all(record["exit_code"] == 0 for record in records)
    return records, passed, "".join(outputs)[-MAX_ACCEPTANCE_OUTPUT:]


def personal_mcp_off():
    """Codex has no option that ignores all its MCP servers, but each one can be turned off by name."""
    from . import capabilities, quota_state
    variable, default = quota_state.PROFILES["codex"]
    folder = os.environ.get(variable) or os.path.join(os.path.expanduser("~"), default)
    servers = capabilities.read_config(Path(folder, "config.toml")).get("mcp_servers", {})
    return [part for name in sorted(servers) if re.fullmatch(r"[\w-]+", name)
            for part in ("-c", "mcp_servers.{}.enabled=false".format(name))]


def cli_command(agent, task, mode, profile=None, option=None):
    if agent not in available_agents():
        raise ValueError("unknown agent: {}".format(agent))
    if mode not in ("research", "implement"):
        raise ValueError("unknown mode: {}".format(mode))
    binary = agent_binary(agent)
    spec = AGENTS[agent]
    model, effort = option or model_options(agent, profile, mode)[0]
    def expand(parts):
        values = []
        for part in parts:
            if part == "{personal_mcp_off}":
                values.extend(personal_mcp_off())
                continue
            value = str(part).replace("{task}", task).replace("{model}", model).replace("{effort}", effort).replace("{agent}", agent).replace("{mode}", mode)
            values.append(value)
        return values
    args = [binary] + expand(spec["args"][mode])
    if model and spec.get("model_args"):
        args.extend(expand(spec["model_args"]))
    if effort and spec.get("effort_args"):
        args.extend(expand(spec["effort_args"]))
    args.extend(expand(spec["task_args"][mode]))
    return args

def json_events(output):
    """Извлекает завершённые структурированные ответы из потока CLI."""
    events = []
    for line in output.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            events.append(value)
    if not events and output.lstrip().startswith("{"):
        try:
            value = json.loads(output)
            if isinstance(value, dict):
                events.append(value)
        except ValueError:
            pass
    return events

def normalized_usage(value):
    """Приводит известные названия полей разных CLI к общей форме."""
    if not isinstance(value, dict):
        return None
    aliases = {
        "input_tokens": ("input_tokens", "total_input_tokens", "input"),
        "output_tokens": ("output_tokens", "total_output_tokens", "output"),
        "cached_input_tokens": ("cached_input_tokens", "cache_read_input_tokens", "cache_read_tokens"),
        "cache_write_tokens": ("cache_creation_input_tokens", "cache_write_tokens"),
        "reasoning_tokens": ("reasoning_output_tokens", "thinking_tokens", "reasoning"),
        "total_tokens": ("total_tokens", "total"),
    }
    normalized = {}
    for target, names in aliases.items():
        for name in names:
            candidate = value.get(name)
            if isinstance(candidate, (int, float)) and not isinstance(candidate, bool) and candidate >= 0:
                normalized[target] = int(candidate)
                break
    cache = value.get("cache")
    if isinstance(cache, dict):
        for key, target in (("read", "cached_input_tokens"), ("write", "cache_write_tokens")):
            candidate = cache.get(key)
            if isinstance(candidate, (int, float)) and not isinstance(candidate, bool) and candidate >= 0:
                normalized[target] = int(candidate)
    return normalized or None

def agent_parser(agent):
    return AGENTS.get(agent, {}).get("parser", agent)


def extract_usage(agent, output, events=None):
    """Возвращает человекочитаемый ответ и только те счётчики, что сообщил CLI."""
    parser = agent_parser(agent)
    events = json_events(output) if events is None else events
    usage = None
    texts = []
    for event in events:
        kind = event.get("type")
        text, found = None, None
        if parser in ("claude", "agy"):
            text = event.get("result" if parser == "claude" else "response")
            found = normalized_usage(event.get("usage"))
        elif parser == "codex":
            item = event.get("item")
            if kind == "item.completed" and isinstance(item, dict) and item.get("type") == "agent_message":
                text = item.get("text")
            if kind == "turn.completed":
                found = normalized_usage(event.get("usage"))
        elif parser == "opencode":
            part = event.get("part")
            part = part if isinstance(part, dict) else {}
            if kind == "text":
                text = part.get("text")
            if kind == "step_finish":
                found = normalized_usage(part.get("tokens") or event.get("tokens"))
        if isinstance(text, str):
            texts.append(text)
        if found:
            if parser == "opencode":
                usage = {key: (usage or {}).get(key, 0) + found.get(key, 0)
                         for key in (usage or {}).keys() | found.keys()}
            else:
                usage = found
    if parser == "codex" and usage is None:
        # Codex may expose a total in its human-readable footer on older versions.
        match = re.search(r"tokens used\s+([0-9][0-9 ,]*)", output, re.IGNORECASE)
        if match:
            usage = {"total_tokens": int(re.sub(r"[^0-9]", "", match.group(1)))}
    if texts:
        prefix = "...[earlier output truncated]\n" if output.startswith("...[earlier output truncated]\n") else ""
        output = prefix + "\n".join(text.strip() for text in texts if text.strip())
    return output, usage

def agent_exit_status(agent, return_code, output, events=None):
    """Trust structured CLI failure status even when the CLI exits zero."""
    parser = agent_parser(agent)
    events = json_events(output) if events is None else events
    if parser == "agy":
        for event in reversed(events):
            if "status" not in event and "error" not in event and "finished_reason" not in event:
                continue
            status = event.get("status")
            error = event.get("error")
            finished_reason = event.get("finished_reason")
            if error or (status is not None and status != "SUCCESS") or finished_reason in (
                    "error", "print_timeout", "interrupted"):
                return return_code if return_code else 1
            break
    if parser == "claude" and any(event.get("is_error") is True or (
            event.get("type") == "result" and isinstance(event.get("subtype"), str)
            and event["subtype"].startswith("error")) for event in events):
        return return_code if return_code else 1
    if parser == "codex" and any(event.get("type") == "turn.failed" for event in events):
        return return_code if return_code else 1
    if not return_code and parser in ("claude", "codex"):
        expected = "result" if parser == "claude" else "turn.completed"
        if not any(event.get("type") == expected and
                   (parser != "claude" or event.get("subtype") == "success")
                   for event in events):
            return 1
    return return_code

def register_child(request_id, pid):
    with MCP_STATE_LOCK:
        ACTIVE_CHILD_GROUPS.add(pid)
        if request_id is not None:
            ACTIVE_CHILDREN_BY_REQUEST.setdefault(request_id, set()).add(pid)

def unregister_child(request_id, pid):
    with MCP_STATE_LOCK:
        ACTIVE_CHILD_GROUPS.discard(pid)
        WINDOWS_PROCESSES.pop(pid, None)
        if request_id is not None:
            children = ACTIVE_CHILDREN_BY_REQUEST.get(request_id)
            if children:
                children.discard(pid)
                if not children:
                    ACTIVE_CHILDREN_BY_REQUEST.pop(request_id, None)

KILL_SIGNAL = getattr(signal, "SIGKILL", 9)
WINDOWS_PROCESSES = {}


def launch(argv, cwd, env, request_id, separate=False, pipe_input=False):
    argv = list(argv)
    if os.name == "nt":
        binary = shutil.which(argv[0])
        if not binary:
            raise FileNotFoundError(argv[0])
        if binary.lower().endswith((".cmd", ".bat", ".ps1")):
            raise OSError("Use a native executable instead of a shell wrapper: " + binary)
        argv = [sys.executable, "-I", os.path.join(os.path.dirname(__file__), "windows_job.py"),
                *(["--forward-stdin"] if pipe_input else []), binary, *argv[1:]]
    stdin = subprocess.PIPE if pipe_input or os.name == "nt" else subprocess.DEVNULL
    proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=stdin,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE if separate else subprocess.STDOUT,
        start_new_session=os.name != "nt")
    if os.name == "nt":
        WINDOWS_PROCESSES[proc.pid] = proc
    register_child(request_id, proc.pid)
    return proc


def signal_child_group(pid, signum):
    if os.name == "nt":
        proc = WINDOWS_PROCESSES.get(pid)
        if proc:
            proc.kill()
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

USAGE_FIELDS = ("input_tokens", "output_tokens", "cached_input_tokens", "cache_write_tokens", "reasoning_tokens", "total_tokens")
USAGE_LABELS = {"input_tokens": "input", "output_tokens": "output", "cached_input_tokens": "cached input",
                "cache_write_tokens": "cache write", "reasoning_tokens": "reasoning", "total_tokens": "total"}

def usage_summary(usage):
    if not usage:
        return "Token usage: not reported by CLI."
    fields = ["{} {}".format(usage[key], USAGE_LABELS[key]) for key in USAGE_FIELDS if key in usage]
    return "Token usage: {} (reported by CLI).".format(", ".join(fields))

def counter_groups(rows):
    """Суммирует счётчики только внутри одной пары агент/запрошенная модель.

    Разные провайдеры считают кэш и рассуждения по-разному, поэтому сложение между
    группами дало бы число без смысла. NULL означает «не сообщено» и в сумму не входит,
    а ноль — сообщённое значение, поэтому покрытие считается отдельно от суммы.
    """
    groups = {}
    for row in rows:
        key = (row["agent"], row["model"])
        group = groups.get(key)
        if group is None:
            group = groups[key] = {"agent": row["agent"], "model": row["model"], "calls": 0, "reported": 0,
                                   "present": dict.fromkeys(USAGE_FIELDS, 0), "sums": dict.fromkeys(USAGE_FIELDS, 0)}
        group["calls"] += 1
        group["reported"] += 1 if row["usage_reported"] else 0
        for field in USAGE_FIELDS:
            if row[field] is not None:
                group["present"][field] += 1
                group["sums"][field] += row[field]
    return list(groups.values())

def counter_text(group):
    """Выводит сумму и покрытие (сообщивших вызовов / всех вызовов) для каждого счётчика."""
    parts = []
    for field in USAGE_FIELDS:
        present = group["present"][field]
        if present:
            parts.append("{} {} ({}/{})".format(USAGE_LABELS[field], group["sums"][field], present, group["calls"]))
        else:
            parts.append("{} unavailable (0/{})".format(USAGE_LABELS[field], group["calls"]))
    return ", ".join(parts)

def group_line(group):
    return "{} / {}: {} calls, {} with usage reported | {}".format(
        group["agent"], group["model"], group["calls"], group["reported"], counter_text(group))

def session_budget_line(task_id, path=None):
    """Shows consumed reservations for one task_id."""
    path = path or USAGE_DB
    if not os.path.isfile(path):
        calls_used, agent_count = 0, 0
    else:
        with open_db(path) as database:
            exists = database.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='task_agent_budgets'").fetchone()
            row = database.execute("SELECT calls_reserved, agents_json FROM task_agent_budgets WHERE task_id = ?",
                                   (task_id,)).fetchone() if exists else None
        calls_used, agent_count = (row[0], len(json.loads(row[1]))) if row else (0, 0)
    return "Task agent budget ({}): {}/{} calls used; {}/{} distinct peer agents.".format(
        task_id, calls_used, MAX_SESSION_AGENT_CALLS, agent_count, MAX_SESSION_PEERS)

def detail_texts(details):
    """Requested and observed values stay apart. An unknown quota change is not a zero."""
    if not details:
        return []
    texts = ["phase {}".format(details["phase"]),
             "observed model {}".format(details["observed_model"] or "unknown"),
             "effort {} requested, applied unknown".format(details["effort"] or "CLI default")]
    if details.get("substitute"):
        texts.append("stopped, unapproved model {}".format(details["substitute"]))
    if details.get("loaded"):
        texts.append("loaded " + ", ".join("{} {}".format(count, key) for key, count in details["loaded"].items()))
    texts.extend("quota {} {} -> {} ({})".format(
        row["window"], *("?" if row[key] is None else "{:g}%".format(row[key]) for key in ("before", "after")),
        "change unknown" if row["change"] is None else "{:+g} points".format(row["change"])) for row in details["quota"])
    return texts


def usage_report(args):
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    task_id = resolve_task_id(args.get("task_id")) if args.get("task_id") else None
    session_id = resolve_task_id(args.get("session_id")) if args.get("session_id") else None
    limit = args.get("limit", 20)
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 100:
        raise ValueError("limit must be an integer from 1 to 100")
    if not os.path.isfile(USAGE_DB):
        if task_id:
            return session_budget_line(task_id)
        return "No usage records yet. Records are stored locally at {}.".format(USAGE_DB)
    if session_id and not task_id:
        return "Budgets are tracked per task_id. Pass task_id to inspect a task's budget and usage."
    with open_db(USAGE_DB) as database:
        database.row_factory = sqlite3.Row
        database.execute("BEGIN IMMEDIATE")
        ensure_usage_columns(database)
        database.commit()
        if task_id:
            rows = database.execute("SELECT * FROM agent_calls WHERE task_id = ? ORDER BY id", (task_id,)).fetchall()
            if not rows:
                return "No usage records found for task_id {}. {}".format(task_id, session_budget_line(task_id))
            report = ["Usage for task_id {} ({} calls).".format(task_id, len(rows)), session_budget_line(task_id)]
            for row in rows:
                usage = {key: row[key] for key in USAGE_FIELDS if row[key] is not None}
                extras = []
                if row["acceptance_status"]:
                    extras.append("acceptance {}".format(row["acceptance_status"]))
                if row["verdict"]:
                    extras.append("verdict {}".format(row["verdict"]))
                if row["profile"]:
                    extras.append("profile {}".format(row["profile"]))
                extras.extend(detail_texts(json.loads(row["details_json"] or "{}")))
                report.append("- {} | {} | {} / {} | exit {}{} | {:.1f}s | {}{}".format(
                    row["created_at"], row["agent"], row["mode"], row["model"], row["exit_code"],
                    " / timed out" if row["timed_out"] else "", row["duration_seconds"],
                    usage_summary(usage) if row["usage_reported"] else "Token usage: not reported by CLI.",
                    " | " + "; ".join(extras) if extras else ""))
            outcomes = outcome_summary(rows)
            if outcomes:
                report.append("Outcomes: {}.".format(outcomes))
            report.append("Counters by agent and model. Sums include only calls from that agent and model; (present/calls) is how many of those calls reported the counter. Groups are not combined.")
            report.extend("- " + group_line(group) for group in counter_groups(rows))
            report.append("Cache counters are shown as each provider reports them; do not infer a shared relationship between cache and input fields.")
            return "\n".join(report)
        tasks = database.execute("""SELECT task_id, MIN(created_at) AS first_seen, COUNT(*) AS calls, MAX(id) AS last_id
            FROM agent_calls GROUP BY task_id ORDER BY last_id DESC LIMIT ?""", (limit,)).fetchall()
        if not tasks:
            return "No usage records yet."
        task_ids = [task["task_id"] for task in tasks]
        call_rows = database.execute("SELECT * FROM agent_calls WHERE task_id IN ({}) ORDER BY id".format(
            ",".join("?" * len(task_ids))), task_ids).fetchall()
    calls_by_task = {}
    for row in call_rows:
        calls_by_task.setdefault(row["task_id"], []).append(row)
    report = ["Recent task usage. Counters are summed per agent and model only; (present/calls) is how many of those calls reported the counter."]
    for task in tasks:
        rows = calls_by_task.get(task["task_id"], [])
        outcomes = outcome_summary(rows)
        report.append("- {} | task_id={} | {} calls, {} with usage reported{}".format(
            task["first_seen"], task["task_id"], len(rows), sum(row["usage_reported"] for row in rows),
            " | " + outcomes if outcomes else ""))
        report.extend("  - " + group_line(group) for group in counter_groups(rows))
    report.append("Pass a task_id to inspect its individual calls. Records are stored locally at {}.".format(USAGE_DB))
    return "\n".join(report)

def answering_models(event):
    """Models that a Claude event names as the author of the answers."""
    message = event.get("message") if event.get("type") == "assistant" else None
    named = [event.get("model") if event.get("subtype") == "init" else None,
             message.get("model") if isinstance(message, dict) else None]
    return [model for model in named if isinstance(model, str) and model and model != "<synthetic>"]


def substitute(requested, observed):
    """Name an observed model that is not the approved one. An alias of unknown meaning proves nothing."""
    requested = (requested or "").lower().split("[")[0]
    if requested in ("opus", "sonnet", "haiku", "fable"):
        same = re.compile(r"(?:.*[-.])?{}(?:[-@\[].*)?".format(requested))
    elif requested.startswith("claude-"):
        same = re.compile(re.escape(requested) + r"(?:[-@]\d{8})?(?:\[.*\])?")
    else:
        return None
    return next((model for model in sorted(observed) if not same.fullmatch(model.lower())), None)


class EventStream:
    """Decode a CLI event stream once, as it arrives, in bounded memory.

    The latest events are kept up to max_bytes. Quota, session and final events are kept
    apart, so a long answer cannot push them out.
    """
    KEPT = 64

    def __init__(self, max_bytes=MAX_RAW_OUTPUT):
        self.max_bytes = max_bytes
        self.lock = threading.Lock()
        self.pending = bytearray()
        self.oversized = False
        self.count = self.size = 0
        self.recent = deque()
        self.kept = {}
        self.models = set()

    def feed(self, chunk):
        with self.lock:
            *lines, rest = chunk.split(b"\n")
            for line in lines:
                self._extend(line)
                self._decode()
            self._extend(rest)

    def _extend(self, part):
        if self.oversized or len(self.pending) + len(part) > self.max_bytes:
            self.oversized = True
            self.pending.clear()
        else:
            self.pending += part

    def _decode(self):
        raw, self.oversized = bytes(self.pending).strip(), False
        self.pending.clear()
        if not raw.startswith(b"{"):
            return
        try:
            event = json.loads(raw.decode("utf-8", errors="replace"))
        except (ValueError, RecursionError):
            return
        self.count += 1
        self.models.update(answering_models(event))
        self.recent.append((self.count, len(raw), event))
        self.size += len(raw)
        while self.size > self.max_bytes:
            self.size -= self.recent.popleft()[1]
        key = self._essential(event)
        if key:
            self.kept.pop(key, None)
            self.kept[key] = (self.count, event)
            if len(self.kept) > self.KEPT:
                self.kept.pop(next(iter(self.kept)))

    @staticmethod
    def _essential(event):
        kind = event.get("type")
        if kind == "rate_limit_event":
            info = event.get("rate_limit_info")
            if isinstance(info, dict):
                # A refusal and a later permission are both kept: their order matters.
                return kind, *(str(info.get(name)) for name in (
                    "status", "rateLimitType", "rate_limit_type", "overageStatus", "overageEnabled", "isUsingOverage"))
        if event.get("method") == "account/rateLimits/updated":
            params = event.get("params")
            bucket = params.get("rateLimits") if isinstance(params, dict) else None
            return "codex", str(bucket.get("limitId")) if isinstance(bucket, dict) else ""
        if kind in ("thread.started", "result", "turn.completed", "turn.failed", "error") or (
                kind == "system" and event.get("subtype") == "init"):
            return (kind,)

    def essentials(self):
        with self.lock:
            return [event for _, event in self.kept.values()]

    def events(self):
        with self.lock:
            if self.pending:
                self._decode()
            found = dict(self.kept.values())
            found.update((number, event) for number, _, event in self.recent)
            return [found[number] for number in sorted(found)]


def read_bounded_stream(stream, max_bytes=MAX_RAW_OUTPUT, observe=None):
    """Читает поток в кольцевой буфер, не позволяя бесконечному выводу исчерпать память."""
    chunks = deque()
    total = 0
    truncated = False
    lock = threading.Lock()
    # read() waits for a full block, so an event would only be seen long after it was written.
    read = getattr(stream, "read1", stream.read)

    def collect():
        nonlocal total, truncated
        try:
            while True:
                chunk = read(65536)
                if not chunk:
                    break
                if observe:
                    observe(chunk)
                with lock:
                    chunks.append(chunk)
                    total += len(chunk)
                    excess = total - max_bytes
                    if excess > 0:
                        truncated = True
                        while excess > 0 and chunks:
                            head = chunks[0]
                            if len(head) <= excess:
                                chunks.popleft()
                                total -= len(head)
                                excess -= len(head)
                            else:
                                chunks[0] = head[excess:]
                                total -= excess
                                excess = 0
        except OSError:
            pass

    def text():
        with lock:
            body = b"".join(chunks).decode("utf-8", errors="replace")
            was_truncated = truncated
        if was_truncated:
            return "...[earlier output truncated]\n" + body
        return body

    return collect, text


def drain_reader(reader, pid):
    """Дожидается закрытия stdout и принудительно останавливает потомков, удерживающих канал."""
    reader.join(timeout=1)
    if reader.is_alive():
        signal_child_group(pid, signal.SIGTERM)
        reader.join(timeout=1)
        if reader.is_alive():
            signal_child_group(pid, KILL_SIGNAL)
            reader.join(timeout=0.5)


CAPABILITY_REFUSAL = "Required capability unavailable or unverified: "


def launch_refusal(agent, cancel_event, cwd, model):
    """Return the exit code and reason that forbid this launch, before any budget is used."""
    if cancel_event is not None and cancel_event.is_set():
        return 130, CANCELLED
    from . import routing
    if agent in routing.AGENTS:
        reason, _ = routing.check(agent, model)
        if reason != "ready":
            return 126, "Subscription preflight: " + reason
    from . import capabilities
    policy = trusted_policy()
    lacking = capabilities.missing(cwd, [agent], policy)
    if lacking:
        return 126, CAPABILITY_REFUSAL + ", ".join(lacking[agent])


def call_facts(events, model, effort):
    """What was requested, and what the CLI reports about it. Unknown is never guessed."""
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
    observed = init.get("model") if isinstance(init.get("model"), str) else None
    facts = dict(model=model or None, effort=effort or None, observed_model=observed, observed_effort=None,
                 speed="standard", observed_speed=init.get("fast_mode_state"),
                 billing=init.get("apiKeySource"),
                 loaded={key: len(init[key]) for key in ("tools", "mcp_servers", "skills", "plugins", "agents")
                         if isinstance(init.get(key), list)} or None)
    return facts


def execute(agent, task, mode, cwd, timeout, profile=None, task_id=None,
            request_id=None, cancel_event=None, usage_extra=None, defer_store=False, checkpoint=None,
            reserve=False, admitted=False, phase=None):
    """Запускает группу процессов и не отдаёт дочернему процессу stdin MCP.

    При defer_store строка журнала не пишется здесь: implement дополнит её
    хэшем diff и приёмкой, которых в момент запуска ещё не существует, и
    запишет сам. Возвращаемый флаг saved при этом всегда False — вызывающий
    обязан записать строку сам.

    reserve takes the budget slot after the last refusal and before the launch.
    admitted means that a group already passed the refusals and holds its slots.
    """
    started = time.monotonic()
    task_id = resolve_task_id(task_id)
    from . import quota_sources, routing
    options = model_options(agent, profile, mode, phase)
    # The last evidence decides here too, so the model that starts is the one that was checked.
    model, effort = option = routing.usable(agent, options)
    refusal = None if admitted else launch_refusal(agent, cancel_event, cwd, model)
    if refusal:
        return (*refusal, False, {}, False)
    before = routing.snapshot(agent)
    try:
        argv = cli_command(agent, task, mode, profile, *([option] if effort else []))
        if checkpoint is not None:
            argv = session_command(agent, argv, checkpoint.get("session"))
    except Exception:
        if admitted:
            release_agent_call(task_id, agent)
        raise
    if reserve:
        reserve_agent_calls(task_id, [agent])
    timed_out = False
    observation_started = time.time()
    stream = EventStream()

    def observe(chunk):
        stream.feed(chunk)
        return agent == "claude" and (quota_sources.paid(stream.essentials()) or substitute(model, stream.models))
    # This variable would silently replace the approved effort.
    clean = dict(env={k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_EFFORT_LEVEL"}) if (
        effort and "CLAUDE_CODE_EFFORT_LEVEL" in os.environ) else {}
    try:
        code, output, _ = run_local(argv, cwd, timeout, request_id, cancel_event, observe=observe, **clean)
        if (code, output) == (130, CANCELLED):
            if reserve or admitted:
                release_agent_call(task_id, agent)
            return code, output, False, {}, False
    except NotLaunched:
        if reserve or admitted:
            release_agent_call(task_id, agent)
        raise
    except subprocess.TimeoutExpired as exc:
        code, timed_out = 124, True
        output = (exc.output or b"").decode("utf-8", "replace") + "\nTimed out"
    except BaseException:
        session = checkpoint is not None and observed_session(agent, "", stream.events())
        if session:
            progress(task_id, session=session)
        raise
    events = stream.events() or json_events(output)
    code = agent_exit_status(agent, code, output, events)
    other = substitute(model, stream.models or {name for event in events for name in answering_models(event)}
                       ) if agent == "claude" else None
    if other:
        code, output, events = code or 1, "Stopped: {} answered instead of the approved {}".format(other, model), [
            event for event in events if event.get("type") != "result"]
    expired = code and any(m in output.lower() for m in (
        "session not found", "no conversation found", "thread not found"))
    provider_issue = None
    if agent in routing.AGENTS and code != 130 and not expired:
        provider_issue = routing.observe(agent, code, output, events, started=observation_started, model=model,
                                         substituted=bool(other))
    details = dict(phase=phase or mode, choice=options.index(option) + 1, substitute=other, **call_facts(events, model, effort),
                   quota=routing.consumption(before, routing.measure(agent), observation_started))
    if checkpoint is not None:
        session = observed_session(agent, output, events) or checkpoint.get("session")
        if expired:
            session = None
        progress(task_id, session=session, provider_issue=provider_issue if code else None,
                 **(dict(call_details=details) if defer_store else {}))
    output, usage = extract_usage(agent, output, events)
    saved = False
    if not defer_store:
        try:
            store_usage(task_id, agent, model or "cli-default", mode, code, timed_out,
                        time.monotonic() - started, usage, details=details, **(usage_extra or {}))
            saved = True
        except (sqlite3.Error, OSError):
            print("Unable to save usage metrics", file=sys.stderr)
    return code, output[-MAX_OUTPUT:], timed_out, usage, saved


def git(path, *args, request_id=None, cancel_event=None):
    code, stdout, stderr = run_local(["git", "-C", path, *args], None, 30,
                                     request_id, cancel_event, separate=True)
    if code or stdout.startswith("...[earlier output truncated]"):
        raise RuntimeError("git {} failed: {}".format(args[0], (stderr or stdout[:200]).strip()))
    return stdout

def repo_root(path):
    return git(path, "rev-parse", "--show-toplevel").strip()

def requested_profile(args):
    profile = args.get("profile")
    if profile is not None and profile not in PROFILES:
        raise ValueError("unknown model profile: {}".format(profile))
    return profile


def consult(args, request_id=None, cancel_event=None):
    task, path = validate_args(args)
    task_id = required_task_id(args)
    session_id = required_session_id(args)
    profile = requested_profile(args)
    agents = args.get("agents")
    if not isinstance(agents, list) or len(agents) < 2 or len(agents) > MAX_CONSULTANTS:
        raise ValueError("agents must contain two or three distinct names")
    if len(set(agents)) != len(agents) or any(a not in available_agents() for a in agents):
        raise ValueError("agents must be distinct installed peer agents")
    from . import routing
    refusals = {a: launch_refusal(a, cancel_event, path,
                                  routing.usable(a, model_options(a, profile, "research"))[0]) for a in agents}
    ready = [a for a in agents if not refusals[a]]
    if ready:
        # One atomic reservation: either every available consultant starts or none does.
        reserve_agent_calls(task_id, ready)
    prompt = task + "\n\nRead-only consultation: do not edit files or run commands that change project state. Give reasoning, risks, and a recommended approach."
    outputs = {a: "### {} — not started\n{}".format(a, refusal[1]) for a, refusal in refusals.items() if refusal}
    statuses = {a: (refusal[0], False) for a, refusal in refusals.items() if refusal}
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(agents)) as pool:
        futures = {pool.submit(execute, a, prompt, "research", path, CONSULT_TIMEOUT, profile,
                               task_id, request_id, cancel_event, admitted=True,
                               usage_extra={"session_id": session_id, "profile": profile or DEFAULT_PROFILE}): a for a in ready}
        for future in concurrent.futures.as_completed(futures):
            agent = futures[future]
            try:
                code, body, timed_out, usage, saved = future.result()
                statuses[agent] = (code, timed_out)
                outputs[agent] = "### {} — exit {}, {}; usage record {}\n{}".format(
                    agent, code, "timed out" if timed_out else "done", "saved" if saved else "not saved", body)
            except Exception as exc:
                statuses[agent] = (1, False)
                outputs[agent] = "### {} — launch error\n{}".format(agent, exc)
    report = "\n\n".join(outputs[a] for a in agents)
    report = "Task ID: {} (usage saved locally)\n\n{}".format(task_id, report)
    failed = all(code != 0 or timed_out for code, timed_out in statuses.values())
    return text_result(report, failed)

@contextlib.contextmanager
def developer_lock(root, **options):
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir", **options).strip()
    # The file stays in place. Removing it could split contenders across two inodes.
    path = os.path.join(os.path.realpath(common), "orchestrator.lock")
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
            raise RuntimeError("Developer lock unavailable for this repository") from exc
        yield


def approved_policy(root, commands):
    raw = os.environ.get("ORCHESTRATOR_POLICY", "")
    policy = json.loads(raw) if raw else {}
    if (not isinstance(policy, dict) or not policy.get("repo") or
            not os.path.samefile(root, policy["repo"]) or
            validate_acceptance(policy.get("commands")) != commands):
        raise ValueError("Implementation requires matching host-approved commands")
    branch = policy.get("branch", "")
    if not branch.startswith(("feature/", "fix/", "roadmap/", "work/")):
        raise ValueError("Expected an authorized working branch")
    return branch, raw


def check_paths(paths, policy):
    protected = {arg.replace("\\", "/").removeprefix("./").casefold()
                 for argv in approved_commands(policy)
                 for arg in argv}
    protected.update(os.path.normpath(p).replace("\\", "/").casefold()
                     for p in [*policy.get("rules", []), *policy.get("scoped_rules", {}).values()])
    for path in paths:
        parts = path.casefold().split("/")
        if (set(parts) & {".github", ".ssh", "node_modules", ".venv", "__pycache__", "dist", "build"}
                or parts[-1].startswith((".env", "conftest.", "credentials", "id_rsa"))
                or parts[-1].endswith((".pem", ".key", ".pfx", ".pyc"))
                or path.casefold() in protected
                or parts[-1] in {"agents.md", "pytest.ini", "pyproject.toml", ".gitattributes", ".gitignore"}):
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


def check_ignored(run_git, root, paths):
    ignored = run_git(root, "ls-files", "--others", "--ignored", "--exclude-standard", "-z")
    for item in filter(None, ignored.split("\0")):
        name = os.path.normcase(item)
        for path in paths:
            if path.endswith("/"):
                continue  # Build output is normal inside a folder, and ignored files never enter the tree.
            candidate = os.path.normcase(path)
            if (candidate == name or name.startswith(candidate + os.sep)
                    or candidate.startswith(name + os.sep)):
                raise RuntimeError("Ignored file conflicts with requested change")


def integrate_tree(root, branch, base, tree):
    """Caller owns developer_lock. Update only a clean authorized working branch."""
    if not branch.startswith(("feature/", "fix/", "roadmap/", "work/")):
        raise RuntimeError("Protected branch")
    check_ignored(git, root, git(root, "diff", "--name-only", "-z", base, tree).split("\0"))
    if clean_head(git, root, branch) != base:
        raise RuntimeError("Integration requires unchanged HEAD")
    print("Applying validated Git tree", file=sys.stderr)
    git(root, "read-tree", "-m", "-u", base, tree)
    if git(root, "write-tree").strip() != tree:
        raise RuntimeError("Integrated tree differs from validated tree")


def checkout_status(run_git, root, branch):
    # One Git observation for branch, object and file changes avoids mismatched reads.
    status = run_git(root, "status", "--porcelain=v2", "--branch", "-z",
                     "--no-renames", "--untracked-files=all").split("\0")
    if len(status) < 2 or not status[0].startswith("# branch.oid ") or status[1] != "# branch.head " + branch:
        raise RuntimeError("Unexpected branch")
    return status[0].removeprefix("# branch.oid "), [s for s in status[2:] if s and not s.startswith("# ")]


def clean_head(run_git, root, branch):
    head, changes = checkout_status(run_git, root, branch)
    if changes or head == "(initial)":
        raise RuntimeError("Expected a clean checkout with a commit")
    return head


def snapshot(run_git, worktree, base, branch):
    head, status = checkout_status(run_git, worktree, branch)
    if head != base:
        raise RuntimeError("Developer moved HEAD")
    dirty = False
    paths = []
    for line in status:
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
    check_paths(paths, trusted_policy())
    if dirty:
        run_git(worktree, "add", "-A", "--", ".")
    return run_git(worktree, "write-tree").strip()


def implement(agent, task, path, profile=None, task_id=None, session_id=None,
              request_id=None, cancel_event=None, acceptance_commands=None, acceptance_timeout=None,
              planner=None, validate_only=False, phase=None):
    def run_git(*args):
        return git(*args, request_id=request_id, cancel_event=cancel_event)

    task_id = resolve_task_id(task_id)
    session_id = resolve_task_id(session_id)
    acceptance_commands = validate_acceptance(acceptance_commands)
    if not acceptance_commands:
        raise ValueError("acceptance_commands are required for implementation")
    acceptance_timeout = validate_acceptance_timeout(acceptance_timeout)
    if cancel_event is not None and cancel_event.is_set():
        return "Implementation cancelled before worktree creation.", False
    root = os.path.realpath(run_git(path, "rev-parse", "--show-toplevel").strip())
    validate_args({"cwd": root}, task_required=False)
    if os.environ.get("ORCHESTRATOR_CHILD"):
        raise RuntimeError("Recursive implementation refused")
    try:
        with developer_lock(root, request_id=request_id, cancel_event=cancel_event):
            report, ok = implement_locked(run_git, root, agent, task, path, profile, task_id,
                                          session_id, request_id, cancel_event,
                                          acceptance_commands, acceptance_timeout, planner, validate_only, phase)
    except Exception as exc:
        print("Implementation refused:", type(exc).__name__, file=sys.stderr)
        raise
    print("Worktree validation:", "passed" if ok else "failed", file=sys.stderr)
    return report, ok


def progress(task_id, **changes):
    """Update a single task atomically without replacing legacy usage or budgets."""
    os.makedirs(os.path.dirname(USAGE_DB), exist_ok=True)
    with open_db() as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS progress(task_id TEXT PRIMARY KEY, state TEXT NOT NULL)")
        row = db.execute("SELECT state FROM progress WHERE task_id=?", (task_id,)).fetchone()
        state = json.loads(row[0]) if row else {}
        if changes:
            state.update(changes)
            db.execute("INSERT OR REPLACE INTO progress VALUES (?,?)", (task_id, json.dumps(state)))
        return state


def session_command(agent, argv, session):
    argv = list(argv)
    if agent == "codex":
        if "--ephemeral" in argv:
            argv.remove("--ephemeral")
        if session:
            argv[-2:-2] = ["resume", session]
    elif agent == "claude" and session:
        argv[-2:-2] = ["--resume", session]
    return argv


def observed_session(agent, output, events=None):
    for event in json_events(output) if events is None else events:
        value = None
        if agent == "codex" and event.get("type") == "thread.started":
            value = event.get("thread_id")
        if agent == "claude" and (event.get("type") == "result" or (
                event.get("type") == "system" and event.get("subtype") == "init")):
            value = event.get("session_id")
        if isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}", value):
            return value


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def file_digest(path):
    with open(path, "rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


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


def tools_key(commands):
    """Fingerprint approved executables, their Python packages and the outside files they name."""
    found = []
    for argv in commands:
        path = shutil.which(argv[0])
        if path:
            stat = os.stat(path)
            found.append([os.path.realpath(path), stat.st_size, stat.st_mtime_ns, python_packages(path)])
        else:
            found.append(None)
        found.extend([arg, file_digest(arg)] for arg in argv[1:] if os.path.isabs(arg) and os.path.isfile(arg))
    return fingerprint(found)


def outside_key(worktree, policy):
    """Fingerprint what the tests can read outside the Git tree: ignored files and named paths.

    None means that it cannot be proven: too much content, or a tool whose own dependencies are
    unknown. The tests must then run again before reuse. The machine is never scanned.
    """
    data = json.loads(policy)
    commands = approved_commands(data)
    if any(python_packages(shutil.which(argv[0]) or argv[0]) is None for argv in commands):
        return None
    names = [os.path.join(worktree, name) for name in git(
        worktree, "ls-files", "--others", "--ignored", "--exclude-standard", "-z").split("\0") if name]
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


def require_proof(state, policy, checked=False):
    """Refuse a saved validation whose inputs changed, or cannot be proven unless just checked."""
    if (state["environment"] != environment_key(policy) or "outside" not in state
            or state["outside"] != outside_key(state["worktree"], policy)
            or (state["outside"] is None and not checked)):
        raise StaleProof("Validation environment changed or cannot be proven")


def environment_key(policy):
    data = json.loads(policy)
    return fingerprint([sys.version, sys.executable, os.name, {k: v for k, v in os.environ.items() if k not in ("_", "SHLVL", "OLDPWD")},
                        tools_key(approved_commands(data))])


def validation_key(root, worktree, base, tree, policy, task, profile, timeout, environment, outside):
    return outside and fingerprint([root, worktree, base, tree, policy, task, profile, timeout,
                                    environment, outside])


def revalidate(root, task_id, state, policy):
    """Run the approved checks again on the saved tree. The caller holds the developer lock."""
    origin = state.get("origin")
    if not origin:
        raise StaleProof("Validation environment changed. This older task cannot be checked again")
    progress(task_id, phase="checking")
    report, ok = implement_locked(
        git, root, state["agent"], "", os.path.join(root, origin["path"]), state.get("profile"), task_id,
        origin["session"], None, None, validate_acceptance(json.loads(policy)["commands"]),
        state["timeout"], None, validate_only=True)
    if not ok:
        raise RuntimeError("The local checks no longer pass: " + report[-500:])
    return progress(task_id)


def finish_task(root, task_id, action, checked=False):
    """Host only. Never remove modified worktrees, including after a crash.

    checked means that the local checks already ran in this process.
    """
    with developer_lock(root):
        state = progress(task_id)
        if not state or state["root"] != root:
            raise ValueError("Unknown task for this checkout")
        if action == "abandon" and state["phase"] not in ("integrated", "integrating"):
            return progress(task_id, phase="abandoned")
        if action != "integrate" or state["phase"] not in ("validated", "integrating", "integrated"):
            raise ValueError("Task is not ready for integration")
        if state.get("workflow"):
            from .controller import audit_passed
            if not audit_passed(state):
                raise RuntimeError("Technical audit required")
        if state["phase"] == "integrated":
            return state
        policy = os.environ.get("ORCHESTRATOR_POLICY", "")
        if fingerprint(policy) != state["policy_hash"]:
            raise ValueError("Changed host policy")
        try:
            # An interrupted integration was already proven when it began.
            require_proof(state, policy, checked or state["phase"] == "integrating")
        except StaleProof:
            # An autonomous task also needs its audit, so its controller runs the checks again.
            if state.get("workflow") or state["phase"] != "validated":
                raise
            state = revalidate(root, task_id, state, policy)
        branch = json.loads(policy)["branch"]
        tree, base, worktree = state["tree"], state["base"], state["worktree"]
        if (git(root, "symbolic-ref", "--short", "HEAD").strip() != branch
                or git(root, "rev-parse", "HEAD").strip() != base
                or snapshot(git, worktree, base, state["branch"]) != tree):
            raise RuntimeError("HEAD or validated tree changed")
        if state["phase"] == "validated" or git(root, "write-tree").strip() != tree:
            progress(task_id, phase="integrating")
            integrate_tree(root, branch, base, tree)
        if (git(root, "diff", "--name-only") or git(root, "ls-files", "--others", "--exclude-standard")
                or git(root, "write-tree").strip() != tree):
            raise RuntimeError("Checkout does not match validated tree")
        return progress(task_id, phase="integrated")


def cleanup_task(root, task_id):
    with developer_lock(root):
        state = progress(task_id)
        cleanup_locked(root, state)


def cleanup_locked(root, state):
    if state.get("phase") != "integrated" or state["root"] != root:
        raise ValueError("Not integrated")
    path = state["worktree"]
    if not os.path.exists(path):
        return
    if (git(root, "rev-parse", "HEAD^{tree}").strip() != state["tree"]
            or git(path, "symbolic-ref", "--short", "HEAD").strip() != state["branch"]
            or git(path, "write-tree").strip() != state["tree"]
            or git(path, "diff", "--name-only").strip()
            or git(path, "ls-files", "--others", "-z")):
        raise RuntimeError("Preserving worktree until committed and clean")
    if git(path, "rev-parse", "HEAD").strip() == state["base"]:
        git(path, "switch", "--detach", git(root, "rev-parse", "HEAD").strip())
    if git(path, "status", "--porcelain", "--ignored").strip():
        raise RuntimeError("Worktree changed during cleanup")
    git(root, "worktree", "remove", path)


def prepare_checkout(run_git, root, task_id, agent, base, policy, identity, previous, origin):
    stamp = time.strftime("%Y%m%d-%H%M%S")
    unique = uuid.uuid4().hex[:8]
    branch = "agent-orchestrator/{}-{}-{}".format(agent, stamp, unique)
    worktree = os.path.join(HOME, ".agent-orchestrator", "worktrees", os.path.basename(root) + "-" + stamp + "-" + unique)
    os.makedirs(os.path.dirname(worktree), exist_ok=True)
    if previous:
        branch, worktree = previous["branch"], previous["worktree"]
    else:
        progress(task_id, phase="creating", identity=identity, base=base, branch=branch,
                 worktree=worktree, agent=agent, authors=[], origin=origin,
                 root=root, policy_hash=fingerprint(policy))
    if not os.path.exists(worktree) and previous.get("phase", "creating") == "creating":
        run_git(root, "worktree", "add", "-b", branch, worktree, base)
    if (os.path.realpath(run_git(worktree, "rev-parse", "--show-toplevel").strip()) != worktree
            or checkout_status(run_git, worktree, branch)[0] != base
            or not os.path.samefile(run_git(worktree, "rev-parse", "--path-format=absolute",
                                           "--git-common-dir").strip(),
                                    run_git(root, "rev-parse", "--path-format=absolute",
                                            "--git-common-dir").strip())):
        raise RuntimeError("Saved checkout changed")
    return branch, worktree


def supplemental_checks(worktree, tree, start_tree, task_id, checks, validation_report,
                        files, config, intermediate, request_id, cancel_event):
    from . import validation
    if config.get("refresh_graph") and tree != start_tree:
        graph = [c for c in checks if c["name"] == "Graphify"]
        refreshed, key = validation.preflight(worktree, graph, tree, progress(task_id).get("graph_key"), request_id, cancel_event,
                                              prior=validation_report)
        validation_report.extend(refreshed)
        progress(task_id, graph_key=key)
    stage = "batch" if config.get("targeted") and intermediate else "final"
    validation_report.extend(validation.run(worktree, checks, files, stage,
                                            request_id, cancel_event, validation_report))
    passed = validation.passed(validation_report)
    progress(task_id, checks=[{k: v for k, v in r.items() if k != "tail"}
                              for r in validation_report])
    return passed, json.dumps(validation_report, ensure_ascii=False)


def implement_locked(run_git, root, agent, task, path, profile, task_id, session_id,
                     request_id, cancel_event, acceptance_commands, acceptance_timeout, planner,
                     validate_only=False, phase=None):
    relative_path = os.path.relpath(path, root)
    from . import routing, validation
    source_branch, policy = approved_policy(root, acceptance_commands)
    base = clean_head(run_git, root, source_branch)
    config = json.loads(policy)
    previous = progress(task_id)
    if "perimeter" in config and not config.get("paths"):
        config["paths"] = previous["scope"] if validate_only else scope_paths(config, task)
    check_ignored(run_git, root, config.get("paths", []))
    checks = validation.freeze(policy)
    validation_report = []
    augmented = task + ("\n\nThis worktree only. No commit, merge, push or delegation. Leave changes for review. Summarize edits. "
                        "The orchestrator runs the approved checks after you: do not insist if a command is refused.")
    index = previous.get("index", 0)
    if "identity" not in previous:
        previous = {}
    identity = fingerprint([root, relative_path, source_branch, base, policy, session_id])
    if previous:
        if previous["identity"] != identity:
            raise RuntimeError("Task base, checkout, host session or policy changed; preserved worktree")
        if previous["phase"] in ("abandoned", "integrated", "integrating", "blocked"):
            raise RuntimeError("Task is " + previous["phase"])
        if previous["agent"] != agent:
            previous["session"] = None
            augmented += " Previous developer stopped at tree " + str(previous.get("tree"))
    if validate_only and (previous.get("phase") != "checking" or previous.get("exit_code") != 0
                          or previous.get("agent") != agent):
        raise RuntimeError("No completed implementation to validate")
    branch, worktree = prepare_checkout(run_git, root, task_id, agent, base, policy, identity, previous,
                                        dict(path=relative_path, session=session_id))
    # Журнал пишется после diff и приёмки, которых при запуске ещё нет;
    # состояние нужно обработчику ошибок ниже, чтобы завершённый вызов не
    # потерялся из журнала при сбое сбора diff.
    state = {"recorded": False, "saved": False}
    code = None
    output = None
    timed_out = False
    usage = {}
    agent_duration = 0.0
    attempt_id = None
    diff_hash = None
    acceptance_records = []
    acceptance_status = "not_run"
    acceptance_output = ""
    authors = before = None

    def record_usage():
        if state["recorded"]:
            return state["saved"]
        try:
            details = progress(task_id).get("call_details") or {}
            store_usage(task_id, agent, details.get("model") or agent_model(agent, profile, "implement") or "cli-default",
                        "implement", code if code is not None else 1, timed_out, agent_duration, usage,
                        session_id=session_id, profile=profile or DEFAULT_PROFILE,
                        base_commit=base, diff_hash=diff_hash,
                        acceptance_status=acceptance_status,
                        acceptance=acceptance_records or None, attempt_id=attempt_id, details=details)
            state["saved"] = True
        except Exception as exc:
            sys.stderr.write("agent-orchestrator: unable to save usage metrics: {}\n".format(exc))
            sys.stderr.flush()
        state["recorded"] = True
        return state["saved"]

    try:
        if previous:
            current = snapshot(run_git, worktree, base, branch)
            if validate_only and current != previous.get("tree"):
                raise RuntimeError("Completed developer tree changed")
            if (not checks and previous["phase"] == "validated" and previous.get("key")
                    and previous["key"] == validation_key(
                        root, worktree, base, current, policy, task, profile, acceptance_timeout,
                        environment_key(policy), outside_key(worktree, policy))):
                return "Reused validated tree {} in {}".format(current, worktree), True
        if checks:
            start_tree = current if previous else run_git(root, "rev-parse", "HEAD^{tree}").strip()
            validation_report, graph_key = validation.preflight(
                worktree, checks, start_tree, previous.get("graph_key"), request_id, cancel_event)
            progress(task_id, graph_key=graph_key)
            if not validation.passed(validation_report):
                raise RuntimeError("Preflight failed: " + json.dumps(validation_report))
            if snapshot(run_git, worktree, base, branch) != start_tree:
                raise RuntimeError("Preflight changed the checkout")
        context = validation.context(worktree, policy, base)
        context_hash = fingerprint(context)
        resumed = previous.get("session") and previous.get("context_hash") == context_hash
        if not resumed:
            augmented += "\n" + context
        evidence = [(r["name"], r["status"]) for r in validation_report]
        if evidence:
            augmented += "\nCheck data: " + json.dumps(evidence)
        request_hash = fingerprint([task, agent, profile, context])
        if (previous.get("phase") in ("checking", "validated")
                and (validate_only or previous.get("request_hash") == request_hash)
                and previous.get("exit_code") == 0
                and current == previous["tree"]):
            code, output = 0, "Recovered completed CLI call. Review the saved worktree."
            attempt_id = previous.get("attempt_id")
            metrics = previous.get("attempt_metrics") or {}
            usage = metrics.get("usage")
            agent_duration = metrics.get("duration", 0.0)
        elif validate_only:
            raise RuntimeError("Completed developer tree changed")
        else:
            if planner:
                instructions = planner(worktree, context, evidence)
                if not resumed or previous.get("plan") != instructions:
                    augmented += "\nPlan: " + instructions
            if not planner:
                ensure_agent_budget(task_id, [agent])
            attempt_id = uuid.uuid4().hex
            before = current if previous else run_git(root, "rev-parse", "HEAD^{tree}").strip()
            # Record provenance before launch so a crash cannot hide a contributor.
            # Tasks saved by older versions have no list and remain unknown.
            authors = previous.get("authors") if previous else []
            if authors is not None:
                progress(task_id, authors=sorted({*authors, agent}))
            progress(task_id, phase="running", audit=None, checks=[], validation_error=False, provider_issue=None,
                     attempt_id=attempt_id, attempt_metrics=None, call_details=None, scope=config.get("paths"),
                     request_hash=request_hash, agent=agent, session=previous.get("session"))
            agent_cwd = worktree if relative_path == "." else os.path.join(worktree, relative_path)
            os.makedirs(agent_cwd, exist_ok=True)
            started = time.monotonic()
            code, output, timed_out, usage, _saved = execute(
                agent, augmented, "implement", agent_cwd, DELEGATE_TIMEOUT, profile, task_id,
                request_id, cancel_event, defer_store=True, checkpoint=previous, reserve=True, phase=phase)
            agent_duration = time.monotonic() - started
            if (code, output) == (130, CANCELLED):
                # Nothing ran: no usage, no contributor and no failed attempt to remember.
                progress(task_id, phase="failed", exit_code=code, authors=previous.get("authors") if previous else [])
                return CANCELLED + " Worktree: " + worktree, False

        tree = snapshot(run_git, worktree, base, branch)
        if authors is not None and tree == before:
            progress(task_id, authors=authors)
        progress(task_id, phase="checking", tree=tree, context_hash=context_hash,
                 exit_code=code if not timed_out else 124,
                 attempt_metrics=dict(usage=usage, duration=agent_duration))
        files = run_git(worktree, "diff", "--no-renames", "--name-only", "-z", base, "--").split("\0")[:-1]
        if not code and not files:
            raise RuntimeError("Empty implementation")
        if config.get("paths") and not all(in_scope(path, config["paths"]) for path in files):
            raise RuntimeError("Scope changed; replan before running checks")
        diff_hash = hashlib.sha256((base + ":" + tree).encode("ascii")).hexdigest()
        issue = progress(task_id).get("provider_issue") if code else None
        if code == 126 and output.startswith("Subscription preflight: "):
            issue = output.removeprefix("Subscription preflight: ")
        elif code == 126 and output.startswith(CAPABILITY_REFUSAL):
            issue = output
        if code and agent in routing.AGENTS:
            issue = issue or routing.classify(output)
        if issue in ("quota", "rate_limit", "unrecognized_limit", "auth", "network", "billing", "model") or (
                code == 126 and issue):
            if code != 126:
                record_usage()
            progress(task_id, phase="quota_wait", diff_hash=diff_hash,
                     provider_issue=issue)
            return f"Subscription preflight: {issue}. Worktree preserved.", False
        if code == 0 and not timed_out:
            if approved_policy(root, acceptance_commands)[1] != policy:
                raise RuntimeError("Policy changed")
            environment = environment_key(policy)
            acceptance_records, passed, acceptance_output = run_acceptance_commands(
                worktree, acceptance_commands, acceptance_timeout, request_id, cancel_event)
            acceptance_status = "failed"
            if checks and passed:
                passed, details = supplemental_checks(
                    worktree, tree, start_tree, task_id, checks, validation_report, files, config,
                    planner and index + 1 < len(config.get("batches", [])), request_id, cancel_event)
                acceptance_output += "\n" + details
            if snapshot(run_git, worktree, base, branch) != tree:
                raise RuntimeError("Validation changed the developer tree")
            if clean_head(run_git, root, source_branch) != base:
                raise RuntimeError("Source repository changed during implementation")
            if approved_policy(root, acceptance_commands)[1] != policy:
                raise RuntimeError("Policy changed")
            if environment_key(policy) != environment:
                raise RuntimeError("Environment changed during validation")
            if passed:
                acceptance_status = "passed"
        else:
            acceptance_status = "skipped"
        saved = record_usage()
        failure = fingerprint([tree, code, acceptance_status, [r["exit_code"] for r in acceptance_records]])
        repeats = previous.get("repeats", 0) + 1 if previous.get("failure") == failure else 1
        phase = "validated" if acceptance_status == "passed" and saved else "failed"
        if phase == "failed" and repeats >= 3:
            phase = "blocked"
        key, proof = None, {}
        if phase == "validated":
            proof = dict(environment=environment, outside=outside_key(worktree, policy))
            if not checks:
                key = validation_key(root, worktree, base, tree, policy, task, profile, acceptance_timeout, **proof)
        progress(task_id, phase=phase, failure=failure, repeats=repeats, diff_hash=diff_hash, key=key,
                 validation=[dict(command=r["argv"][0], exit_code=r["exit_code"],
                                  seconds=r["duration_seconds"]) for r in acceptance_records],
                 profile=profile, timeout=acceptance_timeout, attempt_metrics=None, **proof)
        if planner:
            return acceptance_output[-1500:], phase == "validated"
        diff = run_git(worktree, "diff", base, "--no-ext-diff", "--binary", "--full-index", "--")
        if len(diff) > MAX_OUTPUT:
            diff = diff[:MAX_OUTPUT] + "\n...[full diff in worktree]"
        return (f"Agent: {agent}\nExit code: {code}\nWorktree: {worktree}\nBranch: {branch}\n"
                f"Base commit: {base}\nTree: {tree}\nTask ID: {task_id}\nDiff:\n{diff}\n"
                f"Acceptance: {acceptance_status} ({len(acceptance_records)} commands)\n"
                f"{acceptance_output}\nAgent response:\n{output}"), phase == "validated"
    except Exception as exc:
        if planner and code is None:
            raise
        # При ошибке Git после запуска сообщаем путь к сохранённой рабочей копии.
        if code is not None:
            record_usage()
            progress(task_id, phase="failed", validation_error=True, error=str(exc)[:500])
        return ("Agent: {}\nWorktree: {}\nBranch: {}\nBase commit: {}\n"
                "The worktree was preserved for inspection. Error collecting the final report: {}\n"
                "Agent response:\n{}".format(agent, worktree, branch, base, exc, output if output is not None else "(agent did not start)"), False)

def call_tool(name, args, request_id=None, cancel_event=None):
    if name == "agent_catalog":
        agent_lines = []
        for key, spec in available_agents().items():
            research_model = agent_model(key, mode="research") or "CLI default"
            implement_model = agent_model(key, mode="implement") or "CLI default"
            agent_lines.append("- {}: {}; complex/research: {}; implementation: {}".format(
                key, spec["label"], research_model, implement_model))
        profile_lines = ["- {}: {}".format(key, value.get("description", "custom model choices")) for key, value in sorted(PROFILES.items())]
        return "Current orchestrator: {}. Available peer agents:\n{}\n\nModel profiles (default: {}):\n{}\n\nEach agent can use a separate preferred model for research/complex reasoning and implementation. A selected profile overrides those role preferences; when no model is configured, the CLI's own default is used. Implementation runs in a Git worktree, not an operating-system sandbox; the selected CLI retains the user's permissions.".format(ORCHESTRATOR, "\n".join(agent_lines) or "(none)", DEFAULT_PROFILE, "\n".join(profile_lines))
    if name == "usage_report":
        return usage_report(args)
    if name == "record_outcome":
        return record_outcome(args)
    if cancel_event is not None and cancel_event.is_set():
        return text_result("Cancelled before agent launch.", True)
    if name == "consult_agents":
        return consult(args, request_id, cancel_event)
    task, path = validate_args(args)
    agent, mode = args.get("agent"), args.get("mode")
    if agent not in available_agents() or mode not in ("research", "implement"):
        raise ValueError("select an agent and mode research or implement")
    profile = requested_profile(args)
    if mode == "implement":
        task_id = required_task_id(args)
        session_id = required_session_id(args)
        report, okay = implement(agent, task, path, profile, task_id, session_id,
                                 request_id, cancel_event,
                                 acceptance_commands=args.get("acceptance_commands"),
                                 acceptance_timeout=args.get("acceptance_timeout"))
        return text_result(report, not okay)
    if args.get("acceptance_commands") is not None or args.get("acceptance_timeout") is not None:
        raise ValueError("acceptance_commands and acceptance_timeout apply only to implement mode")
    task_id = required_task_id(args)
    session_id = required_session_id(args)
    code, output, timed_out, usage, saved = execute(
        agent, task, mode, path, CONSULT_TIMEOUT, profile, task_id, request_id, cancel_event, reserve=True,
        usage_extra={"session_id": session_id, "profile": profile or DEFAULT_PROFILE})
    return text_result("Task ID: {} (usage record {})\nAgent: {}\nExit code: {}{}\n{}".format(task_id, "saved" if saved else "not saved", agent, code, " (timed out)" if timed_out else "", output), code != 0 or timed_out)

def run_tool_request(msg_id, params, cancel_event):
    try:
        value = call_tool(params["name"], params.get("arguments", {}), msg_id, cancel_event)
        response = value if isinstance(value, dict) else text_result(value)
    except (ValueError, TypeError) as exc:
        response = text_result(str(exc), True)
    except Exception as exc:
        response = text_result("{}: {}".format(type(exc).__name__, exc), True)
    with MCP_STATE_LOCK:
        if not cancel_event.is_set():
            result(msg_id, response)
        MCP_REQUESTS.pop(msg_id, None)

def handle(request, executor=None):
    if not isinstance(request, dict):
        rpc_error(None, -32600, "Invalid Request")
        return
    msg_id = request.get("id")
    method = request.get("method")
    if method == "notifications/cancelled":
        params = request.get("params", {})
        request_id = params.get("requestId") if isinstance(params, dict) else None
        if request_id is not None and not isinstance(request_id, (dict, list, bool)):
            cancel_request(request_id)
        return
    if method and method.startswith("notifications/"):
        return
    if not isinstance(method, str):
        rpc_error(msg_id, -32600, "method must be a string")
        return
    if "id" not in request:
        return
    params = request.get("params", {})
    if not isinstance(params, dict):
        rpc_error(msg_id, -32602, "params must be an object")
    elif method == "initialize":
        result(msg_id, {"protocolVersion": "2025-03-26", "capabilities": {"tools": {}},
                        "serverInfo": {"name": "agent-orchestrator", "version": "0.4.5"},
                        "instructions": "Для каждой задачи создавай свой task_id и повторяй его во всех вызовах delegate_agent и consult_agents в рамках этой задачи; session_id используется для идентификации чата. Лимит действует на одну задачу (task_id): {}. Обычно достаточно одного исполнителя; ведущий сам проверяет diff и проверки. Для implement обязательны acceptance_commands до делегирования, мост запустит их в рабочей копии сам; после проверки diff запиши вердикт record_outcome. Подключай других только при конкретном риске или нерешённом вопросе.".format(session_limit_phrase())})
    elif method == "ping":
        result(msg_id, {})
    elif method == "tools/list":
        result(msg_id, {"tools": tools_for_host()})
    elif method == "tools/call":
        name = params.get("name")
        if not isinstance(name, str) or name not in {t["name"] for t in tools_for_host()}:
            rpc_error(msg_id, -32602, "Unknown tool: {}".format(name))
            return
        if msg_id is None or isinstance(msg_id, (dict, list, bool)):
            rpc_error(msg_id, -32600, "Invalid request id")
            return
        with MCP_STATE_LOCK:
            if msg_id in MCP_REQUESTS:
                rpc_error(msg_id, -32600, "Request id is already active")
                return
            cancel_event = threading.Event()
            MCP_REQUESTS[msg_id] = cancel_event
        if executor is None:
            run_tool_request(msg_id, params, cancel_event)
        else:
            executor.submit(run_tool_request, msg_id, params, cancel_event)
    else:
        rpc_error(msg_id, -32601, "Method not found")

def stop_active_children(grace_seconds=SHUTDOWN_GRACE_SECONDS):
    """Останавливает активные группы дочерних процессов с эскалацией до SIGKILL."""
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


def main():
    if os.name == "nt":
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
    def stop_children(signum, frame):
        # Ignore repeated signals so the finally block can finish SIGKILL escalation.
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        raise SystemExit(128 + signum)
    signal.signal(signal.SIGTERM, stop_children)
    signal.signal(signal.SIGINT, stop_children)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        try:
            for line in sys.stdin:
                try:
                    request = json.loads(line)
                except ValueError as exc:
                    rpc_error(None, -32700, "Parse error", str(exc))
                    continue
                try:
                    handle(request, executor)
                except Exception as exc:
                    request_id = request.get("id") if isinstance(request, dict) else None
                    if request_id is not None:
                        result(request_id, text_result("{}: {}".format(type(exc).__name__, exc), True))
        finally:
            stop_active_children()
