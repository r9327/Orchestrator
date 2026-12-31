"""One agent call, and one implementation in its worktree with its local proof."""
from collections.abc import Callable
from dataclasses import dataclass, field
import functools
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import threading
import time
import tomllib
import uuid

from . import capabilities, cli_events, library_docs, metrics, process, quota_sources, routing, settings, skills, store, tools, validation, workspace

MAX_TASK = 20000
MAX_COMMAND = 32000  # Windows starts no process whose command line passes 32,767 units of UTF-16.
MAX_OUTPUT = 18000
DELEGATE_TIMEOUT = 7200
CONSULT_TIMEOUT = 7200
# Exit code of a call that was stopped on purpose: nothing starts again by itself.
STOPPED = 125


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


def personal_mcp_off(root=None):
    """Codex has no option that ignores all its MCP servers, but each one can be turned off by name.

    Those of the repository too: Codex starts them outside its sandbox. Their transport is replaced as well,
    because Codex refuses a bare name when it does not trust the repository and so ignores its settings.
    """
    off = {name: "enabled=false" for name in capabilities.read_config(capabilities.codex_config()).get("mcp_servers", {})}
    for folder in (Path(root), *Path(root).parents) if root else ():  # Codex reads each one up to the repository.
        if (local := folder / ".codex/config.toml").is_file():
            for name, server in tomllib.loads(local.read_text(encoding="utf-8")).get("mcp_servers", {}).items():
                off.setdefault(name, 'enabled=false,%s="off"' % ("url" if "url" in server else "command"))
        if (folder / ".git").exists():
            break
    # One table: Codex cuts a dotted key at each dot, even inside quotes.
    return ["-c", "mcp_servers={%s}" % ",".join("%s={%s}" % (json.dumps(name, ensure_ascii=False), off[name]) for name in sorted(off))] if off else []


def cli_command(agent, task, mode, profile=None, option=None, root=None):
    if agent not in settings.available_agents():
        raise ValueError("unknown agent: {}".format(agent))
    if mode not in ("research", "implement"):
        raise ValueError("unknown mode: {}".format(mode))
    binary = settings.agent_binary(agent)
    spec = settings.AGENTS[agent]
    model, effort = option or settings.model_options(agent, profile, mode)[0]
    given = dict(task=task, model=model, effort=effort, agent=agent, mode=mode)

    def expand(parts):
        values = []
        for part in parts:
            if part == "{personal_mcp_off}":
                values.extend(personal_mcp_off(root))
                continue
            # In one pass: a task can hold the same markers, and must arrive unchanged.
            values.append(re.sub(r"\{(%s)\}" % "|".join(given), lambda match: given[match[1]], str(part)))
        return values
    args = [binary] + expand(spec["args"][mode])
    if model and spec.get("model_args"):
        args.extend(expand(spec["model_args"]))
    if effort and spec.get("effort_args"):
        args.extend(expand(spec["effort_args"]))
    args.extend(expand(spec["task_args"][mode]))
    return args


def agent_environment(agent, effort):
    # CLAUDE_CODE_EFFORT_LEVEL would silently replace the approved effort.
    return {name: value for name, value in (settings.clean_environment() if agent in routing.AGENTS else os.environ).items()
            if not (effort and name == "CLAUDE_CODE_EFFORT_LEVEL")}


@functools.lru_cache(maxsize=16)
def sandbox_starts(mode, folder, argv):
    """Ask the sandbox of Codex, without any model, to run a command. None: this version cannot tell.

    On Windows it uses another account, which cannot start a program installed for one user only.
    """
    try:
        code, output, _ = process.run_local(
            [settings.agent_binary("codex"), "sandbox", "-P", ":workspace" if mode == "implement" else ":read-only",
             "-C", folder, "--", *argv], None, 20, None, None, env=settings.clean_environment())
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


def stop_reason(agent, code, model, stream, events):
    """Name what makes the result of a finished call unusable. Return its exit code, the reason, and another model that answered."""
    other = cli_events.substitute(model, stream.models or {name for event in events for name in cli_events.answering_models(event)}
                       ) if agent == "claude" else None
    if other:
        return code or 1, "Stopped: {} answered instead of the approved {}".format(other, model), other
    if stream.lost:
        return code or 1, "Too many quota or final events to keep. The result cannot be trusted", None
    if code != 130 and any(event.get("subtype") == "error_max_turns" for event in events if event.get("type") == "result"):
        return STOPPED, "Stopped at the turn limit of one call. The session is kept", None
    if code != 130 and stream.activity.stuck:
        return STOPPED, "Stopped: the same action failed {} times without changing a file. The session is kept".format(
            metrics.STERILE), None
    return code, None, None


