"""What a run costs locally, and what one agent call really did. Counters only, never any content."""
from collections import Counter
import contextlib
import os
import threading
import time

MAX_NAMES = 64  # Distinct tools kept for one call.
MAX_FILES = 1000
STERILE = 6  # Identical failures without any change to a file: a legitimate long work never looks like that.
MAX_COUNT = 2**63 - 1  # What SQLite can store.

_LOCK = threading.Lock()
_STACK = threading.local()
_SPANS = {}
_STARTED = [0.0, 0.0]
_BUSY = [0, 0.0, 0.0]  # Open spans of all the threads, since when, and the time with at least one before.


def counter(value):
    """A whole number that can be stored, or None. An invalid counter is unknown, never zero."""
    return int(value) if type(value) in (int, float) and 0 <= value <= MAX_COUNT and value == int(value) else None


def start():
    """Forget the previous run of this process."""
    with _LOCK:
        _SPANS.clear()
        _STARTED[:] = time.perf_counter(), time.process_time()  # monotonic() has steps of 16 ms on Windows before Python 3.13.
        _BUSY[1:] = _STARTED[0], 0.0


@contextlib.contextmanager
def span(name):
    """Time one operation. Its seconds exclude the operations inside it, so all of them add up.

    total adds the work of parallel threads. wall counts the moments when at least one was running.
    It gives a record, which receives the cost of the last command that this operation started.
    """
    stack = _STACK.__dict__.setdefault("frames", [])
    frame = [name, 0.0, {}]
    outer = all(name != other for other, *_ in stack)
    stack.append(frame)
    began = time.perf_counter()
    with _LOCK:
        row = _row(name)
        row["since"] = row["since"] if row["open"] else began
        row["open"] += 1
        _BUSY[1] = _BUSY[1] if _BUSY[0] else began
        _BUSY[0] += 1
    try:
        yield frame[2]
    finally:
        elapsed = time.perf_counter() - began
        stack.pop()
        if stack:
            stack[-1][1] += elapsed
        with _LOCK:
            row = _row(name)
            row["count"] += 1
            row["open"] = max(0, row["open"] - 1)
            if not row["open"]:
                row["wall"] += time.perf_counter() - max(row["since"], _STARTED[0])
            _BUSY[0] -= 1
            if not _BUSY[0]:
                _BUSY[2] += time.perf_counter() - _BUSY[1]
            row["seconds"] += elapsed - frame[1]
            row["total"] += elapsed * outer


def _row(name):
    return _SPANS.setdefault(name, dict(count=0, seconds=0.0, total=0.0, wall=0.0, open=0, since=0.0))


def child(cpu, memory):
    """Charge a finished command, with its descendants, to the operation that started it.

    One unavailable counter makes the sum unknown.
    """
    stack = _STACK.__dict__.get("frames")
    if stack:
        stack[-1][2].update(child_cpu_s=cpu and round(cpu, 3), child_ram_mib=memory and round(memory / 2**20))
    with _LOCK:
        row = _row(stack[-1][0] if stack else "other")
        spent, peak = row.get("child_cpu_s", 0.0), row.get("child_ram_mib", 0)
        row["child_cpu_s"] = None if None in (spent, cpu) else spent + cpu
        row["child_ram_mib"] = None if None in (peak, memory) else max(peak, memory / 2**20)


