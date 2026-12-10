"""SQLite persistence for books, one conversation per book, and LLM accounting."""

from __future__ import annotations

import sqlite3

from .db_base import MIGRATIONS, _json, cache_key
from .db_books import BookStoreMixin
from .db_chat import ChatStoreMixin
from .db_ledger import LedgerStoreMixin
from .db_practice import PracticeStoreMixin

__all__ = ["Database", "MIGRATIONS", "_json", "cache_key"]


class Database(BookStoreMixin, PracticeStoreMixin, ChatStoreMixin, LedgerStoreMixin):
    def initialize(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "books").mkdir(exist_ok=True)
        if not self.path.exists():
            self.path.touch(mode=0o600)
        migrations = sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql"))
        connection = self._connect()
        try:
            current = int(connection.execute("PRAGMA user_version").fetchone()[0])
            tracked = (
                connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
                ).fetchone()
                is not None
            )
            applied = (
                {int(row[0]) for row in connection.execute("SELECT version FROM schema_migrations")}
                if tracked
                else set(range(1, current + 1))
            )
            for migration in migrations:
                version = int(migration.name.split("_", 1)[0])
                if version in applied:
                    continue
                backup = self.data_dir / f"app.db.bak-{version:03d}"
                if not backup.exists():
                    snapshot = sqlite3.connect(backup)
                    try:
                        connection.backup(snapshot)
                    finally:
                        snapshot.close()
                    backup.chmod(0o600)
                try:
                    connection.executescript(
                        "BEGIN IMMEDIATE;\n"
                        + "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY);\n"
                        + (
                            ""
                            if tracked
                            else "".join(
                                f"INSERT INTO schema_migrations(version) VALUES ({old});\n"
                                for old in sorted(applied)
                            )
                        )
                        + migration.read_text(encoding="utf-8")
                        + f"\nINSERT INTO schema_migrations(version) VALUES ({version});\n"
                        + f"PRAGMA user_version = {max(current, version)};\nCOMMIT;"
                    )
                except Exception:
                    connection.rollback()
                    raise
                applied.add(version)
                tracked = True
                current = max(current, version)
        finally:
            connection.close()
        self.mark_interrupted_messages()
