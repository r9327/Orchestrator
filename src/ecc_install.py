"""Install one private ECC archive, never execute installers or extract paths."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import zipfile
import tempfile
from urllib.request import urlopen


PIN = json.loads(Path(__file__).with_name("ecc.lock.json").read_text(encoding="utf-8"))
MARK = b"Orchestrator ECC v1 "
LIMIT = 64 * 1024 * 1024


def archive():
    return Path.home() / ".agent-orchestrator" / "ecc.bundle"


def check_path(path):
    for item in (path.parent, path):
        if os.path.lexists(item):
            info = item.lstat()
            if (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    or (item == path and not stat.S_ISREG(info.st_mode))):
                raise ValueError("Unmanaged ECC location")


def digest_of(stream):
    header = stream.readline(128)
    digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if header != MARK + digest.encode() + b"\n":
        raise ValueError("Unmanaged or damaged ECC archive")
    return digest


def resources(path, names):
    check_path(path)
    with path.open("rb") as stream:
        if digest_of(stream) != PIN["sha256"]:
            raise ValueError("ECC version mismatch")
        with zipfile.ZipFile(stream) as package:
            root = package.namelist()[0].split("/")[0] + "/"
            return {key: package.read(root + name).decode() for name, key in names.items()}


def validate(data):
    if len(data) > LIMIT or hashlib.sha256(data).hexdigest() != PIN["sha256"]:
        raise ValueError("ECC download does not match pin")
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        root = package.namelist()[0].split("/")[0] + "/"
        if package.comment.decode() != PIN["revision"] or not package.read(root + "LICENSE").startswith(b"MIT License"):
            raise ValueError("Unexpected ECC identity")
        for path in ("package.json", ".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
            doc = json.loads(package.read(root + path))
            if doc["version"] != PIN["version"] or (
                    doc["license"] != "MIT" if path == "package.json" else doc["name"] != "ecc"):
                raise ValueError("Unexpected ECC manifest")


def manage(action, source=None):
    if os.environ.get("ORCHESTRATOR_CHILD"):
        raise ValueError("Agent installation disabled")
    target = archive()
    check_path(target)
    initial = target.lstat() if os.path.lexists(target) else None
    if initial:
        with target.open("rb") as stream:
            digest = digest_of(stream)
        if action == "uninstall":
            target.unlink()
            return
        if digest == PIN["sha256"]:
            return
    elif action == "uninstall":
        return
    url = "https://codeload.github.com/affaan-m/ECC/legacy.zip/" + PIN["revision"]
    with (source.open("rb") if source else urlopen(url, timeout=60)) as stream:
        data = stream.read(LIMIT + 1)
    validate(data)
    target.parent.mkdir(exist_ok=True)
    staged = tempfile.NamedTemporaryFile(dir=target.parent, delete=False)
    temp = Path(staged.name)
    try:
        with staged as stream:
            stream.write(MARK + PIN["sha256"].encode() + b"\n")
            stream.write(data)
        if initial:
            # Downloads can take minutes. Refuse an intervening user edit or concurrent update.
            check_path(target)
            now = target.lstat()
            if not os.path.samestat(now, initial) or now.st_mtime_ns != initial.st_mtime_ns or now.st_size != initial.st_size:
                raise ValueError("ECC archive changed during installation")
            temp.replace(target)
        else:
            os.link(temp, target)
    finally:
        temp.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "uninstall"))
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    try:
        manage(args.action, args.archive)
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        parser.exit(3, f"ECC {args.action} failed ({type(error).__name__})\n")
