"""Shared preparations of the tests."""
import os
from pathlib import Path
import subprocess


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
