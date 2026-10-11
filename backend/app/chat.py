"""Question routing and page-bounded chat context for one book at a time."""

from __future__ import annotations

from dataclasses import dataclass
import json
import logging
from pathlib import Path
import re
from typing import Any, Literal, Mapping, Sequence

from pydantic import BaseModel

from .db import Database
from .citations import CitableDocument, book_document, citation_to_page, retrieved_document
from .providers import LLMProvider, OutputTruncated, SpendCapExceeded
from .retrieval import hybrid_search
from .study_map import validate_citations


PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
logger = logging.getLogger(__name__)
UNSUPPORTED_ANSWER = "The book does not appear to cover this question."
UNSUPPORTED_ANSWER_VI = "Cuốn sách không có thông tin để trả lời câu hỏi này."
CHAT_PROMPT = "chat-v2.txt"
SELECT_PROMPT_TOKEN_LIMIT = 98_000  # Count API estimates can differ slightly from billed usage.
_PAGE_TAG = re.compile(r"\[p\.(\d+)\]", re.I)
_CHAPTER_NUMBER = re.compile(r"\bchapter\s+(\d+)\b", re.I)
_THIS_CHAPTER = re.compile(r"\bthis\s+chapter\b", re.I)
_BOOK_RULE = re.compile(r"\b(?:the\s+book|overall|the\s+author(?:'|’)?s\s+main\s+argument)\b", re.I)
_THIS_PAGE = re.compile(r"\bthis\s+page\b", re.I)
_NUMBERED_HEADING = re.compile(r"\bchapter\s+(\d+)\b", re.I)
_NUMBERED_TITLE = re.compile(r"^\s*(\d+)\s*(?:[.:-]\s*|\s+)(?=\S)")
_VI_CHAPTER = re.compile(r"\bchương\s+(\d+)\b", re.I)
_VI_THIS_CHAPTER = re.compile(r"\b(?:chương|mục)\s+này\b", re.I)
_VI_BOOK = re.compile(r"\b(?:cuốn sách|toàn bộ sách|cả sách|nhìn chung|tác giả|vấn đề cốt lõi)\b", re.I)
_VI_THIS_PAGE = re.compile(r"\btrang này\b", re.I)
_VI_ASCII_WORDS = re.compile(r"\b(?:la gi|noi gi|cuon sach|chuong nay|trang nay|tom tat|giai thich|so sanh|tai sao|the nao)\b", re.I)


def unsupported_answer(language: str) -> str:
    return UNSUPPORTED_ANSWER_VI if language == "vi" else UNSUPPORTED_ANSWER


class StudyMapLanguageMismatch(ValueError):
    """A saved study-map claim uses a different language from new answers."""


class _RouteJSON(BaseModel):
    scope: Literal["selection", "chapter", "book"]
    chapter_idx: int | None = None
    search_query_en: str = ""


class _ChapterSelectionJSON(BaseModel):
    chapter_indices: list[int]


@dataclass(frozen=True)
class ChatRoute:
    scope: Literal["selection", "chapter", "book"]
    chapter_idx: int | None
    source: Literal["selection", "rule", "classifier", "fallback"]
    search_query_en: str = ""


@dataclass(frozen=True)
class PreparedChat:
    scope: Literal["selection", "chapter", "book"]
    chapter_idx: int | None
    scope_label: str
    context: str
    allowed_pages: frozenset[int]
    messages: tuple[dict[str, str], ...]
    unsupported: bool
    document: CitableDocument | None = None
    branch: str | None = None
    estimated_cost_usd: float | None = None
    cache_status: str | None = None
    retrieval_pages: tuple[int, ...] = ()
    selected_chapters: tuple[int, ...] = ()
    selection_status: str | None = None
    prompt_tokens: int | None = None


