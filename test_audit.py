import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from audit import compare, scan, snapshot, warnings
from demo import fixture


class AuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.source, self.target = fixture(self.base)

    def test_tree_differences(self):
        left = scan(self.source)
        report = compare(left, scan(self.target))
        self.assertEqual(report["missing"], ["archives/history.txt"])
        self.assertEqual(report["changed"], ["schedule.txt"])
        self.assertEqual(report["added"], ["notes.txt"])
        self.assertFalse(any(compare(left, left).values()))

    def test_database_remains_unchanged(self):
        db = self.source / "sample.sqlite"
        before = db.read_bytes(), db.stat().st_mtime_ns, sorted(self.source.iterdir())
        self.assertEqual(scan(self.source)["files"][db.name]["sqlite"], "ok")
        self.assertEqual(before, (db.read_bytes(), db.stat().st_mtime_ns, sorted(self.source.iterdir())))

    def test_invalid_or_empty_database_never_passes(self):
        (self.source / "bad.db").write_bytes(b"not a database")
        (self.source / "empty.sqlite").write_bytes(b"")
        manifest = scan(self.source)
        issues = compare(manifest, manifest)["source_warnings"]
        self.assertEqual(issues, {"bad.db": "check-failed", "empty.sqlite": "empty"})

    def test_wal_requires_manual_review(self):
        sidecar = self.source / "sample.sqlite-wal"
        sidecar.write_bytes(b"fixture only")
        self.assertEqual(warnings(scan(self.source)["files"]), {
            "sample.sqlite": "sidecar-present", sidecar.name: "possible-sidecar"})
        self.assertEqual(sidecar.read_bytes(), b"fixture only")

    def test_exclusive_destination_and_relative_paths(self):
        path = self.base / "baseline.manifest.json"
        with self.assertRaises(ValueError):
            snapshot(self.source, self.source / "bad.json")
        snapshot(self.source, path)
        self.assertIn("archives/history.txt", json.loads(path.read_bytes())["files"])
        self.assertNotIn(str(self.base), path.read_text(encoding="utf-8"))
        with self.assertRaises(FileExistsError):
            snapshot(self.target, path)

    def test_invalid_manifest(self):
        with self.assertRaises(ValueError):
            compare({"version": 1, "files": {"a": {}}}, scan(self.source))

    def test_cli_exit_codes(self):
        def run(*args):
            return subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("audit.py")),
                                   *args], capture_output=True, cwd=self.base).returncode
        self.assertEqual(run("snapshot", "source", "before.json"), 0)
        self.assertEqual(run("snapshot", "target", "after.json"), 0)
        self.assertEqual(run("compare", "before.json", "after.json"), 1)
        self.assertEqual(run("compare", "before.json", "before.json"), 0)
        self.assertEqual(run("compare", "absent.json", "before.json"), 2)


if __name__ == "__main__":
    unittest.main()
