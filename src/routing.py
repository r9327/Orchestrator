"""Subscription-only routing for the local controller, using independent quota and technical signals."""
import contextlib
from datetime import datetime, timezone
import hashlib
import json
import math
import os
import re
import sqlite3
import subprocess
import threading
import time
from typing import NamedTuple

from . import cli_events, metrics, process, quota_sources, quota_state, settings

AGENTS = ("codex", "claude")
FRESH_SECONDS = 300
RESET_PROBE_SECONDS = 30
# A refusal that gives no usable date is tested again by one call at most in this time.
RETRY_SECONDS = 3600
# Ignore small differences in point-in-time measurements when keeping a session.
CONTINUITY_MARGIN = 10
# Points of a reported window that development must leave for the audit.
AUDIT_RESERVE = 5
# A model that the account or the CLI refused is tried again after this time.
MODEL_RECHECK_SECONDS = 86400
TECHNICAL = ("auth", "network", "cli", "billing", "rate_limit", "unrecognized_limit")
NATIVE_DENIALS = ("native_billing", "native_auth", "native_billing_unverified", "native_unverified", "native_pending")
UNPROVEN = ("billing_unverified", "unverified")
DATED = (*quota_sources.CLAUDE_WINDOWS, "restriction", "unscoped")  # Windows whose reset can be trusted.
UNDATED = ("rate_limit", "unrecognized_limit")  # Limits that a text names without any date.
PENDING_SECONDS = 10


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
    folder = settings.profile_folder(agent)
    try:
        return [(path, stat.st_size, max(stat.st_mtime, stat.st_ctime)) for path in (
            binary, os.path.join(folder, "auth.json" if agent == "codex" else ".credentials.json")) for stat in [os.stat(path)]]
    except OSError:
        return None


def _bind_account(agent, answer, files, known, started):
    """Keep the evidence of each account apart. Codex names its account only when its limits are read again."""
    if agent == "claude":
        if isinstance(answer.get("email"), str):
            quota_state.identify(agent, hashlib.sha256(json.dumps(
                [agent, answer.get("orgId"), answer["email"]]).encode()).hexdigest(), started)
        return
    last = quota_state.claimed(agent)
    # Without a readable login file, only a recent reading can be trusted.
    if last is not None and (known and files != known or (files[1][2] > last if files else last + RESET_PROBE_SECONDS < started)):
        quota_state.unbind(agent)


def preflight(agent):
    """Check billing at every call, and ask the CLI again only when its login may have changed."""
    if agent not in AGENTS or any(os.environ.get(k) for k in settings.BILLING
                                  if k.startswith(("ANTHROPIC", "CLAUDE")) == (agent == "claude")):
        return "billing"
    args = ["login", "status"] if agent == "codex" else ["auth", "status", "--json"]
    try:
        binary = settings.agent_binary(agent)
        files = _login_files(agent, binary)
        known, until = _LOGINS.pop(agent, (None, 0))
        if files and files == known and time.monotonic() < until:
            _LOGINS[agent] = known, until
            return "ready"
        started = time.time()
        with metrics.span("login"):
            code, output, _ = process.run_local([binary, *args], None, 10, env=settings.clean_environment())
        if code:
            reason = classify(output)
            return reason if reason != "cli" else "auth"
        data = {}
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
        _bind_account(agent, data, files, known, started)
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


def record(agent, reason, reset=None, now=None, claim=None):
    """Save what stops this agent, or that it answers. claim: only if this account reading is still the expected one."""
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
    quota_state.save_health(agent, reason, now, claim)


def _rejection(observed, reset=None, window="unscoped"):
    return dict(group="subscription", window=window, minutes=None, status="rejected",
                used=None, reset=reset, model=None, observed=observed, source="execution")


def observe(agent, code, output, events=None, started=None, model=None, substituted=False):
    now = time.time()
    # Without a date in the event, a permission counts from the start of the call and a
    # refusal from its end. If another stream overlapped, the refusal therefore wins.
    seen = now if started is None else started
    events = cli_events.json_events(output) if events is None else events
    windows: list[dict] = [dict(row, observed=now) if row["status"] == "rejected" and row["observed"] == seen else row
               for row in quota_sources.latest(quota_sources.events(agent, events, seen))]
    if quota_sources.paid(agent, events):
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
    # No reading tells that Claude stopped asking for a payment: this lasts until the next launch.
    unpaid = [_rejection(now, window="billing")] if agent == "claude" and reason == "billing" else []
    if windows or unpaid:
        quota_state.save(agent, windows + unpaid, snapshot_started=started)
    if not code or reason not in ("quota", "billing", *UNDATED) and any(w["status"].startswith("allowed") for w in windows):
        _lift(agent, model, seen)
    if reason in TECHNICAL and not (reason in ("cli", "unrecognized_limit")
                                    and any(w["status"] == "rejected" for w in windows)):
        record(agent, reason, now=now)
    return "quota" if any(w["status"] == "rejected" for w in windows) else reason


