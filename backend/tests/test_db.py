from __future__ import annotations

import json
import sqlite3

from app import db as db_module
from app.db import Database, cache_key


def make_book(db: Database, book_id: str) -> None:
    db.upsert_book(book_id, f"Book {book_id}", 10, "1-10", chat_model="fake")


def test_migration_creates_backup_and_preserves_data(tmp_path, monkeypatch):
    database = Database(tmp_path / "data")
    database.initialize()
    first_backup = database.data_dir / "app.db.bak-001"
    assert first_backup.exists()
    make_book(database, "book-a")
    with database.connection() as connection:
        next_version = int(connection.execute("PRAGMA user_version").fetchone()[0]) + 1

    migration_dir = tmp_path / "migrations"
    migration_dir.mkdir()
    (migration_dir / f"{next_version:03d}_extra.sql").write_text(
        "ALTER TABLE books ADD COLUMN test_marker TEXT;", encoding="utf-8"
    )
    monkeypatch.setattr(db_module, "MIGRATIONS", migration_dir)
    database.initialize()
    third_backup = database.data_dir / f"app.db.bak-{next_version:03d}"
    assert third_backup.exists()
    with sqlite3.connect(third_backup) as snapshot:
        assert snapshot.execute("SELECT title FROM books WHERE id = 'book-a'").fetchone()[0] == "Book book-a"
        assert "test_marker" not in [row[1] for row in snapshot.execute("PRAGMA table_info(books)")]
    with database.connection() as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert connection.execute("PRAGMA user_version").fetchone()[0] == next_version


def test_stop_reason_migration_preserves_existing_call(tmp_path, monkeypatch):
    migration_dir = tmp_path / "migrations"
    migration_dir.mkdir()
    source = db_module.MIGRATIONS
    for migration in sorted(source.glob("[0-9][0-9][0-9]_*.sql")):
        if int(migration.name[:3]) <= 7:
            (migration_dir / migration.name).write_text(
                migration.read_text(encoding="utf-8"), encoding="utf-8"
            )
    monkeypatch.setattr(db_module, "MIGRATIONS", migration_dir)
    database = Database(tmp_path / "data")
    database.initialize()
    with database.connection() as connection:
        call_id = connection.execute(
            "INSERT INTO llm_calls(provider, model, task, cost_usd, latency_ms, status) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("anthropic", "claude-haiku-5-5", "chat_answer", "0.01", 0, "ok"),
        ).lastrowid
    migration = next(source.glob("008_*.sql"))
    (migration_dir / migration.name).write_text(migration.read_text(encoding="utf-8"), encoding="utf-8")
    database.initialize()
    call = database.list_llm_calls()[0]
    assert call["id"] == call_id and call["cost_usd"] == "0.01"
    assert call["stop_reason"] is None
    assert (database.data_dir / "app.db.bak-008").exists()
    database.record_llm_call(
        provider="anthropic", model="claude-haiku-5-5", task="chat_answer", stop_reason="max_tokens"
    )
    assert database.list_llm_calls()[-1]["stop_reason"] == "max_tokens"


def test_app_language_migration_changes_only_stored_japanese_setting(tmp_path, monkeypatch):
    source = db_module.MIGRATIONS
    migration_dir = tmp_path / "migrations"
    migration_dir.mkdir()
    for migration in sorted(source.glob("[0-9][0-9][0-9]_*.sql")):
        if int(migration.name[:3]) <= 8:
            (migration_dir / migration.name).write_text(
                migration.read_text(encoding="utf-8"), encoding="utf-8"
            )
    monkeypatch.setattr(db_module, "MIGRATIONS", migration_dir)
    database = Database(tmp_path / "data")
    database.initialize()
    database.put_setting("app_language", "ja")
    database.put_setting("default_chat_model", "claude-haiku-5-5")
    for version in (9, 10):
        migration = next(source.glob(f"{version:03d}_*.sql"))
        (migration_dir / migration.name).write_text(migration.read_text(encoding="utf-8"), encoding="utf-8")
    database.initialize()
    assert database.get_setting("app_language") == "vi"
    assert database.get_setting("default_chat_model") == "claude-haiku-5-5"


def test_one_chat_per_book_survives_reopen_and_marks_interruption(tmp_path):
    database = Database(tmp_path)
    database.initialize()
    make_book(database, "book-a")
    make_book(database, "book-b")
    database.add_message("book-a", "user", "Question A")
    partial = database.add_message("book-a", "assistant", "Partial A", status="streaming")
    database.add_message("book-b", "user", "Question B")
    reopened = Database(tmp_path)
    reopened.initialize()
    messages_a = reopened.list_messages("book-a")
    assert [item["content"] for item in messages_a] == ["Question A", "Partial A"]
    assert messages_a[1]["id"] == partial["id"]
    assert messages_a[1]["status"] == "interrupted"
    assert [item["content"] for item in reopened.list_messages("book-b")] == ["Question B"]
    duplicate = reopened.upsert_book("book-a", "Changed title", 20)
    assert duplicate["title"] == "Book book-a"
    assert len(reopened.list_messages("book-a")) == 2


def test_app_settings_persist_without_touching_env(tmp_path):
    database = Database(tmp_path)
    database.initialize()
    database.put_setting("default_chat_model", "fake")
    database.put_setting("default_chat_model", "second-fake")
    reopened = Database(tmp_path)
    reopened.initialize()
    assert reopened.get_setting("default_chat_model") == "second-fake"
    assert reopened.get_setting("missing") is None


def test_chunks_fts_and_cache_are_isolated(tmp_path):
    database = Database(tmp_path)
    database.initialize()
    make_book(database, "book-a")
    make_book(database, "book-b")
    for book_id in ("book-a", "book-b"):
        database.replace_chapters(book_id, [{"idx": 0, "title": "Start", "page_start": 1, "page_end": 3}])
    database.replace_chunks(
        "book-a",
        [
            {
                "chapter_idx": 0,
                "page_start": 1,
                "page_end": 1,
                "text": "bounded context from book A",
            }
        ],
    )
    database.replace_chunks(
        "book-b",
        [
            {
                "chapter_idx": 0,
                "page_start": 1,
                "page_end": 1,
                "text": "bounded context from book B",
            }
        ],
    )
    assert len(database.search_chunks_fts("book-a", "bounded context")) == 1
    assert database.search_chunks_fts("book-a", "book B") == [] or all(
        item["book_id"] == "book-a" for item in database.search_chunks_fts("book-a", "book B")
    )
    key_a = cache_key(input_text="input", prompt_version="v1", model_id="model-a")
    key_b = cache_key(input_text="input", prompt_version="v2", model_id="model-a")
    assert key_a != key_b
    database.put_cache(key_a, json.dumps({"ok": True}), "model-a")
    assert database.get_cache(key_a) == '{"ok": true}'
    assert database.get_cache(key_b) is None
