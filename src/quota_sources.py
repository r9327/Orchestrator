"""Decode the local CLI quota protocols without starting a model turn."""
from datetime import datetime
import hashlib
import json
import queue
import re
import subprocess
import threading
import time

from . import metrics, process, settings


READ_TIMEOUT = 10
MAX_LINE = 1024 * 1024
IDENTIFIER = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,95}")
CLAUDE_WINDOWS = {
    "five_hour": (300, None),
    "seven_day": (10080, None),
    "seven_day_opus": (10080, "opus"),
    "seven_day_sonnet": (10080, "sonnet"),
}
STATUSES = ("allowed", "allowed_warning", "rejected")


class NativeReadError(RuntimeError):
    def __init__(self, message, reason=None, rpc_code=None):
        super().__init__(message)
        self.reason = reason
        self.rpc_code = rpc_code


def identifier(value):
    return value if isinstance(value, str) and IDENTIFIER.fullmatch(value) else None


def number(value, lower, upper):
    return value if type(value) in (float, int) and lower <= value <= upper else None


def epoch(value):
    # Both event contracts use epoch seconds. Reject unqualified milliseconds.
    return number(value, 1, 253402300799)


def quota_window(group, window, observed, source, status, *, used=None, reset=None, minutes=None, model=None):
    return dict(group=group, window=window, observed=observed, source=source, status=status,
                used=used, reset=reset, minutes=minutes, model=model)


def codex_bucket(group, bucket, observed, source, ordinary=False):
    # The Codex TUI identifies this Reserve meter by limitName. normalModelSlug
    # describes the presentation of the alias and does not determine applicability.
    model = "gpt-reserve" if group == "base_model_inference" and bucket.get("limitName") == "gpt-reserve" else None
    rows = []
    for window in ("primary", "secondary"):
        item = bucket.get(window)
        if not isinstance(item, dict):
            continue
        used = number(item.get("usedPercent"), 0, 100)
        reset = epoch(item.get("resetsAt"))
        minutes = number(item.get("windowDurationMins"), 1, 2**31 - 1)
        # A low counter alone cannot confirm recovered permission to use included quota.
        status = "allowed" if used is not None and ordinary else "unknown"
        if used == 100:
            status = "rejected"
        rows.append(quota_window(group, window, observed, source, status,
                                 used=used, reset=reset, minutes=minutes, model=model))
    reached = bucket.get("rateLimitReachedType")
    # An explicit rejection with no matching full counter has unknown scope within this bucket.
    if reached == "rate_limit_reached" and all(row["status"] != "rejected" for row in rows):
        rows.append(quota_window(group, "restriction", observed, source, "rejected", model=model))
    elif ordinary and "rateLimitReachedType" in bucket and reached is None:
        rows.extend(quota_window(group, window, observed, source, "allowed", model=model)
                    for window in ("restriction", "unrecognized"))
    spend = bucket.get("spendControlReached")
    paid = isinstance(reached, str) and any(word in reached for word in ("credit", "spend", "usage_limit"))
    if isinstance(reached, str) and reached != "rate_limit_reached" and not paid:
        # An unknown type is a refusal, but nothing shows that it concerns payment.
        rows.append(quota_window(group, "unrecognized", observed, source, "rejected", model=model))
    if spend is True or paid:
        rows.append(quota_window(group, "billing-spend", observed, source, "rejected"))
    elif spend is False:
        rows.append(quota_window(group, "billing-spend", observed, source, "allowed"))
    credits = bucket.get("credits")
    if isinstance(credits, dict):
        flags = (credits.get("hasCredits"), credits.get("unlimited"))
        if any(flag is True for flag in flags) or all(flag is False for flag in flags):
            # Codex can consume a credit balance automatically when included usage runs out.
            status = "rejected" if any(flag is True for flag in flags) else "allowed"
            rows.append(quota_window(group, "billing-credits", observed, source, status))
    return rows


def codex_snapshot(payload, observed):
    """The limitId map is authoritative when both views describe the same bucket."""
    source = "codex_account_read"
    buckets = {}
    legacy = payload.get("rateLimits")
    if isinstance(legacy, dict):
        buckets[identifier(legacy.get("limitId")) or "codex"] = legacy
    snapshots = payload.get("rateLimitsByLimitId")
    if isinstance(snapshots, dict):
        for key, bucket in snapshots.items():
            group = identifier(key)
            if group and isinstance(bucket, dict):
                buckets[group] = {**buckets.get(group, {}), **bucket}
    rows, verified = [], set()
    ordinary = payload.get("ordinaryUsageAllowed")
    for group, bucket in buckets.items():
        windows = codex_bucket(group, bucket, observed, source, ordinary=ordinary is True)
        rows.extend(windows)
        measured = {row["window"] for row in windows if row["used"] is not None}
        if ordinary is True and "primary" in measured and ("secondary" in measured or
                ("secondary" in bucket and bucket["secondary"] is None)):
            verified.add(group)

    if type(ordinary) is bool:
        # A negative account-wide verdict can inherit an exact recheck time only when
        # every window causing the regular quota refusal has a scheduled reset.
        blocks = [row for row in rows if row["status"] == "rejected"]
        resets = [row["reset"] for row in blocks]
        reset = max(resets) if not ordinary and resets and all(resets) else None
        rows.append(quota_window("subscription", "restriction", observed, source,
                                 "allowed" if ordinary else "rejected", reset=reset))
        if ordinary:
            verified.add("subscription")
    return rows, verified


