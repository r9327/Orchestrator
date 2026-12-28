"""One agent call, and one implementation in its worktree with its local proof."""
import functools
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time
import uuid

from . import capabilities, cli_events, metrics, process, quota_sources, quota_state, routing, settings, store, validation, workspace

MAX_TASK = 20000
MAX_OUTPUT = 18000
DELEGATE_TIMEOUT = 7200
CONSULT_TIMEOUT = 7200


def validate_args(args, task_required=True):
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    task = args.get("task", "")
    if task_required and (not isinstance(task, str) or not task.strip() or len(task) > MAX_TASK):
        raise ValueError("task must be a non-empty string of at most 20,000 characters")
    raw_path = args.get("cwd")
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError("cwd must be a non-empty path")
    path = os.path.realpath(os.path.expanduser(raw_path))
    roots = [settings.HOME]
    extra = os.environ.get("ORCHESTRATOR_REPO")
    if extra and os.path.isabs(extra) and os.path.isdir(extra):
        roots.append(os.path.realpath(extra))
    if not any(os.path.normcase(path) == os.path.normcase(root) or
               os.path.normcase(path).startswith(os.path.normcase(root + os.sep)) for root in roots):
        raise ValueError("cwd must be inside the home folder")
    if not os.path.isdir(path):
        raise ValueError("cwd must be an existing folder")
    return task, path


def personal_mcp_off():
    """Codex has no option that ignores all its MCP servers, but each one can be turned off by name."""
    variable, default = quota_state.PROFILES["codex"]
    folder = os.environ.get(variable) or os.path.join(os.path.expanduser("~"), default)
    servers = capabilities.read_config(Path(folder, "config.toml")).get("mcp_servers", {})
    return [part for name in sorted(servers) if re.fullmatch(r"[\w-]+", name)
            for part in ("-c", "mcp_servers.{}.enabled=false".format(name))]


def cli_command(agent, task, mode, profile=None, option=None):
    if agent not in settings.available_agents():
        raise ValueError("unknown agent: {}".format(agent))
    if mode not in ("research", "implement"):
        raise ValueError("unknown mode: {}".format(mode))
    binary = settings.agent_binary(agent)
    spec = settings.AGENTS[agent]
    model, effort = option or settings.model_options(agent, profile, mode)[0]
    def expand(parts):
        values = []
        for part in parts:
            if part == "{personal_mcp_off}":
                values.extend(personal_mcp_off())
                continue
            value = str(part).replace("{task}", task).replace("{model}", model).replace("{effort}", effort).replace("{agent}", agent).replace("{mode}", mode)
            values.append(value)
        return values
    args = [binary] + expand(spec["args"][mode])
    if model and spec.get("model_args"):
        args.extend(expand(spec["model_args"]))
    if effort and spec.get("effort_args"):
        args.extend(expand(spec["effort_args"]))
    args.extend(expand(spec["task_args"][mode]))
    return args


# Exit code of a call that was stopped on purpose: nothing starts again by itself.
STOPPED = 125
SECRET = re.compile(r"(?:TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIALS?|API_?KEY|PRIVATE_KEY)$", re.IGNORECASE)


def agent_environment(agent, effort):
    """The environment of an agent, without any secret nor any key that could pay, even for another provider."""
    # CLAUDE_CODE_EFFORT_LEVEL would silently replace the approved effort.
    hidden = {*(routing.BILLING if agent in routing.AGENTS else ()), *(["CLAUDE_CODE_EFFORT_LEVEL"] if effort else ())}
    return {name: value for name, value in os.environ.items()
            if name not in hidden and not (agent in routing.AGENTS and SECRET.search(name))}


@functools.lru_cache(maxsize=16)
def sandbox_starts(mode, folder, argv):
    """Ask the sandbox of Codex, without any model, to run a command. None: this version cannot tell.

    On Windows it uses another account, which cannot start a program installed for one user only.
    """
    try:
        code, output, _ = process.run_local(
            [settings.agent_binary("codex"), "sandbox", "-P", ":workspace" if mode == "implement" else ":read-only",
             "-C", folder, "--", *argv], None, 20, None, None)
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        return None
    return True if not code else False if "CreateProcess" in output else None