def _load_json(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _saved_study_language(value: Any) -> str:
    metadata = _load_json(value).get("_study")
    return str(metadata.get("language") or "en") if isinstance(metadata, dict) else "en"


def _same_text_layer(selection: str, markdown: str) -> bool:
    compact_selection = re.sub(r"\W+", "", selection.casefold(), flags=re.UNICODE)
    compact_page = re.sub(r"\W+", "", markdown.casefold(), flags=re.UNICODE)
    return bool(compact_selection) and compact_selection in compact_page


def _valid_claim(value: Any, included_pages: set[int]) -> str | None:
    if isinstance(value, str):
        text, supplied_citations = value.strip(), None
    elif isinstance(value, dict):
        text = str(value.get("text", "")).strip()
        supplied_citations = value.get("citations")
        if value.get("citation_status") == "unverified":
            return None
        if isinstance(supplied_citations, list) and any(
            isinstance(citation, dict) and citation.get("verified") is False
            for citation in supplied_citations
        ):
            return None
    else:
        return None
    if not text:
        return None
    checked = validate_citations(text, included_pages, supplied_citations)
    if not checked or not all(citation["verified"] for citation in checked):
        return None
    explicit = {int(page) for page in _PAGE_TAG.findall(text)}
    suffix = " ".join(f"[p.{citation['page']}]" for citation in checked if citation["page"] not in explicit)
    return f"{text} {suffix}".strip()


def _chapter_summary(chapter: Mapping[str, Any], included_pages: set[int]) -> str | None:
    summary = _load_json(chapter.get("summary_json"))
    chapter_pages = {
        page for page in included_pages
        if int(chapter["page_start"]) <= page <= int(chapter["page_end"])
    }
    lines: list[str] = []
    claim = _valid_claim(summary.get("summary"), chapter_pages)
    if claim:
        lines.append(f"Summary: {claim}")
    for point in summary.get("key_points", []):
        claim = _valid_claim(point, chapter_pages)
        if claim:
            lines.append(f"Key point: {claim}")
    if not lines:
        return None
    return f"Chapter {chapter['idx']}: {chapter['title']}\n" + "\n".join(lines)


def selected_chapter_pages(
    chapters: Sequence[Mapping[str, Any]], pages: Sequence[Mapping[str, Any]],
    indices: Sequence[int],
) -> list[Mapping[str, Any]]:
    """Map valid chapter indices to included physical pages, without duplicates."""
    if not 3 <= len(indices) <= 5 or len(set(indices)) != len(indices):
        raise ValueError("Select three to five distinct chapters")
    by_index = _logical_chapter_groups(chapters)
    if any(index not in by_index for index in indices):
        raise ValueError("Selected chapter is absent")
    selected: dict[int, Mapping[str, Any]] = {}
    for index in indices:
        in_chapter = [row for chapter in by_index[index] for row in pages if row.get("included")
                      and int(chapter["page_start"]) <= int(row["page"]) <= int(chapter["page_end"])]
        if not any(str(row.get("markdown") or "").strip() for row in in_chapter):
            raise ValueError("Selected chapter has no included text")
        selected.update((int(row["page"]), row) for row in in_chapter)
    return [selected[page] for page in sorted(selected)]


def _logical_chapter_groups(chapters: Sequence[Mapping[str, Any]]) -> dict[int, list[Mapping[str, Any]]]:
    groups: dict[int, list[Mapping[str, Any]]] = {}
    for chapter in chapters:
        groups.setdefault(int(chapter.get("parent_idx") or chapter["idx"]), []).append(chapter)
    return groups


def _logical_chapter_summary(group: Sequence[Mapping[str, Any]], included_pages: set[int]) -> str | None:
    first = group[0]
    if len(group) == 1:
        return _chapter_summary(first, included_pages)
    metadata = _load_json(first.get("summary_json")).get("_study")
    merged = metadata.get("merged") if isinstance(metadata, dict) else None
    if not isinstance(merged, dict):
        return None
    chapter = {**first, "idx": int(first.get("parent_idx") or first["idx"]),
               "title": re.sub(r"\s*·\s*Part\s+\d+$", "", str(first["title"])),
               "page_start": min(int(part["page_start"]) for part in group),
               "page_end": max(int(part["page_end"]) for part in group),
               "summary_json": merged}
    return _chapter_summary(chapter, included_pages)


def _overview(book: Mapping[str, Any], included_pages: set[int]) -> str | None:
    overview = _load_json(book.get("overview_json"))
    labels = {
        "topic": "Topic", "central_problem": "Central problem", "thesis": "Thesis",
    }
    lines: list[str] = []
    for key, label in labels.items():
        claim = _valid_claim(overview.get(key), included_pages)
        if claim:
            lines.append(f"{label}: {claim}")
    for idea in overview.get("key_ideas", []):
        claim = _valid_claim(idea, included_pages)
        if claim:
            lines.append(f"Key idea: {claim}")
    return "Book overview\n" + "\n".join(lines) if lines else None


def format_recent_turns(
    messages: Sequence[Mapping[str, Any]],
    *,
    exclude_message_id: int | None = None,
    max_turns: int = 6,
) -> list[dict[str, str]]:
    """Use up to six prior user/assistant exchanges; never feed partial answers."""
    if max_turns < 0:
        raise ValueError("max_turns must be non-negative")
    if max_turns == 0:
        return []
    eligible = [
        {"role": str(message["role"]), "content": str(message["content"])[:6000]}
        for message in messages
        if message.get("id") != exclude_message_id
        and message.get("status", "complete") == "complete"
        and message.get("role") in {"user", "assistant"}
        and str(message.get("content", "")).strip()
    ]
    return eligible[-2 * max_turns:]


class ChatService:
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

    async def route(
        self,
        book_id: str,
        question: str,
        model_id: str,
        current_page: int,
        *,
        selection: str | None = None,
        selection_page: int | None = None,
        chip: str | None = None,
    ) -> ChatRoute:
        chapters = self.db.list_chapters(book_id)
        chapter_groups = _logical_chapter_groups(chapters)
        prompt = f"{question} {chip or ''}".strip()
        rule: ChatRoute | None = ChatRoute("selection", None, "selection") if selection and selection.strip() else None
        if rule is None and (_THIS_PAGE.search(prompt) or _VI_THIS_PAGE.search(prompt) or
                             (chip or "").casefold() in {"explain_page", "explain this page"}):
            rule = ChatRoute("selection", None, "rule")
        explicit_chapter = _CHAPTER_NUMBER.search(prompt) or _VI_CHAPTER.search(prompt)
        if explicit_chapter and rule is None:
            number = int(explicit_chapter.group(1))
            pages = {int(page["page"]): str(page["markdown"])
                     for page in self.db.list_pages(book_id, included_only=True)}
            for logical_idx, group in chapter_groups.items():
                chapter = group[0]
                title_match = _NUMBERED_TITLE.search(str(chapter["title"]))
                if title_match and int(title_match.group(1)) == number:
                    rule = ChatRoute("chapter", logical_idx, "rule")
                    break
                heading = str(chapter["title"]) + "\n" + pages.get(int(chapter["page_start"]), "")[:500]
                heading = re.sub(r"[*_#]", "", heading)
                match = _NUMBERED_HEADING.search(heading)
                if match and int(match.group(1)) == number:
                    rule = ChatRoute("chapter", logical_idx, "rule")
                    break
            if rule is None:
                rule = (ChatRoute("chapter", number, "rule")
                        if number in chapter_groups
                        else ChatRoute("book", None, "fallback"))
        if rule is None and (_THIS_CHAPTER.search(prompt) or _VI_THIS_CHAPTER.search(prompt) or (chip or "").casefold() in {
            "summarize_chapter", "summarize this chapter",
        }):
            current = next(
                (logical_idx for logical_idx, group in chapter_groups.items()
                 if any(int(chapter["page_start"]) <= current_page <= int(chapter["page_end"])
                        for chapter in group)),
                None,
            )
            rule = ChatRoute("chapter", current, "rule")
        if rule is None and (_BOOK_RULE.search(prompt) or _VI_BOOK.search(prompt)):
            rule = ChatRoute("book", None, "rule")
        needs_english_query = ((self.language_override or self.db.get_setting("app_language") or "vi") == "vi"
                               or any(ord(char) > 127 for char in question)
                               or bool(_VI_ASCII_WORDS.search(question)))
        if rule and not needs_english_query:
            return rule

        routing_input = {
            "question": question,
            "current_page": current_page,
            "chapters": [
                {
                    "idx": logical_idx,
                    "title": re.sub(r"\s*·\s*Part\s+\d+$", "", str(group[0]["title"])),
                    "page_start": min(int(part["page_start"]) for part in group),
                    "page_end": max(int(part["page_end"]) for part in group),
                }
                for logical_idx, group in chapter_groups.items()
            ],
        }
        try:
            baseline = model_id == "gpt-6-luna" and not needs_english_query
            router_model = ("gpt-6-luna" if baseline else
                            "claude-haiku-5-5" if "claude-haiku-5-5" in self.provider.models
                            and self.provider.model_available("claude-haiku-5-5") else
                            "gpt-6-luna" if "gpt-6-luna" in self.provider.models else model_id)
            router_settings = getattr(self.provider, "settings", None)
            router_effort = ((router_settings.anthropic_effort_for("chat_router")
                              if router_model == "claude-haiku-5-5" else
                              router_settings.reasoning_effort_for("chat_router"))
                             if router_settings is not None else "none")
            # Reasoning tokens count toward the completion limit. A 64-token
            # JSON budget works for `none` but can be exhausted before the
            # classifier emits any JSON when a user selects higher effort.
            router_output_limit = (2048 if router_model == "claude-haiku-5-5" else
                                   512 if router_effort in {"high", "xhigh", "max"}
                                   else 256 if router_effort in {"low", "medium"} else 64)
            result = await self.provider.complete(
                router_model, "chat_router_v5" if baseline else "chat_router", [
                    {"role": "system", "content": (PROMPTS / ("router-v1.txt" if baseline else "router-v2.txt")).read_text(encoding="utf-8")},
                    {"role": "user", "content": json.dumps(routing_input, ensure_ascii=False)},
                ],
                book_id=book_id, response_model=_RouteJSON,
                max_output_tokens=router_output_limit,
            )
            classified = result.parsed
            search_query = classified.search_query_en.strip()
            if rule:
                return ChatRoute(rule.scope, rule.chapter_idx, rule.source, search_query)
            if classified.scope == "chapter":
                if classified.chapter_idx not in chapter_groups:
                    return ChatRoute("book", None, "fallback", search_query)
                return ChatRoute("chapter", classified.chapter_idx, "classifier", search_query)
            if classified.scope == "selection" and selection_page is not None:
                return ChatRoute("selection", None, "classifier", search_query)
            if classified.scope == "book":
                return ChatRoute("book", None, "classifier", search_query)
        except OutputTruncated:
            raise  # A truncated classifier cannot authorize a whole-book request.
        except SpendCapExceeded:
            raise
        except Exception:
            pass  # An unavailable or invalid classifier must not block the reader.
        return rule or ChatRoute("book", None, "fallback")

    def _chunk_snippets(
        self,
        book_id: str,
        question: str,
        *,
        included_pages: set[int],
        chapter_idx: int | None,
    ) -> list[tuple[str, frozenset[int]]]:
        part_indices = ({int(part["idx"]) for part in _logical_chapter_groups(
            self.db.list_chapters(book_id)).get(chapter_idx, [])} if chapter_idx is not None else set())
        if chapter_idx is not None and not part_indices:
            return []
        with self.db.connection() as connection:
            count = int(connection.execute(
                "SELECT COUNT(*) FROM chunks WHERE book_id = ?", (book_id,)
            ).fetchone()[0])
            if count == 0:
                return []
            hits = hybrid_search(
                connection, book_id, question,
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
                snippets.append((
                    "excerpts",
                    f"Selected text [p.{anchor}]: {selection.strip()[:6000]}",
                    frozenset({anchor}),
                ))
            for page_number in range(anchor - 1, anchor + 2):
                if page_number not in included:
                    continue
                markdown = str(by_page[page_number].get("markdown") or "").strip()
                if markdown:
                    snippets.append(("excerpts", f"[p.{page_number}]\n{markdown[:10000]}",
                                     frozenset({page_number})))
        elif route.scope == "chapter":
            group = chapter_groups.get(route.chapter_idx)
            if group is None:
                return {}, frozenset()
            summary = _logical_chapter_summary(group, included)
            if summary:
                snippets.append(("chapters", summary,
                                 frozenset(int(page) for page in _PAGE_TAG.findall(summary))))
            snippets.extend(("excerpts", text, source_pages) for text, source_pages in
                            self._chunk_snippets(book_id, route.search_query_en or question, included_pages=included,
                                                 chapter_idx=route.chapter_idx))
        else:
            overview = _overview(book, included)
            if overview:
                snippets.append(("overview", overview,
                                 frozenset(int(page) for page in _PAGE_TAG.findall(overview))))
            for group in chapter_groups.values():
                summary = _logical_chapter_summary(group, included)
                if summary:
                    snippets.append(("chapters", summary,
                                     frozenset(int(page) for page in _PAGE_TAG.findall(summary))))
            snippets.extend(("excerpts", text, source_pages) for text, source_pages in
                            self._chunk_snippets(book_id, route.search_query_en or question, included_pages=included,
                                                 chapter_idx=None))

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
                    int(item["page"]) for item in citations
                    if isinstance(item, dict) and isinstance(item.get("page"), int)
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
            piece = (f"User note (not book text), page {annotation['page']}:\n"
                     f"{json.dumps(note, ensure_ascii=False)}")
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
            book_id, question, route, current_page,
            selection=selection, selection_page=selection_page,
        )
        return "\n\n".join(sections.values()), allowed

    def _citable_document(
        self, book_id: str, question: str, route: ChatRoute, current_page: int,
        *, selection: str | None, selection_page: int | None,
        book_scope: bool, selected_chapters: Sequence[int] = (),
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
        chunks.extend(text for text, _ in self._chunk_snippets(
            book_id, route.search_query_en or question, included_pages=included,
            chapter_idx=route.chapter_idx if route.scope == "chapter" else None,
        ))
        if route.scope == "chapter" and not chunks:
            group = _logical_chapter_groups(self.db.list_chapters(book_id)).get(route.chapter_idx)
            if group:
                chapter_pages = [row for row in rows if row["included"] and
                                 any(int(part["page_start"]) <= int(row["page"]) <= int(part["page_end"])
                                     for part in group)]
                chapter_pages.sort(key=lambda row: (int(row["page"]) != current_page, int(row["page"])))
                chunks.extend(f"[p.{row['page']}] {str(row['markdown'])[:10000]}"
                              for row in chapter_pages[:self.top_k] if str(row.get("markdown") or "").strip())
        return retrieved_document(chunks, included)

    async def _select_chapters(self, book_id: str, question: str, model_id: str) -> tuple[int, ...]:
        chapters = self.db.list_chapters(book_id)
        included = {int(row["page"]) for row in self.db.list_pages(book_id, included_only=True)}
        candidates: list[dict[str, Any]] = []
        for chapter_idx, group in _logical_chapter_groups(chapters).items():
            chapter_pages = {page for chapter in group for page in included
                             if int(chapter["page_start"]) <= page <= int(chapter["page_end"])}
            saved = _load_json(group[0].get("summary_json"))
            metadata = saved.get("_study")
            merged = metadata.get("merged") if isinstance(metadata, dict) else None
            summary = (merged.get("summary") if isinstance(merged, dict) else None) if len(group) > 1 else saved.get("summary")
            claim = _valid_claim(summary, chapter_pages)
            if claim:
                candidates.append({"idx": chapter_idx,
                                   "title": re.sub(r"\s*·\s*Part\s+\d+$", "", str(group[0]["title"])),
                                   "summary": claim[:1200]})
        if len(candidates) < 3:
            raise ValueError("Fewer than three chapters have usable summaries")
        result = await self.provider.complete(
            model_id, "chat_chapter_select", [
                {"role": "system", "content": (PROMPTS / "chapter-select-v1.txt").read_text(encoding="utf-8")},
                {"role": "user", "content": "INPUT JSON:\n" + json.dumps(
                    {"question": question, "chapters": candidates}, ensure_ascii=False)},
            ], book_id=book_id, response_model=_ChapterSelectionJSON, max_output_tokens=256,
        )
        indices = tuple(result.parsed.chapter_indices)
        if not 3 <= len(indices) <= 5 or len(set(indices)) != len(indices):
            raise ValueError("Selector returned the wrong number of distinct chapters")
        if not set(indices).issubset({candidate["idx"] for candidate in candidates}):
            raise ValueError("Selector returned an unknown chapter")
        return indices

    async def _prepare_claude(
        self, book_id: str, question: str, model_id: str, current_page: int,
        route: ChatRoute, *, selection: str | None, selection_page: int | None,
        exclude_message_id: int | None, task: str,
    ) -> PreparedChat:
        book = self.db.get_book(book_id)
        if book is None:
            raise KeyError(book_id)
        language = self.language_override or self.db.get_setting("app_language") or "vi"
        sections, _ = self._context_sections(
            book_id, question, route, current_page,
            selection=selection, selection_page=selection_page,
        )
        full_sections = dict(sections)
        selected_chapters: tuple[int, ...] = ()
        selection_status: str | None = None
        select_mode = route.scope == "book" and self.provider.settings is not None and (
            self.provider.settings.book_branch_mode == "select")
        if select_mode:
            try:
                selected_chapters = await self._select_chapters(book_id, question, model_id)
                source = self._citable_document(
                    book_id, question, route, current_page,
                    selection=selection, selection_page=selection_page,
                    book_scope=True, selected_chapters=selected_chapters,
                )
                if source is None:
                    raise ValueError("Selected chapters had no citable text")
                selection_status = "selected"
                logger.info("Selected chapters for book %s: %s", book_id, list(selected_chapters))
            except SpendCapExceeded:
                raise
            except Exception as exc:
                logger.warning("Chapter selection failed for book %s (%s); using whole book",
                               book_id, type(exc).__name__)
                selected_chapters = ()
                selection_status = "fallback_whole"
                source = self._citable_document(book_id, question, route, current_page,
                                                selection=selection, selection_page=selection_page,
                                                book_scope=True)
        else:
            source = self._citable_document(book_id, question, route, current_page,
                                            selection=selection, selection_page=selection_page,
                                            book_scope=route.scope == "book")
        branch = "book" if route.scope == "book" else "retrieved"
        label = ({"vi": {"selection": "Đoạn đã chọn", "chapter": "Chương", "book": "Toàn bộ sách"}}
                 .get(language, {"selection": "Selection", "chapter": "Chapter", "book": "Whole book"})[route.scope])
        if selected_chapters:
            prefix = {"vi": "Chương đã chọn"}.get(language, "Selected chapters")
            label = f"{prefix}: {', '.join(map(str, selected_chapters))}"
            included = {int(row["page"]) for row in self.db.list_pages(book_id, included_only=True)}
            groups = _logical_chapter_groups(self.db.list_chapters(book_id))
            selected_summaries = [_logical_chapter_summary(groups[idx], included)
                                  for idx in selected_chapters if idx in groups]
            sections["chapters"] = "\n\n".join(summary for summary in selected_summaries if summary)
        elif selection_status == "fallback_whole":
            label += {"vi": " (không chọn được chương)"}.get(
                language, " (chapter selection failed)")
        if source is None:
            return PreparedChat(route.scope, route.chapter_idx, label, "", frozenset(), (), True,
                                selected_chapters=selected_chapters, selection_status=selection_status)
        revision = int(book["page_revision"])
        history = format_recent_turns(
            [message for message in self.db.list_messages(book_id)
             if int(message.get("page_revision", 0)) == revision],
            exclude_message_id=exclude_message_id,
        )
        def messages_for(label_text: str) -> tuple[dict[str, str], ...]:
            prepared_messages: list[dict[str, str]] = [
                {"role": "system", "content": (PROMPTS / "chat-claude-v1.txt").read_text(encoding="utf-8")},
            ]
            for key, heading in (("overview", "BOOK OVERVIEW"), ("chapters", "CHAPTER SUMMARIES"),
                                 ("notes", "USER NOTES")):
                if sections.get(key):
                    prepared_messages.append({"role": "system", "content": f"{heading} (not citable):\n{sections[key]}"})
            prepared_messages.extend(history)
            prepared_messages.append({"role": "user", "content":
                                      f"Scope: {label_text}\nApp language: {language}\n"
                                      f"If unsupported, reply exactly: {unsupported_answer(language)}\n\n"
                                      f"READER QUESTION:\n{question}"})
            return tuple(prepared_messages)
        messages = messages_for(label)
        estimate: float | None = None
        cache_status: str | None = None
        prompt_tokens: int | None = None
        if branch == "book":
            try:
                count = await self.provider.count_tokens(model_id, messages, source.document)
            except Exception as exc:
                logger.warning("Book token count failed for book %s (%s); using retrieval",
                               book_id, type(exc).__name__)
                count = None
            settings = getattr(self.provider, "settings", None)
            guard = settings.book_context_max_tokens if settings else 800_000
            over_select_cap = bool(selected_chapters and count is not None
                                   and count >= SELECT_PROMPT_TOKEN_LIMIT)
            if count is None or count > guard or over_select_cap:
                source = self._citable_document(book_id, question, route, current_page,
                                                selection=selection, selection_page=selection_page,
                                                book_scope=False)
                branch = "retrieved"
                if selected_chapters:
                    selection_status = "fallback_retrieved"
                    sections = full_sections
                    label = ({"vi": "Toàn bộ sách"}.get(language, "Whole book"))
                    logger.info("Selected chapters exceeded the prompt cap for book %s; using retrieval",
                                book_id)
                label += {"vi": " (chỉ trang tìm được)"}.get(
                    language, " (retrieved pages only)")
                messages = messages_for(label)
            else:
                prompt_tokens = count
                amount, cache_status = self.provider.book_cost_estimate(
                    model_id, messages, source.document, count,
                    self.provider.settings.chat_max_output_tokens if self.provider.settings else 1200,
                    task,
                )
                estimate = float(amount)
        if source is None:
            return PreparedChat(route.scope, route.chapter_idx, label, "", frozenset(), (), True,
                                selected_chapters=selected_chapters, selection_status=selection_status)
        allowed = (frozenset(source.block_pages) if source.kind == "retrieved"
                   else frozenset(page for _, page in source.page_starts))
        return PreparedChat(route.scope, route.chapter_idx, label,
                            "\n\n".join(sections.values()), allowed, messages, False,
                            source, branch, estimate, cache_status,
                            tuple(dict.fromkeys(source.block_pages))[:5] if source.kind == "retrieved" else (),
                            selected_chapters, selection_status, prompt_tokens)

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
