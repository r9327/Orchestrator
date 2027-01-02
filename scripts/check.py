"""Run every control of a delivery, the same ones as CI: lint, types, whitespace, launcher, tests. No AI."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CONTROLS = dict(
    lint=[sys.executable, "-m", "ruff", "check", "."],
    types=[sys.executable, "-m", "pyright"],
    whitespace=["git", "diff", "--check", "HEAD"],
    launcher=["pwsh", "-NoProfile", "-File", "scripts/test-launcher.ps1"],
    tests=[sys.executable, "scripts/parallel_tests.py"],
)


def main():
    """A launcher that cannot run here is said, never counted as passed. On Windows a missing PowerShell 7 is an error."""
    failed = []
    for name, argv in CONTROLS.items():
        if name == "launcher" and os.name != "nt" and not shutil.which("pwsh"):
            print("launcher: NOT_RUN, it needs PowerShell 7 on Windows", flush=True)
            continue
        print(name, flush=True)
        if subprocess.run(argv, cwd=ROOT).returncode:
            failed.append(name)
    print("FAILED: " + ", ".join(failed) if failed else "All the controls that ran have passed", flush=True)
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
