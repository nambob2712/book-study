from __future__ import annotations

import shutil
import sqlite3
import stat

import pytest

from app import db as db_module
from app.db import Database


_BASE_TABLES = (
    "books",
    "pages",
    "chapters",
    "chunks",
    "chunks_fts",
    "glossary",
    "messages",
    "llm_calls",
    "llm_cache",
)


def _counts(connection: sqlite3.Connection, tables: tuple[str, ...]) -> dict[str, int]:
    return {table: int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]) for table in tables}


def test_initialize_creates_private_database_in_nested_directory(tmp_path) -> None:
    database = Database(tmp_path / "nested" / "data")
    database.initialize()
    assert (database.data_dir / "books").is_dir()
    assert stat.S_IMODE(database.path.stat().st_mode) == 0o600
    with database.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 13
        assert {row[0] for row in connection.execute("SELECT version FROM schema_migrations")} == set(
            range(1, 14)
        )


@pytest.mark.parametrize(
    ("starting_version", "keep_migration_history"),
    [(version, False) for version in range(1, 13)] + [(10, True)],
)
def test_populated_migration_replay_preserves_rows_and_backs_up_each_step(
    tmp_path, monkeypatch, starting_version: int, keep_migration_history: bool
) -> None:
    source = db_module.MIGRATIONS
    migrations = sorted(source.glob("[0-9][0-9][0-9]_*.sql"))
    migration_dir = tmp_path / "migrations"
    migration_dir.mkdir()
    for migration in migrations[:starting_version]:
        shutil.copyfile(migration, migration_dir / migration.name)
    monkeypatch.setattr(db_module, "MIGRATIONS", migration_dir)
    database = Database(tmp_path / "data")
    database.initialize()

    attempt_id = None
    quiz_note_id = None
    with database.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == starting_version
        connection.execute(
            "INSERT INTO books(id, title, page_count, page_range) VALUES ('book-a', 'Original title', 3, '1-3')"
        )
        connection.execute(
            "INSERT INTO pages(book_id, page, label, markdown) VALUES ('book-a', 2, 'ii', 'Study text')"
        )
        connection.execute(
            "INSERT INTO chapters(book_id, idx, title, page_start, page_end) VALUES ('book-a', 0, 'Intro', 1, 3)"
        )
        connection.execute(
            "INSERT INTO chunks(book_id, chapter_idx, page_start, page_end, text) VALUES ('book-a', 0, 2, 2, 'Study text')"
        )
        connection.execute(
            "INSERT INTO glossary(book_id, term, definition, page) VALUES ('book-a', 'term', 'meaning', 2)"
        )
        connection.execute(
            "INSERT INTO messages(book_id, role, content) VALUES ('book-a', 'user', 'Question')"
        )
        message_id = connection.execute("SELECT id FROM messages").fetchone()[0]
        connection.execute(
            "INSERT INTO llm_calls(provider, model, task, cost_usd) VALUES ('fake', 'fake', 'chat', '0.01')"
        )
        connection.execute("INSERT INTO llm_cache(key, output, model_id) VALUES ('key', 'cached', 'fake')")
        if starting_version >= 2:
            connection.execute(
                "INSERT INTO app_settings(key, value) VALUES ('app_language', ?)",
                ("ja" if starting_version <= 8 else "en",),
            )
        if starting_version >= 4:
            connection.execute(
                """INSERT INTO annotations(book_id, page, kind, color, quote, note_body, source, message_id)
                   VALUES ('book-a', 2, 'note', 'yellow', 'Study text', 'My note', 'chat_answer', ?)""",
                (message_id,),
            )
        if starting_version >= 10:
            generation_id = connection.execute(
                "INSERT INTO quiz_generations(book_id, chapter_idx, page_revision, language) VALUES ('book-a', 0, 0, 'en')"
            ).lastrowid
            question_id = connection.execute(
                """INSERT INTO quiz_questions(generation_id, level, question, model_answer, rubric, citation_json)
                   VALUES (?, 'recall', 'Prior question', 'Prior answer', 'Prior rubric', ?)""",
                (generation_id, '{"pages":[2],"verified":true}'),
            ).lastrowid
            attempt_id = connection.execute(
                """INSERT INTO quiz_attempts(question_id, stage, answer, grade, feedback)
                   VALUES (?, 'initial', 'Prior response', 'partly', 'Review')""",
                (question_id,),
            ).lastrowid
            quiz_note_id = connection.execute(
                """INSERT INTO annotations(book_id, page, kind, color, quote, note_body, source, quiz_attempt_id)
                   VALUES ('book-a', 2, 'note', 'yellow', 'Prior response', 'Saved practice', 'quiz_answer', ?)""",
                (attempt_id,),
            ).lastrowid
        tables = (
            _BASE_TABLES
            + (("app_settings",) if starting_version >= 2 else ())
            + (("annotations",) if starting_version >= 4 else ())
            + (("quiz_generations", "quiz_questions", "quiz_attempts") if starting_version >= 10 else ())
        )
        expected_counts = _counts(connection, tables)
        assert all(count >= 1 for count in expected_counts.values())
        if not keep_migration_history:
            connection.execute("DROP TABLE schema_migrations")

    for migration in migrations[starting_version:]:
        shutil.copyfile(migration, migration_dir / migration.name)
    database.initialize()

    with database.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 13
        assert {row[0] for row in connection.execute("SELECT version FROM schema_migrations")} == set(
            range(1, 14)
        )
        assert _counts(connection, tables) == expected_counts
        assert (
            connection.execute("SELECT title FROM books WHERE id = 'book-a'").fetchone()[0]
            == "Original title"
        )
        assert (
            connection.execute("SELECT markdown FROM pages WHERE book_id = 'book-a'").fetchone()[0]
            == "Study text"
        )
        assert (
            connection.execute("SELECT content FROM messages WHERE book_id = 'book-a'").fetchone()[0]
            == "Question"
        )
        assert connection.execute("SELECT cost_usd FROM llm_calls").fetchone()[0] == "0.01"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        if starting_version >= 2:
            assert connection.execute("SELECT value FROM app_settings WHERE key = 'app_language'").fetchone()[
                0
            ] == ("vi" if starting_version <= 8 else "en")
        if starting_version >= 4:
            note = connection.execute(
                "SELECT quote, note_body, source, message_id, page_revision FROM annotations WHERE source = 'chat_answer'"
            ).fetchone()
            assert tuple(note) == ("Study text", "My note", "chat_answer", message_id, 0)
        if starting_version >= 10:
            assert (
                connection.execute("SELECT answer FROM quiz_attempts WHERE id = ?", (attempt_id,)).fetchone()[
                    0
                ]
                == "Prior response"
            )
            assert connection.execute(
                "SELECT note_body, quiz_attempt_id FROM annotations WHERE id = ?", (quiz_note_id,)
            ).fetchone()[:] == ("Saved practice", attempt_id)

    for target_version in range(starting_version + 1, 14):
        backup = database.data_dir / f"app.db.bak-{target_version:03d}"
        assert backup.is_file()
        assert stat.S_IMODE(backup.stat().st_mode) == 0o600
        with sqlite3.connect(backup) as snapshot:
            assert snapshot.execute("PRAGMA user_version").fetchone()[0] == target_version - 1
            assert _counts(snapshot, tables) == expected_counts
