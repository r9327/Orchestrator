"""Measure one isolated, simulated batch in the current checkout without provider calls."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch


def peak_kib():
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
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return rss // 1024 if sys.platform == "darwin" else rss


def measure(correction, preflight=False, bounded=False, complex=False, resume=False):
    sys.path[:0] = [os.getcwd(), str(Path.cwd() / "tests")]
    from test_controller import ControllerTests, b

    case = ControllerTests()
    try:
        case.setUp()
        rule = "R" * 8000 + "exact test rule"
        Path(case.repo, "AGENTS.md").write_text(rule)
        b.git(case.repo, "commit", "-am", "rules")
        if preflight:
            case.policy.update(checks=[dict(name="fixture", stage="before", argv=[
                sys.executable, "-c", "print('x' * 2048)"])])
            os.environ["ORCHESTRATOR_POLICY"] = json.dumps(case.policy)
        if bounded:
            case.policy["criteria"] = ["The file answer contains yes, verified by the approved command."]
        if complex:
            case.policy["paths"].append("other.txt")
            case.policy["commands"].append([sys.executable, "-c", "assert open('other.txt').read() == 'checked'"])
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(case.policy)
        if correction:
            case.answers = ["no", "yes"]
        execute = b.execute.side_effect

        def simulated(agent, prompt, mode, *args, **kwargs):
            if mode == "implement":
                b.progress("ticket", session="fake-observed")
            result = execute(agent, prompt, mode, *args, **kwargs)
            if mode == "implement" and complex:
                Path(args[0], "other.txt").write_text("checked")
            return result

        with patch.object(b, "run_local", wraps=b.run_local) as commands, \
                patch.object(b, "execute", side_effect=simulated) as calls:
            start, cpu = time.monotonic(), time.process_time()
            result = case.go()
            if resume:
                previous = result["sha"], calls.call_count
                result = case.go()
                if previous != (result["sha"], calls.call_count):
                    raise RuntimeError("Resume repeated work")
            elapsed, used = time.monotonic() - start, time.process_time() - cpu
            prompts = [call.args[1] for call in calls.call_args_list]
            if result["delivery"] != "COMMITTED" or Path(case.repo, "answer").read_text() != "yes":
                raise RuntimeError("Workload did not complete")
            if complex and Path(case.repo, "other.txt").read_text() != "checked":
                raise RuntimeError("Second file did not pass")
            return dict(simulated=True, correction=correction, elapsed_ms=round(elapsed * 1000),
                        ecc=result.get("ecc_review", result.get("ecc", {})).get("mode", "NOT_INSTALLED"),
                        controller_cpu_ms=round(used * 1000), peak_kib=peak_kib(),
                        git_commands=sum(c.args[0][0] == "git" for c in commands.call_args_list),
                        calls=len(prompts), characters=sum(map(len, prompts)),
                        rule_copies=sum(p.count(rule) for p in prompts), provider_tokens=None)
    finally:
        case.doCleanups()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--correction", action="store_true")
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--bounded", action="store_true")
    parser.add_argument("--complex", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    print(json.dumps(measure(args.correction, args.preflight, args.bounded, args.complex, args.resume)))
