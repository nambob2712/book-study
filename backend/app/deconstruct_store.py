"""SQLite records for source-grounded reverse-engineering practice."""

from __future__ import annotations

import json
from typing import Any, Mapping, Sequence

from .db import Database


def _decode_step(row: Mapping[str, Any], attempts: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    step = dict(row)
    step["citation"] = json.loads(step.pop("citation_json"))
    step["attempts"] = [dict(attempt) for attempt in attempts]
    return step


def list_sessions(db: Database, book_id: str, chapter_idx: int) -> list[dict[str, Any]]:
    with db.connection() as connection:
        rows = connection.execute(
            """SELECT s.id, s.example_text, s.example_page, s.source_kind, s.language,
                      s.page_revision, s.dropped_count, s.created_at,
                      COUNT(DISTINCT st.id) AS step_count,
                      COUNT(DISTINCT CASE WHEN a.id IS NOT NULL THEN st.id END) AS answered_count
               FROM deconstruct_sessions s
               LEFT JOIN deconstruct_steps st ON st.session_id = s.id
               LEFT JOIN deconstruct_attempts a ON a.step_id = st.id
               WHERE s.book_id = ? AND s.chapter_idx = ?
               GROUP BY s.id ORDER BY s.id DESC""", (book_id, chapter_idx),
        ).fetchall()
    return [dict(row) for row in rows]


def get_session(db: Database, book_id: str, session_id: int) -> dict[str, Any] | None:
    with db.connection() as connection:
        row = connection.execute(
            "SELECT * FROM deconstruct_sessions WHERE id = ? AND book_id = ?",
            (session_id, book_id),
        ).fetchone()
        if row is None:
            return None
        steps = connection.execute(
            "SELECT * FROM deconstruct_steps WHERE session_id = ? ORDER BY position", (session_id,)
        ).fetchall()
        decoded = []
        for step in steps:
            attempts = connection.execute(
                "SELECT * FROM deconstruct_attempts WHERE step_id = ? ORDER BY id", (step["id"],)
            ).fetchall()
            decoded.append(_decode_step(step, attempts))
    result = dict(row)
    result["trail"] = json.loads(result.pop("trail_json"))
    result["steps"] = decoded
    result["complete"] = bool(decoded) and all(step["attempts"] for step in decoded)
    return result


def get_step(db: Database, book_id: str, step_id: int) -> dict[str, Any] | None:
    with db.connection() as connection:
        row = connection.execute(
            """SELECT st.*, s.book_id, s.chapter_idx, s.page_revision, s.language,
                      s.id AS session_id FROM deconstruct_steps st
               JOIN deconstruct_sessions s ON s.id = st.session_id
               WHERE st.id = ? AND s.book_id = ?""", (step_id, book_id),
        ).fetchone()
        if row is None:
            return None
        attempts = connection.execute(
            "SELECT * FROM deconstruct_attempts WHERE step_id = ? ORDER BY id", (step_id,)
        ).fetchall()
    return _decode_step(row, attempts)


def add_session(db: Database, book_id: str, chapter_idx: int, page_revision: int,
                language: str, example_text: str, example_page: int, source_kind: str,
                dropped_count: int, steps: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if len(steps) < 2:
        raise ValueError("At least two supported steps are required")
    trail = [{"concept": step["model_answer"], "citation": step["citation"]}
             for step in steps if step["kind"] == "basis"]
    with db.connection() as connection:
        book = connection.execute(
            "SELECT page_revision FROM books WHERE id = ?", (book_id,)
        ).fetchone()
        setting = connection.execute(
            "SELECT value FROM app_settings WHERE key = 'app_language'"
        ).fetchone()
        current_language = setting[0] if setting else "vi"
        included = connection.execute(
            "SELECT 1 FROM pages WHERE book_id = ? AND page = ? AND included = 1",
            (book_id, example_page),
        ).fetchone()
        if book is None or int(book[0]) != page_revision or included is None:
            raise ValueError("The selected pages changed during generation")
        if language != current_language:
            raise ValueError("App language changed during generation; get a new estimate")
        cursor = connection.execute(
            """INSERT INTO deconstruct_sessions
               (book_id, chapter_idx, page_revision, language, example_text,
                example_page, source_kind, dropped_count, trail_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (book_id, chapter_idx, page_revision, language, example_text,
             example_page, source_kind, dropped_count, json.dumps(trail, ensure_ascii=False)),
        )
        session_id = cursor.lastrowid
        connection.executemany(
            """INSERT INTO deconstruct_steps
               (session_id, position, kind, question, model_answer, rubric, citation_json)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [(session_id, position, step["kind"], step["question"], step["model_answer"],
              step["rubric"], json.dumps(step["citation"], ensure_ascii=False))
             for position, step in enumerate(steps, 1)],
        )
    result = get_session(db, book_id, int(session_id))
    assert result is not None
    return result


def add_attempt(db: Database, book_id: str, step_id: int, answer: str,
                grade: str, feedback: str, language: str) -> dict[str, Any]:
    with db.connection() as connection:
        row = connection.execute(
            """SELECT s.id, s.page_revision, s.language, b.page_revision AS current_revision
               FROM deconstruct_steps st JOIN deconstruct_sessions s ON s.id = st.session_id
               JOIN books b ON b.id = s.book_id WHERE st.id = ? AND s.book_id = ?""",
            (step_id, book_id),
        ).fetchone()
        current_language = connection.execute(
            "SELECT value FROM app_settings WHERE key = 'app_language'"
        ).fetchone()
        effective_language = current_language[0] if current_language else "vi"
        if (row is None or row["page_revision"] != row["current_revision"]
                or row["language"] != language or language != effective_language):
            raise ValueError("This session needs new pages or language")
        connection.execute(
            "INSERT INTO deconstruct_attempts(step_id, answer, grade, feedback) VALUES (?, ?, ?, ?)",
            (step_id, answer, grade, feedback),
        )
        session_id = int(row["id"])
    result = get_session(db, book_id, session_id)
    assert result is not None
    return result
