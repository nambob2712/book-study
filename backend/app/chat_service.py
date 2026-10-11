"""Book chat service composing routing and context behavior."""

from __future__ import annotations

from .chat_types import *
from .chat_routing import ChatRoutingMixin
from .chat_context import ChatContextMixin
from .chat_claude import ChatClaudeMixin


class ChatService(ChatRoutingMixin, ChatContextMixin, ChatClaudeMixin):
    def __init__(
        self,
        db: Database,
        provider: LLMProvider,
        *,
        embedder: Any | None = None,
        top_k: int = 5,
        max_context_chars: int = 120_000,
        language_override: str | None = None,
    ) -> None:
        if top_k < 1 or max_context_chars < 1000:
            raise ValueError("top_k and max_context_chars must be positive")
        self.db = db
        self.provider = provider
        self.embedder = embedder
        self.top_k = top_k
        self.max_context_chars = max_context_chars
        self.language_override = language_override

    def study_map_answer(self, book_id: str, action: str, current_page: int) -> tuple[str, list[dict[str, Any]]] | None:
        """Return a validated saved claim without making a provider call."""
        book = self.db.get_book(book_id)
        if book is None:
            raise KeyError(book_id)
        included = {int(item["page"]) for item in self.db.list_pages(book_id, included_only=True)}
        saved_language = "en"  # Pre-language study maps were written in English.
        if action == "study_map_problem":
            saved_language = _saved_study_language(book.get("overview_json"))
            content = _overview(book, included)
        elif action == "study_map_chapter":
            chapters = self.db.list_chapters(book_id)
            groups: dict[int, list[dict[str, Any]]] = {}
            for row in chapters:
                groups.setdefault(int(row.get("parent_idx") or row["idx"]), []).append(row)
            content = None
            for group in groups.values():
                first, last = group[0], group[-1]
                if not int(first["page_start"]) <= current_page <= int(last["page_end"]):
                    continue
                if any(part["status"] != "ready" for part in group):
                    break
                saved_language = _saved_study_language(first.get("summary_json"))
                if len(group) > 1:
                    meta = _load_json(first.get("summary_json")).get("_study")
                    merged = meta.get("merged") if isinstance(meta, dict) else None
                    if not isinstance(merged, dict):
                        break
                    chapter = {**first, "page_end": last["page_end"],
                               "title": re.sub(r"\s*·\s*Part\s+\d+$", "", str(first["title"])),
                               "summary_json": merged}
                else:
                    chapter = first
                content = _chapter_summary(chapter, included)
                break
        else:
            return None
        if not content:
            return None
        if saved_language != (self.language_override or self.db.get_setting("app_language") or "vi"):
            raise StudyMapLanguageMismatch("The saved study map uses another language. Reprocess it before using a quick answer.")
        citations = validate_citations(content, included)
        return (content, citations) if citations and all(item["verified"] for item in citations) else None

    async def prepare(
        self,
        book_id: str,
        question: str,
        model_id: str,
        current_page: int,
        *,
        selection: str | None = None,
        selection_page: int | None = None,
        chip: str | None = None,
        exclude_message_id: int | None = None,
        route: ChatRoute | None = None,
        task: str = "chat_answer",
    ) -> PreparedChat:
        route = route or await self.route(
            book_id, question, model_id, current_page,
            selection=selection, selection_page=selection_page, chip=chip,
        )
        if model_id == "claude-haiku-5-5":
            return await self._prepare_claude(
                book_id, question, model_id, current_page, route,
                selection=selection, selection_page=selection_page,
                exclude_message_id=exclude_message_id, task=task,
            )
        sections, allowed_pages = self._context_sections(
            book_id, question, route, current_page,
            selection=selection, selection_page=selection_page,
        )
        context = "\n\n".join(sections.values())
        language = self.language_override or self.db.get_setting("app_language") or "vi"
        if route.scope == "selection":
            label = {"vi": "Đoạn đã chọn"}.get(language, "Selection")
        elif route.scope == "chapter":
            label = {"vi": f"Chương {route.chapter_idx}"}.get(
                language, f"Chapter {route.chapter_idx}")
        else:
            label = {"vi": "Toàn bộ sách"}.get(language, "Whole book")
        if not context.strip() or not allowed_pages:
            return PreparedChat(route.scope, route.chapter_idx, label, "", frozenset(), (), True)
        book = self.db.get_book(book_id)
        if book is None:
            raise KeyError(book_id)
        current_revision = int(book["page_revision"])
        history = format_recent_turns(
            [message for message in self.db.list_messages(book_id)
             if int(message.get("page_revision", 0)) == current_revision],
            exclude_message_id=exclude_message_id,
        )
        user_prompt = (
            f"Scope: {label}\n"
            f"Allowed physical pages: {', '.join(str(page) for page in sorted(allowed_pages))}\n\n"
            "User notes are not book text; never cite them.\n\n"
            f"READER QUESTION:\n{question}"
        )
        if language == "vi":
            answer_language = "Vietnamese"
            prompt_text = (PROMPTS / "chat-localized-v1.txt").read_text(encoding="utf-8")
            prompt_text = prompt_text.replace("{{ANSWER_LANGUAGE}}", answer_language).replace(
                "{{UNSUPPORTED_ANSWER}}", unsupported_answer(language))
        else:
            prompt_text = (PROMPTS / CHAT_PROMPT).read_text(encoding="utf-8")
        messages_list = [{"role": "system", "content": prompt_text}]
        # Summaries carry the pages their own claims came from, so citing them
        # spreads an answer across pages the model never read. Excerpts are
        # the primary evidence; summaries orient the answer.
        labels = (
            ("overview", "BOOK OVERVIEW (study note; cite only when no excerpt supports the sentence)"),
            ("chapters", "CHAPTER SUMMARIES (study notes; cite only when no excerpt supports the sentence)"),
            ("excerpts", "BOOK EXCERPTS (the book's own text; preferred citation source)"),
            ("notes", "USER NOTES (not book text; never cite)"),
        )
        for key, heading in labels:
            if key in sections:
                messages_list.append({"role": "system", "content": f"{heading}:\n{sections[key]}"})
        messages_list.extend(history)
        messages_list.append({"role": "user", "content": user_prompt})
        messages = tuple(messages_list)
        return PreparedChat(
            route.scope, route.chapter_idx, label, context,
            allowed_pages, messages, False,
            retrieval_pages=tuple(dict.fromkeys(int(page) for page in _PAGE_TAG.findall(
                sections.get("excerpts", ""))))[:5],
        )

    @staticmethod
    def citations_for_answer(answer: str, prepared: PreparedChat) -> list[dict[str, Any]]:
        if prepared.document is not None:
            return []
        return validate_citations(answer, prepared.allowed_pages)

    @staticmethod
    def citation_from_delta(raw: Mapping[str, Any], prepared: PreparedChat) -> dict[str, Any] | None:
        if prepared.document is None:
            return None
        citation = citation_to_page(raw, prepared.document)
        return citation if citation and set(citation["pages"]).issubset(prepared.allowed_pages) else None
