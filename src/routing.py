"""Subscription-only routing for the local controller, using independent quota and technical signals."""
from datetime import datetime, timezone
import json
import math
import os
import re
import time
import subprocess

from . import agent_orchestrator as bridge
from . import quota_sources, quota_state

AGENTS = ("codex", "claude")
FRESH_SECONDS = 300
RESET_PROBE_SECONDS = 30
# Ignore small differences in point-in-time measurements when keeping a session.
CONTINUITY_MARGIN = 10
TECHNICAL = ("auth", "network", "cli", "billing", "rate_limit", "unrecognized_limit")
NATIVE_DENIALS = ("native_billing", "native_auth", "native_unverified")
BILLING = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
           "OPENAI_BASE_URL", "ANTHROPIC_BASE_URL", "CODEX_API_KEY", "OPENAI_API_BASE",
           "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
           "CLAUDE_CODE_OAUTH_TOKEN")


QUOTA_TEXT = re.compile(
    r"usage_limit_reached|quota exceeded|out of extra usage"
    r"|(?:hit|reached|exceeded|exhausted) (?:your|the) (?:(?!rate |spend)[\w'-]+ ){0,4}(?:limit|quota)\b"
    r"|(?:usage|session|daily|weekly|monthly|hour|opus|sonnet) limit (?:reached|exceeded|hit)")
BILLING_TEXT = re.compile(r"credits_required|credit balance is too low|(?:out of|insufficient) credits"
                          r"|spend(?:ing)?[ _]limit")
LIMIT_TEXT = re.compile(r"\b(?:limits?|quotas?|credits?|allowance)\b")


# Last confirmed login of each agent, in this process only.
_LOGINS = {}


def _login_files(agent, binary):
    """What decides the login: the CLI and its saved credentials. None: this cannot be observed."""
    variable, default = quota_state.PROFILES[agent]
    folder = os.environ.get(variable) or os.path.join(os.path.expanduser("~"), default)
    try:
        found = [(path, os.stat(path)) for path in (
            binary, os.path.join(folder, "auth.json" if agent == "codex" else ".credentials.json"))]
    except OSError:
        return None
    return [(path, stat.st_size, stat.st_mtime_ns) for path, stat in found]


def preflight(agent):
    """Check billing at every call, and ask the CLI again only when its login may have changed."""
    if agent not in AGENTS or any(os.environ.get(k) for k in BILLING
                                  if k.startswith(("ANTHROPIC", "CLAUDE")) == (agent == "claude")):
        return "billing"
    if os.environ.get(f"ORCHESTRATOR_{agent.upper()}_EXTRA_USAGE_DISABLED") != "1":
        return "billing"
    args = ["login", "status"] if agent == "codex" else ["auth", "status", "--json"]
    try:
        binary = bridge.agent_binary(agent)
        files = _login_files(agent, binary)
        known, until = _LOGINS.pop(agent, (None, 0))
        if files and files == known and time.monotonic() < until:
            _LOGINS[agent] = known, until
            return "ready"
        code, output, _ = bridge.run_local([binary, *args], None, 10, None, None)
        if code:
            reason = classify(output)
            return reason if reason != "cli" else "auth"
        if agent == "codex":
            ready = output.strip().splitlines()[-1:] == ["Logged in using ChatGPT"]
        else:
            data = json.loads(output)
            ready = (isinstance(data, dict) and data.get("loggedIn") is True
                     and data.get("authMethod") == "claude.ai"
                     and data.get("subscriptionType") in ("pro", "max", "team", "enterprise")
                     and data.get("apiProvider", "firstParty") == "firstParty")
        if not ready:
            return "auth"
        _LOGINS[agent] = files, time.monotonic() + FRESH_SECONDS
        return "ready"
    except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired):
        return "cli"


def classify(output):
    text = output.lower().replace("\u2019", "'")
    for reason, markers in (
        ("auth", ("token could not be refreshed", "unauthorized", "not logged in",
                  "authentication_error", "sign in again", "invalid api key")),
        ("network", ("connection refused", "connection reset", "network unreachable",
                     "failed to connect", "dns lookup", "timed out"))):
        if any(marker in text for marker in markers):
            return reason
    if QUOTA_TEXT.search(text):
        return "quota"
    if BILLING_TEXT.search(text):
        return "billing"
    if re.search(r"rate_limit_error|too many requests|overloaded_error|rate limit", text):
        return "rate_limit"
    # A new wording about a limit blocks briefly under its own name instead of a guessed cause.
    return "unrecognized_limit" if LIMIT_TEXT.search(text) else "cli"


