#!/usr/bin/env python3
"""Local MCP server over stdio, which hands bounded tasks to coding CLIs."""
from collections import Counter
import concurrent.futures
import json
import os
import signal
import sqlite3
import sys
import threading

if __name__ == "__main__":
    # Direct script and plugin share the same module and cancellation registry.
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from src.agent_orchestrator import main
    sys.exit(main())

from . import engine, process, routing, settings, store, validation

MAX_CONSULTANTS = 3
OUTCOME_VERDICTS = ("accepted", "rejected", "needs_rework")
MCP_STDOUT_LOCK = threading.Lock()


def record_outcome(args):
    """Record the verdict of the host on the last implementation of a task.

    The host gives it after its review and the integration. The server cannot guess it, but must keep it:
    without it, a success looks like an attempt.
    """
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    task_id = store.required_task_id(args)
    verdict = args.get("verdict")
    if verdict not in OUTCOME_VERDICTS:
        raise ValueError("verdict must be one of: {}".format(", ".join(OUTCOME_VERDICTS)))
    session_id = store.resolve_task_id(args["session_id"]) if args.get("session_id") else None
    if not os.path.isfile(store.USAGE_DB):
        raise ValueError("No usage records found for task_id {}".format(task_id))
    with store.transaction() as database:
        database.row_factory = sqlite3.Row
        store.ensure_usage_columns(database)
        row = database.execute("SELECT * FROM agent_calls WHERE task_id = ? AND mode = 'implement' ORDER BY id DESC LIMIT 1",
                               (task_id,)).fetchone()
        if not row:
            raise ValueError("No implementation call found for task_id {}".format(task_id))
        if session_id and row["session_id"] and row["session_id"] != session_id:
            raise ValueError("session_id does not match the session recorded for task_id {}".format(task_id))
        if verdict == "accepted":
            if row["exit_code"] != 0 or row["timed_out"] or row["acceptance_status"] != "passed":
                raise ValueError("accepted requires a successful implementation and passed acceptance checks")
            state = store.saved_state(database, task_id)
            if not state:
                raise ValueError("Missing validation receipt")
            if (not row["diff_hash"] or row["diff_hash"] != state.get("diff_hash")
                    or state.get("phase") not in ("validated", "integrated")):
                raise ValueError("Stale validation receipt")
        database.execute("UPDATE agent_calls SET verdict = ? WHERE id = ?", (verdict, row["id"]))
    return "Outcome recorded for task_id {}: verdict {}.".format(task_id, verdict)


def outcome_summary(rows):
    """Sum up the checks and verdicts of these rows in one line, empty when there is none."""
    statuses = Counter(row["acceptance_status"] for row in rows)
    verdicts = Counter(row["verdict"] for row in rows)
    run = statuses["passed"] + statuses["failed"]
    parts = ["acceptance passed {}/{} run".format(statuses["passed"], run)] if run else []
    parts.extend("acceptance {} {}".format(name, statuses[name]) for name in ("not_run", "skipped") if statuses[name])
    named = ["{}={}".format(name, verdicts[name]) for name in OUTCOME_VERDICTS if verdicts[name]]
    return "; ".join(parts + (["verdicts " + ", ".join(named)] if named else []))


def profile_schema():
    return {"type": "string", "enum": sorted(settings.PROFILES), "default": settings.DEFAULT_PROFILE,
            "description": "Model profile; omitted means {}.".format(settings.DEFAULT_PROFILE)}


def tool(name, description, properties, required):
    return {"name": name, "description": description, "inputSchema": {"type": "object", "properties": properties, "required": required}}


def session_limit_phrase():
    return "at most {} agent calls and {} distinct peer agents".format(settings.call_limit(), settings.MAX_SESSION_PEERS)