def _failures(agent, now):
    failures = quota_state.health(agent)
    recent = {reason for reason, seen in failures if (
        not _due(seen, now) if reason in UNDATED else seen <= now < seen + FRESH_SECONDS)}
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
    return next((option for option in options if judge_windows(agent, option[0], now, rows).reason == "ready"), options[0])


class Signal(NamedTuple):
    """Why one agent can or cannot take one role, when it can be asked again, and how much of its quota is used."""
    reason: str
    retry: float | None = None
    used: float | None = None
    warning: bool = False


def judge_windows(agent, model, now, rows):
    """Read what the windows of this account say about one model."""
    absent = [row["observed"] + MODEL_RECHECK_SECONDS for row in rows if row["group"] == "model" and row["model"] == model]
    if absent and now < max(absent):
        return Signal("model", max(absent))
    rows = [row for row in rows if row["group"] != "model"]
    applicable = [row for row in rows if _applies(agent, row.get("model"), model)]
    if any(row["window"].startswith("billing") and row["status"] == "rejected" for row in applicable):
        return Signal("billing")
    if agent == "claude":  # Codex has a reading that settles its windows. Here, the next call tells.
        applicable = [row for row in applicable if not _refused(row) or _blocks(row, now)]
    rejected = [row for row in applicable if row["status"] == "rejected"]
    # An allowed status with a full counter is contradictory: it cannot authorize a call.
    full = [row for row in applicable if _saturated(row)]
    retry = None
    if (rejected or full) and agent == "claude":
        retry = max(map(_next_call, rejected + full))
    elif (rejected or full) and all(row["observed"] <= now < (row.get("reset") or 0) for row in rejected + full):
        retry = max(row["reset"] for row in rejected + full)
    fresh = [row for row in applicable if _fresh(row, now)]
    used = max((row["used"] for row in fresh if row.get("used") is not None), default=None)
    warning = any(row["status"] == "allowed_warning" for row in fresh)
    reason = "quota" if rejected or full else "ready"
    if rejected and not full and all(row["window"] == "unrecognized" for row in rejected):
        reason = "unrecognized_limit"
    return Signal(reason, retry, used, warning)


def _saturated(row):
    return row["status"] != "rejected" and (row.get("used") or 0) >= 100


def _refused(row):
    return row["status"] == "rejected" or _saturated(row)


def _dated(row):
    """Whether the reset of this window tells when to call again.

    One that was past when the refusal came tells nothing, nor does the one of a kind of window that nobody knows.
    """
    return bool(row.get("reset")) and row["observed"] < row["reset"] and row["window"] in DATED


def _due(seen, now):
    """The clock can have been corrected backwards: a refusal dated far ahead must not block for that long."""
    return abs(now - seen) >= RETRY_SECONDS


def _next_call(row):
    return row["reset"] + RESET_PROBE_SECONDS if _dated(row) else row["observed"] + RETRY_SECONDS


def _blocks(row, now):
    return now < _next_call(row) if _dated(row) else not _due(row["observed"], now)


def _undated(agent, model) -> tuple[list[dict], list[tuple[str, float]]]:
    """The refusals of this model that only another call can lift: the windows of Claude, and the limits read in a text."""
    rows = [row for row in quota_state.read(agent) if agent == "claude" and _refused(row) and not _dated(row)
            and row["group"] != "model" and not row["window"].startswith("billing") and _applies(agent, row["model"], model)]
    return rows, [(reason, seen) for reason, seen in quota_state.health(agent) if reason in UNDATED]


def take_turn(agent, model=None, now=None):
    """Reserve the only call that tests refusals without a date. None: nothing to test. False: it is not our turn.

    The reservation dates the refusal again. A program killed during its test is thus followed by a normal wait.
    """
    now = time.time() if now is None else now
    rows, limits = _undated(agent, model)
    if not rows and not limits:
        return None
    return all(_due(seen, now) for seen in (*(row["observed"] for row in rows), *(seen for _, seen in limits))) and (
        quota_state.renew(agent, rows, limits, now))


