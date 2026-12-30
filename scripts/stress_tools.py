"""Load and break the optional local tools, with the real programs and disposable repositories. No AI, no network.

Each line says what was asked, whether the engine kept its promise, and the time. The exit code is 1 when a promise is broken.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import random
import shutil
import string
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from fixtures import seed_repository  # noqa: E402
from src import library_docs, metrics, process, search, settings, tools, validation  # noqa: E402

PARALLEL = 8
# What a broken program does in place of the real one.
FAULTS = dict(crash="import sys; sys.exit(3)", hang="import time; time.sleep(60)", garbage="print('<html>not json')",
              shape="print('{\"unexpected\": 1}')", silent="", flood="print('x' * 5_000_000)")
RESULTS = []


def case(name, work):
    """Run one case. work returns (promise kept, what was seen)."""
    metrics.start()
    start = time.perf_counter()
    try:
        kept, seen = work()
    except Exception as exc:  # A tool must never stop the engine by itself.
        kept, seen = False, "%s: %s" % (type(exc).__name__, str(exc)[:200])
    RESULTS.append(dict(case=name, ok=bool(kept), ms=round((time.perf_counter() - start) * 1000), seen=seen))
    print(json.dumps(RESULTS[-1]), flush=True)


def broken(name, code, seconds=3):
    """Replace one tool by a program that fails. The launcher, its limits and its cleaning stay the real ones."""
    real, binary = process.run_local, tools.program(name)

    def run_local(argv, cwd, timeout, *args, **kwargs):
        if argv[0] == binary:
            argv, timeout = [sys.executable, "-I", "-c", code], seconds
        return real(argv, cwd, timeout, *args, **kwargs)
    return patch.object(process, "run_local", side_effect=run_local)


def module(functions):
    return "".join("def work_%d(value):\n    return value + %d\n\n\n" % (i, i) for i in range(functions))


def outlines(folder):
    def parse(files, functions, expected):
        paths = []
        for number in range(files):
            path = Path(folder, "f%d_%d.py" % (functions, number))
            path.write_text(module(functions), encoding="utf-8")
            paths.append(str(path))
        found = tools.definitions(paths)
        return sum(map(len, found.values())) == expected, "%d definitions, %d expected" % (sum(map(len, found.values())), expected)
    for files, functions in ((1, 50), (20, 50), (tools.MAX_PARSED, 50), (1, 2000)):
        case("ast-grep: %d files of %d functions" % (files, functions), lambda: parse(files, functions, files * functions))
    case("ast-grep: one file too many falls back", lambda: parse(tools.MAX_PARSED + 1, 50, 0))
    case("ast-grep: an answer too long falls back", lambda: parse(tools.MAX_PARSED, 2000, 0))
    one = Path(folder, "one.py")
    one.write_text(module(5), encoding="utf-8")
    for fault, code in FAULTS.items():
        def fall():
            with broken("ast-grep", code):
                found = tools.definitions([str(one)])
            return found == {} and any(name.endswith("failed") for name in metrics.report()["spans"]) or fault == "silent" and found == {}, "no answer"
        case("ast-grep broken: " + fault, fall)


def commit(repository, files):
    """The commits before and after this change."""
    before = process.git(repository, "rev-parse", "HEAD").strip()
    for name, text in files.items():
        Path(repository, name).parent.mkdir(parents=True, exist_ok=True)
        Path(repository, name).write_text(text, encoding="utf-8")
    process.git(repository, "add", ".")
    process.git(repository, "commit", "-qm", "change")
    return before, process.git(repository, "rev-parse", "HEAD").strip()


def gate(folder):
    chosen = random.Random(19)

    def token():
        return "ghp" + "_" + "".join(chosen.choices(string.ascii_letters + string.digits, k=36))  # Fake, and never written whole here.

    def leak(repository, files):
        expected, texts = set(), {}
        for number in range(files):
            name = "src/part%d.py" % number
            texts[name] = module(3) + 'token = "%s"\n' % token()
            expected.add((name, texts[name].count("\n")))
        change = commit(repository, texts)
        found = tools.secrets(repository, *change)
        seen = {(entry.partition(":")[0], int(entry.partition(":")[2].split()[0])) for entry in found or ()}
        return seen == expected, "%s of %d" % (len(seen & expected) if found is not None else "refused, 0", files)

    def clean(repository, files, functions):
        found = tools.secrets(repository, *commit(repository, {"part%d.py" % n: module(functions) for n in range(files)}))
        return found == [], found
    for files in (1, 50, 500):
        repository = seed_repository(Path(folder, "leak%d" % files), "work/x", {"a.py": "a = 1\n"})
        case("gitleaks: %d secrets in %d files" % (files, files), lambda: leak(repository, files))
    for files, functions in ((1000, 3), (1, 100_000)):
        repository = seed_repository(Path(folder, "clean%d" % files), "work/x", {"a.py": "a = 1\n"})
        case("gitleaks: clean change, %d files of %d functions" % (files, functions), lambda: clean(repository, files, functions))
    repository = seed_repository(Path(folder, "gate"), "work/x", {"a.py": "a = 1\n"})
    change = commit(repository, {"b.py": 'token = "%s"\n' % token()})
    for fault, code in FAULTS.items():
        def stop():
            with broken("gitleaks", code):
                found = tools.secrets(repository, *change)
            return found is None, "refused" if found is None else found
        case("gitleaks broken: " + fault, stop)

    def together():
        path = Path(folder, "one.py")
        with ThreadPoolExecutor(PARALLEL) as pool:
            secrets = [pool.submit(tools.secrets, repository, *change) for _ in range(PARALLEL)]
            outline = [pool.submit(tools.definitions, [str(path)]) for _ in range(PARALLEL)]
            good = sum(len(job.result() or ()) == 1 for job in secrets) + sum(len(job.result()) == 1 for job in outline)
        return good == 2 * PARALLEL, "%d right answers of %d" % (good, 2 * PARALLEL)
    case("both tools, %d times each at once" % PARALLEL, together)

    def endurance():
        before = len(os.listdir(tempfile.gettempdir()))
        with ThreadPoolExecutor(4) as pool:
            good = sum(len(found or ()) == 1 for found in pool.map(lambda _: tools.secrets(repository, *change), range(50)))
        left = len(os.listdir(tempfile.gettempdir())) - before
        return good == 50 and left < 5, "%d of 50, %d folders left, peak %d KiB" % (good, left, metrics.peak_kib())
    case("gitleaks: 50 times, 4 at once", endurance)


def reading(folder):
    """What the reviewer has to read about one changed function, with and without ast-grep."""
    files = {"core/engine.py": "def launch(value):\n    return value\n\n\ndef other():\n    return 1\n"}
    for number in range(60):
        used = "engine.launch(1)" if number < 10 else "engine.other()"
        files["app/user%d.py" % number] = "from core import engine\n\n\ndef run():\n    return %s\n" % used
    repository = seed_repository(Path(folder, "reading"), "work/x", files)
    diff = "diff --git a/core/engine.py b/core/engine.py\n--- a/core/engine.py\n+++ b/core/engine.py\n@@ -2 +2 @@\n-    return value\n+    return value + 1\n"
    users = {"app/user%d.py" % number for number in range(10)}

    def compare():
        changed, explained = tools.changed_definitions(diff, repository, repository)
        precise = set(search.uses(repository, changed, ["core/engine.py"])[0])
        text = set(search.related(repository, ["core/engine.py"], [])[0])
        return explained == {"core/engine.py"} and precise == users and users <= text, (
            "%d true users: %d files to read with the tool, %d without" % (len(users), len(precise), len(text)))
    case("ast-grep: true users of a changed function", compare)


def documentation(folder):
    """Context7 with a simulated service: nothing leaves this machine."""
    asked = [dict(library="/owner/name", version="1.0", topic="a public question")]

    def slow(*_):
        time.sleep(30)

    def refused(*_):
        raise ConnectionError("refused")
    for name, service, state in (("silent service", slow, "unavailable"), ("refused connection", refused, "unavailable"),
                                 ("huge answer", lambda *_: "word " * 40000, "fetched")):
        def gather():
            with patch.object(library_docs, "FOLDER", str(Path(folder, name))), patch.object(library_docs, "download", service), \
                    patch.object(library_docs, "MAX_SECONDS", 2):
                text, states = library_docs.gather(asked)
            return states[0]["state"].startswith(state) and len(text) < library_docs.MAX_TEXT + 500, "%s, %d characters" % (states[0]["state"], len(text))
        case("context7: " + name, gather)


def checks(folder):
    """The programs that a policy can name as checks, on a copy of this repository. They are optional: an absent one is NOT_RUN."""
    copy = str(Path(folder, "copy"))
    process.git(str(ROOT), "clone", "-q", str(ROOT), copy)
    tree = process.git(copy, "rev-parse", "HEAD^{tree}").strip()
    for name, argv in (("Ruff", ["ruff", "check", "--no-fix", "--no-cache", "--select", "F", "."]),
                       ("Graphify", ["graphify", "extract", ".", "--code-only"])):
        def approved():
            results, key = validation.preflight(copy, [dict(name=name, stage="before", argv=argv)], tree)
            return validation.passed(results) and (name != "Graphify" or key), results[0]["status"]
        if shutil.which(argv[0]):
            case("%s: this whole repository" % name, approved)
        else:
            print("NOT_RUN: not installed: " + name)


def main():
    settings.TOOLS.clear()  # The settings of this user must not decide of the result.
    absent = [name for name in tools.NAMES if not tools.program(name)]
    if absent:
        print("NOT_RUN: not installed: " + ", ".join(absent))
        return 2
    print(json.dumps({name: subprocess.run([tools.program(name), "--version"], capture_output=True, text=True).stdout.strip()
                      for name in tools.NAMES}))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        for group in (outlines, gate, reading, documentation, checks):
            group(folder)
    failed = [result["case"] for result in RESULTS if not result["ok"]]
    print("%d cases, %d failed" % (len(RESULTS), len(failed)))
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
