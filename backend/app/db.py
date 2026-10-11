"""SQLite persistence for books, one conversation per book, and LLM accounting."""

from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
from typing import Any, Iterable, Iterator, Mapping


MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


_ANNOTATION_COLORS = {"yellow", "green", "blue"}


def _normalized_rects(rects: Any) -> list[dict[str, float]]:
    """Reject pixel coordinates and malformed boxes before storing page-relative boxes."""
    if not isinstance(rects, list) or len(rects) > 500:
        raise ValueError("rects must be a list of at most 500 normalized rectangles")
    normalized: list[dict[str, float]] = []
    for rect in rects:
        if not isinstance(rect, Mapping) or set(rect) != {"x", "y", "width", "height"}:
            raise ValueError("Each rect needs x, y, width, and height")
        values: dict[str, float] = {}
        for key in ("x", "y", "width", "height"):
            number = rect[key]
            if isinstance(number, bool) or not isinstance(number, (int, float)):
                raise ValueError("Rectangle coordinates must be numbers")
            value = float(number)
            if not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError("Rectangle coordinates must be normalized to 0–1")
            values[key] = value
        if values["width"] <= 0 or values["height"] <= 0:
            raise ValueError("Rectangle width and height must be positive")
        if values["x"] + values["width"] > 1 + 1e-9 or values["y"] + values["height"] > 1 + 1e-9:
            raise ValueError("Rectangle must fit within its page")
        normalized.append(values)
    return normalized


def cache_key(*, input_text: str, prompt_version: str, model_id: str) -> str:
    """A stable key that prevents reuse across prompt or model changes."""
    return hashlib.sha256(_json([input_text, prompt_version, model_id]).encode("utf-8")).hexdigest()


