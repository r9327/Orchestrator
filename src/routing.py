"""Subscription-only routing for the local controller, between batches only."""
import json
import math
import os
import time
import subprocess

from . import agent_orchestrator as bridge

AGENTS = ("codex", "claude")
BILLING = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
           "OPENAI_BASE_URL", "ANTHROPIC_BASE_URL", "CODEX_API_KEY", "OPENAI_API_BASE",
           "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
           "CLAUDE_CODE_OAUTH_TOKEN")


def preflight(agent):
    if agent not in AGENTS or any(os.environ.get(k) for k in BILLING
                                  if k.startswith(("ANTHROPIC", "CLAUDE")) == (agent == "claude")):
        return "billing"
    if agent == "claude" and os.environ.get("ORCHESTRATOR_CLAUDE_EXTRA_USAGE_DISABLED") != "1":
        return "billing"
    args = ["login", "status"] if agent == "codex" else ["auth", "status", "--json"]
    try:
        binary = bridge.agent_binary(agent)
        code, output, _ = bridge.run_local([binary, *args], None, 10, None, None)
        if code:
            return classify(output) if classify(output) != "cli" else "auth"
        if agent == "codex":
            if output.strip().splitlines()[-1:] == ["Logged in using ChatGPT"]:
                return "ready"
        else:
            data = json.loads(output)
            if (isinstance(data, dict) and data.get("loggedIn") is True
                    and data.get("authMethod") == "claude.ai"
                    and data.get("subscriptionType") in ("pro", "max", "team", "enterprise")
                    and data.get("apiProvider", "firstParty") == "firstParty"):
                return "ready"
        return "auth"
    except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired):
        return "cli"


def classify(output):
    text = output.lower()
    for reason, markers in (
        ("auth", ("token could not be refreshed", "unauthorized", "not logged in",
                  "authentication_error", "sign in again", "invalid api key")),
        ("network", ("connection refused", "connection reset", "network unreachable",
                     "failed to connect", "dns lookup", "timed out")),
        ("quota", ("usage_limit_reached", "usage limit reached", "quota exceeded",
                   "rate_limit_error", "you've hit your limit", "out of extra usage"))):
        if any(m in text for m in markers):
            return reason
    return "cli"


def record(agent, reason, reset=None, now=None):
    if agent not in AGENTS or reason not in ("ready", "quota", "auth", "network", "cli", "billing"):
        raise ValueError("Invalid availability signal")
    now = time.time() if now is None else now
    if reset is not None and (reason != "quota" or type(reset) not in (int, float)
                              or not math.isfinite(reset) or reset <= now):
        raise ValueError("Expected a future quota reset timestamp")
    os.makedirs(os.path.dirname(bridge.USAGE_DB), exist_ok=True)
    with bridge.open_db() as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS availability(
            agent TEXT PRIMARY KEY, reason TEXT, reset REAL, observed REAL)""")
        db.execute("INSERT OR REPLACE INTO availability VALUES(?,?,?,?)", (agent, reason, reset, now))


def observe(agent, code, output, events=None):
    reason, reset = (classify(output) if code else None), None
    for event in bridge.json_events(output) if events is None else events:
        error = event.get("error")
        info = event.get("rate_limit_info")
        if isinstance(error, dict) and error.get("type") == "usage_limit_reached":
            reason, value = "quota", error.get("resets_at")
        elif (event.get("type") == "rate_limit_event" and isinstance(info, dict)
              and info.get("status") in ("rejected", "allowed_warning")):
            value = info.get("resetsAt")
            if info.get("status") == "allowed_warning" and not (
                    type(value) in (float, int) and math.isfinite(value) and value > time.time()):
                continue
            reason = "quota"
        else:
            continue
        if type(value) in (float, int) and math.isfinite(value) and value > time.time():
            reset = value
    if not reason:
        return
    record(agent, reason, reset)


def choose(root, task_id, independent=False, now=None):
    """No agent calls here. Probe login only for providers eligible for a new batch."""
    now = time.time() if now is None else now
    with bridge.developer_lock(root):
        previous = bridge.progress(task_id)
        with bridge.open_db() as db:
            rows = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='availability'")
            states = {a: (r, t, seen) for a, r, t, seen in db.execute(
                "SELECT * FROM availability")} if rows.fetchone() else {}
        reasons, wake = {}, []
        for agent in AGENTS:
            reason, reset, seen = states.get(agent, ("ready", None, 0))
            if reason == "quota" and (reset is None or now < reset):
                if reset:
                    wake.append(reset)
            elif reason in ("network", "cli", "auth", "billing") and now < seen + 300:
                wake.append(seen + 300)
            else:
                reason = preflight(agent)
                if reason != "ready":
                    record(agent, reason, now=now)
                    if reason != "quota":
                        wake.append(now + 300)
            reasons[agent] = reason
        ready = [a for a in AGENTS if reasons[a] == "ready"]
        lead = worker = None
        if len(ready) == 2:
            worker = previous.get("roles", {}).get("worker") or "claude"
            lead = next(a for a in ready if a != worker)
            mode = "pair"
        elif ready and not independent:
            lead = worker = ready[0]
            mode = "rescue"
        else:
            mode = "blocked"
        roles = dict(lead=lead, worker=worker, mode=mode, availability=reasons,
                     cross_review_available=len(ready) == 2, retry_at=min(wake, default=None))
        bridge.progress(task_id, roles=roles)
        return roles
