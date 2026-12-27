"""Round-trip and conflict checks on temporary repositories only."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import install_obb as kit


class InstallObbTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source = self.root / "obb"
        self.source.mkdir()
        self.target = self.root / "VisOS"
        self.view = self.target / "components" / "annotation-view.tsx"
        self.view.parent.mkdir(parents=True)
        self.plugin = self.view.parent / "visos-obb"
        self.view.write_bytes("原有中文\r\nconst x = 1\r\nconst y = 2\r\n".encode())
        self.orig = self.view.read_bytes()
        self.spec = [{"find": "const x = 1\nconst y = 2", "replace": "import 'visos-obb'\nconst x = 1\nconst y = 2"},
                     {"find": "const x = 1", "replace": "const x = 3"}]
        self.set_spec(self.spec)
        for name in ("geometry.ts", "bar.tsx", "geometry.test.ts", "test_x.ts", "x.spec.tsx", "geometry.test.mjs"):
            (self.source / name).write_bytes(name.encode())
        src = patch.object(kit, "SOURCE", self.source)
        src.start()
        self.addCleanup(src.stop)

    def set_spec(self, spec):
        (self.source / "patches.json").write_text(json.dumps(spec), encoding="utf-8-sig")

    def apply(self, uninstall=False):
        directory, changes = kit.plan(self.target, uninstall)
        if changes:
            kit.apply_changes(directory, changes, uninstall)
        return changes

    def test_crlf_reinstall_update_and_uninstall(self):
        self.assertTrue(kit.plan(self.target, False)[1])
        self.assertFalse(self.plugin.exists())
        self.assertEqual(self.view.read_bytes(), self.orig)
        self.apply()
        self.assertEqual({p.name for p in self.plugin.iterdir()}, {"geometry.ts", "bar.tsx", kit.MANIFEST})
        self.assertEqual(self.view.read_bytes(), "原有中文\r\nimport 'visos-obb'\r\nconst x = 3\r\nconst y = 2\r\n".encode())
        self.assertFalse(self.apply())
        (self.source / "geometry.ts").write_bytes(b"changed")
        self.spec[1]["replace"] = "const x = 42"
        self.set_spec(self.spec)
        self.apply()
        self.assertIn(b"const x = 42", self.view.read_bytes())
        self.assertEqual((self.plugin / "geometry.ts").read_bytes(), b"changed")
        self.apply(True)
        self.assertEqual(self.view.read_bytes(), self.orig)
        self.assertFalse(self.plugin.exists())
        self.assertFalse(self.apply(True))

    def test_keep_unrelated_lf_changes(self):
        self.view.write_bytes(self.orig.replace(b"\r\n", b"\n"))
        self.apply()
        self.view.write_bytes(b"// extra\n" + self.view.read_bytes())
        self.apply(True)
        self.assertEqual(self.view.read_bytes(), b"// extra\n" + self.orig.replace(b"\r\n", b"\n"))

    def test_fail_closed_on_nonunique_or_missing_anchor(self):
        for old in ("const", "unseen"):
            self.set_spec([{"find": old, "replace": "other"}])
            with self.assertRaises(ValueError):
                self.apply()
            self.assertEqual(self.view.read_bytes(), self.orig)
            self.assertFalse(self.plugin.exists())

    def test_keep_manual_edits(self):
        self.apply()
        user = self.plugin / "geometry.ts"
        before = self.view.read_bytes()
        user.write_bytes(b"user edit")
        for uninstall in (False, True):
            with self.assertRaises(ValueError):
                self.apply(uninstall)
            self.assertEqual(user.read_bytes(), b"user edit")
            self.assertEqual(self.view.read_bytes(), before)
        user.write_bytes(b"geometry.ts")
        self.view.write_bytes(before.replace(b"const x = 3", b"const x = 44"))
        with self.assertRaises(ValueError):
            self.apply(True)
        self.assertIn(b"const x = 44", self.view.read_bytes())

    def test_unknown_directory(self):
        self.plugin.mkdir()
        with self.assertRaises(ValueError):
            self.apply()
        self.assertEqual(self.view.read_bytes(), self.orig)
        self.assertTrue(self.plugin.exists())

    def test_atomic_rollback(self):
        real = kit.atomic_write
        def simulated(path, data):
            if path == self.view:
                raise OSError("locked")
            real(path, data)
        with patch.object(kit, "atomic_write", simulated), self.assertRaises(OSError):
            self.apply()
        self.assertEqual(self.view.read_bytes(), self.orig)
        self.assertFalse(self.plugin.exists())


if __name__ == "__main__":
    unittest.main()
