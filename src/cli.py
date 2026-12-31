"""Local command entry point. No listeners, shell expansion or remote defaults."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid

from . import process

VERSION = "0.5.1"  # The same number as the latest one of CHANGELOG.md.


def cause(exc):
    """Give the real reason of a stop, without credentials."""
    if isinstance(exc, KeyError):
        text = "Missing field " + str(exc)
    elif isinstance(exc, json.JSONDecodeError):
        text = "Invalid JSON: " + str(exc)
    else:
        text = str(exc) or type(exc).__name__
    return process.redacted(text)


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
    report: dict = dict(task=task, **details, status=status)
    if status:
        report["phase"] = status.get("phase", "preflight")
        if report["phase"] not in ("blocked", "abandoned"):
            report["resume"] = resume_command(task, opts)
    print(json.dumps(report), file=sys.stderr)


def summary(task):
    """Read the saved state without changing it."""
    from . import routing, skills, store
    data = store.progress(task)
    if not data:
        return {}
    fields = ("phase", "roles", "delivery", "sha", "ci", "index", "review", "checks", "repeats", "skills", "planning",
              "call_details", "docs", "provider_wait", "provider_issue", "quota_wait_seconds")
    report = {key: data[key] for key in fields if key in data}
    if received := skills.reviewer_receipt(data):
        report["review_skills"] = received
    if data.get("history"):  # An old copy used by a delivered batch stays visible.
        report["docs"] = [item for state in (*data["history"], data) for item in state.get("docs") or ()]
        if data["history"][0].get("skills"):  # The policy is the same for every batch.
            report["skills_by_batch"] = [dict(skills=state.get("skills"), review_skills=skills.reviewer_receipt(state)) for state in (*data["history"], data)]
    report.update(calls_reserved=store.used_slots(task)[0], quotas=routing.status())
    if data.get("audit"):
        report["audit"] = {key: data["audit"].get(key) for key in ("status", "reviewer", "tree")}
    return report


def read_policy(opts):
    """Return the policy exactly as it was approved, or an empty text."""
    if not opts.policy:
        return os.environ.get("ORCHESTRATOR_POLICY", "")
    data = Path(opts.policy).read_bytes()
    if opts.policy_hash and hashlib.sha256(data).hexdigest() != opts.policy_hash.lower():
        from . import controller
        raise controller.Blocked("Approved policy changed. Reinstall after review.")
    return data.decode("utf-8-sig")


def installed(agent):
    from . import settings
    try:
        binary = settings.agent_binary(agent)
    except RuntimeError:
        return False
    return os.name != "nt" or binary.lower().endswith(".exe")


def main(args=None):
    start = time.monotonic()
    parser = argparse.ArgumentParser(description="Run an approved local development task")
    for option in ("repo", "prompt", "branch", "policy", "resume", "status", "policy-hash"):
        parser.add_argument("--" + option)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--version", action="version", version="Orchestrator " + VERSION)
    opts = parser.parse_args(args)
    from . import (capabilities, controller, metrics, routing, search, settings, skills, store, tools, validation, workspace)
    metrics.start()
    started = False
    task = opts.status or opts.resume or uuid.uuid4().hex
    try:
        store.required_task_id({"task_id": task})
        if opts.status:
            info = summary(task)
            print(json.dumps(dict(task=task, status=info or "NOT_RUN")))
            return 0 if info else 3
        raw = read_policy(opts)
        if not raw:
            parser.error("Provide --policy or ORCHESTRATOR_POLICY")
        policy = json.loads(raw)
        root = os.path.realpath(opts.repo or policy["repo"])
        if "perimeter" in policy:
            policy["paths"] = workspace.scope_paths(policy, controller.request_text(policy, opts.prompt or ""))
        policy["report_progress"] = True
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(policy, sort_keys=True)
        os.environ["ORCHESTRATOR_REPO"] = root
        branch, _ = workspace.approved_policy(root, settings.validate_acceptance(policy["commands"]))
        if branch != (opts.branch or policy["branch"]) or not os.path.samefile(root, workspace.top_folder(root)):
            raise controller.Blocked("Checkout or authorized branch mismatch")
        checkout = workspace.observe(process.git, root, branch, ignored=True)
        if not policy["commands"] or not policy.get("paths"):
            raise controller.Blocked("Missing approved paths or commands")
        validation.freeze(raw)
        if opts.dry_run:
            validation.context(root, json.loads(raw))
            workspace.check_ignored(checkout.ignored, policy["paths"])
            controller.check_outcome(root, policy)
        found = capabilities.describe(root, routing.AGENTS, policy)
        lacking = capabilities.missing(root, routing.AGENTS, policy, found)
        if lacking:  # One provider develops and the other reviews: both are needed.
            raise controller.Blocked(controller.capability_reason(lacking))
        saved = store.progress(task) if opts.resume else None
        if opts.resume and not saved:
            raise controller.Blocked("Unknown task")
        located = saved.get("located") or [] if saved else search.locate(root, policy["paths"], controller.request_text(policy, opts.prompt or ""))
        cards = [skills.select(policy, "developer", controller.lot_request(opts.prompt or "", batch),
                               controller.lot_paths(policy, index), root, located=located, batch=index)[0]
                 for index, batch in enumerate(policy.get("batches") or [""])] if opts.dry_run else "NOT_RUN"
        # Each lot edits what its own part names, as the engine decides.
        approved = list(dict.fromkeys(path for index in range(len(policy.get("batches") or [""]))
                                      for path in controller.lot_paths(policy, index)))
        dirty = bool(checkout.changes)
        print(json.dumps(dict(task=task, head=checkout.head, branch=branch, dirty=dirty,
                              python=sys.version.split()[0], git=shutil.which("git") is not None,
                              cli={agent: installed(agent) for agent in routing.AGENTS}, skills=cards,
                              authentication="NOT_RUN", budget=settings.call_limit(),
                              budget_needed=dict(zip(("minimum", "with_one_correction"), controller.call_needs(policy, located))),
                              capabilities=found, tools=tools.describe(), paths=policy["paths"], located=located,
                              existing_tests=dict(editable=workspace.editable_tests(root, checkout.head, dict(policy, paths=approved)),
                                                  others="LOCKED"),
                              locked_paths=validation.locked_paths(root, dict(policy, paths=approved)),
                              preflight_ms=round(1000 * (time.monotonic() - start)))), flush=True)
        if opts.dry_run:
            controller.check_budget(task, policy, located)
            return 3 if dirty else 0
        if not opts.prompt:
            parser.error("Supply the original --prompt, also on resume")
        started = True
        state = controller.run(root, task, opts.prompt, located)
        print(json.dumps(dict(task=task, status=summary(task), seconds=round(time.monotonic() - start, 3))))
        if state.get("ci") == "FAIL":
            return 1
        if not validation.audit_passed(state):
            return 3
        return 0 if not policy.get("publish") or state.get("ci") == "PASS" else 3
    except KeyboardInterrupt:
        process.stop_active_children()
        stopped(task, opts, reason="Interrupted")
        return 130
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, sqlite3.Error,
            subprocess.TimeoutExpired) as exc:
        stopped(task, opts, error=type(exc).__name__, reason=cause(exc))
        return 3
    finally:
        if started:
            try:
                store.save_run(task, metrics.report())
            except (OSError, sqlite3.Error):
                print("Unable to save the costs of this run", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