def peak_kib():
    """Peak memory of this process, without its children."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD),
                        ("peak", ctypes.c_size_t), ("rest", ctypes.c_size_t * 7)]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(
                wintypes.HANDLE(-1), ctypes.byref(counters), counters.cb):
            raise ctypes.WinError()
        return counters.peak // 1024
    import resource
    import sys
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return rss // 1024 if sys.platform == "darwin" else rss


def report():
    """The costs since start. Commands report their own CPU and memory on Windows only. rest is the time without any span."""
    with _LOCK:
        spans = {name: {key: value and round(value, 3) for key, value in row.items()
                        if key not in ("open", "since")} for name, row in _SPANS.items()}
        now = time.perf_counter()
        rest = now - _STARTED[0] - _BUSY[2] - (now - _BUSY[1] if _BUSY[0] else 0)
    return dict(seconds=round(now - _STARTED[0], 3), rest=round(rest, 3), cpu_s=round(time.process_time() - _STARTED[1], 3),
                ram_mib=round(peak_kib() / 1024, 1), spans=spans)


class Activity:
    """Count the steps, tools and reads of one call from its own events. None means not reported by this CLI."""

    def __init__(self):
        self.tools, self.files, self.reads = Counter(), Counter(), set()
        self.claude = self.broken = False
        self.steps = self.refused = self.read_chars = self.tool_chars = 0
        self.step = self.first = self.last = None
        self.pending, self.failures = {}, Counter()

    @property
    def stuck(self):
        return any(count >= STERILE for count in self.failures.values())

    def _ran(self, what, failed):
        """Count the failures of one same action. A change to a file makes the next attempt a new one."""
        if failed and len(self.failures) < MAX_FILES:
            self.failures[what] += 1

    def _use(self, name):
        name = str(name)[:80]
        self.tools[name if name in self.tools or len(self.tools) < MAX_NAMES else "other"] += 1

    def add(self, event):
        """Telemetry never decides the result of a call: an unexpected event only makes it unknown."""
        try:
            self._add(event)
        except Exception:
            self.broken = True

    def _add(self, event):
        kind, message, item = event.get("type"), event.get("message"), event.get("item")
        if kind == "system" and event.get("subtype") == "permission_denied":
            self.refused += 1
        elif kind == "item.completed" and isinstance(item, dict):
            if item.get("type") not in ("agent_message", "reasoning", None):
                self._use(item["type"])
                self.tool_chars += len(str(item.get("aggregated_output") or ""))
            if item.get("type") == "file_change":
                self.failures.clear()
            elif item.get("type") == "command_execution":
                declined = item.get("status") == "declined"
                self.refused += declined
                self._ran(hash(str(item.get("command"))), declined or item.get("exit_code") not in (0, None))
        elif kind in ("assistant", "user") and isinstance(message, dict):
            self.claude = True
            if kind == "assistant" and message.get("id") != self.step:  # One answer is sent in several events.
                self.step = message.get("id")
                self.steps += 1
                self._context(message.get("usage"))
            blocks = message.get("content")
            for block in blocks if isinstance(blocks, list) else ():
                if isinstance(block, dict):
                    self._block(block)

    def _context(self, usage):
        names = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
        counts = [counter(usage.get(name, 0)) for name in names] if isinstance(usage, dict) else [None]
        known = [count for count in counts if count is not None]
        if len(known) == len(names):
            self.last = sum(known)
            self.first = self.last if self.first is None else self.first

    def _block(self, block):
        if block.get("type") == "tool_use":
            self._use(block.get("name"))
            data = block.get("input")
            if len(self.pending) < MAX_FILES:
                self.pending[str(block.get("id"))] = str(block.get("name")), hash(str(data))
            if block.get("name") == "Read" and isinstance(data, dict) and len(self.reads) < MAX_FILES:
                self.files[hash(str(data.get("file_path")))] += 1
                self.reads.add(str(block.get("id")))
        elif block.get("type") == "tool_result":
            content = block.get("content")
            action = self.pending.pop(str(block.get("tool_use_id")), None)
            if action and block.get("is_error") is not True and action[0] in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
                self.failures.clear()
            elif action:
                self._ran(action, block.get("is_error") is True)
            size = sum(len(str(part.get("text") or "")) for part in content if isinstance(part, dict)) if isinstance(
                content, list) else len(str(content or ""))
            self.tool_chars += size
            if str(block.get("tool_use_id")) in self.reads:
                self.read_chars += size

    def report(self):
        if self.broken:
            return None
        # Codex reads files through shell commands: their number cannot be told apart.
        known = dict(steps=self.steps, refused=self.refused, files_read=len(self.files),
                     files_reread=sum(count > 1 for count in self.files.values()), read_chars=self.read_chars)
        if not self.claude:
            known = dict(dict.fromkeys(known), refused=self.refused if self.tools else None)
        return dict(known, tools=dict(self.tools), tool_chars=self.tool_chars,
                    context_first=self.first, context_last=self.last)