def provider_errors(output, events):
    """Keep what the CLI says about its own failure, not what the model wrote about the project."""
    lines = output.splitlines()
    if output.startswith("...[earlier output truncated]"):
        lines = lines[2:]
    found = [line for line in lines if not line.lstrip().startswith("{")]
    for event in events:
        kind, error = event.get("type"), event.get("error")
        if (kind in ("error", "turn.failed") or event.get("is_error") is True or isinstance(error, str)
                or (kind == "result" and str(event.get("subtype")).startswith("error"))):
            found.append(json.dumps([error, *(event.get(key) for key in ("message", "result", "errors"))],
                                    ensure_ascii=False))
    return "\n".join(found)


def record(agent, reason, reset=None, now=None):
    if agent not in AGENTS or reason not in (*TECHNICAL, *NATIVE_DENIALS, "native_ready", "ready", "quota"):
        raise ValueError("Invalid availability signal")
    now = time.time() if now is None else now
    if reason == "quota":
        if reset is not None and (type(reset) not in (int, float)
                                  or not math.isfinite(reset) or reset <= now):
            raise ValueError("Expected a future quota reset timestamp")
        quota_state.save(agent, [_rejection(now, reset)])
        return
    if reset is not None:
        raise ValueError("Technical failures have no subscription reset")
    if reason in TECHNICAL:
        _LOGINS.pop(agent, None)
    scope = quota_state.storage_scope(agent)
    os.makedirs(os.path.dirname(bridge.USAGE_DB), exist_ok=True)
    with bridge.open_db() as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS provider_health(
            agent TEXT, reason TEXT, observed REAL, PRIMARY KEY(agent, reason))""")
        if reason == "ready":
            db.execute("DELETE FROM provider_health WHERE agent=? AND observed<=? AND reason NOT GLOB 'native_*'",
                       (scope, now))
        elif reason == "native_ready":
            db.execute("DELETE FROM provider_health WHERE agent=? AND observed<=? AND reason GLOB 'native_*'",
                       (scope, now))
        else:
            db.execute("""INSERT INTO provider_health VALUES(?,?,?)
                ON CONFLICT(agent,reason) DO UPDATE SET observed=excluded.observed
                WHERE excluded.observed>provider_health.observed""", (scope, reason, now))


def _rejection(observed, reset=None, window="unscoped"):
    return dict(group="subscription", window=window, minutes=None, status="rejected",
                used=None, reset=reset, model=None, observed=observed, source="execution")


def observe(agent, code, output, events=None, started=None):
    now = time.time()
    # Without a date in the event, a permission counts from the start of the call and a
    # refusal from its end. If another stream overlapped, the refusal therefore wins.
    seen = now if started is None else started
    events = bridge.json_events(output) if events is None else events
    windows = [dict(row, observed=now) if row["status"] == "rejected" and row["observed"] == seen else row
               for row in quota_sources.latest(quota_sources.events(agent, events, seen))]
    reason = classify(provider_errors(output, events)) if code else None
    if reason == "quota" and not any(w["status"] == "rejected" for w in windows):
        # Codex gives no date in text, but its account reading can lift this window.
        windows.append(_rejection(now, window="restriction" if agent == "codex" else "unscoped"))
    if windows:
        quota_state.save(agent, windows, snapshot_started=started)
    if reason in TECHNICAL and not (reason in ("cli", "unrecognized_limit")
                                    and any(w["status"] == "rejected" for w in windows)):
        record(agent, reason, now=now)
    return "quota" if any(w["status"] == "rejected" for w in windows) else reason


def _failures(agent, now):
    if not os.path.isfile(bridge.USAGE_DB):
        return None, None
    scope = quota_state.storage_scope(agent)
    with bridge.open_db() as db:
        tables = {row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE name IN ('provider_health', 'availability')")}
        failures = []
        if "provider_health" in tables:
            failures.extend(db.execute("SELECT reason, observed FROM provider_health WHERE agent=?", (scope,)))
        if "availability" in tables:
            failures.extend(db.execute("SELECT reason, observed FROM availability WHERE agent=?", (scope,)))
    recent = {reason for reason, seen in failures if seen <= now < seen + FRESH_SECONDS}
    recent_reason = next((reason for reason in ("billing", "auth", "network", "rate_limit", "unrecognized_limit", "cli")
                          if reason in recent), None)
    native = {reason for reason, _ in failures if reason in NATIVE_DENIALS}
    native_reason = next((reason.removeprefix("native_") for reason in NATIVE_DENIALS if reason in native), None)
    return recent_reason, native_reason


def _applies(agent, scope, model):
    if not scope or not model:
        return True
    requested = model.lower()
    if agent == "claude":
        family = re.search(r"(?:^|-)\b(opus|sonnet|haiku)(?:$|[-\[])", requested)
        if scope in ("opus", "sonnet"):
            return family is None or family[1] == scope
    return requested == scope.lower()


def _windows(agent, model, now, rows):
    applicable = [row for row in rows if _applies(agent, row.get("model"), model)]
    if any(row["window"].startswith("billing") and row["status"] == "rejected" for row in applicable):
        return "billing", None, None, False
    rejected = [row for row in applicable if row["status"] == "rejected"]
    # An allowed status with a full counter is contradictory. It is not a refusal,
    # so it stops applying at its reset, but it cannot authorize a call before then.
    full = [row for row in applicable if _saturated(row, now)]
    retry = None
    if (rejected or full) and (agent == "codex" or not rejected) and all(
            row.get("reset") and row["observed"] <= now for row in rejected + full):
        retry = max(row["reset"] for row in rejected + full)
        if retry <= now:
            retry = None
    fresh = [row for row in applicable if _fresh(row, now)]
    used = max((row["used"] for row in fresh if row.get("used") is not None), default=None)
    warning = any(row["status"] == "allowed_warning" for row in fresh)
    reason = "quota" if rejected or full else "ready"
    if rejected and not full and all(row["window"] == "unrecognized" for row in rejected):
        reason = "unrecognized_limit"
    return reason, retry, used, warning


def _saturated(row, now):
    return (row["status"] != "rejected" and (row.get("used") or 0) >= 100
            and (row.get("reset") is None or now < row["reset"]))


def _needs_confirmation(row, now):
    """Refusals which no later local signal is guaranteed to lift."""
    if row["window"].startswith("billing"):
        return False
    if row["status"] == "rejected":
        return row.get("reset") is None or row["reset"] <= now
    return row.get("reset") is None and _saturated(row, now)


def unverified(agent, now=None):
    """Name Claude windows that need an operator check. Codex has a native reading."""
    now = time.time() if now is None else now
    if agent != "claude":
        return []
    rows = [row for row in quota_state.read(agent) if _needs_confirmation(row, now)]
    return sorted(agent + ":" + row["window"] for row in rows)


def confirm(target, now=None):
    """Lift one refusal after the operator checked the account. Never launch a provider."""
    now = time.time() if now is None else now
    agent, _, window = target.partition(":")
    if agent != "claude" or not window:
        raise ValueError("Expected claude:WINDOW, as listed by --status")
    rows = [row for row in quota_state.read(agent) if row["window"] == window]
    ready = [row for row in rows if _needs_confirmation(row, now)]
    if not ready:
        raise ValueError("This window is not awaiting confirmation: unknown, billing or reset still ahead")
    if not quota_state.forget(agent, ready):
        raise ValueError("Quota evidence changed; check it again")
    return unverified(agent, now)


def _fresh(row, now):
    return (row["observed"] <= now < row["observed"] + FRESH_SECONDS
            and (row.get("reset") is None or now < row["reset"]))


def _awaits_reading(rows, now):
    """A refusal with no future reset can only be settled by another account reading."""
    return any(row["status"] == "rejected" and not row["window"].startswith("billing")
               and (row.get("reset") is None or row["reset"] <= now) for row in rows)


def _next_reading(agent, reason, rows, now):
    """Date the next Codex reading when the last one is too recent to repeat."""
    if agent == "codex" and (reason == "unverified" or (
            reason in ("quota", "unrecognized_limit") and _awaits_reading(rows, now))):
        return max(now + 1, (quota_state.claimed(agent) or now) + RESET_PROBE_SECONDS)


def _probe(agent, now):
    recent, native = _failures(agent, now)
    if recent:
        return recent, []
    reason = preflight(agent)
    if reason != "ready":
        record(agent, reason, now=now)
        return reason, []
    rows = quota_state.read(agent)
    if agent == "codex":
        elapsed = _awaits_reading(rows, now)
        retry_soon = elapsed or native == "unverified"
        if quota_state.claim(agent, now, RESET_PROBE_SECONDS if retry_soon else FRESH_SECONDS):
            try:
                account, observations, verified = quota_sources.read_codex()
            except RuntimeError as error:
                if getattr(error, "reason", None) in ("auth", "billing"):
                    record(agent, "native_" + error.reason, now=now)
                    return error.reason, []
                # Without a reading, included usage and paid credits are indistinguishable.
                record(agent, "native_unverified", now=now)
                _, native = _failures(agent, now)
            else:
                quota_state.save(agent, observations, account, snapshot_started=now, verified_groups=verified)
                rows = quota_state.read(agent)
                if native:
                    record(agent, "native_ready", now=now)
                    _, native = _failures(agent, now)
    return native or "ready", rows


def check(agent, model=None):
    """Check readiness for one call. A Codex account reading older than FRESH_SECONDS is renewed."""
    technical, rows = _probe(agent, time.time())
    if technical != "ready":
        return technical, None
    reason, retry, _, _ = _windows(agent, model, time.time(), rows)
    return reason, retry


def _local_time(timestamp):
    if timestamp is None:
        return None
    try:
        return datetime.fromtimestamp(timestamp, tz=timezone.utc).astimezone().isoformat(timespec="seconds")
    except (OSError, OverflowError, TypeError, ValueError):
        return None


def status(now=None):
    """Show current shared quota evidence without launching a provider."""
    now = time.time() if now is None else now
    report = {agent: {"state": "UNKNOWN", "windows": []} for agent in AGENTS}
    fields = ("group", "window", "model", "minutes", "status", "used", "source")
    for row in quota_state.read():
        entry = report[row["agent"]]
        fresh = _fresh(row, now)
        detail = {key: row.get(key) for key in fields}
        detail.update(remaining=None if detail["used"] is None else 100 - detail["used"],
                      reset_at=_local_time(row.get("reset")), observed_at=_local_time(row["observed"]),
                      freshness="FRESH" if fresh else "STALE",
                      needs_confirmation=row["agent"] == "claude" and _needs_confirmation(row, now))
        entry["windows"].append(detail)
        if fresh and detail["status"] != "unknown":
            entry["state"] = "FRESH"
        elif not fresh and entry["state"] == "UNKNOWN":
            entry["state"] = "STALE"
    return report


def choose(root, task_id, independent=False, now=None, authors=(), unable=()):
    """Pick a safe pair or rescue route using shared evidence and approved models.

    unable lists the agents that lack a required capability in the current checkout.
    """
    probe_at = time.time() if now is None else now
    with bridge.developer_lock(root):
        previous = bridge.progress(task_id).get("roles", {})
    health = {agent: _probe(agent, probe_at) for agent in AGENTS}
    now = time.time() if now is None else now
    by_role = {}
    for agent, (technical, rows) in health.items():
        if agent in unable:
            by_role.update({(agent, mode): ("capability", None, None, False) for mode in ("implement", "research")})
            continue
        for mode in ("implement", "research"):
            model = bridge.agent_model(agent, mode=mode)
            reason, retry, used, warning = (_windows(agent, model, now, rows) if technical == "ready"
                                            else (technical, None, None, False))
            by_role[agent, mode] = reason, retry or _next_reading(agent, reason, rows, now), used, warning
    workers = [a for a in AGENTS if by_role[a, "implement"][0] == "ready"]
    reviewers = [a for a in AGENTS if by_role[a, "research"][0] == "ready"]
    # Once a provider has written part of an independent lot, only it can continue:
    # a second author would leave nobody to review the change.
    def allowed(a, b):
        return a != b and (not independent or not authors or (a in authors and b not in authors))
    pairs = [a for a in workers if any(allowed(a, b) for b in reviewers)]
    rescue = [a for a in workers if a in reviewers]
    lead = worker = None
    last_worker = previous.get("worker") or previous.get("last_worker")
    route_reason = "no_eligible_combination"
    if pairs:
        worker = last_worker
        if worker not in pairs:
            worker = "claude" if "claude" in pairs else pairs[0]
        route_reason = "continuity" if worker == last_worker else "eligible_pair"
        for other in pairs:
            _, _, used, warning = by_role[worker, "implement"]
            _, _, alternative, other_warning = by_role[other, "implement"]
            if ((warning and not other_warning) or (warning == other_warning
                    and used is not None and alternative is not None
                    and used - alternative >= CONTINUITY_MARGIN)):
                worker, route_reason = other, "quota_headroom"
        lead = next(a for a in reviewers if allowed(worker, a))
        mode = "pair"
    elif rescue and not independent:
        lead = worker = rescue[0]
        mode, route_reason = "rescue", "single_eligible_provider"
    else:
        mode = "blocked"
    # A route can only resume after all required roles are eligible. An
    # unknown or ineligible member of a route prevents a reliable deadline.
    routes = [[(a, "implement"), (b, "research")] for a in AGENTS for b in AGENTS
              if not independent or allowed(a, b)]
    wake = []
    for route in routes:
        pending = [by_role[role] for role in route if by_role[role][0] != "ready"]
        if pending and all(signal[1] for signal in pending):
            wake.append(max(signal[1] for signal in pending))
    switches = previous.get("switches", 0) + int(bool(last_worker and worker and worker != last_worker))
    roles = dict(lead=lead, worker=worker, last_worker=worker or last_worker, switches=switches,
                 mode=mode, reason=route_reason,
                 availability={a: by_role[a, "research"][0] for a in AGENTS},
                 implementation_availability={a: by_role[a, "implement"][0] for a in AGENTS},
                 cross_review_available=bool(pairs), retry_at=min(wake, default=None) if mode == "blocked" else None,
                 retry_by_agent={a: by_role[a, "research"][1] for a in AGENTS})
    bridge.progress(task_id, roles=roles)
    return roles
