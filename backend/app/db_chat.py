"""SQLite queries for per-book chat messages and reader annotations."""

from __future__ import annotations

from collections.abc import Mapping
import json
import math
import sqlite3
from typing import Any

from .db_base import _DatabaseBase, _json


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


class ChatStoreMixin(_DatabaseBase):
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
                (
                    book_id,
                    role,
                    content,
                    _json(citations if citations is not None else []),
                    model_id,
                    status,
                    scope,
                    int(revision_row[0]),
                    source_page,
                    selection_text,
                    action,
                ),
            )
            assert cursor.lastrowid is not None
            message_id = int(cursor.lastrowid)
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

    def mark_interrupted_messages(self) -> int:
        with self.connection() as connection:
            return connection.execute(
                "UPDATE messages SET status = 'interrupted' WHERE status = 'streaming'"
            ).rowcount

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
        self,
        book_id: str,
        page: int,
        kind: str,
        color: str,
        *,
        quote: str = "",
        rects: Any = None,
        note_body: str = "",
        source: str = "reader",
        message_id: int | None = None,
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
        if (
            (
                source == "reader"
                and any(
                    value is not None for value in (message_id, quiz_attempt_id, book_question_attempt_id)
                )
            )
            or (
                source == "chat_answer"
                and (
                    kind != "note"
                    or message_id is None
                    or quiz_attempt_id is not None
                    or book_question_attempt_id is not None
                )
            )
            or (
                source == "quiz_answer"
                and (
                    kind != "note"
                    or message_id is not None
                    or quiz_attempt_id is None
                    or book_question_attempt_id is not None
                )
            )
            or (
                source == "book_question_answer"
                and (
                    kind != "note"
                    or message_id is not None
                    or quiz_attempt_id is not None
                    or book_question_attempt_id is None
                )
            )
        ):
            raise ValueError("Note source and linked answer do not match")
        with self.connection() as connection:
            book = connection.execute(
                "SELECT page_count, page_revision FROM books WHERE id = ?", (book_id,)
            ).fetchone()
            if book is None:
                raise KeyError(book_id)
            if isinstance(page, bool) or not isinstance(page, int) or not 1 <= page <= int(book[0]):
                raise ValueError("Page is outside this PDF")
            if source == "chat_answer":
                message = connection.execute(
                    "SELECT role, status, citations_json, page_revision FROM messages "
                    "WHERE id = ? AND book_id = ?",
                    (message_id, book_id),
                ).fetchone()
                if message is None or message["role"] != "assistant" or message["status"] != "complete":
                    raise ValueError("Saved answer must be a complete assistant message from this book")
                if int(message["page_revision"]) != int(book["page_revision"]):
                    raise ValueError(
                        "This answer predates the current page selection and cannot be saved to notes"
                    )
                citations = json.loads(message["citations_json"])
                included_pages = {
                    int(row[0])
                    for row in connection.execute(
                        "SELECT page FROM pages WHERE book_id = ? AND included = 1", (book_id,)
                    )
                }
                first_cited = next(
                    (
                        int(item["page"])
                        for item in citations
                        if isinstance(item, dict)
                        and item.get("verified") is True
                        and isinstance(item.get("page"), int)
                        and not isinstance(item["page"], bool)
                        and item["page"] in included_pages
                    ),
                    None,
                )
                if page != first_cited:
                    raise ValueError("Saved answer must use its first currently included cited page")
            if source == "quiz_answer":
                attempt = connection.execute(
                    """SELECT a.answer, a.grade, q.citation_json, g.page_revision, g.chapter_idx,
                              g.id AS generation_id
                       FROM quiz_attempts a JOIN quiz_questions q ON q.id = a.question_id
                       JOIN quiz_generations g ON g.id = q.generation_id
                       WHERE a.id = ? AND g.book_id = ?""",
                    (quiz_attempt_id, book_id),
                ).fetchone()
                if attempt is None or int(attempt["page_revision"]) != int(book["page_revision"]):
                    raise ValueError("Quiz answer is not from the current selected pages")
                latest = connection.execute(
                    "SELECT MAX(id) FROM quiz_generations WHERE book_id = ? AND chapter_idx = ?",
                    (book_id, attempt["chapter_idx"]),
                ).fetchone()[0]
                citation = json.loads(attempt["citation_json"])
                if (
                    latest != attempt["generation_id"]
                    or attempt["grade"] not in {"partly", "not_yet"}
                    or page != citation.get("page_start")
                    or not citation.get("verified")
                    or quote != attempt["answer"]
                ):
                    raise ValueError("Quiz note must match the latest answer and cited page")
            if source == "book_question_answer":
                attempt = connection.execute(
                    """SELECT a.answer, a.grade, q.id AS question_id, q.answer_page, q.question_page
                       FROM book_question_attempts a JOIN book_questions q ON q.id = a.question_id
                       WHERE a.id = ? AND q.book_id = ? AND q.active = 1""",
                    (book_question_attempt_id, book_id),
                ).fetchone()
                included = {
                    int(item[0])
                    for item in connection.execute(
                        "SELECT page FROM pages WHERE book_id = ? AND included = 1", (book_id,)
                    )
                }
                if (
                    attempt is None
                    or attempt["grade"] not in {"partly", "not_yet"}
                    or attempt["question_page"] not in included
                    or attempt["answer_page"] not in included
                    or page != attempt["answer_page"]
                    or quote != attempt["answer"]
                ):
                    raise ValueError("Book question note must match a current answer and its source page")
            lastrowid = connection.execute(
                """INSERT INTO annotations(book_id, page, kind, color, quote, rects_json,
                                           note_body, source, message_id, quiz_attempt_id,
                                           book_question_attempt_id, page_revision)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    book_id,
                    page,
                    kind,
                    color,
                    quote,
                    _json(boxes),
                    note_body,
                    source,
                    message_id,
                    quiz_attempt_id,
                    book_question_attempt_id,
                    int(book["page_revision"]),
                ),
            ).lastrowid
            assert lastrowid is not None
            annotation_id = int(lastrowid)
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
                "SELECT kind FROM annotations WHERE book_id = ? AND id = ?",
                (book_id, annotation_id),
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

    def delete_annotation(self, book_id: str, annotation_id: int) -> None:
        with self.connection() as connection:
            cursor = connection.execute(
                "DELETE FROM annotations WHERE book_id = ? AND id = ?", (book_id, annotation_id)
            )
            if cursor.rowcount != 1:
                raise KeyError((book_id, annotation_id))
