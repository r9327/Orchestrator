"""Run every control of a delivery, the same ones as CI: lint, types, tests, launcher, whitespace. No AI."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CONTROLS = (
    ("lint", [sys.executable, "-m", "ruff", "check", "."]),
    ("types", [sys.executable, "-m", "pyright"]),
    ("whitespace", ["git", "diff", "--check", "HEAD"]),
    ("compile", [sys.executable, "-m", "compileall", "-q", "src", "scripts"]),
    ("launcher", ["pwsh", "-NoProfile", "-File", "scripts/test-launcher.ps1"]),
    ("tests", [sys.executable, "scripts/parallel_tests.py"]),
)


def main():
    """A launcher that cannot run here is said, never counted as passed. On Windows it is required."""
    failed = []
    for name, argv in CONTROLS:
        if name == "launcher" and os.name != "nt" and not shutil.which("pwsh"):
            print("launcher: NOT_RUN, it needs PowerShell 7 on Windows", flush=True)
            continue
        print(name + ": " + " ".join(argv[1:] if argv[0] == sys.executable else argv), flush=True)
        try:
            code = subprocess.run(argv, cwd=ROOT).returncode
        except OSError as exc:
            code = exc
        if code:
            failed.append(name)
    print("FAILED: " + ", ".join(failed) if failed else "All the controls that ran have passed", flush=True)
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
