"""Shared preparations of the tests: repositories, simulated providers, and the base classes. No test here."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from src import cli, controller as c, engine, process, routing, settings, store, tools, validation

REAL_EXECUTE = engine.execute


def seed_repository(path, branch, files):
    """Create a committed repository with three Git processes. On Windows each one is slow."""
    path = Path(path)
    subprocess.run(["git", "init", "-q", "-b", branch, str(path)], check=True)
    with open(path / ".git" / "config", "a", encoding="utf-8") as config:
        config.write("[user]\nname = Test\nemail = test@example.invalid\n[commit]\ngpgsign = false\n")
    for name, text in files.items():
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_text(text, encoding="utf-8")
    subprocess.run(["git", "-C", str(path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(path), "commit", "-q", "-m", "seed"], check=True)
    return str(path)


def write_link(repository, name, target):
    """Create a link as Git does here. On Windows, without a privilege, it is a file that holds its target."""
    path = Path(repository, name)
    path.unlink(missing_ok=True)
    if os.name != "nt":
        path.symlink_to(target)
        return
    path.write_bytes(target.encode())
    git = ["git", "-C", str(repository)]
    subprocess.run([*git, "config", "core.symlinks", "false"], check=True)
    blob = subprocess.run([*git, "hash-object", "-w", "--no-filters", name], check=True, capture_output=True, text=True).stdout.strip()
    subprocess.run([*git, "update-index", "--add", "--cacheinfo", "120000,{},{}".format(blob, name)], check=True)


def window(name, *, status="allowed", used=None, reset=None, seen=100, model=None):
    return dict(group="subscription", window=name, status=status, used=used, reset=reset,
                observed=seen, model=model, source="fixture")


# What a real account reading reports when no paid credit can be used.
NO_CREDITS = window("billing-credits")


def line(**event):
    return json.dumps(event).encode() + b"\n"


def record_launch(agent, args, kwargs):
    if kwargs.get("reserve"):
        store.reserve_agent_calls(kwargs.get("task_id") or args[2], [agent])


class WorkflowCase(unittest.TestCase):
    """One approved lot on a real repository, with simulated providers."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        self.repo = str(home / "project")
        seed_repository(self.repo, "work/demo", {"AGENTS.md": "exact test rule"})
        self.base = process.git(self.repo, "rev-parse", "HEAD").strip()
        self.enterContext(patch.object(settings, "HOME", str(home)))
        self.enterContext(patch.object(store, "USAGE_DB", str(home / "db")))
        self.policy = dict(repo=self.repo, branch="work/demo", paths=["answer"], commit=True, quota_wait_seconds=0,
                           commands=[[sys.executable, "-c", "assert open('answer').read().strip() == 'yes'"]])
        self.enterContext(patch.dict(os.environ, ORCHESTRATOR_POLICY=json.dumps(self.policy)))
        for name in settings.BILLING:  # Nor a paid access of the shell that runs the tests.
            os.environ.pop(name, None)
        self.enterContext(patch.object(c.routing, "preflight", return_value="ready"))
        self.enterContext(patch.object(engine, "sandbox_starts", return_value=None))  # Never the installed Codex.
        self.enterContext(patch.dict(settings.TOOLS, dict.fromkeys(tools.NAMES, False)))  # Nor an installed tool.
        self.enterContext(patch.object(c.routing.quota_sources, "read_codex", return_value=("account", [NO_CREDITS], ())))
        self.calls = []
        self.answers = ["yes"]
        self.defects = []
        def fake(agent, prompt, mode, cwd, *args, **kwargs):
            record_launch(agent, args, kwargs)
            self.calls.append(mode)
            if mode == "research":
                if prompt.startswith("Plan"):
                    self.assertEqual("exact test rule" in prompt, agent != "codex")  # Codex loads the root rules itself.
                    text = "write answer"
                else:
                    issue = self.defects.pop(0) if self.defects else ""
                    given = json.loads(prompt.split("\n", 1)[1])
                    red = "".join(", %s is not from the change" % row["name"] for row in given.get("checks", []) if row["status"] == "FAIL")
                    text = json.dumps(dict(tree=given["tree"],
                        status="FAIL" if issue else "PASS", findings=issue,
                        evidence={k: "answer checked against test for " + k + red for k in validation.AUDIT_AREAS}))
            else:
                value = self.answers.pop(0)
                if value == "quota":
                    Path(cwd, "answer").write_text("partial")
                    c.routing.observe(agent, 1, "quota exceeded")
                    return 1, "quota exceeded", False, {}, True
                Path(cwd, "answer").write_text(value)
                text = "done"
            return 0, text, False, {}, True
        self.enterContext(patch.object(engine, "execute", side_effect=fake))

    def go(self):
        return c.run(self.repo, "ticket", "write answer")

    def sync(self, **changes):
        self.policy.update(changes)
        os.environ["ORCHESTRATOR_POLICY"] = json.dumps(self.policy)

    def used(self, task="ticket"):
        return store.used_slots(task)[0]


