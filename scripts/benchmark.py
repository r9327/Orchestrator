"""Measure one isolated, simulated batch in the current checkout without provider calls."""
import argparse
import json
import os
from pathlib import Path
import runpy
import sys
import time
from unittest.mock import patch

# Loaded by path: the measured checkout can be another version, without this module.
peak_kib = runpy.run_path(str(Path(__file__).resolve().parents[1] / "src/metrics.py"))["peak_kib"]


def measure(correction, preflight=False, bounded=False, complex=False, resume=False, tools=False):
    sys.path[:0] = [os.getcwd(), str(Path.cwd() / "tests")]
    from test_controller import ControllerTests
    from src import engine, process, settings, store

    case = ControllerTests()
    try:
        case.setUp()
        if tools:  # The tests turn them off.
            settings.TOOLS.clear()
        rule = "R" * 8000 + "exact test rule"
        Path(case.repo, "AGENTS.md").write_text(rule)
        process.git(case.repo, "commit", "-am", "rules")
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
        execute = engine.execute.side_effect

        def simulated(agent, prompt, mode, *args, **kwargs):
            if mode == "implement":
                store.progress("ticket", session="fake-observed")
            result = execute(agent, prompt, mode, *args, **kwargs)
            if mode == "implement" and complex:
                Path(args[0], "other.txt").write_text("checked")
            return result

        with patch.object(process, "run_local", wraps=process.run_local) as commands, \
                patch.object(engine, "execute", side_effect=simulated) as calls:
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
            return dict(simulated=True, correction=correction, tools=tools, elapsed_ms=round(elapsed * 1000),
                        ecc=result.get("ecc_review", result.get("ecc", {})).get("mode", "NOT_INSTALLED"),
                        controller_cpu_ms=round(used * 1000), peak_kib=peak_kib(),
                        git_commands=sum(c.args[0][0] == "git" for c in commands.call_args_list),
                        calls=len(prompts), characters=sum(map(len, prompts)),
                        rule_copies=sum(p.count(rule) for p in prompts), provider_tokens=None)
    finally:
        case.doCleanups()


def lots(pipeline, seconds):
    """Two independent lots whose simulated developments and reviews each last this long."""
    sys.path[:0] = [os.getcwd(), str(Path.cwd() / "tests")]
    from tests.test_pipeline import TwoLots

    case = TwoLots()
    try:
        case.setUp()
        case.sync(pipeline=pipeline)
        case.during = dict.fromkeys(("write x", "review x", "write y", "review y"), lambda: time.sleep(seconds))
        start = time.monotonic()
        result = case.go()
        elapsed = time.monotonic() - start
        case.delivered(result)
        return dict(simulated=True, pipeline=pipeline, provider_seconds=seconds, elapsed_ms=round(elapsed * 1000),
                    peak_kib=peak_kib(), calls=len(case.log), provider_tokens=None)
    finally:
        case.doCleanups()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--correction", action="store_true")
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--bounded", action="store_true")
    parser.add_argument("--complex", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--tools", action="store_true", help="with the installed local tools")
    parser.add_argument("--lots", choices=("sequential", "pipeline"), help="two independent lots, by one of the routes")
    parser.add_argument("--provider-seconds", type=float, default=5, help="with --lots, the length of each simulated call")
    args = parser.parse_args()
    print(json.dumps(lots(args.lots == "pipeline", args.provider_seconds)) if args.lots else json.dumps(measure(args.correction, args.preflight, args.bounded, args.complex, args.resume, args.tools)))