def tools_for_host():
    agents = settings.available_agents()
    names = list(agents)
    profile = profile_schema()
    limit_phrase = session_limit_phrase()
    tools = [
        tool("agent_catalog", "Show available coding agents, preferred models, and model profiles.", {}, []),
        tool("usage_report", "Read locally stored token usage and outcomes by task and agent. Pass task_id to group usage for one task, or session_id to inspect the per-chat agent-call budget.",
             {"task_id": {"type": "string", "description": "Optional task group identifier; omitted lists recent task groups."},
              "session_id": {"type": "string", "description": "Optional chat identifier; shows reserved calls out of the session budget."},
              "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20}}, []),
        tool("record_outcome", "Record the verdict on the last implementation of task_id after the diff review and the integration: accepted, rejected or needs_rework. It starts no agent and uses no budget.",
             {"task_id": {"type": "string", "description": "Task whose last implementation receives the verdict."},
              "verdict": {"type": "string", "enum": list(OUTCOME_VERDICTS)},
              "session_id": {"type": "string", "description": "Optional chat identifier, when one was recorded for this task."}},
             ["task_id", "verdict"]),
    ]
    if len(names) >= 2:
        tools.append(tool(
            "consult_agents",
            "Use sparingly: one worker is usually enough, and the host reviews the changes and checks itself. Start two or three agents in parallel only if independent opinions can change an important or uncertain decision; this replaces a separate research call. Hard limit per task (task_id), shared with delegate_agent: {}. Reuse one task_id within a task and create a new one for the next task of the chat; session_id identifies the chat. A request over the limit is refused before any agent starts. Do not repeat a call without a failure or a specific finding.".format(limit_phrase),
            {"agents": {"type": "array", "items": {"type": "string", "enum": names}, "minItems": 2, "maxItems": min(MAX_CONSULTANTS, len(names))}, "task": {"type": "string"}, "cwd": {"type": "string"}, "profile": profile, "task_id": {"type": "string", "description": "Required stable identifier of one task. Limit per task: {}.".format(limit_phrase)}, "session_id": {"type": "string", "description": "Required chat identifier."}},
            ["agents", "task", "cwd", "task_id", "session_id"]))
    if names:
        tools.append(tool(
            "delegate_agent",
            "Give one bounded task to one installed agent. One worker is usually enough: the host reviews the changes and runs checks itself. Use research mode for one independent opinion or check when the risk requires it. Add a helper only for a separate open question; repeat a call only after a failure or a specific finding. Hard limit per task (task_id), shared with consult_agents: {}. Reuse one task_id within a task and create a new one for the next task of the chat. A request over the limit is refused before the launch. implement mode creates a separate Git branch and worktree, returns the diff, and neither merges nor pushes. It requires acceptance_commands before the delegation: the server runs them in the worktree after the worker and records the result; a failed check marks the call as an error. After the diff review, record the verdict with record_outcome.".format(limit_phrase),
            {"agent": {"type": "string", "enum": names}, "task": {"type": "string"}, "cwd": {"type": "string"}, "mode": {"type": "string", "enum": ["research", "implement"]}, "profile": profile, "task_id": {"type": "string", "description": "Required stable identifier of one task. Limit per task: {}.".format(limit_phrase)}, "session_id": {"type": "string", "description": "Required chat identifier."}, "acceptance_commands": {"type": "array", "items": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": settings.MAX_ACCEPTANCE_ARGV}, "maxItems": settings.MAX_ACCEPTANCE_COMMANDS, "description": "Required for implement: argv arrays without a shell, for example [[\"python3\", \"-m\", \"unittest\", \"discover\", \"-s\", \"tests\"]]. The server runs them in order at the root of the worktree and stops at the first failure."}, "acceptance_timeout": {"type": "integer", "minimum": 1, "maximum": 3600, "default": settings.ACCEPTANCE_TIMEOUT, "description": "Timeout of one acceptance command, in seconds."}},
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


USAGE_LABELS = {"input_tokens": "input", "output_tokens": "output", "cached_input_tokens": "cached input",
                "cache_write_tokens": "cache write", "reasoning_tokens": "reasoning", "total_tokens": "total"}


def usage_summary(usage):
    if not usage:
        return "Token usage: not reported by CLI."
    fields = ["{} {}".format(usage[key], USAGE_LABELS[key]) for key in store.USAGE_FIELDS if key in usage]
    return "Token usage: {} (reported by CLI).".format(", ".join(fields))


def counter_groups(rows):
    """Add the counters inside one pair of agent and requested model only.

    Providers count cache and reasoning differently, so a sum across groups would mean nothing. NULL means not
    reported and is left out, while zero is a reported value: the coverage (calls that reported / all calls)
    is therefore given beside the sum.
    """
    groups = {}
    for row in rows:
        groups.setdefault((row["agent"], row["model"]), []).append(row)
    for (agent, model), calls in groups.items():
        parts = []
        for field in store.USAGE_FIELDS:
            known = [row[field] for row in calls if row[field] is not None]
            parts.append("{} {} ({}/{})".format(USAGE_LABELS[field], sum(known) if known else "unavailable",
                                                len(known), len(calls)))
        yield "- {} / {}: {} calls, {} with usage reported | {}".format(
            agent, model, len(calls), sum(1 for row in calls if row["usage_reported"]), ", ".join(parts))


def session_budget_line(task_id):
    """Shows consumed reservations for one task_id."""
    calls, agents = store.used_slots(task_id)
    # The limit of a controller task without an explicit one follows its policy, which this server does not have.
    followed = not settings.MAX_SESSION_AGENT_CALLS and store.progress(task_id).get("workflow")
    return "Task agent budget ({}): {}{} calls used; {}/{} distinct peer agents.".format(
        task_id, calls, "" if followed else "/%d" % settings.call_limit(), len(agents), settings.MAX_SESSION_PEERS)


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


def call_line(row):
    usage = {key: row[key] for key in store.USAGE_FIELDS if row[key] is not None}
    extras = ["{} {}".format(label, row[key]) for label, key in (
        ("acceptance", "acceptance_status"), ("verdict", "verdict"), ("profile", "profile")) if row[key]]
    extras.extend(detail_texts(json.loads(row["details_json"] or "{}")))
    return "- {} | {} | {} / {} | exit {}{} | {:.1f}s | {}{}".format(
        row["created_at"], row["agent"], row["mode"], row["model"], row["exit_code"],
        " / timed out" if row["timed_out"] else "", row["duration_seconds"],
        usage_summary(usage if row["usage_reported"] else None), " | " + "; ".join(extras) if extras else "")


def usage_report(args):
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    task_id = store.resolve_task_id(args.get("task_id")) if args.get("task_id") else None
    session_id = store.resolve_task_id(args.get("session_id")) if args.get("session_id") else None
    limit = args.get("limit", 20)
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be an integer from 1 to 100")
    if not os.path.isfile(store.USAGE_DB):
        return session_budget_line(task_id) if task_id else (
            "No usage records yet. Records are stored locally at {}.".format(store.USAGE_DB))
    if session_id and not task_id:
        return "Budgets are tracked per task_id. Pass task_id to inspect a task's budget and usage."
    with store.open_db() as database:
        database.row_factory = sqlite3.Row
        # Only a database of an earlier version needs a write before it can be read.
        if store.USAGE_COLUMNS.keys() - {row["name"] for row in database.execute("PRAGMA table_info(agent_calls)")}:
            with store.transaction() as older:
                store.ensure_usage_columns(older)
        tasks = [task_id] if task_id else [row["task_id"] for row in database.execute(
            "SELECT task_id FROM agent_calls GROUP BY task_id ORDER BY MAX(id) DESC LIMIT ?", (limit,))]
        calls = [database.execute("SELECT * FROM agent_calls WHERE task_id = ? ORDER BY id", (task,)).fetchall()
                 for task in tasks]
    if task_id:
        [rows] = calls
        if not rows:
            return "No usage records found for task_id {}. {}".format(task_id, session_budget_line(task_id))
        outcomes = outcome_summary(rows)
        return "\n".join([
            "Usage for task_id {} ({} calls).".format(task_id, len(rows)), session_budget_line(task_id),
            *map(call_line, rows), *(["Outcomes: {}.".format(outcomes)] if outcomes else []),
            "Counters by agent and model. Sums include only calls from that agent and model; (present/calls) is how many of those calls reported the counter. Groups are not combined.",
            *counter_groups(rows),
            "Cache counters are shown as each provider reports them; do not infer a shared relationship between cache and input fields."])
    if not tasks:
        return "No usage records yet."
    report = ["Recent task usage. Counters are summed per agent and model only; (present/calls) is how many of those calls reported the counter."]
    for task, rows in zip(tasks, calls):
        outcomes = outcome_summary(rows)
        report.append("- {} | task_id={} | {} calls, {} with usage reported{}".format(
            min(row["created_at"] for row in rows), task, len(rows), sum(row["usage_reported"] for row in rows),
            " | " + outcomes if outcomes else ""))
        report.extend("  " + line for line in counter_groups(rows))
    report.append("Pass a task_id to inspect its individual calls. Records are stored locally at {}.".format(store.USAGE_DB))
    return "\n".join(report)


def requested_profile(args):
    profile = args.get("profile")
    if profile is not None and profile not in settings.PROFILES:
        raise ValueError("unknown model profile: {}".format(profile))
    return profile


def consult(args, request_id=None, cancel_event=None):
    task, path = engine.validate_args(args)
    task_id = store.required_task_id(args)
    session_id = store.required_session_id(args)
    profile = requested_profile(args)
    agents = args.get("agents")
    if not isinstance(agents, list) or len(agents) < 2 or len(agents) > MAX_CONSULTANTS:
        raise ValueError("agents must contain two or three distinct names")
    if len(set(agents)) != len(agents) or any(a not in settings.available_agents() for a in agents):
        raise ValueError("agents must be distinct installed peer agents")
    choices = {a: routing.usable(a, settings.model_options(a, profile, "research")) for a in agents}
    prompt = task + "\n\nRead-only consultation: do not edit files or run commands that change project state. Give reasoning, risks, and a recommended approach."
    refusals, prompts = {}, {}
    for a in agents:
        step = "The launch check failed"
        try:
            refusals[a] = engine.launch_refusal(a, cancel_event, path, choices[a][0])
            step = "The project rules could not be read"
            if not refusals[a]:
                prompts[a] = validation.with_rules(prompt, path, a)
        except Exception as exc:  # As for a launch error, the other consultants go on.
            refusals[a] = 1, "{}: {}".format(step, exc)
    ready = list(prompts)
    if ready:
        # One atomic reservation: either every available consultant starts or none does.
        store.reserve_agent_calls(task_id, ready)
    outputs = {a: "### {} — not started\n{}".format(a, refusal[1]) for a, refusal in refusals.items() if refusal}
    statuses = {a: (refusal[0], False) for a, refusal in refusals.items() if refusal}
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(agents)) as pool:
        futures = {pool.submit(engine.execute, a, prompts[a], "research", path, engine.CONSULT_TIMEOUT, profile,
                               task_id, request_id, cancel_event, admitted=choices[a],
                               usage_extra={"session_id": session_id, "profile": profile or settings.DEFAULT_PROFILE}): a for a in ready}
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


def call_tool(name, args, request_id=None, cancel_event=None):
    if name == "agent_catalog":
        agent_lines = []
        for key, spec in settings.available_agents().items():
            research_model = settings.agent_model(key, mode="research") or "CLI default"
            implement_model = settings.agent_model(key, mode="implement") or "CLI default"
            agent_lines.append("- {}: {}; complex/research: {}; implementation: {}".format(
                key, spec["label"], research_model, implement_model))
        profile_lines = ["- {}: {}".format(key, value.get("description", "custom model choices")) for key, value in sorted(settings.PROFILES.items())]
        return "Current orchestrator: {}. Available peer agents:\n{}\n\nModel profiles (default: {}):\n{}\n\nEach agent can use a separate preferred model for research/complex reasoning and implementation. A selected profile overrides those role preferences; when no model is configured, the CLI's own default is used. Implementation runs in a Git worktree, not an operating-system sandbox; the selected CLI retains the user's permissions.".format(settings.ORCHESTRATOR, "\n".join(agent_lines) or "(none)", settings.DEFAULT_PROFILE, "\n".join(profile_lines))
    if name == "usage_report":
        return usage_report(args)
    if name == "record_outcome":
        return record_outcome(args)
    if cancel_event is not None and cancel_event.is_set():
        return text_result("Cancelled before agent launch.", True)
    if name == "consult_agents":
        return consult(args, request_id, cancel_event)
    task, path = engine.validate_args(args)
    agent, mode = args.get("agent"), args.get("mode")
    if agent not in settings.available_agents() or mode not in ("research", "implement"):
        raise ValueError("select an agent and mode research or implement")
    profile = requested_profile(args)
    if mode == "implement":
        task_id = store.required_task_id(args)
        session_id = store.required_session_id(args)
        report, okay = engine.implement(agent, task, path, profile, task_id, session_id,
                                 request_id, cancel_event,
                                 acceptance_commands=args.get("acceptance_commands"),
                                 acceptance_timeout=args.get("acceptance_timeout"))
        return text_result(report, not okay)
    if args.get("acceptance_commands") is not None or args.get("acceptance_timeout") is not None:
        raise ValueError("acceptance_commands and acceptance_timeout apply only to implement mode")
    task_id = store.required_task_id(args)
    session_id = store.required_session_id(args)
    code, output, timed_out, usage, saved = engine.execute(
        agent, validation.with_rules(task, path, agent), mode, path, engine.CONSULT_TIMEOUT, profile, task_id, request_id, cancel_event, reserve=True,
        usage_extra={"session_id": session_id, "profile": profile or settings.DEFAULT_PROFILE})
    return text_result("Task ID: {} (usage record {})\nAgent: {}\nExit code: {}{}\n{}".format(task_id, "saved" if saved else "not saved", agent, code, " (timed out)" if timed_out else "", output), code != 0 or timed_out)


def run_tool_request(msg_id, params, cancel_event):
    try:
        value = call_tool(params["name"], params.get("arguments", {}), msg_id, cancel_event)
        response = value if isinstance(value, dict) else text_result(value)
    except (ValueError, TypeError) as exc:
        response = text_result(str(exc), True)
    except Exception as exc:
        response = text_result(process.redacted("{}: {}".format(type(exc).__name__, exc)), True)
    with process.MCP_STATE_LOCK:
        if not cancel_event.is_set():
            result(msg_id, response)
        process.MCP_REQUESTS.pop(msg_id, None)


def handle(request, executor=None):
    if not isinstance(request, dict):
        rpc_error(None, -32600, "Invalid Request")
        return
    msg_id, method, params = request.get("id"), request.get("method"), request.get("params", {})
    known = type(msg_id) in (str, int)
    if not isinstance(method, str) or "id" in request and not known:
        rpc_error(msg_id if known else None, -32600, "Invalid Request: method must be a string, id a string or an integer")
        return
    if "id" not in request:  # A notification never gets a reply.
        request_id = params.get("requestId") if isinstance(params, dict) else None
        if method == "notifications/cancelled" and type(request_id) in (str, int):
            process.cancel_request(request_id)
        return
    if not isinstance(params, dict):
        rpc_error(msg_id, -32602, "params must be an object")
    elif method == "initialize":
        result(msg_id, {"protocolVersion": "2025-03-26", "capabilities": {"tools": {}},
                        "serverInfo": {"name": "agent-orchestrator", "version": "0.4.5"},
                        "instructions": "Create one task_id per task and reuse it in every delegate_agent and consult_agents call of that task; session_id identifies the chat. The limit applies to one task (task_id): {}. One worker is usually enough; the host reviews the diff and the checks itself. implement requires acceptance_commands before the delegation, and the server runs them in the worktree itself; after the diff review, record the verdict with record_outcome. Involve others only for a specific risk or an open question.".format(session_limit_phrase())})
    elif method == "ping":
        result(msg_id, {})
    elif method == "tools/list":
        result(msg_id, {"tools": tools_for_host()})
    elif method == "tools/call":
        name = params.get("name")
        if not isinstance(name, str) or name not in {t["name"] for t in tools_for_host()}:
            rpc_error(msg_id, -32602, "Unknown tool: {}".format(name))
            return
        if not isinstance(params.get("arguments", {}), dict):
            rpc_error(msg_id, -32602, "arguments must be an object")
            return
        with process.MCP_STATE_LOCK:
            if msg_id in process.MCP_REQUESTS:
                rpc_error(msg_id, -32600, "Request id is already active")
                return
            cancel_event = threading.Event()
            process.MCP_REQUESTS[msg_id] = cancel_event
        if executor is None:
            run_tool_request(msg_id, params, cancel_event)
        else:
            executor.submit(run_tool_request, msg_id, params, cancel_event)
    else:
        rpc_error(msg_id, -32601, "Method not found")


def main():
    # A wrong byte spoils its own request, not the server.
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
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
                except (ValueError, RecursionError) as exc:
                    rpc_error(None, -32700, "Parse error", str(exc))
                    continue
                try:
                    handle(request, executor)
                except Exception as exc:
                    if "id" in request:
                        rpc_error(request["id"], -32603, "Internal error",
                                  process.redacted("{}: {}".format(type(exc).__name__, exc)))
        finally:
            process.stop_active_children()
