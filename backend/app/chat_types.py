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
logger = logging.getLogger("app.chat")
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



__all__ = [name for name in globals() if not name.startswith("__")]
