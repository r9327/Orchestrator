"""Route B: write the next independent lot while the other provider reviews the current one.

It makes no call that the sequential route does not make. The same provider writes both lots, so the
other one stays independent for the whole delivery. The lot written ahead has its own state and its own
worktree. It joins the delivery only on top of the approved commit, then passes the usual checks and review.
"""
import contextlib
import contextvars
import json
import os
from pathlib import Path
import re
import subprocess
import threading

from . import engine, process, settings, store, tools, validation, workspace

INLINE_PLAN = "Before editing, plan briefly against the criteria."


def lot_id(task, index):
    """The state of a lot written ahead. Its calls are charged to the task."""
    return "%s#%d" % (task, index)


def independent(root, current, following):
    """Whether no file of the next lot names a module of the current one: it would be written against code that is about to change.

    The policy states that the lots are independent. This finds an oversight in the files that exist. A namesake only makes
    the lots follow each other, as they do without this route.
    """
    try:
        texts = [Path(root, name).read_bytes() for name in following if Path(root, name).is_file()]
        tracked = process.git(root, "--literal-pathspecs", "ls-files", "-z", "--", *current).split("\0")
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        return False
    words = {word for name in [*current, *tracked] if name and not name.endswith("/") for word in (tools.module(name), Path(name).stem)}
    if not words:
        return True
    used = re.compile(r"(?<!\w)(?:%s)(?!\w)" % "|".join(map(re.escape, sorted(words))))
    return not any(used.search(text.decode("utf-16" if text.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8", "replace")) for text in texts)


def ready(lot):
    """Whether this lot is developed. A crash can come after its result and before its last phase."""
    return lot.get("phase") in ("ahead", "merging") or lot.get("phase") == "checking" and lot.get("exit_code") == 0


def written(task, index):
    """Whether the development of this lot is already paid."""
    lot = store.progress(lot_id(task, index))
    return ready(lot) or engine.developed(lot)


@contextlib.contextmanager
def ahead(root, task, request, index, state):
    """Develop one lot while the caller, who holds the developer lock, waits for a review of state."""
    lot = lot_id(task, index)
    # Once the review is made, only a lot that was stopped while an agent wrote it is worth waiting for.
    unfinished = ("running",) if validation.audit_passed(state) else (None, "creating", "running")
    if store.progress(lot).get("phase") not in unfinished:
        yield
        return
    policy, cancel = settings.trusted_policy(), threading.Event()

    def develop():
        try:
            engine.implement_locked(engine.Request(
                root, state["agent"], request, root, lot, task, settings.validate_acceptance(policy["commands"]),
                state["timeout"], settings.work_profile(policy), cancel_event=cancel, planner=lambda *_: INLINE_PLAN,
                phase="implement", scope=policy["batch_paths"][index], develop_only=True, batch=index))
        except Exception as exc:  # The review goes on. This lot is then developed in its turn.
            store.progress(lot, phase="failed", error=process.redacted(str(exc)))

    # The same context: its agent holds the same repository lock.
    worker = threading.Thread(target=contextvars.copy_context().run, args=(develop,), name="ahead " + lot)

    def wait():
        while worker.is_alive():  # Without a limit, Windows would hold back an interruption.
            worker.join(.2)
    worker.start()
    try:
        try:
            yield
        except Exception:
            wait()  # A refused review says nothing about this lot.
            raise
        wait()
    finally:
        if worker.is_alive():
            cancel.set()
            process.stop_active_children()
            worker.join()


def adopt(root, task, index):
    """Move the lot written ahead onto the approved commit, and make it the current lot.

    Its checks and its review follow on the whole tree: those of the separate lots prove nothing here.
    An interruption at any point is completed by the next run.
    """
    name = lot_id(task, index)
    with workspace.developer_lock(root):
        state, lot = store.progress(task), store.progress(name)
        if state.get("agent") or not ready(lot):
            return
        raw = os.environ["ORCHESTRATOR_POLICY"]
        source = json.loads(raw)["branch"]
        head, folder = workspace.observe(process.git, root, source).clean(), lot["worktree"]
        if head != state["history"][-1]["sha"] or process.git(root, "rev-parse", head + "^").strip() != lot["base"]:
            raise RuntimeError("HEAD is not the approved commit that follows the base of the next lot. Worktree preserved: " + folder)
        changed = "The next lot changed after its development. Worktree preserved: " + folder
        files = workspace.changed_files(folder, lot["base"], lot["tree"])
        if lot["phase"] == "checking" and not (files and all(workspace.in_scope(path, lot["scope"]) for path in files)):
            store.progress(name, phase="failed")
            return
        checkout = workspace.observe(process.git, folder, lot["branch"], ignored=True)
        merged = lot["phase"] == "merging" and checkout.head == head
        if not merged and (checkout.head != lot["base"] or not checkout.holds(lot["base"], lot["tree"]) and (
                lot["phase"] != "merging" or workspace.unknown_changes(
                    folder, lot["tree"], head, workspace.changed_files(root, lot["base"], head)))):
            raise RuntimeError(changed)
        lot = store.progress(name, phase="merging")
        if not merged:
            workspace.check_ignored(checkout.ignored, [*files, *workspace.changed_files(root, lot["base"], head)])
            # Starting again from the saved tree makes an interrupted merge harmless.
            process.git(folder, "read-tree", "--reset", "-u", lot["tree"])
            process.git(folder, "read-tree", "-m", "-u", "--aggressive", lot["base"], lot["tree"], head)
            # A conflict is refused here, before the branch moves.
            lot = store.progress(name, merged=process.git(folder, "write-tree").strip())
            process.git(folder, "update-ref", "refs/heads/" + lot["branch"], head, lot["base"])
        tree = lot["merged"]
        if not workspace.observe(process.git, folder, lot["branch"]).holds(head, tree):
            raise RuntimeError(changed)
        if not all(workspace.in_scope(path, lot["scope"]) for path in workspace.changed_files(folder, head, tree)):
            raise RuntimeError("The next lot leaves its scope once merged. Worktree preserved: " + folder)
        moved = dict(lot, **state, base=head, tree=tree, phase="checking", session=None, planning="inline", plan=INLINE_PLAN,
                     identity=engine.task_identity(root, lot["origin"]["path"], source, head, raw, task))
        if not store.swap((task, state, moved), (name, lot, dict(lot, phase="adopted"))):
            raise RuntimeError("Another controller moved this task")
