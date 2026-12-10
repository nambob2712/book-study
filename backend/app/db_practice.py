"""SQLite queries for quizzes, printed book questions, free recall, and reminders."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import hashlib
import json
from typing import Any

from .db_base import _DatabaseBase, _json


def _validate_attempt_stage(
    prior: list[dict[str, Any]],
    stage: str,
    parent_attempt_id: int | None,
) -> int | None:
    if stage == "initial":
        if parent_attempt_id is not None:
            raise ValueError("Initial answers cannot have a parent attempt")
        return None
    if stage != "follow_up":
        raise ValueError("Unknown answer stage")
    if parent_attempt_id is None:
        parent_attempt_id = next(
            (row["id"] for row in reversed(prior) if row["stage"] == "initial"),
            None,
        )
    parent = next(
        (row for row in prior if row["id"] == parent_attempt_id and row["stage"] == "initial"),
        None,
    )
    if parent is None or not parent["follow_up_question"]:
        raise ValueError("No follow-up question is available")
    if any(row["parent_attempt_id"] == parent_attempt_id for row in prior):
        raise ValueError("This follow-up was already graded")
    return parent_attempt_id


class PracticeStoreMixin(_DatabaseBase):
    def latest_quiz_generation(self, book_id: str, chapter_idx: int) -> dict[str, Any] | None:
        with self.connection() as connection:
            generation = connection.execute(
                "SELECT * FROM quiz_generations WHERE book_id = ? AND chapter_idx = ? "
                "ORDER BY id DESC LIMIT 1",
                (book_id, chapter_idx),
            ).fetchone()
            if generation is None:
                return None
            questions = self._rows(
                connection.execute(
                    "SELECT * FROM quiz_questions WHERE generation_id = ? ORDER BY id",
                    (generation["id"],),
                )
            )
            for question in questions:
                question["citation"] = json.loads(question.pop("citation_json"))
                question["attempts"] = self._rows(
                    connection.execute(
                        "SELECT * FROM quiz_attempts WHERE question_id = ? ORDER BY id",
                        (question["id"],),
                    )
                )
            return {**dict(generation), "questions": questions}

    def add_quiz_generation(
        self,
        book_id: str,
        chapter_idx: int,
        page_revision: int,
        language: str,
        dropped_count: int,
        questions: Iterable[Mapping[str, Any]],
    ) -> dict[str, Any]:
        rows = list(questions)
        with self.connection() as connection:
            book = connection.execute("SELECT page_revision FROM books WHERE id = ?", (book_id,)).fetchone()
            if book is None or int(book[0]) != page_revision:
                raise ValueError("The selected pages changed during quiz generation")
            cursor = connection.execute(
                "INSERT INTO quiz_generations(book_id, chapter_idx, page_revision, language, dropped_count) "
                "VALUES (?, ?, ?, ?, ?)",
                (book_id, chapter_idx, page_revision, language, dropped_count),
            )
            connection.executemany(
                """INSERT INTO quiz_questions(
                       generation_id, level, question, model_answer, rubric, citation_json
                   ) VALUES (?, ?, ?, ?, ?, ?)""",
                [
                    (
                        cursor.lastrowid,
                        row["level"],
                        row["question"],
                        row["model_answer"],
                        row["rubric"],
                        _json(row["citation"]),
                    )
                    for row in rows
                ],
            )
        result = self.latest_quiz_generation(book_id, chapter_idx)
        assert result is not None
        return result

    def get_quiz_question(self, book_id: str, question_id: int) -> dict[str, Any] | None:
        with self.connection() as connection:
            row = connection.execute(
                """SELECT q.*, g.book_id, g.chapter_idx, g.page_revision, g.language,
                          g.id AS generation_id
                   FROM quiz_questions q JOIN quiz_generations g ON g.id = q.generation_id
                   WHERE g.book_id = ? AND q.id = ?""",
                (book_id, question_id),
            ).fetchone()
            if row is None:
                return None
            question = dict(row)
            question["citation"] = json.loads(question.pop("citation_json"))
            question["attempts"] = self._rows(
                connection.execute(
                    "SELECT * FROM quiz_attempts WHERE question_id = ? ORDER BY id",
                    (question_id,),
                )
            )
            return question

    def book_questions_scan_needed(self, book_id: str) -> bool:
        with self.connection() as connection:
            book = connection.execute(
                "SELECT page_revision, book_questions_scanned_revision FROM books WHERE id = ?",
                (book_id,),
            ).fetchone()
        if book is None:
            raise KeyError(book_id)
        return book["book_questions_scanned_revision"] is None or int(
            book["book_questions_scanned_revision"]
        ) != int(book["page_revision"])

    def sync_book_questions(self, book_id: str, rows: Iterable[Mapping[str, Any]]) -> None:
        """Keep stable question IDs and attempts when the same printed pair reappears."""
        prepared: dict[str, tuple[Any, ...]] = {}
        for row in rows:
            chapter_idx = row["chapter_idx"]
            number = row["number"]
            question_page = row["question_page"]
            answer_page = row["answer_page"]
            if any(
                isinstance(value, bool) or not isinstance(value, int) or value < 1
                for value in (chapter_idx, number, question_page, answer_page)
            ):
                raise ValueError("Book question indices and pages must be positive integers")
            chapter_number = str(row["chapter_number"]).strip()
            question = row["question"]
            model_answer = row["model_answer"]
            cited_text = row["cited_text"]
            if not chapter_number or any(
                not isinstance(value, str) or not value.strip()
                for value in (question, model_answer, cited_text)
            ):
                raise ValueError("Book question text and chapter number are required")
            fingerprint = hashlib.sha256(
                _json(
                    [
                        chapter_number,
                        number,
                        question,
                        question_page,
                        model_answer,
                        answer_page,
                        cited_text,
                    ]
                ).encode("utf-8")
            ).hexdigest()
            prepared[fingerprint] = (
                book_id,
                chapter_idx,
                chapter_number,
                number,
                question,
                question_page,
                model_answer,
                answer_page,
                cited_text,
                fingerprint,
            )
        with self.connection() as connection:
            book = connection.execute("SELECT page_revision FROM books WHERE id = ?", (book_id,)).fetchone()
            if book is None:
                raise KeyError(book_id)
            included = {
                int(item[0])
                for item in connection.execute(
                    "SELECT page FROM pages WHERE book_id = ? AND included = 1", (book_id,)
                )
            }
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
            questions = self._rows(
                connection.execute(
                    """SELECT q.* FROM book_questions q
                       JOIN pages qp ON qp.book_id = q.book_id AND qp.page = q.question_page
                           AND qp.included = 1
                       JOIN pages ap ON ap.book_id = q.book_id AND ap.page = q.answer_page
                           AND ap.included = 1
                       WHERE q.book_id = ? AND q.chapter_idx = ? AND q.active = 1
                       ORDER BY q.number, q.id""",
                    (book_id, chapter_idx),
                )
            )
            for question in questions:
                question["attempts"] = self._rows(
                    connection.execute(
                        "SELECT * FROM book_question_attempts WHERE question_id = ? ORDER BY id",
                        (question["id"],),
                    )
                )
        return questions

    def get_book_question(self, book_id: str, question_id: int) -> dict[str, Any] | None:
        with self.connection() as connection:
            row = connection.execute(
                """SELECT q.* FROM book_questions q
                   JOIN pages qp ON qp.book_id = q.book_id AND qp.page = q.question_page
                       AND qp.included = 1
                   JOIN pages ap ON ap.book_id = q.book_id AND ap.page = q.answer_page
                       AND ap.included = 1
                   WHERE q.book_id = ? AND q.id = ? AND q.active = 1""",
                (book_id, question_id),
            ).fetchone()
            if row is None:
                return None
            question = dict(row)
            question["attempts"] = self._rows(
                connection.execute(
                    "SELECT * FROM book_question_attempts WHERE question_id = ? ORDER BY id",
                    (question_id,),
                )
            )
            return question

    def add_book_question_attempt(
        self,
        book_id: str,
        question_id: int,
        stage: str,
        answer: str,
        grade: str,
        feedback: str,
        follow_up_question: str | None,
        parent_attempt_id: int | None = None,
        expected_language: str | None = None,
    ) -> dict[str, Any]:
        del expected_language
        with self.connection() as connection:
            question = connection.execute(
                """SELECT q.id FROM book_questions q
                   JOIN pages qp ON qp.book_id = q.book_id AND qp.page = q.question_page
                       AND qp.included = 1
                   JOIN pages ap ON ap.book_id = q.book_id AND ap.page = q.answer_page
                       AND ap.included = 1
                   WHERE q.book_id = ? AND q.id = ? AND q.active = 1""",
                (book_id, question_id),
            ).fetchone()
            if question is None:
                raise ValueError("Book question source pages changed")
            prior = self._rows(
                connection.execute(
                    """SELECT id, stage, follow_up_question, parent_attempt_id
                       FROM book_question_attempts WHERE question_id = ? ORDER BY id""",
                    (question_id,),
                )
            )
            parent_attempt_id = _validate_attempt_stage(prior, stage, parent_attempt_id)
            lastrowid = connection.execute(
                """INSERT INTO book_question_attempts(question_id, stage, parent_attempt_id,
                       answer, grade, feedback, follow_up_question)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (question_id, stage, parent_attempt_id, answer, grade, feedback, follow_up_question),
            ).lastrowid
            assert lastrowid is not None
            attempt_id = int(lastrowid)
            if grade != "correct":
                connection.execute(
                    "DELETE FROM practice_reminders "
                    "WHERE book_id = ? AND kind = 'book_question' AND item_id = ?",
                    (book_id, question_id),
                )
            row = connection.execute(
                "SELECT * FROM book_question_attempts WHERE id = ?", (attempt_id,)
            ).fetchone()
            assert row is not None
            return dict(row)

    def add_quiz_attempt(
        self,
        book_id: str,
        question_id: int,
        stage: str,
        answer: str,
        grade: str,
        feedback: str,
        follow_up_question: str | None,
        parent_attempt_id: int | None = None,
        expected_language: str | None = None,
    ) -> dict[str, Any]:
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
            if expected_language is not None and current["language"] != expected_language:
                raise ValueError("This check needs regeneration for current language")
            latest = connection.execute(
                "SELECT MAX(id) FROM quiz_generations WHERE book_id = ? AND chapter_idx = ?",
                (book_id, current["chapter_idx"]),
            ).fetchone()[0]
            if latest != current["generation_id"]:
                raise ValueError("This quiz was replaced; open the latest check")
            prior = self._rows(
                connection.execute(
                    "SELECT id, stage, follow_up_question, parent_attempt_id "
                    "FROM quiz_attempts WHERE question_id = ?",
                    (question_id,),
                )
            )
            parent_attempt_id = _validate_attempt_stage(prior, stage, parent_attempt_id)
            connection.execute(
                """INSERT INTO quiz_attempts(
                       question_id, stage, parent_attempt_id, answer, grade, feedback, follow_up_question
                   ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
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
            rows = self._rows(
                connection.execute(
                    """SELECT * FROM chapter_recall_attempts WHERE book_id = ? AND chapter_idx = ?
                       ORDER BY id""",
                    (book_id, chapter_idx),
                )
            )
        for row in rows:
            row["points"] = json.loads(row.pop("results_json"))
            row["contradictions"] = json.loads(row.pop("contradictions_json"))
        return rows

    def add_recall_attempt(
        self,
        book_id: str,
        chapter_idx: int,
        page_revision: int,
        language: str,
        source_json: str,
        fingerprint: str,
        answer: str,
        points: list[dict[str, Any]],
        contradictions: list[str],
    ) -> dict[str, Any]:
        with self.connection() as connection:
            book = connection.execute("SELECT page_revision FROM books WHERE id = ?", (book_id,)).fetchone()
            chapter = connection.execute(
                "SELECT status, summary_json FROM chapters WHERE book_id = ? AND idx = ?",
                (book_id, chapter_idx),
            ).fetchone()
            if (
                book is None
                or int(book[0]) != page_revision
                or chapter is None
                or chapter["status"] != "ready"
                or chapter["summary_json"] != source_json
            ):
                raise ValueError("The study map changed during free recall; reprocess or try again")
            cursor = connection.execute(
                """INSERT INTO chapter_recall_attempts(book_id, chapter_idx, page_revision,
                       language, source_fingerprint, answer, results_json, contradictions_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    book_id,
                    chapter_idx,
                    page_revision,
                    language,
                    fingerprint,
                    answer,
                    _json(points),
                    _json(contradictions),
                ),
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

    def set_practice_reminder(self, book_id: str, kind: str, item_id: int, suppressed: bool) -> None:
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