def test_advice(agent, folder, commands):
    """Who runs the approved checks. An agent that cannot start them must not spend its turns trying."""
    able = agent != "claude" and not (agent == "codex" and os.name == "nt" and any(
        sandbox_starts("implement", folder, (program, "--version")) is False for program in {argv[0] for argv in commands}))
    return "The orchestrator runs the approved checks after you" + (
        ": " + json.dumps(commands, ensure_ascii=False) if able else ": do not run them.")


CAPABILITY_REFUSAL = "Required capability unavailable or unverified: "


def launch_refusal(agent, cancel_event, cwd, model, mode="research"):
    """Return the exit code and reason that forbid this launch, before any budget is used."""
    if cancel_event is not None and cancel_event.is_set():
        return 130, process.CANCELLED
    if agent in routing.AGENTS:
        reason, _ = routing.check(agent, model)
        if reason != "ready":
            return 126, "Subscription preflight: " + reason
    policy = settings.trusted_policy()
    lacking = capabilities.missing(cwd, [agent], policy)
    if lacking:
        return 126, CAPABILITY_REFUSAL + ", ".join(lacking[agent])
    if agent == "codex" and os.name == "nt" and sandbox_starts(mode, cwd, ("git", "rev-parse", "HEAD")) is False:
        raise RuntimeError("The Codex sandbox cannot start any program in {}. No call was made. Run: codex sandbox "
                           "-P :read-only -C <folder> -- git status".format(cwd))


def execute(agent, task, mode, cwd, timeout, profile=None, task_id=None,
            request_id=None, cancel_event=None, usage_extra=None, defer_store=False, checkpoint=None,
            reserve=False, admitted=None, phase=None):
    """Запускает группу процессов и не отдаёт дочернему процессу stdin MCP.

    При defer_store строка журнала не пишется здесь: implement дополнит её
    хэшем diff и приёмкой, которых в момент запуска ещё не существует, и
    запишет сам. Возвращаемый флаг saved при этом всегда False — вызывающий
    обязан записать строку сам.

    reserve takes the budget slot after the last refusal and before the launch.
    admitted is the choice with which a group passed the refusals and took its slots.
    """
    started = time.monotonic()
    task_id = store.resolve_task_id(task_id)
    options = settings.model_options(agent, profile, mode, phase)
    # The last evidence decides here too, so the model that starts is the one that was checked.
    model, effort = option = admitted or routing.usable(agent, options)
    refusal = None if admitted else launch_refusal(agent, cancel_event, cwd, model, mode)
    if refusal:
        return (*refusal, False, {}, False)
    before = routing.snapshot(agent)
    try:
        argv = cli_command(agent, task, mode, profile, option)
        if checkpoint is not None:
            argv = session_command(agent, argv, checkpoint.get("session"))
    except Exception:
        if admitted:
            store.release_agent_call(task_id, agent)
        raise
    if reserve:
        store.reserve_agent_calls(task_id, [agent])
    timed_out = False
    observation_started = time.time()
    stream = cli_events.EventStream()

    def observe(chunk):
        stream.feed(chunk)
        return stream.activity.stuck or agent == "claude" and (quota_sources.paid(stream.essentials()) or cli_events.substitute(model, stream.models))
    failure = None
    try:
        with metrics.span("provider"):
            code, output, _ = process.run_local(argv, cwd, timeout, request_id, cancel_event, observe=observe,
                                               env=agent_environment(agent, effort))
        if (code, output) == (130, process.CANCELLED):
            if reserve or admitted:
                store.release_agent_call(task_id, agent)
            return code, output, False, {}, False
    except process.NotLaunched:
        if reserve or admitted:
            store.release_agent_call(task_id, agent)
        raise
    except subprocess.TimeoutExpired as exc:
        code, timed_out = 124, True
        output = (exc.output or b"").decode("utf-8", "replace") + "\nTimed out"
    except process.UnreadOutput as exc:
        code, output = 1, ""
        failure = str(exc)
    except BaseException:
        session = checkpoint is not None and cli_events.observed_session(agent, stream.events())
        if session:
            store.progress(task_id, session=session)
        raise
    events = stream.events() or cli_events.json_events(output)
    code = cli_events.agent_exit_status(agent, code, events)
    other = cli_events.substitute(model, stream.models or {name for event in events for name in cli_events.answering_models(event)}
                       ) if agent == "claude" else None
    if other:
        failure = "Stopped: {} answered instead of the approved {}".format(other, model)
    elif stream.lost:
        failure = "Too many quota or final events to keep. The result cannot be trusted"
    elif code != 130 and any(event.get("subtype") == "error_max_turns" for event in events if event.get("type") == "result"):
        code, failure = STOPPED, "Stopped at the turn limit of one call. The session is kept"
    elif code != 130 and stream.activity.stuck:
        code, failure = STOPPED, "Stopped: the same action failed {} times without changing a file. The session is kept".format(
            metrics.STERILE)
    if failure:
        code, output, events = code or 1, failure, [event for event in events if event.get("type") != "result"]
    expired = code and any(m in output.lower() for m in (
        "session not found", "no conversation found", "thread not found"))
    provider_issue = None
    if agent in routing.AGENTS and code != 130 and not expired and (other or not failure):
        provider_issue = routing.observe(agent, code, output, events, started=observation_started, model=model,
                                         substituted=bool(other))
    details = dict(phase=phase or mode, choice=options.index(option) + 1, substitute=other, **cli_events.call_facts(events, model, effort),
                   prompt_chars=len(task), first_event_s=stream.first_event_s, activity=stream.activity.report(),
                   quota=routing.consumption(before, routing.measure(agent), observation_started))
    if checkpoint is not None:
        session = cli_events.observed_session(agent, events) or checkpoint.get("session")
        if expired:
            session = None
        store.progress(task_id, checkpoint.get("attempt"), session=session, provider_issue=failure if code == STOPPED else provider_issue if code else None,
                 **(dict(call_details=details) if defer_store else {}))
    output, usage = cli_events.extract_usage(agent, output, events)
    output = failure or output
    saved = False
    if not defer_store:
        try:
            store.store_usage(task_id, agent, model or "cli-default", mode, code, timed_out,
                        time.monotonic() - started, usage, details=details, **(usage_extra or {}))
            saved = True
        except (sqlite3.Error, OSError):
            print("Unable to save usage metrics", file=sys.stderr)
    return code, output[-MAX_OUTPUT:], timed_out, usage, saved


