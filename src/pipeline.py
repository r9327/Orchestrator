"""Route B: write the next independent lot while the other provider reviews the current one.

It makes no call that the sequential route does not make. The same provider writes both lots, so the
other one stays independent for the whole delivery. The lot written ahead has its own state and its own
worktree. It joins the delivery only on top of the approved commit, then passes the usual checks and review.
"""
import contextlib
import json
import os
import threading

from . import engine, process, settings, store, workspace

INLINE_PLAN = "Before editing, plan briefly against the criteria."


def lot_id(task, index):
    """The state of a lot written ahead. Its calls are charged to the task."""
    return "%s#%d" % (task, index)


def written(task, index):
    """Whether the development of this lot is already paid."""
    return store.progress(lot_id(task, index)).get("phase") in ("ahead", "merging")


@contextlib.contextmanager
def ahead(root, task, request, index, state):
    """Develop one lot while the caller, who holds the developer lock, waits for a review of state."""
    lot = lot_id(task, index)
    if store.progress(lot).get("phase") not in (None, "creating", "running"):
        yield
        return
    policy, cancel = settings.trusted_policy(), threading.Event()

    def develop():
        try:
            engine.implement_locked(engine.Request(
                root, state["agent"], request, root, lot, task, settings.validate_acceptance(policy["commands"]),
                state["timeout"], settings.work_profile(policy), cancel_event=cancel, planner=lambda *_: INLINE_PLAN,
                phase="implement", scope=policy["batch_paths"][index], develop_only=True))
        except Exception as exc:  # The review goes on. This lot is then developed in its turn.
            store.progress(lot, phase="failed", error=process.redacted(str(exc)))

    worker = threading.Thread(target=develop, name="ahead " + lot)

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
        if state.get("agent") or lot.get("phase") not in ("ahead", "merging"):
            return
        raw = os.environ["ORCHESTRATOR_POLICY"]
        source = json.loads(raw)["branch"]
        head, folder = workspace.clean_head(process.git, root, source), lot["worktree"]
        if process.git(root, "rev-parse", head + "^").strip() != lot["base"]:
            raise RuntimeError("The approved commit does not follow the base of the next lot. Worktree preserved: " + folder)
        if lot["phase"] == "ahead":
            if workspace.snapshot(process.git, folder, lot["base"], lot["branch"]) != lot["tree"]:
                raise RuntimeError("The next lot changed after its development. Worktree preserved: " + folder)
            lot = store.progress(name, phase="merging")
        if process.git(folder, "rev-parse", "HEAD").strip() == lot["base"]:
            # Starting again from the saved tree makes an interrupted merge harmless.
            process.git(folder, "read-tree", "--reset", "-u", lot["tree"])
            process.git(folder, "read-tree", "-m", "-u", "--aggressive", lot["base"], lot["tree"], head)
            process.git(folder, "write-tree")  # Refuses a conflict before the branch moves.
            process.git(folder, "update-ref", "refs/heads/" + lot["branch"], head, lot["base"])
        tree = workspace.snapshot(process.git, folder, head, lot["branch"])
        if not all(workspace.in_scope(path, lot["scope"]) for path in workspace.changed_files(folder, head, tree)):
            raise RuntimeError("The next lot leaves its scope once merged. Worktree preserved: " + folder)
        moved = dict(lot, **state, base=head, tree=tree, phase="checking", session=None, planning="inline", plan=INLINE_PLAN,
                     identity=engine.task_identity(root, lot["origin"]["path"], source, head, raw, task))
        if not store.swap((task, state, moved), (name, lot, dict(lot, phase="adopted"))):
            raise RuntimeError("Another controller moved this task")
