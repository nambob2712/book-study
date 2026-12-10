"""Claude chapter selection and cited chat preparation."""

from __future__ import annotations

import json
import re
from typing import Any

from .chat_types import (
    PROMPTS,
    SELECT_PROMPT_TOKEN_LIMIT,
    UNSUPPORTED_ANSWER,
    ChatRoute,
    PreparedChat,
    _ChapterSelectionJSON,
    _load_json,
    _logical_chapter_groups,
    _logical_chapter_summary,
    _valid_claim,
    format_recent_turns,
    logger,
)
from .providers import SpendCapExceeded


class ChatClaudeMixin:
    db: Any
    provider: Any
    _context_sections: Any
    _citable_document: Any

    async def _select_chapters(self, book_id: str, question: str, model_id: str) -> tuple[int, ...]:
        chapters = self.db.list_chapters(book_id)
        included = {int(row["page"]) for row in self.db.list_pages(book_id, included_only=True)}
        candidates: list[dict[str, Any]] = []
        for chapter_idx, group in _logical_chapter_groups(chapters).items():
            chapter_pages = {
                page
                for chapter in group
                for page in included
                if int(chapter["page_start"]) <= page <= int(chapter["page_end"])
            }
            saved = _load_json(group[0].get("summary_json"))
            metadata = saved.get("_study")
            merged = metadata.get("merged") if isinstance(metadata, dict) else None
            summary = (
                (merged.get("summary") if isinstance(merged, dict) else None)
                if len(group) > 1
                else saved.get("summary")
            )
            claim = _valid_claim(summary, chapter_pages)
            if claim:
                candidates.append(
                    {
                        "idx": chapter_idx,
                        "title": re.sub(r"\s*·\s*Part\s+\d+$", "", str(group[0]["title"])),
                        "summary": claim[:1200],
                    }
                )
        if not candidates:
            raise ValueError("No chapters have usable summaries")
        result = await self.provider.complete(
            model_id,
            "chat_chapter_select",
            [
                {
                    "role": "system",
                    "content": (PROMPTS / "chapter-select-v1.txt").read_text(encoding="utf-8"),
                },
                {
                    "role": "user",
                    "content": "INPUT JSON:\n"
                    + json.dumps({"question": question, "chapters": candidates}, ensure_ascii=False),
                },
            ],
            book_id=book_id,
            response_model=_ChapterSelectionJSON,
            max_output_tokens=256,
        )
        known = {candidate["idx"] for candidate in candidates}
        indices = tuple(dict.fromkeys(idx for idx in result.parsed.chapter_indices if idx in known))[:5]
        if not indices:
            raise ValueError("Selector returned no known chapters")
        return indices

    async def _prepare_claude(
        self,
        book_id: str,
        question: str,
        model_id: str,
        current_page: int,
        route: ChatRoute,
        *,
        selection: str | None,
        selection_page: int | None,
        exclude_message_id: int | None,
        task: str,
    ) -> PreparedChat:
        book = self.db.get_book(book_id)
        if book is None:
            raise KeyError(book_id)
        sections, _ = self._context_sections(
            book_id,
            question,
            route,
            current_page,
            selection=selection,
            selection_page=selection_page,
        )
        full_sections = dict(sections)
        selected_chapters: tuple[int, ...] = ()
        selection_status: str | None = None
        select_mode = (
            route.scope == "book"
            and self.provider.settings is not None
            and (self.provider.settings.book_branch_mode == "select")
        )
        if select_mode:
            try:
                selected_chapters = await self._select_chapters(book_id, question, model_id)
                source = self._citable_document(
                    book_id,
                    question,
                    route,
                    current_page,
                    selection=selection,
                    selection_page=selection_page,
                    book_scope=True,
                    selected_chapters=selected_chapters,
                )
                if source is None:
                    raise ValueError("Selected chapters had no citable text")
                selection_status = "selected"
                logger.info("Selected chapters for book %s: %s", book_id, list(selected_chapters))
            except SpendCapExceeded:
                raise
            except Exception as exc:
                logger.warning(
                    "Chapter selection failed for book %s (%s); checking whole-book fallback",
                    book_id,
                    type(exc).__name__,
                )
                selected_chapters = ()
                selection_status = "fallback_whole"
                source = self._citable_document(
                    book_id,
                    question,
                    route,
                    current_page,
                    selection=selection,
                    selection_page=selection_page,
                    book_scope=True,
                )
        else:
            source = self._citable_document(
                book_id,
                question,
                route,
                current_page,
                selection=selection,
                selection_page=selection_page,
                book_scope=route.scope == "book",
            )
        branch = "book" if route.scope == "book" else "retrieved"
        label = {"selection": "Selection", "chapter": "Chapter", "book": "Whole book"}[route.scope]
        if selected_chapters:
            label = f"Selected chapters: {', '.join(map(str, selected_chapters))}"
            included = {int(row["page"]) for row in self.db.list_pages(book_id, included_only=True)}
            groups = _logical_chapter_groups(self.db.list_chapters(book_id))
            selected_summaries = [
                _logical_chapter_summary(groups[idx], included) for idx in selected_chapters if idx in groups
            ]
            sections["chapters"] = "\n\n".join(summary for summary in selected_summaries if summary)
        elif selection_status == "fallback_whole":
            label += " (chapter selection failed)"
        if source is None:
            return PreparedChat(
                route.scope,
                route.chapter_idx,
                label,
                "",
                frozenset(),
                (),
                True,
                selected_chapters=selected_chapters,
                selection_status=selection_status,
            )
        revision = int(book["page_revision"])
        history = format_recent_turns(
            [
                message
                for message in self.db.list_messages(book_id)
                if int(message.get("page_revision", 0)) == revision
            ],
            exclude_message_id=exclude_message_id,
        )

        def messages_for(label_text: str) -> tuple[dict[str, str], ...]:
            prepared_messages: list[dict[str, str]] = [
                {"role": "system", "content": (PROMPTS / "chat-claude-v2.txt").read_text(encoding="utf-8")},
            ]
            for key, heading in (
                ("overview", "BOOK OVERVIEW"),
                ("chapters", "CHAPTER SUMMARIES"),
                ("notes", "USER NOTES"),
            ):
                if sections.get(key):
                    prepared_messages.append(
                        {"role": "system", "content": f"{heading} (not citable):\n{sections[key]}"}
                    )
            prepared_messages.extend(history)
            prepared_messages.append(
                {
                    "role": "user",
                    "content": f"Scope: {label_text}\n"
                    f"If unsupported, reply exactly: {UNSUPPORTED_ANSWER}\n\n"
                    f"READER QUESTION:\n{question}",
                }
            )
            return tuple(prepared_messages)

        messages = messages_for(label)
        estimate: float | None = None
        cache_status: str | None = None
        prompt_tokens: int | None = None
        if branch == "book":
            try:
                count = await self.provider.count_tokens(model_id, messages, source.document)
            except SpendCapExceeded:
                raise
            except Exception as exc:
                logger.warning(
                    "Book token count failed for book %s (%s); using retrieval", book_id, type(exc).__name__
                )
                count = None
            settings = getattr(self.provider, "settings", None)
            guard = settings.book_context_max_tokens if settings else 800_000
            fallback_guard = settings.book_fallback_whole_max_tokens if settings else 150_000
            over_select_cap = bool(
                selected_chapters and count is not None and count >= SELECT_PROMPT_TOKEN_LIMIT
            )
            over_fallback_cap = bool(
                selection_status == "fallback_whole" and count is not None and count > fallback_guard
            )
            if count is None or count > guard or over_select_cap or over_fallback_cap:
                source = self._citable_document(
                    book_id,
                    question,
                    route,
                    current_page,
                    selection=selection,
                    selection_page=selection_page,
                    book_scope=False,
                )
                branch = "retrieved"
                if selection_status in {"selected", "fallback_whole"}:
                    selection_status = "fallback_retrieved"
                    sections = full_sections
                    label = "Whole book"
                    logger.info("Book selection path using retrieval for book %s", book_id)
                label += " (retrieved pages only)"
                messages = messages_for(label)
            else:
                prompt_tokens = count
                amount, cache_status = self.provider.book_cost_estimate(
                    model_id,
                    messages,
                    source.document,
                    count,
                    self.provider.settings.chat_max_output_tokens if self.provider.settings else 1200,
                    task,
                )
                estimate = float(amount)
        if source is None:
            return PreparedChat(
                route.scope,
                route.chapter_idx,
                label,
                "",
                frozenset(),
                (),
                True,
                selected_chapters=selected_chapters,
                selection_status=selection_status,
            )
        allowed = (
            frozenset(source.block_pages)
            if source.kind == "retrieved"
            else frozenset(page for _, page in source.page_starts)
        )
        return PreparedChat(
            route.scope,
            route.chapter_idx,
            label,
            "\n\n".join(sections.values()),
            allowed,
            messages,
            False,
            source,
            branch,
            estimate,
            cache_status,
            tuple(dict.fromkeys(source.block_pages))[:5] if source.kind == "retrieved" else (),
            selected_chapters,
            selection_status,
            prompt_tokens,
        )
