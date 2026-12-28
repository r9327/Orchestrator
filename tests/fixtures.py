"""Shared preparations of the tests."""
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