@contextlib.contextmanager
def hold_turn(agent, model=None):
    """Keep the reservation of take_turn while its call runs: a call can last longer than the interval between two tests."""
    over, last, dates = threading.Event(), None, {}

    def date(restore=False):
        nonlocal last
        with contextlib.suppress(sqlite3.Error, OSError):  # The next beat comes long before the end of the reservation.
            rows, limits = _undated(agent, model)
            for item in (*rows, *limits):
                seen, key = (item["observed"], (item["group"], item["window"])) if isinstance(item, dict) else (item[1], item[0])
                if seen != last:
                    dates[key] = seen  # The reservation itself, or a refusal that another call met meanwhile.
                if restore:
                    quota_state.renew(agent, *(([item], []) if isinstance(item, dict) else ([], [item])), dates.get(key, seen))
            now = time.time()
            if not restore and quota_state.renew(agent, rows, limits, now):
                last = now

    def beat():
        while not over.wait(RETRY_SECONDS / 60):  # Often: after a sleep of the computer, the reservation looks old until the next beat.
            date()
    thread = threading.Thread(target=beat, daemon=True)
    thread.start()
    try:
        yield
    finally:
        over.set()
        thread.join()
        date(restore=True)  # An accepted call lifts only the refusals older than itself.


def _lift(agent, model, started):
    """A call that started after a refusal was accepted: this refusal is over."""
    rows, limits = _undated(agent, model)
    quota_state.forget(agent, [row for row in rows if row["observed"] <= started])
    if any(seen <= started for _, seen in limits):
        record(agent, "ready", now=started)


def forget_billing():
    """A new launch checks the payment settings again: nothing else could tell that they were corrected.

    A provider that still reports a paid usage is stopped again, at its first event or at the next Codex reading.
    """
    for agent in AGENTS:
        quota_state.forget_billing(agent)


def _fresh(row, now):
    return (row["observed"] <= now < row["observed"] + FRESH_SECONDS
            and (row.get("reset") is None or now < row["reset"]))


def _awaits_reading(rows, now):
    """A refusal with no future reset can only be settled by another account reading."""
    return any(row["status"] == "rejected" and not row["window"].startswith("billing") and row["group"] != "model"
               and (row.get("reset") is None or row["reset"] <= now) for row in rows)


def _next_try(agent, reason, rows, now):
    """Date the next try: after a limit without a date, or when the last Codex reading is too recent to repeat."""
    if reason in UNDATED:
        seen = dict(quota_state.health(agent)).get(reason)
        if seen is not None and not _due(seen, now):
            return seen + RETRY_SECONDS
    if agent == "codex" and (reason in UNPROVEN or (
            reason in ("quota", "unrecognized_limit") and _awaits_reading(rows, now))):
        return max(now + 1, (quota_state.claimed(agent) or now) + RESET_PROBE_SECONDS)


def _probe(agent, now):
    # Claude names its account at login, and a failure of another account says nothing about it.
    reason = preflight(agent) if agent == "claude" else None
    recent, native = _failures(agent, now)
    if recent and reason in (None, "ready"):
        return recent, []
    reason = reason or preflight(agent)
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
        return
    started = time.time()  # Not now, which is older than the login that was just checked.
    try:
        account, observations, verified = quota_sources.read_codex()
    except RuntimeError as error:
        # Without a reading, included usage and paid credits are indistinguishable.
        reason = getattr(error, "reason", None)
        record("codex", "native_" + (reason if reason in ("auth", "billing") else "unverified"), now=now, claim=now)
    else:
        quota_state.save("codex", observations, account, snapshot_started=started, verified_groups=verified)
        # Without its name, nothing ties this answer to the account that will work.
        record("codex", "native_billing_unverified" if not states_credits(observations) else
               "native_ready" if account else "native_unverified", now=now, claim=now)


def states_credits(rows):
    """Counters alone do not tell whether Codex can spend a credit balance. Only an explicit answer does."""
    return any(row["window"] == "billing-credits" for row in rows)


def snapshot(agent):
    return [row for row in quota_state.read(agent) if row["used"] is not None] if agent in AGENTS else []


