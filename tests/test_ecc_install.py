import hashlib
import io
import json
from pathlib import Path
import zipfile
import tempfile
import unittest
from unittest.mock import patch

from src import ecc_install as ecc


def fixture(version):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.comment = ecc.PIN["revision"].encode()
        manifest = json.dumps(dict(name="ecc", version=version, license="MIT")).encode()
        for path in ("LICENSE", "package.json", ".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
            data = b"MIT License\n" if path == "LICENSE" else manifest
            archive.writestr("ECC/" + path, data)
    return output.getvalue()


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.target = ecc.archive()
        self.download = self.enterContext(patch.object(ecc, "urlopen"))
        self.local = self.home / "source.zip"
        self.pin("1")

    def pin(self, version):
        self.data = fixture(version)
        self.local.write_bytes(self.data)
        self.enterContext(patch.dict(ecc.PIN, version=version, sha256=hashlib.sha256(self.data).hexdigest()))

    def test_repeat_and_remove_only_owned_file(self):
        self.download.return_value = io.BytesIO(self.data)
        ecc.manage("install")
        self.download.assert_called_once_with(
            "https://codeload.github.com/affaan-m/ECC/legacy.zip/" + ecc.PIN["revision"], timeout=60)
        self.download.reset_mock()
        ecc.manage("install")
        self.download.assert_not_called()
        self.assertEqual(self.target.read_bytes().split(b"\n", 1)[1], self.data)
        other = self.target.with_name("config.json")
        other.write_bytes(b"existing")
        for _ in range(2):
            ecc.manage("uninstall")
        self.assertFalse(self.target.exists())
        self.assertEqual(other.read_bytes(), b"existing")

    def test_offline_update_bad_download_and_rollback(self):
        ecc.manage("install", self.local)
        original = self.target.read_bytes()
        v1 = ecc.PIN.copy()
        self.pin("2")
        with self.assertRaises(ValueError):
            ecc.resources(self.target, {})
        with self.assertRaises(ValueError):
            ecc.manage("install", self.target)
        self.assertEqual(original, self.target.read_bytes())
        ecc.manage("install", self.local)
        self.assertEqual(self.target.read_bytes().split(b"\n", 1)[1], self.data)
        with patch.dict(ecc.PIN, v1):
            self.local.write_bytes(original.split(b"\n", 1)[1])
            ecc.manage("install", self.local)
            self.assertEqual(original, self.target.read_bytes())
        self.download.assert_not_called()

    def test_reject_wrong_manifest_and_child_install(self):
        with patch.dict(ecc.PIN, version="wrong"), self.assertRaises(ValueError):
            ecc.manage("install", self.local)
        with patch.dict("os.environ", ORCHESTRATOR_CHILD="1"), self.assertRaises(ValueError):
            ecc.manage("install", self.local)
        self.assertFalse(self.target.exists())

    def test_preserve_replacement_during_download(self):
        ecc.manage("install", self.local)
        self.pin("2")

        def replace(*args, **kwargs):
            self.target.write_bytes(b"other")
            return io.BytesIO(self.data)

        self.download.side_effect = replace
        with self.assertRaises(ValueError):
            ecc.manage("install")
        self.assertEqual(self.target.read_bytes(), b"other")

    def test_preserve_collision_and_corruption(self):
        self.target.parent.mkdir()
        for data in (b"unmanaged", ecc.MARK + ecc.PIN["sha256"].encode() + b"\nchanged"):
            self.target.write_bytes(data)
            for action in ("install", "uninstall"):
                with self.assertRaises(ValueError):
                    ecc.manage(action, self.local)
                self.assertEqual(self.target.read_bytes(), data)