def claude_event(info, observed):
    source = "claude_window"
    status = info.get("status")
    window = identifier(info.get("rateLimitType", info.get("rate_limit_type"))) or "restriction"
    if status not in STATUSES:
        if isinstance(status, str):
            window, status = "unrecognized", "rejected"
        else:
            status = "unknown"
    billing = info.get("overageEnabled", info.get("overage_enabled"))
    # One sign of a possible payment is enough, whatever the other fields say.
    if billing is True or info.get("isUsingOverage") is True or info.get("overageStatus", info.get("overage_status")) in (
            "allowed", "allowed_warning"):
        yield quota_window("subscription", "billing", observed, source, "rejected")
    elif billing is False:
        yield quota_window("subscription", "billing", observed, source, "allowed")
    if info.get("errorCode") == "credits_required":
        status = "rejected"
        if window == "overage":
            window = "restriction"
    if window == "overage":
        return
    # A rejection without a type is genuine, but an unscoped success cannot
    # clear it or refresh an earlier model- or window-specific observation.
    if window == "restriction" and status == "allowed":
        status = "unknown"
    # Recent versions give one counter per window beside the window that triggered the event.
    counters = info.get("unifiedWindows")
    counters = counters if isinstance(counters, dict) else {}
    for name, item in counters.items():
        if name != window and identifier(name) and isinstance(item, dict):
            yield from claude_event(dict(item, rateLimitType=name, unifiedWindows=None), observed)
    minutes, model = CLAUDE_WINDOWS.get(window, (None, None))
    own = counters.get(window)
    own = own if isinstance(own, dict) else {}
    used = number(info.get("utilization", own.get("utilization")), 0, 1)
    if own.get("status") == "rejected":
        status = "rejected"
    if status == "allowed" and used == 1:
        status = "unknown"
    reset = epoch(info.get("resetsAt", info.get("resets_at")))
    yield quota_window("subscription", window, observed, source, status,
                       used=used * 100 if used is not None else None, reset=reset, minutes=minutes, model=model)


def paid(agent, events_seen):
    """Whether this stream reports a paid usage, credits, or an account that allows them. Nothing may go on then."""
    if any(row["window"].startswith("billing") and row["status"] == "rejected" for row in events(agent, events_seen, 0)):
        return True
    keys = [event.get("apiKeySource") for event in events_seen if agent == "claude" and event.get("subtype") == "init"]
    return any(isinstance(source, str) and source not in ("none", "oauth") for source in keys)


def written_at(event, earliest):
    """Return the time the CLI wrote this event, when it states a plausible one."""
    try:
        seen = datetime.fromisoformat(event["written_at"]).timestamp()
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return earliest
    return seen if earliest <= seen <= time.time() else earliest


def latest(rows):
    """Keep the last explicit signal of each window, in the order of one stream.

    A paid usage signal is never lifted by a later event of the same stream.
    """
    kept = {}
    for row in rows:
        key = row["group"], row["window"]
        previous = kept.get(key)
        if previous and (row["status"] == "unknown" and previous["status"] != "unknown" or (
                row["window"].startswith("billing") and previous["status"] == "rejected")):
            continue
        kept[key] = row
    return list(kept.values())


def events(agent, decoded_events, observed):
    rows = []
    for event in decoded_events:
        kind = event.get("type")
        if agent == "claude" and kind == "rate_limit_event":
            info = event.get("rate_limit_info")
            if isinstance(info, dict):
                rows.extend(claude_event(info, written_at(event, observed)))
        elif agent == "codex" and event.get("method") == "account/rateLimits/updated":
            params = event.get("params")
            bucket = params.get("rateLimits") if isinstance(params, dict) else None
            if isinstance(bucket, dict):
                group = identifier(bucket.get("limitId")) or "codex"
                rows.extend(codex_bucket(group, bucket, observed, "codex_event"))
        elif agent == "codex" and kind in ("error", "turn.failed"):
            error = event.get("error")
            if isinstance(error, dict) and error.get("type") == "usage_limit_reached":
                rows.append(quota_window("subscription", "restriction", observed, "codex_event",
                                         "rejected", reset=epoch(error.get("resets_at"))))
    return rows


def read_packets(stream, inbox):
    """Only a bounded set of protocol replies from the local CLI enters the queue."""
    try:
        for _ in range(128):
            line = stream.readline(MAX_LINE + 1)
            if not line or len(line) > MAX_LINE:
                break
            try:
                packet = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(packet, dict) and "id" in packet:
                inbox.put_nowait(packet)
    except (OSError, queue.Full):
        pass
    finally:
        try:
            inbox.put_nowait(None)
        except queue.Full:
            pass