def implement(agent, task, path, profile=None, task_id=None, session_id=None,
              request_id=None, cancel_event=None, acceptance_commands=None, acceptance_timeout=None,
              planner=None, validate_only=False, phase=None, scope=None):
    def run_git(*args):
        return process.git(*args, request_id=request_id, cancel_event=cancel_event)

    task_id = store.resolve_task_id(task_id)
    session_id = store.resolve_task_id(session_id)
    acceptance_commands = settings.validate_acceptance(acceptance_commands)
    if not acceptance_commands:
        raise ValueError("acceptance_commands are required for implementation")
    acceptance_timeout = settings.validate_acceptance_timeout(acceptance_timeout)
    if cancel_event is not None and cancel_event.is_set():
        return "Implementation cancelled before worktree creation.", False
    root = os.path.realpath(run_git(path, "rev-parse", "--show-toplevel").strip())
    validate_args({"cwd": root}, task_required=False)
    if os.environ.get("ORCHESTRATOR_CHILD"):
        raise RuntimeError("Recursive implementation refused")
    try:
        with workspace.developer_lock(root):
            report, ok = implement_locked(run_git, root, agent, task, path, profile, task_id,
                                          session_id, request_id, cancel_event,
                                          acceptance_commands, acceptance_timeout, planner, validate_only, phase, scope)
    except Exception as exc:
        print("Implementation refused:", type(exc).__name__, file=sys.stderr)
        raise
    print("Worktree validation:", "passed" if ok else "failed", file=sys.stderr)
    return report, ok


def session_command(agent, argv, session):
    argv = list(argv)
    if agent == "codex":
        if "--ephemeral" in argv:
            argv.remove("--ephemeral")
        if session:
            argv[-2:-2] = ["resume", session]
    elif agent == "claude" and session:
        argv[-2:-2] = ["--resume", session]
    return argv


def revalidate(root, task_id, state, policy):
    """Run the approved checks again on the saved tree. The caller holds the developer lock."""
    origin = state.get("origin")
    if not origin:
        raise workspace.StaleProof("Validation environment changed. This older task cannot be checked again")
    store.progress(task_id, phase="checking")
    report, ok = implement_locked(
        process.git, root, state["agent"], "", os.path.join(root, origin["path"]), state.get("profile"), task_id,
        origin["session"], None, None, settings.validate_acceptance(json.loads(policy)["commands"]),
        state["timeout"], None, validate_only=True)
    if not ok:
        raise RuntimeError("The local checks no longer pass: " + report[-500:])
    return store.progress(task_id)


