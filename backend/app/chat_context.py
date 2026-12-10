"""Selected-page context assembly and citable documents."""

from __future__ import annotations

from collections.abc import Sequence
import json
from typing import Any

from .chat_types import (
    ChatRoute,
    _PAGE_TAG,
    _logical_chapter_groups,
    _logical_chapter_summary,
    _overview,
    _same_text_layer,
    selected_chapter_pages,
)
from .citations import CitableDocument, book_document, retrieved_document
from .retrieval import hybrid_search


class ChatContextMixin:
    db: Any
    embedder: Any
    top_k: int
    max_context_chars: int

    def _chunk_snippets(
        self,
        book_id: str,
        question: str,
        *,
        included_pages: set[int],
        chapter_idx: int | None,
    ) -> list[tuple[str, frozenset[int]]]:
        part_indices = (
            {
                int(part["idx"])
                for part in _logical_chapter_groups(self.db.list_chapters(book_id)).get(chapter_idx, [])
            }
            if chapter_idx is not None
            else set()
        )
        if chapter_idx is not None and not part_indices:
            return []
        with self.db.connection() as connection:
            count = int(
                connection.execute("SELECT COUNT(*) FROM chunks WHERE book_id = ?", (book_id,)).fetchone()[0]
            )
            if count == 0:
                return []
            hits = hybrid_search(
                connection,
                book_id,
                question,
                current_chapter_idx=min(part_indices) if part_indices else None,
                k=min(count, max(80, self.top_k * 8)),
                candidate_limit=min(count, max(80, self.top_k * 8)),
                embedder=self.embedder,
            )
        snippets: list[tuple[str, frozenset[int]]] = []
        for hit in hits:
            if chapter_idx is not None and hit.chapter_idx not in part_indices:
                continue
            if not set(range(hit.page_start, hit.page_end + 1)).issubset(included_pages):
                continue
            tagged = {int(page) for page in _PAGE_TAG.findall(hit.text)}
            span = set(range(hit.page_start, hit.page_end + 1))
            if not tagged or not tagged.issubset(span & included_pages):
                continue
            snippets.append((hit.text, frozenset(tagged)))
            if len(snippets) >= self.top_k:
                break
        return snippets

    def _context_sections(
        self,
        book_id: str,
        question: str,
        route: ChatRoute,
        current_page: int,
        *,
        selection: str | None = None,
        selection_page: int | None = None,
    ) -> tuple[dict[str, str], frozenset[int]]:
        book = self.db.get_book(book_id)
        if book is None:
            raise KeyError(book_id)
        pages = self.db.list_pages(book_id)
        included = {int(page["page"]) for page in pages if page["included"]}
        by_page = {int(page["page"]): page for page in pages}
        chapters = self.db.list_chapters(book_id)
        chapter_groups = _logical_chapter_groups(chapters)
        snippets: list[tuple[str, str, frozenset[int]]] = []

        if route.scope == "selection":
            anchor = selection_page if selection_page is not None else current_page
            if anchor not in included:
                return {}, frozenset()
            anchor_text = str(by_page[anchor].get("markdown") or "")
            if selection and selection.strip() and _same_text_layer(selection, anchor_text):
                snippets.append(
                    (
                        "excerpts",
                        f"Selected text [p.{anchor}]: {selection.strip()[:6000]}",
                        frozenset({anchor}),
                    )
                )
            for page_number in range(anchor - 1, anchor + 2):
                if page_number not in included:
                    continue
                markdown = str(by_page[page_number].get("markdown") or "").strip()
                if markdown:
                    snippets.append(
                        ("excerpts", f"[p.{page_number}]\n{markdown[:10000]}", frozenset({page_number}))
                    )
        elif route.scope == "chapter":
            group = chapter_groups.get(route.chapter_idx) if route.chapter_idx is not None else None
            if group is None:
                return {}, frozenset()
            summary = _logical_chapter_summary(group, included)
            if summary:
                snippets.append(
                    ("chapters", summary, frozenset(int(page) for page in _PAGE_TAG.findall(summary)))
                )
            snippets.extend(
                ("excerpts", text, source_pages)
                for text, source_pages in self._chunk_snippets(
                    book_id, question, included_pages=included, chapter_idx=route.chapter_idx
                )
            )
        else:
            overview = _overview(book, included)
            if overview:
                snippets.append(
                    ("overview", overview, frozenset(int(page) for page in _PAGE_TAG.findall(overview)))
                )
            for group in chapter_groups.values():
                summary = _logical_chapter_summary(group, included)
                if summary:
                    snippets.append(
                        ("chapters", summary, frozenset(int(page) for page in _PAGE_TAG.findall(summary)))
                    )
            snippets.extend(
                ("excerpts", text, source_pages)
                for text, source_pages in self._chunk_snippets(
                    book_id, question, included_pages=included, chapter_idx=None
                )
            )

        sections: dict[str, list[str]] = {"overview": [], "chapters": [], "excerpts": [], "notes": []}
        allowed: set[int] = set()
        remaining = self.max_context_chars
        for category, snippet, source_pages in snippets:
            if remaining <= 0:
                break
            piece = snippet[:remaining]
            sections[category].append(piece)
            allowed.update({int(page) for page in _PAGE_TAG.findall(piece)} & source_pages & included)
            remaining -= len(piece) + 2
        # Personal notes may guide the answer, but their page is never added to
        # allowed_pages. Only pages supplied by book text or validated study
        # claims above can become citation sources.
        for annotation in self.db.list_annotations(book_id):
            if int(annotation["page"]) not in allowed:
                continue
            if annotation["source"] == "chat_answer":
                if int(annotation.get("page_revision", 0)) != int(book["page_revision"]):
                    continue
                message = self.db.get_message(int(annotation["message_id"]))
                if message is None or message["book_id"] != book_id:
                    continue
                if int(message["page_revision"]) != int(book["page_revision"]):
                    continue
                try:
                    citations = json.loads(message["citations_json"])
                except (TypeError, ValueError):
                    continue
                cited_pages = {
                    int(item["page"])
                    for item in citations
                    if isinstance(item, dict)
                    and isinstance(item.get("page"), int)
                    and not isinstance(item["page"], bool)
                }
                if not cited_pages or not cited_pages.issubset(allowed):
                    continue
            note = _PAGE_TAG.sub(
                lambda match: f"(page {match.group(1)} mentioned in a user note)",
                str(annotation["note_body"]).strip()[:4000],
            )
            if not note:
                continue
            piece = (
                f"User note (not book text), page {annotation['page']}:\n"
                f"{json.dumps(note, ensure_ascii=False)}"
            )
            if len(piece) + 2 > remaining:
                continue
            sections["notes"].append(piece)
            remaining -= len(piece) + 2
        return {name: "\n\n".join(pieces) for name, pieces in sections.items() if pieces}, frozenset(allowed)

    def build_context(
        self,
        book_id: str,
        question: str,
        route: ChatRoute,
        current_page: int,
        *,
        selection: str | None = None,
        selection_page: int | None = None,
    ) -> tuple[str, frozenset[int]]:
        sections, allowed = self._context_sections(
            book_id,
            question,
            route,
            current_page,
            selection=selection,
            selection_page=selection_page,
        )
        return "\n\n".join(sections.values()), allowed

    def _citable_document(
        self,
        book_id: str,
        question: str,
        route: ChatRoute,
        current_page: int,
        *,
        selection: str | None,
        selection_page: int | None,
        book_scope: bool,
        selected_chapters: Sequence[int] = (),
    ) -> CitableDocument | None:
        rows = self.db.list_pages(book_id)
        included = {int(row["page"]) for row in rows if row["included"]}
        if book_scope:
            if selected_chapters:
                rows = selected_chapter_pages(self.db.list_chapters(book_id), rows, selected_chapters)
            return book_document(rows, cache=not selected_chapters)
        chunks: list[str] = []
        if route.scope == "selection":
            anchor = selection_page or current_page
            page = next((row for row in rows if int(row["page"]) == anchor and row["included"]), None)
            if page:
                markdown = str(page.get("markdown") or "")
                if selection and _same_text_layer(selection, markdown):
                    chunks.append(f"[p.{anchor}] {selection.strip()[:6000]}")
                if markdown.strip():
                    chunks.append(f"[p.{anchor}] {markdown[:10000]}")
        chunks.extend(
            text
            for text, _ in self._chunk_snippets(
                book_id,
                question,
                included_pages=included,
                chapter_idx=route.chapter_idx if route.scope == "chapter" else None,
            )
        )
        if route.scope == "chapter" and not chunks:
            group = (
                _logical_chapter_groups(self.db.list_chapters(book_id)).get(route.chapter_idx)
                if route.chapter_idx is not None
                else None
            )
            if group:
                chapter_pages = [
                    row
                    for row in rows
                    if row["included"]
                    and any(
                        int(part["page_start"]) <= int(row["page"]) <= int(part["page_end"]) for part in group
                    )
                ]
                chapter_pages.sort(key=lambda row: (int(row["page"]) != current_page, int(row["page"])))
                chunks.extend(
                    f"[p.{row['page']}] {str(row['markdown'])[:10000]}"
                    for row in chapter_pages[: self.top_k]
                    if str(row.get("markdown") or "").strip()
                )
        return retrieved_document(chunks, included)
