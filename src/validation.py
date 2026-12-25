"""Deterministic local checks. Only trusted host configuration supplies argv."""
from fnmatch import fnmatchcase
import json
import os
import sys
from pathlib import Path
import subprocess
import time

if __package__:
    from . import agent_orchestrator as bridge
else:
    import agent_orchestrator as bridge


def atlas(paths, structural=False):
    if not paths or any(p.startswith("-") or ".." in Path(p).parts or Path(p).is_absolute()
                        for p in paths):
        raise ValueError("Atlas requires explicit repository-relative paths")
    python = ["py", "-3.13", "-X", "utf8", "-m"]
    checks = [
        dict(name="Graphify", stage="before", required=structural, json=True,
             argv=python + ["tools.graphify", "build", "--json"], timeout=3600),
    ]
    for action, stage, flags in (("plan", "before", ["--compact", "--startup"]),
                                  ("check", "always", ["--run-tests"]), ("validate", "final", [])):
        checks.append(dict(name=action, stage=stage, json=True,
                           argv=python + ["tools.atlas_doctor", "agent", action, *paths,
                                          "--base-ref", "HEAD", *flags, "--json"]))
    return checks


def freeze(policy):
    data = json.loads(policy)
    checks = data.get("checks", [])
    if "atlas" in data:
        checks = checks + atlas(**data["atlas"])
    seen = set()
    for check in checks:
        bridge.validate_acceptance([check["argv"]])
        bridge.validate_acceptance_timeout(check.get("timeout"))
        if (check["name"] in seen or check["stage"] not in ("before", "always", "target", "final")
                or type(check.get("required", True)) is not bool
                or not set(check.get("needs", ())).issubset(seen)):
            raise ValueError("Invalid check or dependency order")
        seen.add(check["name"])
    return checks


def selected(checks, files, stage):
    targets = [c for c in checks if c["stage"] == "target"]
    def matches(check, path):
        return any(fnmatchcase(path, pattern) for pattern in check.get("paths", []))
    broad = stage == "final" or not files or any(
        path.endswith((".toml", ".ini", ".yaml", ".yml", ".lock", ".json", ".cfg"))
        or Path(path).name.startswith(("requirements", "setup.", "conftest"))
        or not any(matches(c, path) for c in targets) for path in files)
    for check in checks:
        kind = check["stage"]
        if stage == "before":
            if kind == "before":
                yield check
        elif kind == "always" or (kind == "final" and broad) or (
                kind == "target" and (broad or any(matches(check, p) for p in files))):
            yield check


def run(root, checks, files, stage, request=None, cancel=None, prior=()):
    results = []
    statuses = {r["name"]: r["status"] for r in prior}
    for check in selected(checks, files, stage):
        start = time.monotonic()
        cwd = (Path(root) / check.get("cwd", ".")).resolve()
        name = check["name"]
        status, code, output = "NOT_RUN", None, ""
        if (cwd.is_relative_to(Path(root).resolve()) and cwd.is_dir()
                and all(statuses.get(n) == "PASS" for n in check.get("needs", ()))
                and not (cancel and cancel.is_set())):
            try:
                code, output, _ = bridge.run_local(check["argv"], str(cwd),
                    check.get("timeout", 900), request, cancel)
                status = "FAIL" if code else "PASS"
                if not code and check.get("json"):
                    status = "FAIL"
                    payload = json.loads(output)
                    if isinstance(payload, dict) and payload.get("status") in (
                            ("READY", "PASS") if name == "plan" else ("PASS",)):
                        status = "PASS"
            except subprocess.TimeoutExpired:
                status = "TIMEOUT"
            except (OSError, ValueError) as exc:
                output = str(exc)
        statuses[name] = status
        results.append(dict(name=name, status=status, exit_code=code,
                            required=check.get("required", True), tail=output[-2048:],
                            seconds=round(time.monotonic() - start, 3)))
    return results


def passed(results):
    return all(r["status"] == "PASS" for r in results if r["required"])


def graph_key(root, tree, checks):
    """Only reuse Atlas output when both the source tree and graph still match."""
    graph = Path(root, "graphify-out", "graph.json")
    if not graph.is_file() or graph.is_symlink() or not graph.stat().st_size:
        return None
    import hashlib
    with graph.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return bridge.fingerprint([tree, checks, digest, sys.version, os.environ.get("PATH")])