def send_packet(proc, method, *, request=None, params=None):
    packet = {"method": method}
    if request is not None:
        packet["id"] = request
    if params is not None:
        packet["params"] = params
    proc.stdin.write((json.dumps(packet) + "\n").encode("utf-8"))
    proc.stdin.flush()


def result_packet(inbox, request, deadline):
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise NativeReadError("Codex account read timed out")
        try:
            packet = inbox.get(timeout=remaining)
        except queue.Empty:
            raise NativeReadError("Codex account read timed out") from None
        if packet is None:
            raise NativeReadError("Codex app-server closed before completing the account read")
        if packet.get("id") == request and "method" not in packet:
            result = packet.get("result")
            if "error" in packet or not isinstance(result, dict):
                error = packet.get("error")
                rpc_code = error.get("code") if isinstance(error, dict) else None
                raise NativeReadError("Codex app-server could not read local account or rate limits",
                                      rpc_code=rpc_code if type(rpc_code) is int else None)
            return result


def account_key(account, payload):
    provider_id = identifier(payload.get("accountId"))
    user_id = identifier(account.get("userId"))
    if not provider_id or not user_id:
        return None
    # A user can select multiple workspaces and a workspace can have many users.
    material = json.dumps(["codex", provider_id, user_id], separators=(",", ":"))
    return hashlib.sha256(material.encode()).hexdigest()


def read_subscription(proc, inbox, request, deadline):
    send_packet(proc, "account/read", request=request, params={"refreshToken": False})
    account = result_packet(inbox, request, deadline)
    identity = account.get("account")
    if "account" in account and identity is None:
        raise NativeReadError("Codex subscription is disconnected", reason="auth")
    if not isinstance(identity, dict) or not isinstance(identity.get("type"), str):
        raise NativeReadError("Codex app-server did not report an account type")
    if identity["type"] != "chatgpt":
        raise NativeReadError("Codex app-server reported a non-subscription account", reason="billing")
    plan = identity.get("planType")
    if isinstance(plan, str) and plan.endswith("_usage_based"):
        raise NativeReadError("Codex app-server reported a usage-based workspace", reason="billing")
    return account


@metrics.span("quota")
def read_codex():
    """Return the active subscription key, observed windows and verified bucket IDs."""
    observed = time.time()
    deadline = time.monotonic() + READ_TIMEOUT
    env = settings.clean_environment()
    env.update(NO_COLOR="1", ORCHESTRATOR_CHILD="1")
    try:
        proc = process.launch([settings.agent_binary("codex"), "app-server"], None, env,
                             separate=True, stdin=subprocess.PIPE)
    except (OSError, RuntimeError):
        raise NativeReadError("Codex app-server is unavailable") from None
    inbox = queue.Queue(maxsize=16)
    stdout = threading.Thread(target=read_packets, args=(proc.stdout, inbox), daemon=True)
    drain, _ = process.read_bounded_stream(proc.stderr, max_bytes=0)
    stderr = threading.Thread(target=drain, daemon=True)
    stdout.start()
    stderr.start()
    try:
        send_packet(proc, "initialize", request=1,
                    params={"clientInfo": {"name": "orchestrator", "version": "1.0"}})
        result_packet(inbox, 1, deadline)
        send_packet(proc, "initialized")
        account = read_subscription(proc, inbox, 2, deadline)
        send_packet(proc, "account/rateLimits/read", request=3, params={"excludeResetCreditDetails": True})
        try:
            payload = result_packet(inbox, 3, deadline)
        except NativeReadError as error:
            if error.rpc_code != -32602:
                raise
            # Older versions accept only the bare method. Invalid params did not start a read.
            send_packet(proc, "account/rateLimits/read", request=4)
            payload = result_packet(inbox, 4, deadline)
        active = read_subscription(proc, inbox, 5, deadline)
        # The rate-limit response supplies a workspace ID but no user ID.
        # Recheck the local account before attributing the result to that user.
        if (account.get("userId") != active.get("userId") or
                account["account"].get("workspaceName") != active["account"].get("workspaceName")):
            raise NativeReadError("Codex account changed while reading rate limits", reason="auth")
        rows, verified = codex_snapshot(payload, observed)
        return account_key(account, payload), rows, verified
    except OSError:
        raise NativeReadError("Codex app-server disconnected during the account read") from None
    finally:
        try:
            if proc.stdin:
                proc.stdin.close()
            proc.wait(timeout=1)
        except (OSError, subprocess.TimeoutExpired):
            process.signal_child_group(proc.pid, process.KILL_SIGNAL)
            proc.wait()
        finally:
            for worker, stream in ((stdout, proc.stdout), (stderr, proc.stderr)):
                process.drain_reader(worker, proc.pid)
                if stream and not worker.is_alive():
                    stream.close()
            process.unregister_child(proc.pid)