def finish_task(root, task_id, action, checked=False):
    """Host only. Never remove modified worktrees, including after a crash.

    checked means that the local checks already ran in this process.
    """
    with workspace.developer_lock(root):
        state = store.progress(task_id)
        if not state or state["root"] != root:
            raise ValueError("Unknown task for this checkout")
        if action == "abandon" and state["phase"] not in ("integrated", "integrating"):
            return store.progress(task_id, phase="abandoned")
        if action != "integrate" or state["phase"] not in ("validated", "integrating", "integrated"):
            raise ValueError("Task is not ready for integration")
        if state.get("workflow"):
            if not validation.audit_passed(state):
                raise RuntimeError("Technical audit required")
        if state["phase"] == "integrated":
            return state
        policy = os.environ.get("ORCHESTRATOR_POLICY", "")
        if workspace.fingerprint(policy) != state["policy_hash"]:
            raise ValueError("Changed host policy")
        try:
            # An interrupted integration was already proven when it began.
            workspace.require_proof(state, policy, checked or state["phase"] == "integrating")
        except workspace.StaleProof:
            # An autonomous task also needs its audit, so its controller runs the checks again.
            if state.get("workflow") or state["phase"] != "validated":
                raise
            state = revalidate(root, task_id, state, policy)
        branch, tree, base = json.loads(policy)["branch"], state["tree"], state["base"]
        if workspace.snapshot(process.git, state["worktree"], base, state["branch"]) != tree:
            raise RuntimeError("HEAD or validated tree changed")
        if state["phase"] == "validated" or workspace.staged_tree(process.git, root, branch) != (base, tree):
            store.progress(task_id, phase="integrating")
            workspace.integrate_tree(root, branch, base, tree)
        return store.progress(task_id, phase="integrated")


def cleanup_task(root, task_id):
    with workspace.developer_lock(root):
        state = store.progress(task_id)
        workspace.cleanup_locked(root, state)


@metrics.span("worktree")
def prepare_checkout(run_git, root, task_id, agent, base, policy, identity, previous, origin):
    """Create the worktree of a new task, or find the saved one. The caller checks its branch and content.

    Also return the tree of the base, which a new worktree holds."""
    if previous:
        branch, worktree = previous["branch"], previous["worktree"]
    else:
        name = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8]
        branch = "agent-orchestrator/{}-{}".format(agent, name)
        worktree = os.path.join(settings.HOME, ".agent-orchestrator", "worktrees", os.path.basename(root) + "-" + name)
        store.progress(task_id, phase="creating", identity=identity, base=base, branch=branch,
                 worktree=worktree, agent=agent, authors=[], origin=origin,
                 root=root, policy_hash=workspace.fingerprint(policy))
    if not os.path.exists(worktree) and previous.get("phase", "creating") == "creating":
        os.makedirs(os.path.dirname(worktree), exist_ok=True)
        run_git(root, "worktree", "add", "-b", branch, worktree, base)
    top, common, tree = run_git(worktree, "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir",
                                base + "^{tree}").splitlines()
    if os.path.realpath(top) != worktree or not os.path.samefile(common, workspace.common_dir(root)):
        raise RuntimeError("Saved checkout changed")
    return branch, worktree, tree


def supplemental_checks(worktree, tree, start_tree, task_id, checks, results,
                        files, config, intermediate, request_id, cancel_event):
    if config.get("refresh_graph") and tree != start_tree:
        graph = [c for c in checks if c["name"] == "Graphify"]
        refreshed, key = validation.preflight(worktree, graph, tree, store.progress(task_id).get("graph_key"), request_id, cancel_event,
                                              prior=results)
        results.extend(refreshed)
        store.progress(task_id, graph_key=key)
    stage = "batch" if config.get("targeted") and intermediate else "final"
    results.extend(validation.run(worktree, checks, files, stage, request_id, cancel_event, results))
    return validation.passed(results), json.dumps(results, ensure_ascii=False)