def measure(agent):
    """Date the counters after a call. The next routing reuses this Codex reading instead of its own."""
    if agent == "codex" and quota_state.claimed(agent) is not None:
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
        result.append(dict(group=row["group"], window=row["window"], model=row["model"], before=old and old["used"], after=row["used"],
                           before_at=old and old["observed"], after_at=row["observed"], reset=row["reset"],
                           change=round(row["used"] - old["used"], 2) if old and known else None))
    return result


def check(agent, model=None):
    """Check readiness for one call. A Codex account reading older than FRESH_SECONDS is renewed."""
    technical, rows = _probe(agent, time.time())
    if technical != "ready":
        return technical, None
    return judge_windows(agent, model, time.time(), rows)[:2]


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
        detail: dict = {key: row.get(key) for key in fields}
        detail.update(remaining=None if detail["used"] is None else 100 - detail["used"],
                      reset_at=_local_time(row.get("reset")), observed_at=_local_time(row["observed"]),
                      freshness="FRESH" if fresh else "STALE",
                      retry_at=_local_time(_next_call(row)) if (
                          row["agent"] == "claude" and _refused(row) and not row["window"].startswith("billing")
                          and row["group"] != "model" and _blocks(row, now)) else None)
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


def _signals(health, now, unable, profile, phases, audit):
    """What each agent answers for each mode, and the models that would be used."""
    signals, models = {}, {}
    for agent, (technical, rows) in health.items():
        def ask(mode, phase, label):
            model, effort = usable(agent, settings.model_options(agent, profile, mode, phase), rows, now)
            models[agent + " " + label] = " ".join(filter(None, (model or "CLI default", effort)))
            return model, judge_windows(agent, model, now, rows)
        for mode in ("implement", "research"):
            if agent in unable:
                signals[agent, mode] = Signal("capability")
                continue
            _, signal = ask(mode, phases.get(mode), mode)
            if technical != "ready":
                signal = Signal(technical)
            elif audit and mode == "research" and signal.reason == "ready":
                model, signal = ask(mode, audit, "audit")
                enough, reset = _keeps_reserve(agent, model, now, rows)
                if signal.reason == "ready" and not enough:
                    signal = Signal("audit_reserve", reset)
            signals[agent, mode] = signal._replace(retry=signal.retry or _next_try(agent, signal.reason, rows, now))
    return signals, models


def choose(last_worker=None, now=None, authors=(), unable=(), profile=None, phases=None, audit=None, reviewing=False):
    """Pick a developer and the other provider to review it, using shared evidence and approved models.

    last_worker keeps its place unless the other one has clearly more quota left.
    authors already wrote a part of the delivery. Only one of them can continue: a second author
    would leave nobody to review the change.
    unable lists the agents that lack a required capability in the current checkout.
    phases names the work of each mode. audit names the audit phase that must follow this work:
    its own model must then be usable, with a margin, before anything is written.
    reviewing: the work is written, so only the reviewer must be ready.
    """
    phases = phases or {}
    health = {agent: _probe(agent, time.time() if now is None else now) for agent in AGENTS}
    now = time.time() if now is None else now
    signals, models = _signals(health, now, unable, profile, phases, audit)
    # For each allowed pair, the signals that must be ready.
    routes = {(a, b): [signals[b, "research"]] + ([] if reviewing else [signals[a, "implement"]])
              for a in AGENTS for b in AGENTS if a != b and (not authors or a in authors and b not in authors)}
    ready = dict(pair for pair, needed in routes.items() if all(signal.reason == "ready" for signal in needed))
    worker, reason, retry_at = None, "no_eligible_combination", None
    if ready:
        worker = last_worker if last_worker in ready else min(ready, key=lambda agent: agent != "claude")
        reason = "continuity" if worker == last_worker else "eligible_pair"
        for other in ready:
            mine, its = signals[worker, "implement"], signals[other, "implement"]
            if mine.warning and not its.warning or mine.warning == its.warning and (
                    None not in (mine.used, its.used) and mine.used - its.used >= CONTINUITY_MARGIN):
                worker, reason = other, "quota_headroom"
    else:
        # A route resumes once all its signals are ready. One without a date prevents a reliable deadline.
        waits = [[signal.retry for signal in needed if signal.reason != "ready"] for needed in routes.values()]
        retry_at = min((max(dates) for dates in waits if all(dates)), default=None)
    return dict(lead=ready[worker] if worker else None, worker=worker, last_worker=worker or last_worker, mode="pair" if ready else "blocked",
                reason=reason, models=models, phases=phases, retry_at=retry_at,
                availability={agent: signals[agent, "research"].reason for agent in AGENTS})
