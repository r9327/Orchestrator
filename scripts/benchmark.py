"""Measure standalone CLI preflight on an isolated local checkout, Linux/macOS."""
import json
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import tempfile
import time

with tempfile.TemporaryDirectory() as tmp:
    repo = Path(tmp, "repo")
    subprocess.run(["git", "init", "-q", "-b", "work/demo", repo], check=True)
    subprocess.run(["git", "-C", repo, "-c", "user.name=Test", "-c", "user.email=t@example.org",
                    "commit", "-qm", "seed", "--allow-empty"], check=True)
    policy = Path(tmp, "policy.json")
    policy.write_text(json.dumps(dict(repo=str(repo), paths=["example.py"], branch="work/demo",
                                      commands=[[sys.executable, "--version"]])))
    def measure(args):
        samples = []
        start_cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
        for _ in range(5):
            start = time.monotonic()
            subprocess.run([sys.executable, "-B", "-m", "src.cli", *args],
                           stdout=subprocess.DEVNULL, check=True)
            samples.append(round(1000 * (time.monotonic() - start), 1))
        cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
        print(args[0], "median ms", statistics.median(samples), "peak RSS", cpu.ru_maxrss,
              "mean CPU ms", round(200 * (cpu.ru_utime + cpu.ru_stime -
                                          start_cpu.ru_utime - start_cpu.ru_stime), 1))
    measure(["--help"])
    measure(["--dry-run", "--repo", str(repo), "--branch", "work/demo", "--policy", str(policy)])