def from_stdin(agent, argv):
    """Both CLIs read a prompt that is too long for a command line on their standard input. Return the command and this text."""
    if agent not in routing.AGENTS or argv[-2:-1] != ["--"] or (
            len(subprocess.list2cmdline(argv).encode("utf-16-le", "surrogatepass")) // 2 <= MAX_COMMAND):
        return argv, None
    return argv[:-2] + ["-"] * (agent == "codex"), argv[-1]


def run_cli(agent, argv, cwd, timeout, model, effort, stream, request_id, cancel_event):
    """Run one provider call. Return its exit code, its output, whether it was too long, and why the output has no value."""
    def observe(chunk):
        stream.feed(chunk)
        return stream.activity.stuck or agent == "claude" and (quota_sources.paid(stream.essentials()) or cli_events.substitute(model, stream.models))
    argv, text = from_stdin(agent, argv)
    try:
        with metrics.span("provider") as stream.child:
            code, output, _ = process.run_local(argv, cwd, timeout, request_id, cancel_event, observe=observe,
                                               env=agent_environment(agent, effort), text=text)
        return code, output, False, None
    except subprocess.TimeoutExpired as exc:
        return 124, (exc.output or b"").decode("utf-8", "replace") + "\nTimed out", True, None
    except process.UnreadOutput as exc:
        return 1, "", False, str(exc)


def execute(agent, task, mode, cwd, timeout, profile=None, task_id=None,
            request_id=None, cancel_event=None, usage_extra=None, defer_store=False, checkpoint=None,
            reserve=False, admitted=None, phase=None, keep=None):
    """Launch one provider call in its own process group. It never receives the stdin of the MCP server.

    With defer_store the caller writes the journal row itself, because it must hold the diff hash and the checks,
    which do not exist yet. The returned saved flag is then always False.

    reserve takes the budget slot after the last refusal and before the launch.
    admitted is the choice with which a group passed the refusals and took its slots.
    keep saves a complete answer as soon as it is known: reading the quota after it takes seconds, and can be stopped.
    """
    started = time.monotonic()
    # A lot written ahead has a name that only the pipeline can give. The entry points refuse it.
    task_id = task_id if task_id and store.resolve_task_id(store.owner(task_id)) else store.resolve_task_id()
    options = settings.model_options(agent, profile, mode, phase)
    # The last evidence decides here too, so the model that starts is the one that was checked.
    model, effort = option = admitted or routing.usable(agent, options)
    refusal = None if admitted else launch_refusal(agent, cancel_event, cwd, model, mode)
    if refusal:
        return (*refusal, False, {}, False)
    testing = routing.take_turn(agent, model) if agent in routing.AGENTS and not admitted else None
    if testing is False:
        return 126, "Subscription preflight: quota", False, {}, False
    before = routing.snapshot(agent)
    lot = int(task_id.partition("#")[2] or store.progress(task_id).get("index", 0))  # Lots can overlap: a cost names its own.
    try:
        argv = cli_command(agent, task, mode, profile, option, cwd)
        if checkpoint is not None:
            argv = session_command(agent, argv, checkpoint.get("session"))
    except Exception:
        if admitted:
            store.release_agent_call(task_id, agent)
        raise
    if reserve:
        store.reserve_agent_calls(task_id, [agent])
    observation_started = time.time()
    stream = cli_events.EventStream()
    try:
        code, output, timed_out, failure = run_cli(agent, argv, cwd, timeout, model, effort, stream, request_id, cancel_event)
        if (code, output) == (130, process.CANCELLED):
            if reserve or admitted:
                store.release_agent_call(task_id, agent)
            return code, output, False, {}, False
    except process.NotLaunched:
        if reserve or admitted:
            store.release_agent_call(task_id, agent)
        raise
    except BaseException:
        session = checkpoint is not None and cli_events.observed_session(agent, stream.events())
        if session:
            store.progress(task_id, session=session)
        raise
    events = stream.events() or cli_events.json_events(output)
    code = cli_events.agent_exit_status(agent, code, events)
    code, stopped, other = stop_reason(agent, code, model, stream, events)
    failure = stopped or failure
    if failure:
        code, output, events = code or 1, failure, [event for event in events if event.get("type") != "result"]
    expired = code and any(m in output.lower() for m in (
        "session not found", "no conversation found", "thread not found"))
    provider_issue = None
    paid = agent == "claude" and quota_sources.paid(events)
    if agent in routing.AGENTS and code != 130 and not expired and (paid or other or not failure):
        provider_issue = routing.observe(agent, code, output, events, started=observation_started, model=model,
                                         substituted=bool(other))
    if paid and not code:  # It ended before the stop: its answer must not look like one of the subscription.
        code, failure = 1, "Stopped: Claude reported paid usage"
    output, usage = cli_events.extract_usage(agent, output, events)
    output = (failure or output)[-MAX_OUTPUT:]
    if testing and reserve and code and provider_issue in ("quota", *routing.UNDATED) and not any((usage or {}).values()):
        store.release_agent_call(task_id, agent)  # Only a test each hour, refused again without any work.
    finished = code == 0 and not timed_out
    if keep and finished:
        keep(output)
    duration = time.monotonic() - started  # Without the reading of the quota, for a recovered call too.
    details = dict(phase=phase or mode, lot=lot, choice=options.index(option) + 1, substitute=other, **cli_events.call_facts(events, model, effort),
                   prompt_chars=len(task), duration=duration, first_event_s=stream.first_event_s, activity=stream.activity.report(), **stream.child, quota=[])
    if checkpoint is not None:  # One write: a stop during the reading of the quota loses nothing else.
        session = None if expired else cli_events.observed_session(agent, events) or checkpoint.get("session")
        store.progress(task_id, checkpoint.get("attempt"), call_details=details, session=session, provider_issue=failure if code == STOPPED else provider_issue if code else None,
                 attempt_metrics=dict(usage=usage, duration=duration) if finished else None)
    details["quota"] = routing.consumption(before, routing.measure(agent), observation_started)
    if checkpoint is not None:
        store.progress(task_id, checkpoint.get("attempt"), call_details=details)
    saved = False
    if not defer_store:
        try:
            store.store_usage(task_id, agent, model or "cli-default", mode, code, timed_out,
                        duration, usage, details=details, **(usage_extra or {}))
            saved = True
        except (sqlite3.Error, OSError):
            print("Unable to save usage metrics", file=sys.stderr)
    return code, output, timed_out, usage, saved


@dataclass(frozen=True)
class Request:
    """One lot to develop, or only to check again, exactly as the caller asked for it."""
    root: str
    agent: str
    task: str
    path: str
    task_id: str
    session_id: str
    commands: list
    timeout: int
    profile: str | None = None
    request_id: object = None
    cancel_event: threading.Event | None = None
    planner: Callable | None = None  # Only the controller plans. Without it, the host reads the whole report.
    validate_only: bool = False
    phase: str | None = None
    scope: list | None = None  # Narrows the approved paths to those of this lot.
    develop_only: bool = False  # Leaves the checks for the tree that will really be delivered.
    batch: int = 0  # Which batch of the policy this lot is.

    def git(self, *args):
        # A lot written ahead is stopped with its agent. Reading what the agent left must still succeed: it is paid.
        return process.git(*args, request_id=self.request_id, cancel_event=None if self.develop_only else self.cancel_event)


def implement(agent, task, path, profile=None, task_id=None, session_id=None,
              request_id=None, cancel_event=None, acceptance_commands=None, acceptance_timeout=None,
              planner=None, validate_only=False, phase=None, scope=None, batch=0):
    task_id = store.resolve_task_id(task_id)
    session_id = store.resolve_task_id(session_id)
    acceptance_commands = settings.validate_acceptance(acceptance_commands)
    if not acceptance_commands:
        raise ValueError("acceptance_commands are required for implementation")
    acceptance_timeout = settings.validate_acceptance_timeout(acceptance_timeout)
    if cancel_event is not None and cancel_event.is_set():
        return "Implementation cancelled before worktree creation.", False
    root = workspace.top_folder(path)
    validate_args({"cwd": root}, task_required=False)
    if os.environ.get("ORCHESTRATOR_CHILD"):
        raise RuntimeError("Recursive implementation refused")
    try:
        with workspace.developer_lock(root):
            report, ok = implement_locked(Request(
                root, agent, task, path, task_id, session_id, acceptance_commands, acceptance_timeout, profile,
                request_id, cancel_event, planner, validate_only, phase, scope, batch=batch))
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
    report, ok = implement_locked(Request(
        root, state["agent"], "", os.path.join(root, origin["path"]), task_id, origin["session"],
        settings.validate_acceptance(json.loads(policy)["commands"]), state["timeout"], state.get("profile"),
        validate_only=True))
    if not ok:
        raise RuntimeError("The local checks no longer pass: " + process.excerpt(report, process.MAX_FAILURE))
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
        saved = workspace.observe(process.git, state["worktree"], state["branch"], ignored=True)
        if not saved.holds(state["base"], state["tree"]):
            raise RuntimeError("HEAD or validated tree changed")
        try:
            # An interrupted integration was already proven when it began.
            workspace.require_proof(state, policy, checked or state["phase"] == "integrating", saved.ignored)
        except workspace.StaleProof:
            # An autonomous task also needs its audit, so its controller runs the checks again.
            if state.get("workflow") or state["phase"] != "validated":
                raise
            state = revalidate(root, task_id, state, policy)
        branch, tree, base = json.loads(policy)["branch"], state["tree"], state["base"]
        interrupted = state["phase"] == "integrating"
        checkout = workspace.observe(process.git, root, branch) if interrupted else None
        if not checkout or not checkout.holds(base, tree):
            store.progress(task_id, phase="integrating")
            workspace.integrate_tree(root, branch, base, tree, interrupted)
        return store.progress(task_id, phase="integrated")


def cleanup_task(root, task_id):
    """Documented for hosts: remove the clean worktree of an integrated task."""
    with workspace.developer_lock(root):
        workspace.cleanup_locked(root, store.progress(task_id), *process.git(root, "rev-parse", "HEAD", "HEAD^{tree}").split())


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
    if os.path.realpath(top) != worktree or not os.path.samefile(common, workspace.checkout_of(root)[1]):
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
    failed = [row for row in results if row["status"] != "PASS"]
    passed = validation.passed(results)
    names = [row["name"] + ": PASS" for row in results if passed and row["status"] == "PASS"]
    return passed, "\n".join(([failure_report(failed, keep_output(worktree, failed))] if failed else []) + names)


def keep_output(worktree, failed):
    """Save all that the failed checks said, since a check with effects cannot run again to be read. Return where.

    The private Git folder of the worktree is outside its tree, and goes away with it."""
    path = os.path.normpath(process.git(worktree, "rev-parse", "--absolute-git-dir").strip() + "/failed-checks.log")
    with open(path, "w", encoding="utf-8") as file:
        file.write("\n".join("%s (%s)\n%s" % (row["name"], row["status"], row.get("output", "")) for row in failed))
    return "Full output: %s\n" % path


def kept_output(worktree):
    """The start and the end of what keep_output saved, and where, or nothing."""
    path = os.path.normpath(process.git(worktree, "rev-parse", "--absolute-git-dir").strip() + "/failed-checks.log")
    try:
        with open(path, encoding="utf-8") as file:
            said = file.read()
        shown = settings.masked(said)
        if shown != said:  # An older version wrote it whole, and an agent can open this path. A stop leaves one or the other.
            Path(path + ".new").write_text(shown, encoding="utf-8")
            os.replace(path + ".new", path)
        return "Full output: %s\n%s" % (path, process.excerpt(shown, process.MAX_FAILURE))
    except OSError:
        return ""


def failure_report(failed, start=""):
    """What the developer gets of these checks after start: each one with its name and an equal part for its cause."""
    failed = sorted(failed, key=lambda row: not row.get("required", True))  # What blocks the delivery comes first.
    titles = ["%s (%s%s):\n" % (process.excerpt(row["name"], 200), row["status"], ", exit code %s" % row["exit_code"] if row.get("exit_code") else "")
              for row in failed]
    room, count = process.MAX_FAILURE - 40 - len(start), len(failed)
    while count > 1 and room - sum(map(len, titles[:count])) < 60 * count:  # A cause cut shorter would say nothing.
        count -= 1
    share = (room - sum(map(len, titles[:count]))) // count - 1
    return start + "\n".join([title + process.excerpt(row.get("output", ""), share) for title, row in zip(titles[:count], failed)]
                     + ["%d more failed checks" % (len(failed) - count)] * (count < len(failed)))


NO_SEARCH = "Gitleaks failed, is absent or lies inside the repository: no change can be searched for secrets. Repair or move it, or set tools.gitleaks to false in config.json, then resume"


def secret_check(worktree, base, tree):
    """A failed check when the change holds a secret, else nothing. A tool that nobody asked for can be absent, not broken."""
    started = time.monotonic()
    found = tools.secrets(worktree, base, tree)
    if found is None:  # The developer cannot repair it: no call is spent.
        raise workspace.Unprovable(NO_SEARCH)
    return [dict(name="gitleaks", status="FAIL", exit_code=1, required=True, seconds=round(time.monotonic() - started, 3),
                 output="Secrets in the change. Remove them and read them from the environment:\n" + "\n".join(found))] if found else []


@metrics.span("validation")
def run_checks(run_git, task_id, state, policy, start_tree, prior, named, intermediate, request_id=None, cancel_event=None):
    """Run the approved commands and checks on the saved tree, without any provider call.

    named is the outside_key of the inputs that the commands name, taken before the first check.
    The tree and the environment must be the same before and after. Return the command records,
    every check result, the output, and on success what this validation depends on.
    """
    config = json.loads(policy)
    checks = config.get("checks", [])  # The caller already refused an invalid profile.
    worktree, base, tree = state["worktree"], state["base"], state["tree"]
    environment, results = workspace.environment_key(worktree, policy), list(prior)
    commands = settings.validate_acceptance(config["commands"])
    # First: a test that fails can print the secret, and its output goes to a file and to the developer.
    secrets = secret_check(worktree, base, tree)
    records, passed, output = ([], False, "") if secrets else process.run_acceptance_commands(
        worktree, commands, state["timeout"], request_id, cancel_event, workspace.tree_environment(worktree, commands))
    if records and not passed:
        output = keep_output(worktree, [dict(name="acceptance", status="FAIL", output=output)]) + output
    if secrets:
        results += secrets
        output = failure_report(secrets, keep_output(worktree, secrets))
    elif checks and passed:
        passed, details = supplemental_checks(worktree, tree, start_tree, task_id, checks, results,
                                              workspace.changed_files(worktree, base, tree), config, intermediate,
                                              request_id, cancel_event)
        output = output + "\n" + details if passed else details  # The commands passed: only the failed checks matter.
    after = workspace.observe(run_git, worktree, state["branch"], ignored=True)
    if not after.holds(base, tree):
        raise RuntimeError("Validation changed the developer tree")
    proof = workspace.proof_inputs(worktree, policy, after.ignored) if passed else dict(environment=workspace.environment_key(worktree, policy))
    if proof["environment"] != environment:
        raise RuntimeError("Environment changed during validation")
    if passed and workspace.outside_key(worktree, policy, ignored=()) != named:  # The checks may write ignored files.
        proof["outside"] = None  # Nobody knows which version the checks read.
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
    measured = store.progress(task_id).get("call_details") or {}  # Of a failed call too.
    return authors, dict(code=code, output=output, timed_out=timed_out, usage=usage,
                         duration=measured.get("duration", time.monotonic() - started), attempt_id=attempt)


def developed(state):
    """Whether the developer finished, so that only the checks are missing. A stop can come just after its answer.

    Only a complete answer has attempt_metrics: execute saves them, and each launch clears them.
    """
    return state.get("phase") == "checking" and state.get("exit_code") == 0 or (
        state.get("phase") == "running" and bool(state.get("attempt_metrics")))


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


@dataclass
class Lot:
    """What is known about the lot while it is developed and checked."""
    policy: str
    config: dict
    checks: list
    source_branch: str
    relative_path: str
    base: str
    located: list  # Files that the request names, when they are known.
    previous: dict  # The saved state, empty for a new task.
    branch: str
    worktree: str
    start_tree: str
    tree: str  # The current one.
    results: list = field(default_factory=list)
    named: str | None = None  # The inputs outside Git that the commands name, before the first check.
    call: dict | None = None
    outcome: dict = field(default_factory=lambda: dict(diff_hash=None, acceptance_status="not_run", acceptance=None))

    def snapshot(self, request):
        return workspace.snapshot(request.git, self.worktree, self.base, self.branch)

    def key(self, request, proof):
        return workspace.validation_key(request.root, self.worktree, self.base, self.tree, self.policy, request.task,
                                        request.profile, request.timeout, **proof)


def open_lot(request):
    """Refuse what the policy or the saved state does not allow, then find or create the worktree."""
    root, task_id = request.root, request.task_id
    relative_path = os.path.relpath(request.path, root)
    source_branch, policy = workspace.approved_policy(root, request.commands)
    checkout = workspace.observe(request.git, root, source_branch, ignored=True)
    base = checkout.clean()
    config, checks = json.loads(policy), validation.freeze(policy)
    previous = store.progress(task_id)
    delivered = previous.get("history")
    if delivered and base != delivered[-1]["sha"]:
        raise RuntimeError("HEAD is not the approved commit of the previous lot. Restore it, then resume: " + delivered[-1]["sha"])
    located = previous.get("located") or []
    if "identity" not in previous:
        previous = {}
    if "perimeter" in config and not config.get("paths"):
        config["paths"] = previous["scope"] if request.validate_only else workspace.scope_paths(config, request.task)
    if request.scope:
        config["paths"] = request.scope
    workspace.check_ignored(checkout.ignored, config.get("paths", []))
    identity = task_identity(root, relative_path, source_branch, base, policy, request.session_id)
    if previous:
        if previous["identity"] != identity:
            raise RuntimeError("Task base, checkout, host session or policy changed; preserved worktree")
        if previous["phase"] in ("abandoned", "integrated", "integrating", "blocked"):
            raise RuntimeError("Task is " + previous["phase"])
    if request.validate_only and not (developed(previous) and previous.get("agent") == request.agent):
        raise RuntimeError("No completed implementation to validate")
    branch, worktree, base_tree = prepare_checkout(request.git, root, task_id, request.agent, base, policy, identity,
                                                   previous, dict(path=relative_path, session=request.session_id))
    return Lot(policy, config, checks, source_branch, relative_path, base, located, previous, branch, worktree, base_tree, base_tree)


def record_usage(request, lot):
    call, details = lot.call, store.progress(request.task_id).get("call_details") or {}
    try:
        store.store_usage(
            request.task_id, request.agent,
            details.get("model") or settings.agent_model(request.agent, request.profile, "implement") or "cli-default",
            "implement", call["code"], call["timed_out"], call["duration"], call["usage"],
            session_id=request.session_id, profile=request.profile or settings.DEFAULT_PROFILE, base_commit=lot.base,
            attempt_id=call["attempt_id"], details=details, **lot.outcome)
        return True
    except Exception as exc:
        print("agent-orchestrator: unable to save usage metrics:", exc, file=sys.stderr)
        return False


def preflight(request, lot):
    lot.results, graph_key = validation.preflight(lot.worktree, lot.checks, lot.start_tree, lot.previous.get("graph_key"),
                                                  request.request_id, request.cancel_event)
    store.progress(request.task_id, graph_key=graph_key)
    failed = [row for row in lot.results if row["status"] != "PASS"]
    # A resumed work can hold a secret that no validation has searched yet. An optional check that shows it is kept until the end.
    if failed and lot.start_tree != process.git(lot.worktree, "rev-parse", lot.base + "^{tree}").strip() and (
            tools.secrets(lot.worktree, lot.base, lot.start_tree) != []):
        for row in failed:
            row["output"] = "Not shown: the change held a secret, or it could not be searched"
    if not validation.passed(lot.results):
        raise RuntimeError("Preflight failed: " + failure_report(failed))
    ran = any(not result.get("reused") for result in lot.results)
    if ran and lot.snapshot(request) != lot.start_tree:
        raise RuntimeError("Preflight changed the checkout")


# From the rules of Ponytail and Code Simplifier (both compared in docs/roadmap/18-local-tools-context.md).
SIMPLE = ("Make the smallest change that is complete: reuse what this project, its dependencies and the standard library already have, "
          "fix a cause once in the shared code, update its callers and tests. Nothing that was not asked. "
          "Keep validation, error handling and readability. "
          "An independent reviewer refuses a change that " + validation.REFUSED + ": check yours against that before you finish. ")


def skill_cards(request, lot):
    """The cards of this lot, as a part of its context. Chosen once: a session and a paid call go on with what they got."""
    text = lot.previous.get("skills_text")
    if text is None:
        receipt, text = skills.select(lot.config, "developer", request.task, lot.config.get("paths") or [], lot.worktree, located=lot.located, batch=request.batch)
        if receipt["mode"] == "DISABLED":
            return ""
        store.progress(request.task_id, skills=receipt, skills_text=text)
    return "\n" + text if text else ""


def develop(request, lot, context, request_hash):
    """Send the work to the developer. Return False when the cancellation came before any process started."""
    previous, context_hash = lot.previous, workspace.fingerprint(SIMPLE + context)
    prompt = request.task + ("\n\nThis worktree only. No commit, merge, push or delegation. Leave changes for review. "
                             "Summarize edits. ") + test_advice(request.agent, request.root, request.commands)
    if previous and previous["agent"] != request.agent:
        previous["session"] = None
        prompt += " Previous developer stopped at tree " + str(previous.get("tree"))
    # A session continues only from what it knows: the same rules, and the tree it left or was writing.
    resumed = previous.get("session") and previous.get("context_hash") == context_hash and (
        previous["phase"] == "running" or previous.get("tree") == lot.start_tree)
    if previous and not resumed:
        previous["session"] = None
    evidence = [(r["name"], r["status"]) for r in lot.results]
    documents = ""
    wanted = [item for item in lot.config.get("docs", []) if item.get("batch", request.batch + 1) == request.batch + 1]
    if not resumed and wanted:
        documents, states = library_docs.gather(wanted)
        store.progress(request.task_id, docs=states)
    prompt += ("" if resumed else "\n" + SIMPLE + "\n" + context + documents) + ("\nCheck data: " + json.dumps(evidence) if evidence else "")
    if request.planner:
        instructions = request.planner(lot.worktree, evidence)
        if not resumed or previous.get("plan") != instructions:
            prompt += "\nPlan: " + instructions
    else:
        store.ensure_agent_budget(request.task_id, [request.agent])
    authors, call = run_developer(
        request.agent, prompt, os.path.normpath(os.path.join(lot.worktree, lot.relative_path)), request.profile,
        request.task_id, previous, request.phase, request.request_id, request.cancel_event,
        scope=lot.config.get("paths"), request_hash=request_hash, context_hash=context_hash)
    if (call["code"], call["output"]) == (130, process.CANCELLED):
        # Nothing ran: no usage, no contributor and no failed attempt to remember.
        store.progress(request.task_id, phase="failed", exit_code=130, authors=authors)
        return False
    lot.call, lot.tree = call, lot.snapshot(request)
    if lot.tree == lot.start_tree:
        store.progress(request.task_id, authors=authors)
    return True


def judge_call(request, lot):
    """Save what the call left. Return its state, and a final answer when no check must follow."""
    call, task_id = lot.call, request.task_id
    code, output, tree = call["code"], call["output"], lot.tree
    state = store.progress(task_id, call["attempt_id"], phase="checking", tree=tree, timeout=request.timeout,
                           exit_code=124 if call["timed_out"] else code)
    files, paths = workspace.changed_files(lot.worktree, lot.base, tree), lot.config.get("paths")
    if not code and not files:
        activity = (state.get("call_details") or {}).get("activity") or {}
        raise RuntimeError("Empty implementation: {} refused actions. The agent said: {}".format(
            activity.get("refused") or 0, process.redacted(output[-300:].strip()) or "nothing"))
    if paths and not all(workspace.in_scope(path, paths) for path in files):
        raise RuntimeError("Scope changed; replan before running checks")
    validation.check_rules(lot.worktree, lot.config, files)
    lot.outcome["diff_hash"] = hashlib.sha256((lot.base + ":" + tree).encode("ascii")).hexdigest()
    issue = provider_refusal(task_id, request.agent, code, output)
    if issue:
        if code != 126:
            record_usage(request, lot)
        store.progress(task_id, phase="quota_wait", diff_hash=lot.outcome["diff_hash"], provider_issue=issue)
        return state, (f"Subscription preflight: {issue}. Worktree preserved.", False)
    if request.develop_only:
        ready = record_usage(request, lot) and not code and not call["timed_out"]
        # An interrupted development can continue. A failed one leaves the lot to the usual route.
        store.progress(task_id, phase="ahead" if ready else "running" if code == 130 else "failed")
        return state, (output, ready)
    return state, None


def check_lot(request, lot, state):
    """Run the approved checks on the tree of the call, and save the verdict with everything it depends on."""
    task_id, call, tree, outcome = request.task_id, lot.call, lot.tree, lot.outcome
    records, report, proof = [], "", None
    outcome["acceptance_status"] = "skipped"
    if call["code"] == 0 and not call["timed_out"]:
        outcome["acceptance_status"] = "failed"
        intermediate = request.planner and state.get("index", 0) + 1 < len(lot.config.get("batches", []))
        records, results, report, proof = run_checks(request.git, task_id, state, lot.policy, lot.start_tree, lot.results,
                                                     lot.named, intermediate, request.request_id, request.cancel_event)
        store.progress(task_id, checks=[{k: v for k, v in r.items() if k != "output"} for r in results])
        if workspace.observe(request.git, request.root, lot.source_branch).clean() != lot.base:
            raise RuntimeError("Source repository changed during implementation")
        if workspace.approved_policy(request.root, request.commands)[1] != lot.policy:
            raise RuntimeError("Policy changed")
        outcome.update(acceptance=records, acceptance_status="passed" if proof else "failed")
    valid = record_usage(request, lot) and outcome["acceptance_status"] == "passed"
    failure = workspace.fingerprint([tree, call["code"], outcome["acceptance_status"], [r["exit_code"] for r in records]])
    repeats = lot.previous.get("repeats", 0) + 1 if lot.previous.get("failure") == failure else 1
    store.progress(task_id, phase="validated" if valid else "blocked" if repeats >= 3 else "failed",
                   failure=failure, repeats=repeats, diff_hash=outcome["diff_hash"],
                   key=lot.key(request, proof) if valid and not lot.checks else None,
                   validation=[dict(command=r["argv"][0], exit_code=r["exit_code"],
                                    seconds=r["duration_seconds"], **{k: r[k] for k in ("no_test",) if k in r}) for r in records],
                   profile=request.profile, attempt_metrics=None, **(proof if valid else {}))
    return (process.excerpt(report, process.MAX_FAILURE) if request.planner or request.validate_only else host_report(request, lot, len(records), report)), valid


def host_report(request, lot, commands, report):
    # A validation has just searched this tree. It fails before any command when it found a secret.
    status = lot.outcome["acceptance_status"]
    found = tools.secrets(lot.worktree, lot.base, lot.tree) if status == "skipped" else [report] * (status == "failed" and not commands)
    if found or found is None:  # The change and the words of its author can hold the value.
        return (f"Worktree: {lot.worktree}\nTask ID: {request.task_id}\nAcceptance: {lot.outcome['acceptance_status']} ({commands} commands)\n"
                "The diff and the answer are not shown: " + ("they hold secrets.\n" + "\n".join(found) if found else "Gitleaks failed."))
    try:
        diff = request.git(lot.worktree, "diff", "--no-ext-diff", "--binary", "--full-index", lot.base, lot.tree, "--")
    except process.TooLong:  # The verdict stands without it.
        diff = "[too large to show: read it in the worktree]"
    if len(diff) > MAX_OUTPUT:
        diff = diff[:MAX_OUTPUT] + "\n...[full diff in worktree]"
    return (f"Agent: {request.agent}\nExit code: {lot.call['code']}\nWorktree: {lot.worktree}\nBranch: {lot.branch}\n"
            f"Base commit: {lot.base}\nTree: {lot.tree}\nTask ID: {request.task_id}\nDiff:\n{diff}\n"
            f"Acceptance: {lot.outcome['acceptance_status']} ({commands} commands)\n"
            f"{process.excerpt(report, process.MAX_ACCEPTANCE_OUTPUT)}\nAgent response:\n{lot.call['output']}")


def implement_locked(request):
    """Develop then check one lot in its worktree. The caller holds the developer lock."""
    lot = open_lot(request)
    previous = lot.previous
    try:
        if previous:
            lot.start_tree = lot.tree = lot.snapshot(request)
        # The tree of a developer that was stopped with its controller is not saved yet: it is the one of the worktree.
        done = (developed(previous) or previous.get("phase") == "validated" and previous.get("exit_code") == 0) and (
            previous["phase"] == "running" or previous.get("tree") == lot.tree)
        if request.validate_only and not done:
            raise RuntimeError("Completed developer tree changed")
        # An expired validation is in phase checking: only new tests can restore it.
        if not lot.checks and done and previous["phase"] == "validated" and previous.get("key") and (
                previous["key"] == lot.key(request, workspace.proof_inputs(lot.worktree, lot.policy))):
            return "Reused validated tree {} in {}".format(lot.tree, lot.worktree), True
        lot.named = workspace.outside_key(lot.worktree, lot.policy, ignored=())
        if lot.checks:
            preflight(request, lot)
        if not request.validate_only:
            context = validation.context(lot.worktree, lot.config, lot.located, request.agent, request.task) + skill_cards(request, lot)
            request_hash = workspace.fingerprint([request.task, request.agent, request.profile, context])
            done = done and previous.get("request_hash") == request_hash
        if done:
            saved = previous.get("attempt_metrics") or {}
            lot.call = dict(code=0, output="Recovered completed CLI call. Review the saved worktree.", timed_out=False,
                            usage=saved.get("usage"), duration=saved.get("duration", 0.0),
                            attempt_id=previous.get("attempt_id"))
        elif tools.unguarded():  # Known before the work: no call is spent.
            raise workspace.Unprovable(NO_SEARCH)
        elif not develop(request, lot, context, request_hash):
            return process.CANCELLED + " Worktree: " + lot.worktree, False
        state, answer = judge_call(request, lot)
        return answer or check_lot(request, lot, state)
    except workspace.Unprovable:
        if lot.call:  # The work is complete: once the install is corrected, a resume only checks it.
            record_usage(request, lot)
        raise
    except Exception as exc:
        call = lot.call
        if call:
            record_usage(request, lot)
            store.progress(request.task_id, call["attempt_id"], phase="failed", validation_error=True, error=str(exc)[:500])
        elif request.planner:
            raise
        # After a launch, even a Git error must name the worktree that was kept.
        searched = call and tools.secrets(lot.worktree, lot.base, lot.tree) == []
        return ("Agent: {}\nWorktree: {}\nBranch: {}\nBase commit: {}\n"
                "The worktree was preserved for inspection. Error collecting the final report: {}\n"
                "Agent response:\n{}".format(request.agent, lot.worktree, lot.branch, lot.base, exc,
                                             call["output"] if searched else
                                             "(not shown: secrets were found, or the search failed)" if call else "(agent did not start)"), False)