class LaunchCase(WorkflowCase):
    """The real launch of a call, with a local program in place of the provider."""
    def setUp(self):
        super().setUp()
        self.gate = {"codex": "ready", "claude": "ready"}
        self.enterContext(patch.object(engine, "cli_command", side_effect=lambda agent, *a: [
            sys.executable, "-c", "print('ok')", "--", agent]))
        self.enterContext(patch.object(routing, "check", side_effect=lambda agent, *a, **k: (self.gate[agent], None)))
        self.enterContext(patch.object(engine, "execute", REAL_EXECUTE))

    def ask(self, agent="codex", **extra):
        return engine.execute(agent, "look", "research", self.repo, 60, task_id="ticket", reserve=True, **extra)

    def write(self, task="ticket", **extra):
        return engine.implement("codex", "look", self.repo, None, task, "chat", acceptance_commands=self.policy["commands"], **extra)


class PerimeterCase(WorkflowCase):
    """The command line with a profile that approves a perimeter, not the files of one request."""
    def setUp(self):
        super().setUp()
        self.profile = Path(self.repo).parent / "it's a profile.json"
        self.target = "src/a.py"
        self.asked = []
        audit = engine.execute.side_effect

        def fake(agent, prompt, mode, cwd, *args, **kwargs):
            if mode == "research":
                code, text, *rest = audit(agent, prompt, mode, cwd, *args, **kwargs)
                return code, text.replace("answer checked", self.target + " checked"), *rest
            record_launch(agent, args, kwargs)
            self.asked.append(prompt)
            Path(cwd, "src").mkdir(exist_ok=True)
            Path(cwd, self.target).write_text("new")
            return 0, "done", False, {}, True
        self.enterContext(patch.object(engine, "execute", side_effect=fake))
        self.policy.pop("paths")
        self.policy.update(perimeter=["src/", "setup.cfg"], commands=[[sys.executable, "--version"]])

    def cli(self, prompt, *extra, **changes):
        self.profile.write_text(json.dumps(dict(self.policy, **changes)))
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            code = cli.main(["--policy", str(self.profile), "--prompt", prompt, *extra])
        out, err = ([json.loads(line) for line in text.getvalue().splitlines() if line.startswith("{")]
                    for text in (out, err))
        return code, out, err[-1] if err else {}

    def sources(self, **files):
        Path(self.repo, "src").mkdir(exist_ok=True)
        for name, text in files.items():
            Path(self.repo, "src", name + ".py").write_text(text)
        process.git(self.repo, "add", ".")
        process.git(self.repo, "commit", "-qm", "sources")


class ReviewCase(WorkflowCase):
    """What the reviewer was given."""
    def add(self, **files):
        for name, text in files.items():
            path = Path(self.repo, name.replace("__", "/").replace("_py", ".py").replace("_md", ".md"))
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, encoding="utf-8")
        process.git(self.repo, "add", ".")
        process.git(self.repo, "commit", "-m", "files")

    def reviews(self):
        """Phase, prompt and evidence of each review."""
        return [(call.kwargs["phase"], call.args[1], json.loads(call.args[1].split("\n", 1)[1]))
                for call in engine.execute.call_args_list if call.args[2] == "research" and not call.args[1].startswith("Plan")]


class RoutingCase(unittest.TestCase):
    """The routing on an empty record of quotas, with a Codex account that answers."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        process.git(self.root, "init", "-q")
        self.enterContext(patch.object(store, "USAGE_DB", os.path.join(self.root, "usage.db")))
        self.read = self.enterContext(patch.object(routing.quota_sources, "read_codex", return_value=("account", [NO_CREDITS], ())))
        self.auth = routing.preflight
        self.probe = self.enterContext(patch.object(routing, "preflight", return_value="ready"))

    def choose(self, now=101, authors=()):
        self.roles = routing.choose(getattr(self, "roles", {}).get("last_worker"), now, authors=authors)
        return self.roles


class CallCase(unittest.TestCase):
    """One provider call, played by a script."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.enterContext(patch.object(store, "USAGE_DB", str(Path(folder.name, "u.db"))))
        self.enterContext(patch.object(engine, "launch_refusal", return_value=None))
        self.enterContext(patch.object(routing, "measure", return_value=[]))

    def call(self, script, agent="claude", cancel=None, **options):
        with patch.object(engine, "cli_command", return_value=[sys.executable, "-c", script]):
            return engine.execute(agent, "work", "research", self.folder, 30, task_id="t", cancel_event=cancel, **options)