@metrics.span("validation")
def run_checks(run_git, task_id, state, policy, start_tree, prior, intermediate, request_id=None, cancel_event=None):
    """Run the approved commands and checks on the saved tree, without any provider call.

    The tree and the environment must be the same before and after. Return the command records,
    every check result, the output, and on success what this validation depends on.
    """
    config = json.loads(policy)
    checks = config.get("checks", [])  # The caller already refused an invalid profile.
    worktree, base, tree = state["worktree"], state["base"], state["tree"]
    environment, results = workspace.environment_key(policy), list(prior)
    records, passed, output = process.run_acceptance_commands(
        worktree, settings.validate_acceptance(config["commands"]), state["timeout"], request_id, cancel_event)
    if checks and passed:
        passed, details = supplemental_checks(worktree, tree, start_tree, task_id, checks, results,
                                              workspace.changed_files(worktree, base, tree), config, intermediate,
                                              request_id, cancel_event)
        output += "\n" + details
    if workspace.snapshot(run_git, worktree, base, state["branch"]) != tree:
        raise RuntimeError("Validation changed the developer tree")
    proof = workspace.proof_inputs(worktree, policy) if passed else dict(environment=workspace.environment_key(policy))
    if proof["environment"] != environment:
        raise RuntimeError("Environment changed during validation")
    return records, results, output, proof if passed else None


def run_developer(agent, prompt, cwd, profile, task_id, previous, phase, request_id, cancel_event, **saved):
    """Launch the developer once. The provenance is saved first, so a crash cannot hide a contributor."""
    # Tasks saved by older versions have no list of authors and remain unknown.
    authors = previous.get("authors") if previous else []
    attempt = uuid.uuid4().hex
    store.progress(task_id, phase="running", audit=None, checks=[], validation_error=False, provider_issue=None,
             attempt_id=attempt, attempt_metrics=None, call_details=None, agent=agent, session=previous.get("session"),
             authors=authors if authors is None else sorted({*authors, agent}), **saved)
    os.makedirs(cwd, exist_ok=True)
    started = time.monotonic()
    code, output, timed_out, usage, _ = execute(
        agent, prompt, "implement", cwd, DELEGATE_TIMEOUT, profile, task_id,
        request_id, cancel_event, defer_store=True, checkpoint=dict(previous, attempt=attempt), reserve=True, phase=phase)
    return authors, dict(code=code, output=output, timed_out=timed_out, usage=usage,
                         duration=time.monotonic() - started, attempt_id=attempt)


def provider_refusal(task_id, agent, code, output):
    """Name the limit of the provider that stopped this call. None: the work itself can be judged."""
    if code == 126 and output.startswith("Subscription preflight: "):
        return output.removeprefix("Subscription preflight: ")
    if code == 126 and output.startswith(CAPABILITY_REFUSAL):
        return output
    issue = code and (store.progress(task_id).get("provider_issue") or agent in routing.AGENTS and routing.classify(output))
    if issue in ("quota", "rate_limit", "unrecognized_limit", "auth", "network", "billing", "model") or code == 126:
        return issue or None


def task_identity(root, relative_path, source_branch, base, policy, session_id):
    """What a saved task belongs to. Any change preserves its worktree and refuses to continue."""
    return workspace.fingerprint([root, relative_path, source_branch, base, policy, session_id])


