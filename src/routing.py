"""Subscription-only routing for the local controller, using independent quota and technical signals."""
from datetime import datetime, timezone
import json
import math
import os
import re
import time
import subprocess

from . import agent_orchestrator as bridge
from . import metrics, quota_sources, quota_state

AGENTS = ("codex", "claude")
FRESH_SECONDS = 300
RESET_PROBE_SECONDS = 30
# Ignore small differences in point-in-time measurements when keeping a session.
CONTINUITY_MARGIN = 10
# Points of a reported window that development must leave for the audit.
AUDIT_RESERVE = 5
# A model that the account or the CLI refused is tried again after this time.
MODEL_RECHECK_SECONDS = 86400
TECHNICAL = ("auth", "network", "cli", "billing", "rate_limit", "unrecognized_limit")
NATIVE_DENIALS = ("native_billing", "native_auth", "native_billing_unverified", "native_unverified", "native_pending")
UNPROVEN = ("billing_unverified", "unverified")
PENDING_SECONDS = 10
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
MODEL_TEXT = re.compile(r"issue with the selected model|model_not_found"
                        r"|model\b[^.\n]{0,60}(?:not found|does not exist|not supported|not available|unsupported)"
                        r"|(?:unsupported|invalid|unknown)[^.\n]{0,30}(?:model|effort)\b")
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
        with metrics.span("login"):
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
            if reason in NATIVE_DENIALS:
                db.execute("DELETE FROM provider_health WHERE agent=? AND reason='native_pending'", (scope,))
            db.execute("""INSERT INTO provider_health VALUES(?,?,?)
                ON CONFLICT(agent,reason) DO UPDATE SET observed=excluded.observed
                WHERE excluded.observed>provider_health.observed""", (scope, reason, now))


def _rejection(observed, reset=None, window="unscoped"):
    return dict(group="subscription", window=window, minutes=None, status="rejected",
                used=None, reset=reset, model=None, observed=observed, source="execution")


def observe(agent, code, output, events=None, started=None, model=None, substituted=False):
    now = time.time()
    # Without a date in the event, a permission counts from the start of the call and a
    # refusal from its end. If another stream overlapped, the refusal therefore wins.
    seen = now if started is None else started
    events = bridge.json_events(output) if events is None else events
    windows = [dict(row, observed=now) if row["status"] == "rejected" and row["observed"] == seen else row
               for row in quota_sources.latest(quota_sources.events(agent, events, seen))]
    if agent == "claude" and quota_sources.paid(events):
        quota_state.save(agent, windows, snapshot_started=started)
        record(agent, "billing", now=now)
        return "billing"
    errors = provider_errors(output, events) if code else ""
    if model and (substituted or MODEL_TEXT.search(errors.lower())):
        # Only this model is refused or replaced. The other approved choices stay usable.
        quota_state.save(agent, [*windows, dict(_rejection(now, window="model:" + model), group="model", model=model)],
                         snapshot_started=started)
        return "model"
    reason = classify(errors) if code else None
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


def usable(agent, options, rows=None, now=None):
    """The first approved choice with no known refusal, else the preferred one with its reason."""
    if agent not in AGENTS or len(options) == 1:
        return options[0]
    rows = quota_state.read(agent) if rows is None else rows
    now = time.time() if now is None else now
    return next((option for option in options if _windows(agent, option[0], now, rows)[0] == "ready"), options[0])


def _windows(agent, model, now, rows):
    absent = [row["observed"] + MODEL_RECHECK_SECONDS for row in rows if row["group"] == "model" and row["model"] == model]
    if absent and now < max(absent):
        return "model", max(absent), None, False
    rows = [row for row in rows if row["group"] != "model"]
    applicable = [row for row in rows if _applies(agent, row.get("model"), model)]
    if any(row["window"].startswith("billing") and row["status"] == "rejected" for row in applicable):
        return "billing", None, None, False
    rejected = [row for row in applicable if row["status"] == "rejected"]
    # An allowed status with a full counter is contradictory: it cannot authorize a call.
    # Its reset alone proves nothing for Claude, which has no reading that could confirm it.
    full = [row for row in applicable if _saturated(row)]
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


def _saturated(row):
    return row["status"] != "rejected" and (row.get("used") or 0) >= 100


def _needs_confirmation(row, now):
    """Refusals which no later local signal is guaranteed to lift."""
    return (not row["window"].startswith("billing") and (row["status"] == "rejected" or _saturated(row))
            and (row.get("reset") is None or row["reset"] <= now))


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
    return any(row["status"] == "rejected" and not row["window"].startswith("billing") and row["group"] != "model"
               and (row.get("reset") is None or row["reset"] <= now) for row in rows)


