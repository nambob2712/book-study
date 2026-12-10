"""The backup command works only with disposable databases and directories here."""

from __future__ import annotations

from decimal import Decimal
import importlib.util
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from app.config import Settings


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "backup-study-data.py"
spec = importlib.util.spec_from_file_location("backup_study_data", SCRIPT)
assert spec and spec.loader
backup_command = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup_command)


def _settings(data_dir: Path) -> Settings:
    return Settings(
        project_root=data_dir.parent,
        data_dir=data_dir,
        app_port=8765,
        default_ingest_model="claude-haiku-5-5",
        default_chat_model="claude-haiku-5-5",
        max_spend_usd=Decimal("0"),
        env_values={},
    )


def _database(data_dir: Path) -> sqlite3.Connection:
    data_dir.mkdir()
    connection = sqlite3.connect(data_dir / "app.db")
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA user_version=7")
    connection.execute("CREATE TABLE notes (text TEXT NOT NULL)")
    connection.execute("INSERT INTO notes VALUES ('committed')")
    connection.commit()
    return connection


def test_backup_snapshots_committed_wal_data_with_writer_open(tmp_path: Path) -> None:
    data_dir, destination = tmp_path / "data", tmp_path / "outside"
    writer = _database(data_dir)
    try:
        writer.execute("BEGIN IMMEDIATE")
        writer.execute("INSERT INTO notes VALUES ('uncommitted')")
        snapshot = backup_command.backup(_settings(data_dir), destination, 5)
        with sqlite3.connect(snapshot) as copy:
            assert copy.execute("SELECT text FROM notes").fetchall() == [("committed",)]
            assert copy.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert copy.execute("PRAGMA user_version").fetchone()[0] == 7
        assert snapshot.name.startswith("app-") and snapshot.name.endswith(".db")
        assert snapshot.stat().st_size > 0
        assert snapshot.stat().st_mode & 0o777 == 0o600
        assert destination.stat().st_mode & 0o777 == 0o700
    finally:
        writer.rollback()
        writer.close()