def implement_locked(run_git, root, agent, task, path, profile, task_id, session_id,
                     request_id, cancel_event, commands, timeout, planner,
                     validate_only=False, phase=None, scope=None, develop_only=False):
    """Develop then check one lot in its worktree. The caller holds the developer lock.

    scope narrows the approved paths to those of this lot. develop_only leaves the checks for the
    tree that will really be delivered.
    """
    relative_path = os.path.relpath(path, root)
    source_branch, policy = workspace.approved_policy(root, commands)
    base = workspace.clean_head(run_git, root, source_branch)
    config = json.loads(policy)
    checks = validation.freeze(policy)
    previous = store.progress(task_id)
    index, located = previous.get("index", 0), previous.get("located") or ()
    if "identity" not in previous:
        previous = {}
    if "perimeter" in config and not config.get("paths"):
        config["paths"] = previous["scope"] if validate_only else workspace.scope_paths(config, task)
    if scope:
        config["paths"] = scope
    workspace.check_ignored(run_git, root, config.get("paths", []))
    prompt = task + ("\n\nThis worktree only. No commit, merge, push or delegation. Leave changes for review. "
                     "Summarize edits. ") + test_advice(agent, root, commands)
    identity = task_identity(root, relative_path, source_branch, base, policy, session_id)
    if previous:
        if previous["identity"] != identity:
            raise RuntimeError("Task base, checkout, host session or policy changed; preserved worktree")
        if previous["phase"] in ("abandoned", "integrated", "integrating", "blocked"):
            raise RuntimeError("Task is " + previous["phase"])
        if previous["agent"] != agent:
            previous["session"] = None
            prompt += " Previous developer stopped at tree " + str(previous.get("tree"))
    if validate_only and (previous.get("phase") != "checking" or previous.get("exit_code") != 0
                          or previous.get("agent") != agent):
        raise RuntimeError("No completed implementation to validate")
    branch, worktree, base_tree = prepare_checkout(run_git, root, task_id, agent, base, policy, identity, previous,
                                                   dict(path=relative_path, session=session_id))
    # Журнал пишется после diff и приёмки; при сбое между ними завершённый вызов не должен потеряться.
    call, results = None, []
    outcome = dict(diff_hash=None, acceptance_status="not_run", acceptance=None)

    def record_usage():
        details = store.progress(task_id).get("call_details") or {}
        try:
            store.store_usage(task_id, agent, details.get("model") or settings.agent_model(agent, profile, "implement") or "cli-default",
                        "implement", call["code"], call["timed_out"], call["duration"], call["usage"],
                        session_id=session_id, profile=profile or settings.DEFAULT_PROFILE, base_commit=base,
                        attempt_id=call["attempt_id"], details=details, **outcome)
            return True
        except Exception as exc:
            print("agent-orchestrator: unable to save usage metrics:", exc, file=sys.stderr)
            return False

    try:
        tree = start_tree = workspace.snapshot(run_git, worktree, base, branch) if previous else base_tree
        done = (previous.get("phase") in ("checking", "validated") and previous.get("exit_code") == 0
                and previous.get("tree") == tree)
        if validate_only and not done:
            raise RuntimeError("Completed developer tree changed")
        # An expired validation is in phase checking: only new tests can restore it.
        if not checks and done and previous["phase"] == "validated" and previous.get("key") and previous["key"] == workspace.validation_key(
                root, worktree, base, tree, policy, task, profile, timeout, **workspace.proof_inputs(worktree, policy)):
            return "Reused validated tree {} in {}".format(tree, worktree), True
        if checks:
            results, graph_key = validation.preflight(
                worktree, checks, tree, previous.get("graph_key"), request_id, cancel_event)
            store.progress(task_id, graph_key=graph_key)
            if not validation.passed(results):
                raise RuntimeError("Preflight failed: " + json.dumps(results))
            if workspace.snapshot(run_git, worktree, base, branch) != tree:
                raise RuntimeError("Preflight changed the checkout")
        context_hash = previous.get("context_hash")
        if not validate_only:
            context = validation.context(worktree, config, located, agent, task)
            request_hash = workspace.fingerprint([task, agent, profile, context])
            done = done and previous.get("request_hash") == request_hash
        if done:
            metrics = previous.get("attempt_metrics") or {}
            call = dict(code=0, output="Recovered completed CLI call. Review the saved worktree.", timed_out=False,
                        usage=metrics.get("usage"), duration=metrics.get("duration", 0.0), attempt_id=previous.get("attempt_id"))
        else:
            # A session continues only from what it knows: the same rules, and the tree it left or was writing.
            resumed = previous.get("session") and context_hash == workspace.fingerprint(context) and (
                previous["phase"] == "running" or previous.get("tree") == start_tree)
            if previous and not resumed:
                previous["session"] = None
            context_hash = workspace.fingerprint(context)
            evidence = [(r["name"], r["status"]) for r in results]
            prompt += ("" if resumed else "\n" + context) + ("\nCheck data: " + json.dumps(evidence) if evidence else "")
            if planner:
                instructions = planner(worktree, evidence)
                if not resumed or previous.get("plan") != instructions:
                    prompt += "\nPlan: " + instructions
            else:
                store.ensure_agent_budget(task_id, [agent])
            authors, call = run_developer(agent, prompt, os.path.normpath(os.path.join(worktree, relative_path)), profile,
                                          task_id, previous, phase, request_id, cancel_event,
                                          scope=config.get("paths"), request_hash=request_hash, context_hash=context_hash)
            if (call["code"], call["output"]) == (130, process.CANCELLED):
                # Nothing ran: no usage, no contributor and no failed attempt to remember.
                store.progress(task_id, phase="failed", exit_code=130, authors=authors)
                return process.CANCELLED + " Worktree: " + worktree, False
            tree = workspace.snapshot(run_git, worktree, base, branch)
            if tree == start_tree:
                store.progress(task_id, authors=authors)

        code, output = call["code"], call["output"]
        state = store.progress(task_id, call["attempt_id"], phase="checking", tree=tree, context_hash=context_hash, timeout=timeout,
                         exit_code=124 if call["timed_out"] else code,
                         attempt_metrics=dict(usage=call["usage"], duration=call["duration"]))
        files = workspace.changed_files(worktree, base, tree)
        if not code and not files:
            activity = (state.get("call_details") or {}).get("activity") or {}
            raise RuntimeError("Empty implementation: {} refused actions. The agent said: {}".format(
                activity.get("refused") or 0, process.redacted(output[-300:].strip()) or "nothing"))
        if config.get("paths") and not all(workspace.in_scope(path, config["paths"]) for path in files):
            raise RuntimeError("Scope changed; replan before running checks")
        outcome["diff_hash"] = hashlib.sha256((base + ":" + tree).encode("ascii")).hexdigest()
        issue = provider_refusal(task_id, agent, code, output)
        if issue:
            if code != 126:
                record_usage()
            store.progress(task_id, phase="quota_wait", diff_hash=outcome["diff_hash"], provider_issue=issue)
            return f"Subscription preflight: {issue}. Worktree preserved.", False
        if develop_only:
            ready = record_usage() and not code and not call["timed_out"]
            # An interrupted development can continue. A failed one leaves the lot to the usual route.
            store.progress(task_id, phase="ahead" if ready else "running" if code == 130 else "failed")
            return output, ready
        records, report, proof = [], "", None
        outcome["acceptance_status"] = "skipped"
        if code == 0 and not call["timed_out"]:
            outcome["acceptance_status"] = "failed"
            records, results, report, proof = run_checks(
                run_git, task_id, state, policy, start_tree, results,
                planner and index + 1 < len(config.get("batches", [])), request_id, cancel_event)
            store.progress(task_id, checks=[{k: v for k, v in r.items() if k != "tail"} for r in results])
            if workspace.clean_head(run_git, root, source_branch) != base:
                raise RuntimeError("Source repository changed during implementation")
            if workspace.approved_policy(root, commands)[1] != policy:
                raise RuntimeError("Policy changed")
            outcome.update(acceptance=records, acceptance_status="passed" if proof else "failed")
        status = outcome["acceptance_status"]
        valid = record_usage() and status == "passed"
        failure = workspace.fingerprint([tree, code, status, [r["exit_code"] for r in records]])
        repeats = previous.get("repeats", 0) + 1 if previous.get("failure") == failure else 1
        store.progress(task_id, phase="validated" if valid else "blocked" if repeats >= 3 else "failed",
                 failure=failure, repeats=repeats, diff_hash=outcome["diff_hash"],
                 key=workspace.validation_key(root, worktree, base, tree, policy, task, profile, timeout, **proof)
                 if valid and not checks else None,
                 validation=[dict(command=r["argv"][0], exit_code=r["exit_code"],
                                  seconds=r["duration_seconds"]) for r in records],
                 profile=profile, attempt_metrics=None, **(proof if valid else {}))
        if planner:
            return report[-1500:], valid
        diff = run_git(worktree, "diff", base, "--no-ext-diff", "--binary", "--full-index", "--")
        if len(diff) > MAX_OUTPUT:
            diff = diff[:MAX_OUTPUT] + "\n...[full diff in worktree]"
        return (f"Agent: {agent}\nExit code: {code}\nWorktree: {worktree}\nBranch: {branch}\n"
                f"Base commit: {base}\nTree: {tree}\nTask ID: {task_id}\nDiff:\n{diff}\n"
                f"Acceptance: {status} ({len(records)} commands)\n"
                f"{report}\nAgent response:\n{output}"), valid
    except Exception as exc:
        if call:
            record_usage()
            store.progress(task_id, call["attempt_id"], phase="failed", validation_error=True, error=str(exc)[:500])
        elif planner:
            raise
        # При ошибке Git после запуска сообщаем путь к сохранённой рабочей копии.
        return ("Agent: {}\nWorktree: {}\nBranch: {}\nBase commit: {}\n"
                "The worktree was preserved for inspection. Error collecting the final report: {}\n"
                "Agent response:\n{}".format(agent, worktree, branch, base, exc, call["output"] if call else "(agent did not start)"), False)
