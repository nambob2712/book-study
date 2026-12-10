"""SQLite queries for books, pages, chapters, chunks, and glossary."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import re
from typing import Any

from .db_base import _DatabaseBase, _json


class BookStoreMixin(_DatabaseBase):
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
            "title",
            "page_range",
            "status",
            "last_page",
            "chat_model",
            "ingest_model",
            "overview_json",
            "chapter_method",
            "error",
            "opened_at",
            "page_revision",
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

    def replace_pages(self, book_id: str, pages: Iterable[Mapping[str, Any]]) -> None:
        rows = list(pages)
        with self.connection() as connection:
            connection.execute("DELETE FROM pages WHERE book_id = ?", (book_id,))
            connection.executemany(
                """INSERT INTO pages(
                       book_id, page, label, label_uncertain, markdown, included, exclusion_reason
                   ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        book_id,
                        row["page"],
                        row.get("label"),
                        int(row.get("label_uncertain", False)),
                        row.get("markdown", ""),
                        int(row.get("included", True)),
                        row.get("exclusion_reason"),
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
        self,
        book_id: str,
        pages: Iterable[Mapping[str, Any]],
        chapters: Iterable[Mapping[str, Any]],
        *,
        ingest_model: str,
        chapter_method: str,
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
            old_boundaries = [
                tuple(row)
                for row in connection.execute(
                    "SELECT idx, page_start, page_end FROM chapters WHERE book_id = ? ORDER BY idx",
                    (book_id,),
                )
            ]
            connection.execute("DELETE FROM chunks WHERE book_id = ?", (book_id,))
            connection.execute("DELETE FROM glossary WHERE book_id = ?", (book_id,))
            connection.execute("DELETE FROM pages WHERE book_id = ?", (book_id,))
            connection.executemany(
                """INSERT INTO pages(
                       book_id, page, label, label_uncertain, markdown, included, exclusion_reason
                   ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        book_id,
                        row["page"],
                        row.get("label"),
                        int(row.get("label_uncertain", False)),
                        row.get("markdown", ""),
                        int(row.get("included", True)),
                        row.get("exclusion_reason"),
                    )
                    for row in page_rows
                ],
            )
            if old_boundaries == new_boundaries:
                connection.execute(
                    "UPDATE chapters SET status = 'pending', summary_json = NULL, error = NULL "
                    "WHERE book_id = ?",
                    (book_id,),
                )
            else:
                connection.execute("DELETE FROM chapters WHERE book_id = ?", (book_id,))
                connection.executemany(
                    """INSERT INTO chapters(book_id, idx, title, page_start, page_end,
                                            status, method, parent_idx, part, parts)
                       VALUES (?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?)""",
                    [
                        (
                            book_id,
                            row["idx"],
                            row["title"],
                            row["page_start"],
                            row["page_end"],
                            row.get("method"),
                            row.get("parent_idx"),
                            row.get("part", 1),
                            row.get("parts", 1),
                        )
                        for row in chapter_rows
                    ],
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
                        book_id,
                        row["idx"],
                        row["title"],
                        row["page_start"],
                        row["page_end"],
                        row.get("summary_json"),
                        row.get("status", "pending"),
                        row.get("method"),
                        row.get("parent_idx"),
                        row.get("part", 1),
                        row.get("parts", 1),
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

    def update_chapter(self, book_id: str, idx: int, **fields: Any) -> None:
        allowed = {
            "title",
            "page_start",
            "page_end",
            "summary_json",
            "status",
            "method",
            "parent_idx",
            "part",
            "parts",
            "error",
        }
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
                        book_id,
                        row["chapter_idx"],
                        row["page_start"],
                        row["page_end"],
                        row["text"],
                        row.get("embedding"),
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
                    (
                        book_id,
                        row["term"],
                        row.get("definition"),
                        row.get("page"),
                        _json(row.get("also_pages", [])),
                    )
                    for row in rows
                ],
            )

    def list_glossary(self, book_id: str) -> list[dict[str, Any]]:
        with self.connection() as connection:
            return self._rows(
                connection.execute("SELECT * FROM glossary WHERE book_id = ? ORDER BY term", (book_id,))
            )
