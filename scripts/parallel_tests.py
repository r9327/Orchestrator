"""Run the tests on all the cores: every one, or only those of the named modules. Standard library, no provider."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
GROUP = 3  # Small groups keep every core busy until the end. Each one costs the start of a Python.


def names(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from names(item)
        else:
            yield item.id()


def module(name):
    """tests/test_store.py, test_store.py, tests.test_store and test_store all name the same module."""
    return Path(name).stem if name.endswith(".py") else name.removeprefix("tests.")


def run(group):
    result = subprocess.run([sys.executable, "-m", "unittest", "-v", *group], cwd=ROOT, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONPATH=os.pathsep.join((str(ROOT), str(ROOT / "tests")))))
    ran = re.search(r"^Ran (\d+) test", result.stderr, re.MULTILINE)
    return result.returncode, int(ran[1]) if ran else 0, result.stderr


def main(modules):
    started = time.monotonic()
    sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
    os.chdir(ROOT)
    loader = unittest.TestLoader()
    chosen = {name: list(names(loader.loadTestsFromName(module(name)))) for name in modules} if modules else {
        "tests": list(names(loader.discover("tests")))}
    empty = [name for name, tests in chosen.items() if not tests]
    if empty:
        print("No test in: " + ", ".join(empty))
        return 1
    found = list(dict.fromkeys(name for tests in chosen.values() for name in tests))
    with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
        results = list(pool.map(run, (found[i:i + GROUP] for i in range(0, len(found), GROUP))))
    for code, _, output in results:
        if code:
            print(output)
    skipped = [line for *_, output in results for line in output.splitlines() if " ... skipped " in line]
    print(*skipped, sep="\n")
    ran, failed = sum(count for _, count, _ in results), sum(bool(code) for code, *_ in results)
    print("{} tests found, {} run, {} skipped, {} failed groups, {:.0f} s".format(
        len(found), ran, len(skipped), failed, time.monotonic() - started))
    return int(bool(failed) or ran != len(found))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
