"""Compare frozen local directory snapshots. No network or remote operations."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import stat
import sys


DB_SUFFIXES = {".db", ".sqlite", ".sqlite3"}
SIDECARS = ("-wal", "-shm", "-journal")


def status_sqlite(path):
    """Read one standalone, previously frozen database. Never create sidecars."""
    companions = [Path(str(path) + suffix) for suffix in SIDECARS]
    if any(p.exists() or p.is_symlink() for p in companions):
        return "sidecar-present"
    try:
        uri = path.as_uri() + "?mode=ro&immutable=1"
        connection = sqlite3.connect(uri, uri=True, timeout=1)
        try:
            connection.execute("PRAGMA query_only=ON")
            connection.execute("PRAGMA trusted_schema=OFF")
            result = connection.execute("PRAGMA quick_check(1)").fetchone()
            return "ok" if result == ("ok",) else "check-failed"
        finally:
            connection.close()
    except sqlite3.Error:
        return "check-failed"


def inspect_file(path):
    before = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        header = stream.read(16)
        digest.update(header)
        for part in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(part)
    record = {"bytes": before.st_size, "sha256": digest.hexdigest()}
    if header == b"SQLite format 3\0" or path.suffix.lower() in DB_SUFFIXES:
        record["sqlite"] = status_sqlite(path) if before.st_size else "empty"
    after = path.stat()
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (
            after.st_size, after.st_mtime_ns, after.st_ino):
        raise ValueError("input changed during inspection")
    return record


def reject_link(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError("links and reparse points are unsupported")
    return info.st_mode


def scan(directory):
    reject_link(directory)
    root = directory.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("expected a directory")
    records = {}

    def visit(folder):
        for path in sorted(folder.iterdir()):
            mode = reject_link(path)
            if stat.S_ISDIR(mode):
                visit(path)
            elif stat.S_ISREG(mode):
                records[path.relative_to(root).as_posix()] = inspect_file(path)
            else:
                raise ValueError("special file in input tree")

    visit(root)
    if not records:
        raise ValueError("refusing an empty directory as evidence")
    return {"version": 1, "files": records}


def validate(manifest):
    if (not isinstance(manifest, dict) or manifest.get("version") != 1
            or not isinstance(manifest.get("files"), dict) or not manifest["files"]):
        raise ValueError("invalid manifest")
    for name, item in manifest["files"].items():
        if (not name or name.startswith("/") or ".." in name.split("/")
                or not isinstance(item, dict)
                or type(item.get("bytes")) is not int or item["bytes"] < 0
                or not isinstance(item.get("sha256"), str)
                or not re.fullmatch("[a-f0-9]{64}", item["sha256"])
                or item.get("sqlite", "ok") not in ("ok", "sidecar-present", "empty", "check-failed")):
            raise ValueError("invalid file record")
    return manifest["files"]


def warnings(records):
    problems = {}
    for name, item in records.items():
        if name.endswith(SIDECARS):
            problems[name] = "possible-sidecar"
        elif item.get("sqlite", "ok") != "ok":
            problems[name] = item["sqlite"]
    return problems


def compare(source, target):
    left = validate(source)
    right = validate(target)
    return {
        "missing": sorted(left.keys() - right.keys()),
        "added": sorted(right.keys() - left.keys()),
        "changed": sorted(name for name in left.keys() & right.keys()
                          if (left[name]["bytes"], left[name]["sha256"]) !=
                             (right[name]["bytes"], right[name]["sha256"])),
        "source_warnings": warnings(left),
        "target_warnings": warnings(right),
    }


def snapshot(directory, destination):
    root = directory.resolve(strict=True)
    if destination.resolve().is_relative_to(root):
        raise ValueError("write the manifest outside the input tree")
    data = scan(directory)
    # Exclusive creation keeps the previous baseline intact on accidental repeats.
    with destination.open("x", encoding="utf-8") as output:
        json.dump(data, output, indent=2, sort_keys=True)
        output.write("\n")
    return {"files": len(data["files"]), "warnings": warnings(data["files"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    freeze = commands.add_parser("snapshot", help="hash a frozen local directory")
    freeze.add_argument("directory", type=Path)
    freeze.add_argument("manifest", type=Path)
    diff = commands.add_parser("compare", help="compare two previously recorded manifests")
    diff.add_argument("source", type=Path)
    diff.add_argument("target", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "snapshot":
            report = snapshot(args.directory, args.manifest)
            review = bool(report["warnings"])
        else:
            report = compare(json.loads(args.source.read_text(encoding="utf-8-sig")),
                             json.loads(args.target.read_text(encoding="utf-8-sig")))
            review = any(report.values())
    except FileExistsError:
        parser.error("manifest exists, choose a fresh destination")
    except (ValueError, OSError):
        parser.error("cannot read inputs or write output, check paths, file types and manifest format")
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(review)


if __name__ == "__main__":
    sys.exit(main())