def _next_reading(agent, reason, rows, now):
    """Date the next Codex reading when the last one is too recent to repeat."""
    if agent == "codex" and (reason in UNPROVEN or (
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
        _read_account(now, RESET_PROBE_SECONDS if (
            native in (*UNPROVEN, "pending") or _awaits_reading(rows, now)) else FRESH_SECONDS)
        native = _reading_result(now)
        rows = quota_state.read(agent)
    return native or "ready", [] if native in ("auth", "billing") else rows


def _reading_result(now):
    """Wait briefly for a reading started by another process. An unfinished one authorizes nothing."""
    while (native := _failures("codex", now)[1]) == "pending" and 0 <= time.time() - now < PENDING_SECONDS:
        time.sleep(0.2)
    return "unverified" if native == "pending" else native


def _read_account(now, interval):
    """Read the Codex account without generation, unless a reading younger than interval exists."""
    if not quota_state.claim("codex", now, interval):
        return False
    try:
        account, observations, verified = quota_sources.read_codex()
    except RuntimeError as error:
        # Without a reading, included usage and paid credits are indistinguishable.
        reason = getattr(error, "reason", None)
        record("codex", "native_" + (reason if reason in ("auth", "billing") else "unverified"), now=now)
    else:
        quota_state.save("codex", observations, account, snapshot_started=now, verified_groups=verified)
        record("codex", "native_ready" if states_credits(observations) else "native_billing_unverified", now=now)
    return True


def states_credits(rows):
    """Counters alone do not tell whether Codex can spend a credit balance. Only an explicit answer does."""
    return any(row["window"] == "billing-credits" for row in rows)


def snapshot(agent):
    return [row for row in quota_state.read(agent) if row["used"] is not None] if agent in AGENTS else []


def measure(agent):
    """Date the counters after a call. The next routing reuses this Codex reading instead of its own."""
    if agent == "codex" and os.path.isfile(bridge.USAGE_DB) and quota_state.claimed(agent) is not None:
        _read_account(time.time(), RESET_PROBE_SECONDS)
    return snapshot(agent)


def consumption(before, after, started):
    """Compare each window around a call. A change is known only between two fresh readings of one period.

    Other sessions of the same account can contribute to it.
    """
    earlier = {(row["group"], row["window"]): row for row in before}
    result = []
    for row in after:
        old = earlier.get((row["group"], row["window"]))
        known = (old and row["observed"] >= started and row["observed"] > old["observed"]
                 and started - old["observed"] <= FRESH_SECONDS
                 and abs((old["reset"] or 0) - (row["reset"] or 0)) <= 120)
        result.append(dict(window=row["window"], model=row["model"], before=old and old["used"], after=row["used"],
                           before_at=old and old["observed"], after_at=row["observed"], reset=row["reset"],
                           change=round(row["used"] - old["used"], 2) if known else None))
    return result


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


def _keeps_reserve(agent, model, now, rows):
    """An unknown counter cannot prove a shortage, so it does not block."""
    tight = [row.get("reset") for row in rows if _fresh(row, now) and _applies(agent, row.get("model"), model)
             and (row.get("used") or 0) > 100 - AUDIT_RESERVE]
    return not tight, max(tight) if tight and all(tight) else None


def choose(root, task_id, independent=False, now=None, authors=(), unable=(), profile=None, phases=None, audit=None):
    """Pick a safe pair or rescue route using shared evidence and approved models.

    unable lists the agents that lack a required capability in the current checkout.
    phases names the work of each mode. audit names the audit phase that must follow this work:
    its own model must then be usable, with a margin, before anything is written.
    """
    phases = phases or {}
    models = {}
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
            model, effort = usable(agent, bridge.model_options(agent, profile, mode, phases.get(mode)), rows, now)
            models[agent + " " + mode] = " ".join(filter(None, (model or "CLI default", effort)))
            reason, retry, used, warning = (_windows(agent, model, now, rows) if technical == "ready"
                                            else (technical, None, None, False))
            if audit and mode == "research" and reason == "ready":
                model, effort = usable(agent, bridge.model_options(agent, profile, mode, audit), rows, now)
                models[agent + " audit"] = " ".join(filter(None, (model or "CLI default", effort)))
                reason, retry, _, _ = _windows(agent, model, now, rows)
                enough, reset = _keeps_reserve(agent, model, now, rows)
                if reason == "ready" and not enough:
                    reason, retry = "audit_reserve", reset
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
                 mode=mode, reason=route_reason, models=models, phases=phases,
                 availability={a: by_role[a, "research"][0] for a in AGENTS},
                 implementation_availability={a: by_role[a, "implement"][0] for a in AGENTS},
                 cross_review_available=bool(pairs), retry_at=min(wake, default=None) if mode == "blocked" else None,
                 retry_by_agent={a: by_role[a, "research"][1] for a in AGENTS})
    bridge.progress(task_id, roles=roles)
    return roles
