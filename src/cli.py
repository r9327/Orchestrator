"""Local command entry point. No listeners, shell expansion or remote defaults."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import time
import uuid



def cause(exc):
    """Give the real reason of a stop, without credentials."""
    if isinstance(exc, KeyError):
        text = "Missing field " + str(exc)
    elif isinstance(exc, json.JSONDecodeError):
        text = "Invalid JSON: " + str(exc)
    else:
        text = str(exc) or type(exc).__name__
    text = re.sub(r"://[^/@\s]+@", "://***@", text)
    return re.sub(r"\b(?:sk-|gh[pousr]_|github_pat_|eyJ)[\w.-]{8,}|(?i:bearer\s+)\S+", "***", text)[:800]


def resume_command(task, opts):
    """Return the exact command that continues a saved task. The objective is never repeated."""
    options = [("Resume", task)] + [(name, getattr(opts, name.lower())) for name in ("Repo", "Branch", "Policy")]
    options += [("PolicyHash", opts.policy_hash), ("Prompt", "SAME OBJECTIVE")]
    options = [(name, str(value).replace("'", "''")) for name, value in options if value]
    if os.name == "nt":
        script = str(Path(__file__).resolve().parents[1] / "Orchestrator.ps1").replace("'", "''")
        return "& '%s' " % script + " ".join("-%s '%s'" % option for option in options)
    names = {"PolicyHash": "policy-hash"}
    return "python -B -m src.cli " + " ".join(
        "--%s '%s'" % (names.get(name, name.lower()), value) for name, value in options)


def stopped(task, opts, **details):
    """Report why the work stopped, the saved phase and how to continue."""
    status = summary(task)
    report = dict(task=task, **details, status=status)
    if status:
        report["phase"] = status.get("phase", "preflight")
        if report["phase"] not in ("blocked", "abandoned"):
            report["resume"] = resume_command(task, opts)
    print(json.dumps(report), file=sys.stderr)


def summary(task):
    """Read the saved state without changing it."""
    from . import agent_orchestrator as bridge, routing
    data = bridge.progress(task)
    if not data:
        return {}
    fields = ("phase", "roles", "delivery", "sha", "ci", "index", "review", "checks", "repeats", "ecc", "ecc_review", "planning",
              "call_details", "provider_wait", "provider_issue", "quota_wait_seconds")
    report = {key: data[key] for key in fields if key in data}
    report.update(calls_reserved=bridge.used_slots(task)[0], quotas=routing.status())
    if data.get("audit"):
        report["audit"] = {key: data["audit"].get(key) for key in ("status", "reviewer", "tree")}
    return report


def main(args=None):
    start = time.monotonic()
    parser = argparse.ArgumentParser(description="Run an approved local development task")
    for option in ("repo", "prompt", "branch", "policy", "resume", "status", "policy-hash", "confirm-quota"):
        parser.add_argument("--" + option)
    parser.add_argument("--dry-run", action="store_true")
    opts = parser.parse_args(args)
    from . import agent_orchestrator as bridge
    from . import capabilities, controller, metrics, routing, validation
    metrics.start()
    started = False
    task = opts.status or opts.resume or uuid.uuid4().hex
    try:
        bridge.required_task_id({"task_id": task})
        if opts.confirm_quota:
            if os.environ.get("ORCHESTRATOR_CHILD"):
                raise controller.Blocked("Only the operator can confirm a quota")
            try:
                remaining = routing.confirm(opts.confirm_quota)
            except ValueError as exc:
                raise controller.Blocked(str(exc)) from exc
            print(json.dumps(dict(confirmed=opts.confirm_quota, still_unverified=remaining)))
            return 0
        if opts.status:
            info = summary(task)
            print(json.dumps(dict(task=task, status=info or "NOT_RUN")))
            return 0 if info else 3
        raw = os.environ.get("ORCHESTRATOR_POLICY", "")
        if opts.policy:
            data = Path(opts.policy).read_bytes()
            if opts.policy_hash and hashlib.sha256(data).hexdigest() != opts.policy_hash.lower():
                raise controller.Blocked("Approved policy changed. Reinstall after review.")
            raw = data.decode("utf-8-sig")
        if not raw:
            parser.error("Provide --policy or ORCHESTRATOR_POLICY")
        policy = json.loads(raw)
        root = os.path.realpath(opts.repo or policy["repo"])
        if "perimeter" in policy:
            policy["paths"] = bridge.scope_paths(policy, controller.request_text(policy, opts.prompt or ""))
        policy["report_progress"] = True
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(policy, sort_keys=True)
        os.environ["ORCHESTRATOR_REPO"] = root
        os.environ["GIT_OPTIONAL_LOCKS"] = "0"
        branch, _ = bridge.approved_policy(root, bridge.validate_acceptance(policy["commands"]))
        if (branch != (opts.branch or policy["branch"]) or bridge.git(root, "symbolic-ref", "--short", "HEAD").strip() != branch
                or not os.path.samefile(root, bridge.repo_root(root))):
            raise controller.Blocked("Checkout or authorized branch mismatch")
        if not policy["commands"] or not policy.get("paths"):
            raise controller.Blocked("Missing approved paths or commands")
        validation.freeze(raw)
        head = bridge.git(root, "rev-parse", "HEAD").strip()
        ecc = {"mode": "NOT_RUN"}
        if opts.dry_run:
            validation.context(root, raw, head)
            bridge.check_ignored(bridge.git, root, policy["paths"])
            ecc, _ = capabilities.review_checks(policy, opts.prompt or "", routing.AGENTS)
        found = capabilities.describe(root, routing.AGENTS, policy)
        lacking = capabilities.missing(root, routing.AGENTS, policy, found)
        if lacking and (policy.get("independent") or len(lacking) == len(routing.AGENTS)):
            raise controller.Blocked(controller.capability_reason(lacking))

        def available(name):
            try:
                binary = bridge.agent_binary(name)
                return os.name != "nt" or binary.lower().endswith(".exe")
            except RuntimeError:
                return False
        located = validation.locate(root, policy["paths"], controller.request_text(policy, opts.prompt or ""))
        installed = {a: available(a) for a in routing.AGENTS}
        dirty = bool(bridge.git(root, "status", "--porcelain").strip())
        print(json.dumps(dict(task=task, head=head, branch=branch, dirty=dirty,
                              python=sys.version.split()[0], git=shutil.which("git") is not None,
                              cli=installed, ecc=ecc,
                              authentication="NOT_RUN", budget=bridge.MAX_SESSION_AGENT_CALLS,
                              budget_needed=dict(zip(("minimum", "with_one_correction"), controller.call_needs(policy, located))),
                              capabilities=found, paths=policy["paths"], located=located,
                              preflight_ms=round(1000 * (time.monotonic() - start)))), flush=True)
        if opts.dry_run:
            controller.check_budget(task, policy, located)
            return 3 if dirty else 0
        if opts.resume and not summary(task):
            raise controller.Blocked("Unknown task")
        if not opts.prompt:
            parser.error("Supply the original --prompt, also on resume")
        started = True
        state = controller.run(root, task, opts.prompt, located)
        print(json.dumps(dict(task=task, status=summary(task), seconds=round(time.monotonic() - start, 3))))
        if state.get("ci") == "FAIL":
            return 1
        if not controller.audit_passed(state):
            return 3
        return 0 if not policy.get("publish") or state.get("ci") == "PASS" else 3
    except KeyboardInterrupt:
        bridge.stop_active_children()
        stopped(task, opts, reason="Interrupted")
        return 130
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, sqlite3.Error,
            bridge.subprocess.TimeoutExpired) as exc:
        stopped(task, opts, error=type(exc).__name__, reason=cause(exc))
        return 3
    finally:
        if started:
            try:
                bridge.save_run(task, metrics.report())
            except (OSError, sqlite3.Error):
                print("Unable to save the costs of this run", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
