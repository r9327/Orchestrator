"""Meaning of the events that each agent CLI prints. Their content is untrusted data."""
from collections import deque
import json
import re
import threading
import time

from . import metrics, process, settings


def json_events(output):
    """Read the complete structured events of a CLI stream."""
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
    """Give one shape to the counters that each CLI names in its own way."""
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
    nested = dict(cached_input_tokens=("cache", "read"), cache_write_tokens=("cache", "write"),
                  reasoning_tokens=("output_tokens_details", "thinking_tokens"))
    found = {}
    for target, names in aliases.items():
        group, key = nested.get(target, ("", ""))
        inner = value.get(group)
        for count in (inner.get(key) if isinstance(inner, dict) else None, *map(value.get, names)):
            count = metrics.counter(count)
            if count is not None:
                found[target] = count
                break
    return found or None


def agent_parser(agent):
    return settings.AGENTS.get(agent, {}).get("parser", agent)


def _answer(parser, event):
    """The part of the answer and the counters that this event brings, each as the CLI wrote it."""
    kind = event.get("type")
    if parser in ("claude", "agy"):
        return event.get("result" if parser == "claude" else "response"), event.get("usage")
    if parser == "codex":
        item = event.get("item")
        said = kind == "item.completed" and isinstance(item, dict) and item.get("type") == "agent_message"
        return item.get("text") if said else None, event.get("usage") if kind == "turn.completed" else None
    if parser == "opencode":
        part = event.get("part")
        part = part if isinstance(part, dict) else {}
        return part.get("text") if kind == "text" else None, (
            part.get("tokens") or event.get("tokens")) if kind == "step_finish" else None
    return None, None


def extract_usage(agent, output, events):
    """Return the readable answer, and only the counters that the CLI reported."""
    parser, usage, texts = agent_parser(agent), None, []
    for event in events:
        text, found = _answer(parser, event)
        found = normalized_usage(found)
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
            usage = {"total_tokens": int(re.sub(r"[^0-9]", "", match.group(1)[:40]))}
    if usage:  # A sum or a printed total can also exceed what the database holds.
        usage = {key: count for key, count in usage.items() if metrics.counter(count) is not None} or None
    if texts:
        prefix = "...[earlier output truncated]\n" if output.startswith("...[earlier output truncated]\n") else ""
        output = prefix + "\n".join(text.strip() for text in texts if text.strip())
    return output, usage


def agent_exit_status(agent, return_code, events):
    """Trust structured CLI failure status even when the CLI exits zero."""
    parser = agent_parser(agent)
    failed = False
    if parser == "agy":
        last = next((event for event in reversed(events) if {"status", "error", "finished_reason"} & set(event)), {})
        failed = (last.get("error") or last.get("status") not in (None, "SUCCESS")
                  or last.get("finished_reason") in ("error", "print_timeout", "interrupted"))
    elif parser == "claude":
        failed = any(event.get("is_error") is True or event.get("type") == "result"
                     and str(event.get("subtype")).startswith("error") for event in events) or not (
            return_code or any(event.get("type") == "result" and event.get("subtype") == "success" for event in events))
    elif parser == "codex":
        kinds = [event.get("type") for event in events]
        failed = "turn.failed" in kinds or not return_code and "turn.completed" not in kinds
    return return_code or int(bool(failed))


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
    apart, up to max_bytes too, so a long answer cannot push them out.
    """
    KEPT = 64

    def __init__(self, max_bytes=process.MAX_RAW_OUTPUT):
        self.max_bytes = max_bytes
        self.lock = threading.Lock()
        self.pending = bytearray()
        self.oversized = False
        self.count = self.size = 0
        self.recent = deque()
        self.kept, self.kept_size = {}, 0
        self.lost = False  # An evicted refusal or final state could change the verdict.
        self.models = set()
        self.activity = metrics.Activity()
        self.child = {}  # What the program of this call cost.
        self.started, self.first_event_s = time.monotonic(), None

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
        if self.first_event_s is None:
            self.first_event_s = round(time.monotonic() - self.started, 3)
        self.activity.add(event)
        self.models.update(answering_models(event))
        self.recent.append((self.count, len(raw), event))
        self.size += len(raw)
        while self.size > self.max_bytes:
            self.size -= self.recent.popleft()[1]
        key = self._essential(event)
        if key:
            self._forget(key)
            self.kept[key] = (len(raw), self.count, event)
            self.kept_size += len(raw)
            while len(self.kept) > self.KEPT or self.kept_size > self.max_bytes:
                self._forget(next(iter(self.kept)))
                self.lost = True

    def _forget(self, key):
        self.kept_size -= self.kept.pop(key, (0,))[0]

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
            return [event for *_, event in self.kept.values()]

    def events(self):
        with self.lock:
            if self.pending:
                self._decode()
            found = {number: event for _, number, event in self.kept.values()}
            found.update((number, event) for number, _, event in self.recent)
            return [found[number] for number in sorted(found)]


def call_facts(events, model, effort):
    """What was requested, and what the CLI reports about it. Unknown is never guessed."""
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
    observed = init.get("model") if isinstance(init.get("model"), str) else None
    return dict(model=model or None, effort=effort or None, observed_model=observed,
                loaded={key: len(init[key]) for key in ("tools", "mcp_servers", "skills", "plugins", "agents")
                         if isinstance(init.get(key), list)} or None)


def observed_session(agent, events):
    for event in events:
        value = None
        if agent == "codex" and event.get("type") == "thread.started":
            value = event.get("thread_id")
        if agent == "claude" and (event.get("type") == "result" or (
                event.get("type") == "system" and event.get("subtype") == "init")):
            value = event.get("session_id")
        if isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}", value):
            return value