def test_backup_prunes_only_recognized_old_files(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data_dir, destination = tmp_path / "data", tmp_path / "outside"
    connection = _database(data_dir)
    connection.close()
    destination.mkdir(mode=0o700)
    old_snapshots = [destination / f"app-2020010{day}-120000.db" for day in range(1, 4)]
    for path in old_snapshots:
        path.write_bytes(b"old")
    unrelated_external = destination / "app-20200104-120000.db.keep"
    unrelated_external.write_bytes(b"keep")
    numbered = [data_dir / f"app.db.bak-{number:03d}" for number in range(1, 6)]
    for path in numbered:
        path.write_bytes(b"old")
    survivors = [
        data_dir / name
        for name in (
            "app.db.bak-before-chapter-fix-20261008",
            "app.db.bak-before-chapter-fix-20261008-shm",
            "app.db.bak-before-chapter-fix-20261008-wal",
            "app.db.bak-1",
            "app.db.bak-1000",
            "app.db.bak-１２３",
        )
    ]
    for path in survivors:
        path.write_bytes(b"keep")

    snapshot = backup_command.backup(_settings(data_dir), destination, 2)
    assert snapshot.exists()
    assert old_snapshots[2].exists()
    assert not old_snapshots[0].exists() and not old_snapshots[1].exists()
    assert all(path.exists() for path in numbered[2:] + survivors + [unrelated_external])
    assert all(not path.exists() for path in numbered[:2])
    output = capsys.readouterr().out
    assert str(snapshot) in output and f"{snapshot.stat().st_size} bytes" in output
    assert output.count("Removed:") == 4


def test_dry_run_lists_changes_and_touches_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data_dir, destination = tmp_path / "data", tmp_path / "outside"
    connection = _database(data_dir)
    connection.close()
    destination.mkdir(mode=0o700)
    old = destination / "app-20200101-120000.db"
    old.write_bytes(b"old")
    numbered = [data_dir / f"app.db.bak-{number:03d}" for number in range(1, 5)]
    for path in numbered:
        path.write_bytes(b"old")
    before = {path: path.read_bytes() for path in [old, *numbered]}
    snapshot = backup_command.backup(_settings(data_dir), destination, 1, dry_run=True)
    assert not snapshot.exists()
    assert {path: path.read_bytes() for path in before} == before
    output = capsys.readouterr().out
    assert f"Would write: {snapshot}" in output
    assert f"Would remove: {old}" in output
    assert f"Would remove: {numbered[0]}" in output
    assert "Snapshot:" not in output


def test_verification_failure_removes_partial_snapshot_and_prunes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir, destination = tmp_path / "data", tmp_path / "outside"
    connection = _database(data_dir)
    connection.close()
    destination.mkdir(mode=0o700)
    old = destination / "app-20200101-120000.db"
    old.write_bytes(b"old")
    numbered = [data_dir / f"app.db.bak-{number:03d}" for number in range(1, 5)]
    for path in numbered:
        path.write_bytes(b"old")

    def reject_snapshot(_source: sqlite3.Connection, _snapshot: sqlite3.Connection) -> None:
        raise RuntimeError("synthetic verification failure")

    monkeypatch.setattr(backup_command, "_verify_snapshot", reject_snapshot)
    with pytest.raises(RuntimeError, match="synthetic verification failure"):
        backup_command.backup(_settings(data_dir), destination, 1)
    assert list(destination.iterdir()) == [old]
    assert all(path.exists() for path in numbered)


def test_command_dry_run_uses_environment_paths(tmp_path: Path) -> None:
    data_dir, destination = tmp_path / "data", tmp_path / "outside"
    connection = _database(data_dir)
    connection.close()
    for env_key in ("BOOK_STUDY_BACKUP_DIR", "BOOK_KEEPER_BACKUP_DIR"):
        env = {**os.environ, "DATA_DIR": str(data_dir), env_key: str(destination)}
        env.pop(
            "BOOK_STUDY_BACKUP_DIR" if env_key == "BOOK_KEEPER_BACKUP_DIR" else "BOOK_KEEPER_BACKUP_DIR", None
        )
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--dry-run"],
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert "Would write:" in result.stdout
        assert not destination.exists()


def test_default_backup_dir_prefers_book_study_with_legacy_fallback(tmp_path: Path) -> None:
    settings = _settings(tmp_path / "data")
    default_dir, keep = backup_command.resolve_backup_config(settings, home=tmp_path)
    assert default_dir == (tmp_path / "Documents" / "Book Study Backups").resolve()
    assert keep == 5

    legacy = tmp_path / "Documents" / "Book Keeper Backups"
    legacy.mkdir(parents=True)
    fallback_dir, _ = backup_command.resolve_backup_config(settings, home=tmp_path)
    assert fallback_dir == legacy.resolve()

    primary = tmp_path / "Documents" / "Book Study Backups"
    primary.mkdir(parents=True)
    preferred_dir, _ = backup_command.resolve_backup_config(settings, home=tmp_path)
    assert preferred_dir == primary.resolve()


def test_new_snapshot_is_not_discarded_for_future_dated_file(tmp_path: Path) -> None:
    data_dir, destination = tmp_path / "data", tmp_path / "outside"
    connection = _database(data_dir)
    connection.close()
    destination.mkdir(mode=0o700)
    future = destination / "app-99991231-235959.db"
    future.write_bytes(b"existing")
    with pytest.raises(RuntimeError, match="system clock"):
        backup_command.backup(_settings(data_dir), destination, 1)
    assert [path.name for path in destination.iterdir()] == [future.name]
    assert future.read_bytes() == b"existing"


def test_interrupted_verification_leaves_no_partial_or_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir, destination = tmp_path / "data", tmp_path / "outside"
    connection = _database(data_dir)
    connection.close()
    destination.mkdir(mode=0o700)

    def interrupt(_source: sqlite3.Connection, _snapshot: sqlite3.Connection) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(backup_command, "_verify_snapshot", interrupt)
    with pytest.raises(KeyboardInterrupt):
        backup_command.backup(_settings(data_dir), destination, 5)
    assert list(destination.iterdir()) == []


def test_existing_destination_mode_is_not_changed(tmp_path: Path) -> None:
    data_dir, destination = tmp_path / "data", tmp_path / "outside"
    connection = _database(data_dir)
    connection.close()
    destination.mkdir(mode=0o755)
    destination.chmod(0o755)
    with pytest.raises(PermissionError, match="mode 700"):
        backup_command.backup(_settings(data_dir), destination, 5, dry_run=True)
    with pytest.raises(PermissionError, match="mode 700"):
        backup_command.backup(_settings(data_dir), destination, 5)
    assert destination.stat().st_mode & 0o777 == 0o755
    assert list(destination.iterdir()) == []
