"""Build small synthetic source and target trees without using existing data."""

import json
from pathlib import Path
import shutil
import sqlite3
import tempfile

from audit import compare, snapshot


def fixture(base):
    source = base / "source"
    target = base / "target"
    source.mkdir()
    (source / "archives").mkdir()
    (source / "archives/history.txt").write_bytes(b"fictional backlog\n")
    (source / "schedule.txt").write_bytes(b"paused\n")
    db = sqlite3.connect(source / "sample.sqlite")
    try:
        db.execute("CREATE TABLE sample (value INTEGER)")
        db.execute("INSERT INTO sample VALUES (1)")
        db.commit()
    finally:
        db.close()
    target.mkdir()
    shutil.copyfile(source / "sample.sqlite", target / "sample.sqlite")
    (target / "schedule.txt").write_bytes(b"active\n")
    (target / "notes.txt").write_bytes(b"target-only note\n")
    return source, target


def main():
    with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
        base = Path(tmp)
        source, target = fixture(base)
        paths = [base / "before.manifest.json", base / "after.manifest.json"]
        for directory, path in zip((source, target), paths):
            snapshot(directory, path)
        report = compare(*(json.loads(path.read_bytes()) for path in paths))
        print(json.dumps(report, indent=2))
        assert report["missing"] == ["archives/history.txt"]
        assert report["changed"] == ["schedule.txt"]
        assert report["added"] == ["notes.txt"]
        assert not report["source_warnings"] and not report["target_warnings"]


if __name__ == "__main__":
    main()
