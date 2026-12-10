"""A reserved lower migration can arrive after this feature's migration."""

import sqlite3

from app import db as db_module
from app.db import Database


def test_late_reserved_migration_is_applied_without_replaying_existing_work(tmp_path, monkeypatch):
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    for source in sorted(db_module.MIGRATIONS.glob("*.sql")):
        if source.name.startswith("011_") or int(source.name[:3]) > 12:
            continue
        (migrations / source.name).write_bytes(source.read_bytes())
    monkeypatch.setattr(db_module, "MIGRATIONS", migrations)
    data = tmp_path / "data"
    database = Database(data)
    database.initialize()
    database.upsert_book("preserved", "Preserved", 1)
    with database.connection() as connection:
        applied = {row[0] for row in connection.execute("SELECT version FROM schema_migrations")}
        assert 12 in applied and 11 not in applied
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 12
    assert (data / "app.db.bak-012").exists()

    (migrations / "011_late.sql").write_text("CREATE TABLE later_feature (id INTEGER PRIMARY KEY);\n")
    database.initialize()
    with database.connection() as connection:
        applied = {row[0] for row in connection.execute("SELECT version FROM schema_migrations")}
        assert 11 in applied and 12 in applied
        assert (
            connection.execute("SELECT title FROM books WHERE id = 'preserved'").fetchone()[0] == "Preserved"
        )
        assert (
            connection.execute("SELECT name FROM sqlite_master WHERE name = 'later_feature'").fetchone()
            is not None
        )
    backup = sqlite3.connect(data / "app.db.bak-011")
    try:
        assert backup.execute("SELECT title FROM books WHERE id = 'preserved'").fetchone()[0] == "Preserved"
        assert (
            backup.execute("SELECT name FROM sqlite_master WHERE name = 'later_feature'").fetchone() is None
        )
    finally:
        backup.close()