class Database:
    def __init__(self, data_dir: str | Path):
        self.data_dir = Path(data_dir).expanduser().resolve()
        self.path = self.data_dir / "app.db"

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "books").mkdir(exist_ok=True)
        if not self.path.exists():
            self.path.touch(mode=0o600)
        migrations = sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql"))
        connection = self._connect()
        try:
            current = int(connection.execute("PRAGMA user_version").fetchone()[0])
            tracked = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
            ).fetchone() is not None
            applied = ({int(row[0]) for row in connection.execute("SELECT version FROM schema_migrations")}
                       if tracked else set(range(1, current + 1)))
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
                        + ("" if tracked else "".join(
                            f"INSERT INTO schema_migrations(version) VALUES ({old});\n"
                            for old in sorted(applied)))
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

    @staticmethod
    def _rows(rows: Iterable[sqlite3.Row]) -> list[dict[str, Any]]:
        return [dict(row) for row in rows]

    def upsert_book(
        self,
        book_id: str,
        title: str,
        page_count: int,
        page_range: str = "",
        status: str = "needs_page_check",
        chat_model: str = "",
        ingest_model: str = "",
    ) -> dict[str, Any]:
        """Insert once; an existing PDF hash preserves its chat and study state."""
        if page_count < 1:
            raise ValueError("page_count must be positive")
        with self.connection() as connection:
            connection.execute(
                """INSERT INTO books(id, title, page_count, page_range, status, chat_model, ingest_model)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET opened_at = CURRENT_TIMESTAMP""",
                (book_id, title, page_count, page_range, status, chat_model, ingest_model),
            )
        result = self.get_book(book_id)
        assert result is not None
        return result

    def get_book(self, book_id: str) -> dict[str, Any] | None:
        with self.connection() as connection:
            row = connection.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
        return dict(row) if row else None

    def list_books(self) -> list[dict[str, Any]]:
        with self.connection() as connection:
            return self._rows(connection.execute("SELECT * FROM books ORDER BY opened_at DESC, id"))

    def update_book(self, book_id: str, **fields: Any) -> None:
        allowed = {
            "title", "page_range", "status", "last_page", "chat_model", "ingest_model",
            "overview_json", "chapter_method", "error", "opened_at", "page_revision",
        }
        if not fields or set(fields) - allowed:
            raise ValueError("No valid book fields to update")
        assignments = ", ".join(f"{field} = ?" for field in fields)
        with self.connection() as connection:
            cursor = connection.execute(
                f"UPDATE books SET {assignments} WHERE id = ?", (*fields.values(), book_id)
            )
            if cursor.rowcount != 1:
                raise KeyError(book_id)

    def replace_pages(self, book_id: str, pages: Iterable[Mapping[str, Any]]) -> None:
        rows = list(pages)
        with self.connection() as connection:
            connection.execute("DELETE FROM pages WHERE book_id = ?", (book_id,))
            connection.executemany(
                """INSERT INTO pages(book_id, page, label, label_uncertain, markdown, included, exclusion_reason)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        book_id, row["page"], row.get("label"), int(row.get("label_uncertain", False)),
                        row.get("markdown", ""),
                        int(row.get("included", True)), row.get("exclusion_reason"),
                    )
                    for row in rows
                ],
            )

    def list_pages(self, book_id: str, included_only: bool = False) -> list[dict[str, Any]]:
        with self.connection() as connection:
            return self._rows(
                connection.execute(
                    "SELECT * FROM pages WHERE book_id = ? AND (? = 0 OR included = 1) ORDER BY page",
                    (book_id, int(included_only)),
                )
            )

    def reprocess_book_pages(
        self, book_id: str, pages: Iterable[Mapping[str, Any]],
        chapters: Iterable[Mapping[str, Any]], *, ingest_model: str, chapter_method: str,
    ) -> None:
        """Swap parsed text and invalidate dependent results in one transaction."""
        page_rows = list(pages)
        chapter_rows = list(chapters)
        if not page_rows or not chapter_rows:
            raise ValueError("Reprocessing needs readable pages and chapters")
        new_boundaries = [(row["idx"], row["page_start"], row["page_end"]) for row in chapter_rows]
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("SELECT 1 FROM books WHERE id = ?", (book_id,)).fetchone() is None:
                raise KeyError(book_id)
            old_boundaries = [tuple(row) for row in connection.execute(
                "SELECT idx, page_start, page_end FROM chapters WHERE book_id = ? ORDER BY idx",
                (book_id,),
            )]
            connection.execute("DELETE FROM chunks WHERE book_id = ?", (book_id,))
            connection.execute("DELETE FROM glossary WHERE book_id = ?", (book_id,))
            connection.execute("DELETE FROM pages WHERE book_id = ?", (book_id,))
            connection.executemany(
                """INSERT INTO pages(book_id, page, label, label_uncertain, markdown, included, exclusion_reason)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [(book_id, row["page"], row.get("label"), int(row.get("label_uncertain", False)),
                  row.get("markdown", ""), int(row.get("included", True)), row.get("exclusion_reason"))
                 for row in page_rows],
            )
            if old_boundaries == new_boundaries:
                connection.execute(
                    "UPDATE chapters SET status = 'pending', summary_json = NULL, error = NULL WHERE book_id = ?",
                    (book_id,),
                )
            else:
                connection.execute("DELETE FROM chapters WHERE book_id = ?", (book_id,))
                connection.executemany(
                    """INSERT INTO chapters(book_id, idx, title, page_start, page_end,
                                            status, method, parent_idx, part, parts)
                       VALUES (?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?)""",
                    [(book_id, row["idx"], row["title"], row["page_start"], row["page_end"],
                      row.get("method"), row.get("parent_idx"), row.get("part", 1), row.get("parts", 1))
                     for row in chapter_rows],
                )
            connection.execute(
                """UPDATE books SET ingest_model = ?, status = 'indexing', error = NULL,
                                  overview_json = NULL, page_revision = page_revision + 1,
                                  chapter_method = ? WHERE id = ?""",
                (ingest_model, chapter_method, book_id),
            )

    def replace_chapters(self, book_id: str, chapters: Iterable[Mapping[str, Any]]) -> None:
        rows = list(chapters)
        with self.connection() as connection:
            connection.execute("DELETE FROM chapters WHERE book_id = ?", (book_id,))
            connection.executemany(
                """INSERT INTO chapters(book_id, idx, title, page_start, page_end,
                                        summary_json, status, method, parent_idx, part, parts, error)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        book_id, row["idx"], row["title"], row["page_start"], row["page_end"],
                        row.get("summary_json"), row.get("status", "pending"), row.get("method"),
                        row.get("parent_idx"), row.get("part", 1), row.get("parts", 1),
                        row.get("error"),
                    )
                    for row in rows
                ],
            )

    def list_chapters(self, book_id: str) -> list[dict[str, Any]]:
        with self.connection() as connection:
            return self._rows(
                connection.execute("SELECT * FROM chapters WHERE book_id = ? ORDER BY idx", (book_id,))
            )

    def latest_quiz_generation(self, book_id: str, chapter_idx: int) -> dict[str, Any] | None:
        with self.connection() as connection:
            generation = connection.execute(
                "SELECT * FROM quiz_generations WHERE book_id = ? AND chapter_idx = ? ORDER BY id DESC LIMIT 1",
                (book_id, chapter_idx),
            ).fetchone()
            if generation is None:
                return None
            questions = self._rows(connection.execute(
                "SELECT * FROM quiz_questions WHERE generation_id = ? ORDER BY id", (generation["id"],)
            ))
            for question in questions:
                question["citation"] = json.loads(question.pop("citation_json"))
                question["attempts"] = self._rows(connection.execute(
                    "SELECT * FROM quiz_attempts WHERE question_id = ? ORDER BY id", (question["id"],)
                ))
            return {**dict(generation), "questions": questions}

    def add_quiz_generation(self, book_id: str, chapter_idx: int, page_revision: int,
                            language: str, dropped_count: int,
                            questions: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
        rows = list(questions)
        with self.connection() as connection:
            book = connection.execute("SELECT page_revision FROM books WHERE id = ?", (book_id,)).fetchone()
            if book is None or int(book[0]) != page_revision:
                raise ValueError("The selected pages changed during quiz generation")
            cursor = connection.execute(
                "INSERT INTO quiz_generations(book_id, chapter_idx, page_revision, language, dropped_count) VALUES (?, ?, ?, ?, ?)",
                (book_id, chapter_idx, page_revision, language, dropped_count),
            )
            connection.executemany(
                """INSERT INTO quiz_questions(generation_id, level, question, model_answer, rubric, citation_json)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                [(cursor.lastrowid, row["level"], row["question"], row["model_answer"],
                  row["rubric"], _json(row["citation"])) for row in rows],
            )
        result = self.latest_quiz_generation(book_id, chapter_idx)
        assert result is not None
        return result

    def get_quiz_question(self, book_id: str, question_id: int) -> dict[str, Any] | None:
        with self.connection() as connection:
            row = connection.execute(
                """SELECT q.*, g.book_id, g.chapter_idx, g.page_revision, g.language, g.id AS generation_id
                   FROM quiz_questions q JOIN quiz_generations g ON g.id = q.generation_id
                   WHERE g.book_id = ? AND q.id = ?""", (book_id, question_id),
            ).fetchone()
            if row is None:
                return None
            question = dict(row)
            question["citation"] = json.loads(question.pop("citation_json"))
            question["attempts"] = self._rows(connection.execute(
                "SELECT * FROM quiz_attempts WHERE question_id = ? ORDER BY id", (question_id,)
            ))
            return question

    def book_questions_scan_needed(self, book_id: str) -> bool:
        with self.connection() as connection:
            book = connection.execute(
                "SELECT page_revision, book_questions_scanned_revision FROM books WHERE id = ?",
                (book_id,),
            ).fetchone()
        if book is None:
            raise KeyError(book_id)
        return (book["book_questions_scanned_revision"] is None
                or int(book["book_questions_scanned_revision"]) != int(book["page_revision"]))

    def sync_book_questions(self, book_id: str, rows: Iterable[Mapping[str, Any]]) -> None:
        """Keep stable question IDs and attempts when the same printed pair reappears."""
        prepared: dict[str, tuple[Any, ...]] = {}
        for row in rows:
            chapter_idx = row["chapter_idx"]
            number = row["number"]
            question_page = row["question_page"]
            answer_page = row["answer_page"]
            if any(isinstance(value, bool) or not isinstance(value, int) or value < 1
                   for value in (chapter_idx, number, question_page, answer_page)):
                raise ValueError("Book question indices and pages must be positive integers")
            chapter_number = str(row["chapter_number"]).strip()
            question = row["question"]
            model_answer = row["model_answer"]
            cited_text = row["cited_text"]
            if not chapter_number or any(not isinstance(value, str) or not value.strip()
                                         for value in (question, model_answer, cited_text)):
                raise ValueError("Book question text and chapter number are required")
            fingerprint = hashlib.sha256(_json([
                chapter_number, number, question, question_page,
                model_answer, answer_page, cited_text,
            ]).encode("utf-8")).hexdigest()
            prepared[fingerprint] = (book_id, chapter_idx, chapter_number, number, question,
                                     question_page, model_answer, answer_page, cited_text, fingerprint)
        with self.connection() as connection:
            book = connection.execute("SELECT page_revision FROM books WHERE id = ?", (book_id,)).fetchone()
            if book is None:
                raise KeyError(book_id)
            included = {int(item[0]) for item in connection.execute(
                "SELECT page FROM pages WHERE book_id = ? AND included = 1", (book_id,)
            )}
            if any(row[5] not in included or row[7] not in included for row in prepared.values()):
                raise ValueError("Book question and answer pages must both be included")
            connection.execute("UPDATE book_questions SET active = 0 WHERE book_id = ?", (book_id,))
            connection.executemany(
                """INSERT INTO book_questions(book_id, chapter_idx, chapter_number, number,
                       question, question_page, model_answer, answer_page, cited_text, fingerprint)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(book_id, fingerprint) DO UPDATE SET
                       chapter_idx = excluded.chapter_idx, active = 1""",
                prepared.values(),
            )
            connection.execute(
                "UPDATE books SET book_questions_scanned_revision = ? WHERE id = ?",
                (int(book["page_revision"]), book_id),
            )

    def list_book_questions(self, book_id: str, chapter_idx: int) -> list[dict[str, Any]]:
        with self.connection() as connection:
            questions = self._rows(connection.execute(
                """SELECT q.* FROM book_questions q
                   JOIN pages qp ON qp.book_id = q.book_id AND qp.page = q.question_page AND qp.included = 1
                   JOIN pages ap ON ap.book_id = q.book_id AND ap.page = q.answer_page AND ap.included = 1
                   WHERE q.book_id = ? AND q.chapter_idx = ? AND q.active = 1
                   ORDER BY q.number, q.id""", (book_id, chapter_idx),
            ))
            for question in questions:
                question["attempts"] = self._rows(connection.execute(
                    "SELECT * FROM book_question_attempts WHERE question_id = ? ORDER BY id",
                    (question["id"],),
                ))
        return questions

    def get_book_question(self, book_id: str, question_id: int) -> dict[str, Any] | None:
        with self.connection() as connection:
            row = connection.execute(
                """SELECT q.* FROM book_questions q
                   JOIN pages qp ON qp.book_id = q.book_id AND qp.page = q.question_page AND qp.included = 1
                   JOIN pages ap ON ap.book_id = q.book_id AND ap.page = q.answer_page AND ap.included = 1
                   WHERE q.book_id = ? AND q.id = ? AND q.active = 1""", (book_id, question_id),
            ).fetchone()
            if row is None:
                return None
            question = dict(row)
            question["attempts"] = self._rows(connection.execute(
                "SELECT * FROM book_question_attempts WHERE question_id = ? ORDER BY id", (question_id,)
            ))
            return question

    def add_book_question_attempt(self, book_id: str, question_id: int, stage: str, answer: str,
                                  grade: str, feedback: str, follow_up_question: str | None,
                                  parent_attempt_id: int | None = None,
                                  expected_language: str | None = None) -> dict[str, Any]:
        with self.connection() as connection:
            question = connection.execute(
                """SELECT q.id FROM book_questions q
                   JOIN pages qp ON qp.book_id = q.book_id AND qp.page = q.question_page AND qp.included = 1
                   JOIN pages ap ON ap.book_id = q.book_id AND ap.page = q.answer_page AND ap.included = 1
                   WHERE q.book_id = ? AND q.id = ? AND q.active = 1""", (book_id, question_id),
            ).fetchone()
            if question is None:
                raise ValueError("Book question source pages changed")
            if expected_language is not None:
                app_language = connection.execute(
                    "SELECT value FROM app_settings WHERE key = 'app_language'"
                ).fetchone()
                if app_language and app_language[0] != expected_language:
                    raise ValueError("App language changed during grading")
            prior = self._rows(connection.execute(
                """SELECT id, stage, follow_up_question, parent_attempt_id
                   FROM book_question_attempts WHERE question_id = ? ORDER BY id""", (question_id,),
            ))
            if stage == "initial":
                if parent_attempt_id is not None:
                    raise ValueError("Initial answers cannot have a parent attempt")
            elif stage == "follow_up":
                if parent_attempt_id is None:
                    parent_attempt_id = next((row["id"] for row in reversed(prior)
                                              if row["stage"] == "initial"), None)
                parent = next((row for row in prior if row["id"] == parent_attempt_id
                               and row["stage"] == "initial"), None)
                if parent is None or not parent["follow_up_question"]:
                    raise ValueError("No follow-up question is available")
                if any(row["parent_attempt_id"] == parent_attempt_id for row in prior):
                    raise ValueError("This follow-up was already graded")
            else:
                raise ValueError("Unknown answer stage")
            attempt_id = int(connection.execute(
                """INSERT INTO book_question_attempts(question_id, stage, parent_attempt_id,
                       answer, grade, feedback, follow_up_question)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (question_id, stage, parent_attempt_id, answer, grade, feedback, follow_up_question),
            ).lastrowid)
            if grade != "correct":
                connection.execute(
                    "DELETE FROM practice_reminders WHERE book_id = ? AND kind = 'book_question' AND item_id = ?",
                    (book_id, question_id),
                )
            row = connection.execute("SELECT * FROM book_question_attempts WHERE id = ?", (attempt_id,)).fetchone()
            assert row is not None
            return dict(row)

    def add_quiz_attempt(self, book_id: str, question_id: int, stage: str, answer: str,
                         grade: str, feedback: str, follow_up_question: str | None,
                         parent_attempt_id: int | None = None,
                         expected_language: str | None = None) -> dict[str, Any]:
        with self.connection() as connection:
            current = connection.execute(
                """SELECT q.id, g.chapter_idx, g.id AS generation_id, g.page_revision,
                          g.language, b.page_revision AS current_revision
                   FROM quiz_questions q JOIN quiz_generations g ON g.id = q.generation_id
                   JOIN books b ON b.id = g.book_id WHERE g.book_id = ? AND q.id = ?""",
                (book_id, question_id),
            ).fetchone()
            if current is None or current["page_revision"] != current["current_revision"]:
                raise ValueError("Quiz source pages changed")
            if expected_language is not None:
                app_language = connection.execute(
                    "SELECT value FROM app_settings WHERE key = 'app_language'"
                ).fetchone()
                if current["language"] != expected_language or (app_language and app_language[0] != expected_language):
                    raise ValueError("This check needs regeneration for current language")
            latest = connection.execute(
                "SELECT MAX(id) FROM quiz_generations WHERE book_id = ? AND chapter_idx = ?",
                (book_id, current["chapter_idx"]),
            ).fetchone()[0]
            if latest != current["generation_id"]:
                raise ValueError("This quiz was replaced; open the latest check")
            prior = self._rows(connection.execute(
                "SELECT id, stage, follow_up_question, parent_attempt_id FROM quiz_attempts WHERE question_id = ?",
                (question_id,)
            ))
            if stage == "initial":
                if parent_attempt_id is not None:
                    raise ValueError("Initial answers cannot have a parent attempt")
            elif stage == "follow_up":
                if parent_attempt_id is None:
                    parent_attempt_id = next((row["id"] for row in reversed(prior)
                                              if row["stage"] == "initial"), None)
                parent = next((row for row in prior if row["id"] == parent_attempt_id
                               and row["stage"] == "initial"), None)
                if parent is None or not parent["follow_up_question"]:
                    raise ValueError("No follow-up question is available")
                if any(row["parent_attempt_id"] == parent_attempt_id for row in prior):
                    raise ValueError("This follow-up was already graded")
            else:
                raise ValueError("Unknown answer stage")
            connection.execute(
                """INSERT INTO quiz_attempts(question_id, stage, parent_attempt_id, answer, grade, feedback, follow_up_question)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (question_id, stage, parent_attempt_id, answer, grade, feedback, follow_up_question),
            )
            if grade != "correct":
                connection.execute(
                    "DELETE FROM practice_reminders WHERE book_id = ? AND kind = 'question' AND item_id = ?",
                    (book_id, question_id),
                )
        result = self.latest_quiz_generation(book_id, int(current["chapter_idx"]))
        assert result is not None
        return result

    def list_recall_attempts(self, book_id: str, chapter_idx: int) -> list[dict[str, Any]]:
        with self.connection() as connection:
            rows = self._rows(connection.execute(
                """SELECT * FROM chapter_recall_attempts WHERE book_id = ? AND chapter_idx = ?
                   ORDER BY id""", (book_id, chapter_idx),
            ))
        for row in rows:
            row["points"] = json.loads(row.pop("results_json"))
            row["contradictions"] = json.loads(row.pop("contradictions_json"))
        return rows

    def add_recall_attempt(self, book_id: str, chapter_idx: int, page_revision: int,
                           language: str, source_json: str, fingerprint: str, answer: str,
                           points: list[dict[str, Any]], contradictions: list[str]) -> dict[str, Any]:
        with self.connection() as connection:
            book = connection.execute("SELECT page_revision FROM books WHERE id = ?", (book_id,)).fetchone()
            chapter = connection.execute(
                "SELECT status, summary_json FROM chapters WHERE book_id = ? AND idx = ?",
                (book_id, chapter_idx),
            ).fetchone()
            current_language = connection.execute(
                "SELECT value FROM app_settings WHERE key = 'app_language'"
            ).fetchone()
            if (book is None or int(book[0]) != page_revision or chapter is None
                    or chapter["status"] != "ready" or chapter["summary_json"] != source_json
                    or (current_language and current_language[0] != language)):
                raise ValueError("The study map changed during free recall; reprocess or try again")
            cursor = connection.execute(
                """INSERT INTO chapter_recall_attempts(book_id, chapter_idx, page_revision,
                       language, source_fingerprint, answer, results_json, contradictions_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (book_id, chapter_idx, page_revision, language, fingerprint, answer,
                 _json(points), _json(contradictions)),
            )
            if any(point["status"] == "missed" for point in points):
                connection.execute(
                    "DELETE FROM practice_reminders WHERE book_id = ? AND kind = 'chapter' AND item_id = ?",
                    (book_id, chapter_idx),
                )
        attempts = self.list_recall_attempts(book_id, chapter_idx)
        return next(row for row in attempts if row["id"] == cursor.lastrowid)

    def list_practice_reminders(self, book_id: str) -> set[tuple[str, int]]:
        with self.connection() as connection:
            rows = connection.execute(
                "SELECT kind, item_id FROM practice_reminders WHERE book_id = ?", (book_id,)
            ).fetchall()
        return {(row["kind"], int(row["item_id"])) for row in rows}

    def set_practice_reminder(self, book_id: str, kind: str, item_id: int,
                              suppressed: bool) -> None:
        if kind not in {"question", "book_question", "chapter"} or item_id < 1:
            raise ValueError("Invalid practice item")
        with self.connection() as connection:
            if suppressed:
                connection.execute(
                    "INSERT OR IGNORE INTO practice_reminders(book_id, kind, item_id) VALUES (?, ?, ?)",
                    (book_id, kind, item_id),
                )
            else:
                connection.execute(
                    "DELETE FROM practice_reminders WHERE book_id = ? AND kind = ? AND item_id = ?",
                    (book_id, kind, item_id),
                )

    def update_chapter(self, book_id: str, idx: int, **fields: Any) -> None:
        allowed = {"title", "page_start", "page_end", "summary_json", "status", "method", "parent_idx", "part", "parts", "error"}
        if not fields or set(fields) - allowed:
            raise ValueError("No valid chapter fields to update")
        assignments = ", ".join(f"{field} = ?" for field in fields)
        with self.connection() as connection:
            cursor = connection.execute(
                f"UPDATE chapters SET {assignments} WHERE book_id = ? AND idx = ?",
                (*fields.values(), book_id, idx),
            )
            if cursor.rowcount != 1:
                raise KeyError((book_id, idx))

    def replace_chunks(self, book_id: str, chunks: Iterable[Mapping[str, Any]]) -> None:
        rows = list(chunks)
        with self.connection() as connection:
            connection.execute("DELETE FROM chunks WHERE book_id = ?", (book_id,))
            connection.executemany(
                """INSERT INTO chunks(book_id, chapter_idx, page_start, page_end, text, embedding)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                [
                    (
                        book_id, row["chapter_idx"], row["page_start"], row["page_end"],
                        row["text"], row.get("embedding"),
                    )
                    for row in rows
                ],
            )

    def list_chunks(self, book_id: str, chapter_idx: int | None = None) -> list[dict[str, Any]]:
        with self.connection() as connection:
            return self._rows(
                connection.execute(
                    """SELECT * FROM chunks WHERE book_id = ?
                       AND (? IS NULL OR chapter_idx = ?) ORDER BY id""",
                    (book_id, chapter_idx, chapter_idx),
                )
            )

    def search_chunks_fts(self, book_id: str, query: str, limit: int = 10) -> list[dict[str, Any]]:
        terms = re.findall(r"\w+", query, flags=re.UNICODE)
        if not terms:
            return []
        expression = " OR ".join('"' + term.replace('"', '""') + '"' for term in terms[:24])
        with self.connection() as connection:
            return self._rows(
                connection.execute(
                    """SELECT c.*, bm25(chunks_fts) AS rank FROM chunks_fts
                       JOIN chunks c ON c.id = chunks_fts.rowid
                       WHERE chunks_fts MATCH ? AND c.book_id = ?
                       ORDER BY rank LIMIT ?""",
                    (expression, book_id, max(1, limit)),
                )
            )

    def replace_glossary(self, book_id: str, terms: Iterable[Mapping[str, Any]]) -> None:
        rows = list(terms)
        with self.connection() as connection:
            connection.execute("DELETE FROM glossary WHERE book_id = ?", (book_id,))
            connection.executemany(
                """INSERT INTO glossary(book_id, term, definition, page, also_pages)
                   VALUES (?, ?, ?, ?, ?)""",
                [
                    (book_id, row["term"], row.get("definition"), row.get("page"),
                     _json(row.get("also_pages", [])))
                    for row in rows
                ],
            )

    def list_glossary(self, book_id: str) -> list[dict[str, Any]]:
        with self.connection() as connection:
            return self._rows(
                connection.execute("SELECT * FROM glossary WHERE book_id = ? ORDER BY term", (book_id,))
            )

    def add_message(
        self,
        book_id: str,
        role: str,
        content: str = "",
        *,
        citations: Any = None,
        model_id: str | None = None,
        status: str = "complete",
        scope: str | None = None,
        source_page: int | None = None,
        selection_text: str | None = None,
        action: str | None = None,
    ) -> dict[str, Any]:
        with self.connection() as connection:
            revision_row = connection.execute(
                "SELECT page_revision FROM books WHERE id = ?", (book_id,)
            ).fetchone()
            if revision_row is None:
                raise KeyError(book_id)
            cursor = connection.execute(
                """INSERT INTO messages(book_id, role, content, citations_json, model_id, status, scope,
                                        page_revision, source_page, selection_text, action)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (book_id, role, content, _json(citations if citations is not None else []),
                 model_id, status, scope, int(revision_row[0]), source_page, selection_text, action),
            )
            message_id = cursor.lastrowid
        result = self.get_message(message_id)
        assert result is not None
        return result

    def get_message(self, message_id: int) -> dict[str, Any] | None:
        with self.connection() as connection:
            row = connection.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
        return dict(row) if row else None

    def update_message(self, message_id: int, **fields: Any) -> None:
        if "citations" in fields:
            fields["citations_json"] = _json(fields.pop("citations"))
        allowed = {"content", "citations_json", "model_id", "status", "scope"}
        if not fields or set(fields) - allowed:
            raise ValueError("No valid message fields to update")
        assignments = ", ".join(f"{field} = ?" for field in fields)
        with self.connection() as connection:
            cursor = connection.execute(
                f"UPDATE messages SET {assignments} WHERE id = ?", (*fields.values(), message_id)
            )
            if cursor.rowcount != 1:
                raise KeyError(message_id)

    def list_messages(self, book_id: str) -> list[dict[str, Any]]:
        with self.connection() as connection:
            return self._rows(
                connection.execute("SELECT * FROM messages WHERE book_id = ? ORDER BY id", (book_id,))
            )

    @staticmethod
    def _annotation_row(row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["rects"] = json.loads(result.pop("rects_json"))
        return result

    def get_annotation(self, book_id: str, annotation_id: int) -> dict[str, Any] | None:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT * FROM annotations WHERE book_id = ? AND id = ?", (book_id, annotation_id)
            ).fetchone()
        return self._annotation_row(row) if row else None

    def list_annotations(self, book_id: str) -> list[dict[str, Any]]:
        with self.connection() as connection:
            rows = connection.execute(
                "SELECT * FROM annotations WHERE book_id = ? ORDER BY updated_at DESC, id DESC",
                (book_id,),
            ).fetchall()
        return [self._annotation_row(row) for row in rows]

    def add_annotation(
        self, book_id: str, page: int, kind: str, color: str, *,
        quote: str = "", rects: Any = None, note_body: str = "",
        source: str = "reader", message_id: int | None = None,
        quiz_attempt_id: int | None = None,
        book_question_attempt_id: int | None = None,
    ) -> dict[str, Any]:
        if kind not in {"highlight", "note"} or color not in _ANNOTATION_COLORS:
            raise ValueError("Invalid annotation kind or color")
        if source not in {"reader", "chat_answer", "quiz_answer", "book_question_answer"}:
            raise ValueError("Invalid annotation source")
        if not isinstance(quote, str) or not isinstance(note_body, str):
            raise ValueError("Annotation text must be a string")
        boxes = _normalized_rects(rects if rects is not None else [])
        if kind == "highlight" and (not boxes or not quote.strip()):
            raise ValueError("Highlights need selected text and at least one rectangle")
        if kind == "note" and not note_body.strip():
            raise ValueError("Notes need text")
        if ((source == "reader" and any(value is not None for value in
                                         (message_id, quiz_attempt_id, book_question_attempt_id)))
                or (source == "chat_answer" and (kind != "note" or message_id is None
                                                 or quiz_attempt_id is not None or book_question_attempt_id is not None))
                or (source == "quiz_answer" and (kind != "note" or message_id is not None
                                                 or quiz_attempt_id is None or book_question_attempt_id is not None))
                or (source == "book_question_answer" and (kind != "note" or message_id is not None
                                                          or quiz_attempt_id is not None or book_question_attempt_id is None))):
            raise ValueError("Note source and linked answer do not match")
        with self.connection() as connection:
            book = connection.execute("SELECT page_count, page_revision FROM books WHERE id = ?", (book_id,)).fetchone()
            if book is None:
                raise KeyError(book_id)
            if isinstance(page, bool) or not isinstance(page, int) or not 1 <= page <= int(book[0]):
                raise ValueError("Page is outside this PDF")
            if source == "chat_answer":
                message = connection.execute(
                    "SELECT role, status, citations_json, page_revision FROM messages WHERE id = ? AND book_id = ?",
                    (message_id, book_id),
                ).fetchone()
                if message is None or message["role"] != "assistant" or message["status"] != "complete":
                    raise ValueError("Saved answer must be a complete assistant message from this book")
                if int(message["page_revision"]) != int(book["page_revision"]):
                    raise ValueError("This answer predates the current page selection and cannot be saved to notes")
                citations = json.loads(message["citations_json"])
                included_pages = {
                    int(row[0]) for row in connection.execute(
                        "SELECT page FROM pages WHERE book_id = ? AND included = 1", (book_id,)
                    )
                }
                first_cited = next(
                    (int(item["page"]) for item in citations if isinstance(item, dict)
                     and item.get("verified") is True and isinstance(item.get("page"), int)
                     and not isinstance(item["page"], bool)
                     and item["page"] in included_pages),
                    None,
                )
                if page != first_cited:
                    raise ValueError("Saved answer must use its first currently included cited page")
            if source == "quiz_answer":
                attempt = connection.execute(
                    """SELECT a.answer, a.grade, q.citation_json, g.page_revision, g.chapter_idx, g.id AS generation_id
                       FROM quiz_attempts a JOIN quiz_questions q ON q.id = a.question_id
                       JOIN quiz_generations g ON g.id = q.generation_id
                       WHERE a.id = ? AND g.book_id = ?""", (quiz_attempt_id, book_id),
                ).fetchone()
                if attempt is None or int(attempt["page_revision"]) != int(book["page_revision"]):
                    raise ValueError("Quiz answer is not from the current selected pages")
                latest = connection.execute(
                    "SELECT MAX(id) FROM quiz_generations WHERE book_id = ? AND chapter_idx = ?",
                    (book_id, attempt["chapter_idx"]),
                ).fetchone()[0]
                citation = json.loads(attempt["citation_json"])
                if (latest != attempt["generation_id"] or attempt["grade"] not in {"partly", "not_yet"}
                        or page != citation.get("page_start")
                        or not citation.get("verified") or quote != attempt["answer"]):
                    raise ValueError("Quiz note must match the latest answer and cited page")
            if source == "book_question_answer":
                attempt = connection.execute(
                    """SELECT a.answer, a.grade, q.id AS question_id, q.answer_page, q.question_page
                       FROM book_question_attempts a JOIN book_questions q ON q.id = a.question_id
                       WHERE a.id = ? AND q.book_id = ? AND q.active = 1""",
                    (book_question_attempt_id, book_id),
                ).fetchone()
                included = {int(item[0]) for item in connection.execute(
                    "SELECT page FROM pages WHERE book_id = ? AND included = 1", (book_id,)
                )}
                if (attempt is None or attempt["grade"] not in {"partly", "not_yet"}
                        or attempt["question_page"] not in included or attempt["answer_page"] not in included
                        or page != attempt["answer_page"] or quote != attempt["answer"]):
                    raise ValueError("Book question note must match a current answer and its source page")
            annotation_id = int(connection.execute(
                """INSERT INTO annotations(book_id, page, kind, color, quote, rects_json,
                                           note_body, source, message_id, quiz_attempt_id,
                                           book_question_attempt_id, page_revision)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (book_id, page, kind, color, quote, _json(boxes), note_body, source,
                 message_id, quiz_attempt_id, book_question_attempt_id, int(book["page_revision"])),
            ).lastrowid)
        result = self.get_annotation(book_id, annotation_id)
        assert result is not None
        return result

    def update_annotation(self, book_id: str, annotation_id: int, **fields: Any) -> dict[str, Any]:
        if not fields or set(fields) - {"color", "note_body"}:
            raise ValueError("Only color and note text can be edited")
        if "color" in fields and fields["color"] not in _ANNOTATION_COLORS:
            raise ValueError("Invalid annotation color")
        if "note_body" in fields and not isinstance(fields["note_body"], str):
            raise ValueError("Note text must be a string")
        with self.connection() as connection:
            annotation = connection.execute(
                "SELECT kind FROM annotations WHERE book_id = ? AND id = ?", (book_id, annotation_id)
            ).fetchone()
            if annotation is None:
                raise KeyError((book_id, annotation_id))
            if annotation["kind"] == "note" and "note_body" in fields and not fields["note_body"].strip():
                raise ValueError("Notes need text")
            assignments = ", ".join(f"{field} = ?" for field in fields)
            connection.execute(
                f"""UPDATE annotations SET {assignments},
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                    WHERE book_id = ? AND id = ?""",
                (*fields.values(), book_id, annotation_id),
            )
        result = self.get_annotation(book_id, annotation_id)
        assert result is not None
        return result

    def delete_book(self, book_id: str) -> None:
        """Remove a book and everything derived from it.

        Pages, chapters, chunks (and their FTS rows), glossary, chat and
        annotations cascade. The spend log keeps its rows with a NULL book id,
        and the LLM cache stays, so re-adding the same PDF costs nothing extra.
        """
        with self.connection() as connection:
            cursor = connection.execute("DELETE FROM books WHERE id = ?", (book_id,))
            if cursor.rowcount != 1:
                raise KeyError(book_id)

    def delete_annotation(self, book_id: str, annotation_id: int) -> None:
        with self.connection() as connection:
            cursor = connection.execute(
                "DELETE FROM annotations WHERE book_id = ? AND id = ?", (book_id, annotation_id)
            )
            if cursor.rowcount != 1:
                raise KeyError((book_id, annotation_id))

    def mark_interrupted_messages(self) -> int:
        with self.connection() as connection:
            return connection.execute(
                "UPDATE messages SET status = 'interrupted' WHERE status = 'streaming'"
            ).rowcount

    def record_llm_call(
        self,
        *,
        provider: str,
        model: str,
        task: str,
        tokens_in: int = 0,
        tokens_cached: int = 0,
        tokens_cache_write: int = 0,
        tokens_out: int = 0,
        tokens_reasoning: int = 0,
        reasoning_effort: str | None = None,
        service_tier: str | None = None,
        branch: str | None = None,
        stop_reason: str | None = None,
        ttft_ms: int | None = None,
        cost_usd: Decimal | str | float = Decimal(0),
        latency_ms: int = 0,
        book_id: str | None = None,
        status: str = "ok",
    ) -> int:
        with self.connection() as connection:
            return int(connection.execute(
                """INSERT INTO llm_calls(provider, model, task, tokens_in, tokens_cached, tokens_cache_write,
                                         tokens_out, tokens_reasoning, reasoning_effort, service_tier,
                                         cost_usd, latency_ms, ttft_ms, book_id, status, branch, stop_reason)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (provider, model, task, tokens_in, tokens_cached, tokens_cache_write,
                 tokens_out, tokens_reasoning,
                 reasoning_effort, service_tier, str(cost_usd), latency_ms, ttft_ms, book_id, status, branch,
                 stop_reason),
            ).lastrowid)

    def list_llm_calls(self, book_id: str | None = None) -> list[dict[str, Any]]:
        with self.connection() as connection:
            if book_id is None:
                rows = connection.execute("SELECT * FROM llm_calls ORDER BY id")
            else:
                rows = connection.execute(
                    "SELECT * FROM llm_calls WHERE book_id = ? ORDER BY id", (book_id,)
                )
            return self._rows(rows)

    def spent_usd(self) -> Decimal:
        with self.connection() as connection:
            rows = connection.execute("SELECT cost_usd FROM llm_calls")
            return sum((Decimal(row[0]) for row in rows), Decimal(0))

    def get_cache(self, key: str) -> str | None:
        with self.connection() as connection:
            row = connection.execute("SELECT output FROM llm_cache WHERE key = ?", (key,)).fetchone()
        return str(row[0]) if row else None

    def put_cache(self, key: str, output: str, model_id: str) -> None:
        with self.connection() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO llm_cache(key, output, model_id) VALUES (?, ?, ?)",
                (key, output, model_id),
            )

    def get_setting(self, key: str) -> str | None:
        with self.connection() as connection:
            row = connection.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return str(row[0]) if row else None

    def put_setting(self, key: str, value: str) -> None:
        with self.connection() as connection:
            connection.execute(
                """INSERT INTO app_settings(key, value) VALUES (?, ?)
                   ON CONFLICT(key) DO UPDATE SET value = excluded.value""",
                (key, value),
            )
