#!/usr/bin/env python3
"""Take a verified SQLite snapshot and prune only recognized old backups."""

from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import Settings  # noqa: E402


SNAPSHOT_NAME = re.compile(r"app-[0-9]{8}-[0-9]{6}\.db\Z")
MIGRATION_NAME = re.compile(r"app\.db\.bak-([0-9]{3})\Z")


def _snapshot_candidates(directory: Path) -> list[Path]:
    return (
        [path for path in directory.iterdir() if path.is_file() and SNAPSHOT_NAME.fullmatch(path.name)]
        if directory.exists()
        else []
    )


def _migration_candidates(directory: Path) -> list[tuple[int, Path]]:
    candidates = []
    for path in directory.iterdir():
        match = MIGRATION_NAME.fullmatch(path.name)
        if path.is_file() and match:
            candidates.append((int(match.group(1)), path))
    return candidates


def _verify_snapshot(source: sqlite3.Connection, snapshot: sqlite3.Connection) -> None:
    checks = snapshot.execute("PRAGMA integrity_check").fetchall()
    if checks != [("ok",)]:
        raise RuntimeError("Snapshot integrity check failed")
    source_version = int(source.execute("PRAGMA user_version").fetchone()[0])
    snapshot_version = int(snapshot.execute("PRAGMA user_version").fetchone()[0])
    if snapshot_version != source_version:
        raise RuntimeError("Snapshot schema version differs from source")


def backup(settings: Settings, destination: Path, keep: int, *, dry_run: bool = False) -> Path:
    source_path = settings.data_dir / "app.db"
    if not source_path.is_file():
        raise FileNotFoundError(f"Database does not exist: {source_path}")
    if keep < 1:
        raise ValueError("BOOK_STUDY_BACKUP_KEEP must be at least 1")

    snapshot_path = destination / f"app-{datetime.now().strftime('%Y%m%d-%H%M%S')}.db"
    if snapshot_path.exists():
        raise FileExistsError(f"Snapshot already exists: {snapshot_path}; try again in one second")

    external = sorted(
        [*_snapshot_candidates(destination), snapshot_path], key=lambda path: path.name, reverse=True
    )
    if snapshot_path not in external[:keep]:
        raise RuntimeError("Existing snapshots are newer than this one; check the system clock")
    external_to_remove = external[keep:]
    numbered = sorted(_migration_candidates(settings.data_dir), key=lambda item: item[0], reverse=True)
    numbered_to_remove = [path for _, path in numbered[3:]]
    if destination.exists():
        if not destination.is_dir():
            raise NotADirectoryError(destination)
        if (destination.stat().st_mode & 0o777) != 0o700:
            raise PermissionError(f"Backup directory must have mode 700: {destination}")
    if dry_run:
        print(f"Would write: {snapshot_path}")
        for path in [*external_to_remove, *numbered_to_remove]:
            print(f"Would remove: {path}")
        return snapshot_path

    if not destination.exists():
        destination.mkdir(mode=0o700, parents=True)
        destination.chmod(0o700)
    partial_path: Path | None = None
    try:
        descriptor, partial_name = tempfile.mkstemp(prefix=".app-", suffix=".partial", dir=destination)
        partial_path = Path(partial_name)
        os.close(descriptor)
        with closing(sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)) as source:
            source_version = int(source.execute("PRAGMA user_version").fetchone()[0])
            with closing(sqlite3.connect(partial_path)) as snapshot:
                source.backup(snapshot)
                _verify_snapshot(source, snapshot)
                if int(snapshot.execute("PRAGMA user_version").fetchone()[0]) != source_version:
                    raise RuntimeError("Source schema version changed during backup")
        partial_path.chmod(0o600)
        os.link(partial_path, snapshot_path)
    finally:
        if partial_path is not None:
            for suffix in ("", "-wal", "-shm", "-journal"):
                Path(f"{partial_path}{suffix}").unlink(missing_ok=True)

    print(f"Snapshot: {snapshot_path} ({snapshot_path.stat().st_size} bytes)")
    for path in [*external_to_remove, *numbered_to_remove]:
        path.unlink()
        print(f"Removed: {path}")
    return snapshot_path


def _default_backup_dir(home: Path | None = None) -> Path:
    base = (home or Path.home()).expanduser()
    primary = base / "Documents" / "Book Study Backups"
    legacy = base / "Documents" / "Book Keeper Backups"
    if not primary.exists() and legacy.exists():
        return legacy
    return primary


def resolve_backup_config(settings: Settings, *, home: Path | None = None) -> tuple[Path, int]:
    raw_dir = settings.get_value("BOOK_STUDY_BACKUP_DIR", "") or settings.get_value(
        "BOOK_KEEPER_BACKUP_DIR", ""
    )
    destination = Path(raw_dir).expanduser().resolve() if raw_dir else _default_backup_dir(home).resolve()
    raw_keep = (
        settings.get_value("BOOK_STUDY_BACKUP_KEEP", "")
        or settings.get_value("BOOK_KEEPER_BACKUP_KEEP", "")
        or "5"
    )
    return destination, int(raw_keep)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Show changes without writing or deleting")
    args = parser.parse_args(argv)
    try:
        settings = Settings.from_env()
        destination, keep = resolve_backup_config(settings)
        backup(settings, destination, keep, dry_run=args.dry_run)
    except KeyboardInterrupt:
        print("Backup interrupted", file=sys.stderr)
        return 130
    except (OSError, sqlite3.Error, RuntimeError, ValueError) as exc:
        print(f"Backup failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
