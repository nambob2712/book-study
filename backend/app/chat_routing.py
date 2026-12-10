"""Question scope selection for one book."""

from __future__ import annotations

from collections.abc import Mapping
import json
import re
from typing import Any

from .chat_types import (
    PROMPTS,
    ChatRoute,
    _BOOK_RULE,
    _CHAPTER_NUMBER,
    _NUMBERED_HEADING,
    _NUMBERED_TITLE,
    _RouteJSON,
    _THIS_CHAPTER,
    _THIS_PAGE,
    _logical_chapter_groups,
)
from .providers import OutputTruncated, SpendCapExceeded


def _match_explicit_chapter(
    number: int,
    chapter_groups: Mapping[int, list[Mapping[str, Any]]],
    pages: dict[int, str],
) -> ChatRoute:
    for logical_idx, group in chapter_groups.items():
        chapter = group[0]
        title_match = _NUMBERED_TITLE.search(str(chapter["title"]))
        if title_match and int(title_match.group(1)) == number:
            return ChatRoute("chapter", logical_idx, "rule")
        heading = str(chapter["title"]) + "\n" + pages.get(int(chapter["page_start"]), "")[:500]
        match = _NUMBERED_HEADING.search(re.sub(r"[*_#]", "", heading))
        if match and int(match.group(1)) == number:
            return ChatRoute("chapter", logical_idx, "rule")
    if number in chapter_groups:
        return ChatRoute("chapter", number, "rule")
    return ChatRoute("book", None, "fallback")


def _current_chapter_idx(
    chapter_groups: Mapping[int, list[Mapping[str, Any]]],
    current_page: int,
) -> int | None:
    return next(
        (
            logical_idx
            for logical_idx, group in chapter_groups.items()
            if any(
                int(chapter["page_start"]) <= current_page <= int(chapter["page_end"]) for chapter in group
            )
        ),
        None,
    )


def _select_router_model(provider: Any, model_id: str) -> str:
    if model_id == "gpt-6-luna":
        return "gpt-6-luna"
    if "claude-haiku-5-5" in provider.models and provider.model_available("claude-haiku-5-5"):
        return "claude-haiku-5-5"
    return "gpt-6-luna" if "gpt-6-luna" in provider.models else model_id


def _router_output_limit(provider: Any, router_model: str) -> int:
    if router_model == "claude-haiku-5-5":
        return 2048
    router_settings = getattr(provider, "settings", None)
    router_effort = (
        router_settings.reasoning_effort_for("chat_router") if router_settings is not None else "none"
    )
    # Reasoning tokens count toward the completion limit. A 64-token JSON budget works for `none`
    # but can be exhausted before the classifier emits JSON when higher effort is selected.
    if router_effort in {"high", "xhigh", "max"}:
        return 512
    if router_effort in {"low", "medium"}:
        return 256
    return 64


def _routing_payload(
    question: str,
    current_page: int,
    chapter_groups: Mapping[int, list[Mapping[str, Any]]],
) -> dict[str, Any]:
    return {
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


class ChatRoutingMixin:
    db: Any
    provider: Any

    def _rule_route(
        self,
        book_id: str,
        prompt: str,
        current_page: int,
        chapter_groups: Mapping[int, list[Mapping[str, Any]]],
        *,
        selection: str | None,
        chip: str | None,
    ) -> ChatRoute | None:
        chip_lower = (chip or "").casefold()
        if selection and selection.strip():
            return ChatRoute("selection", None, "selection")
        if _THIS_PAGE.search(prompt) or chip_lower in {"explain_page", "explain this page"}:
            return ChatRoute("selection", None, "rule")
        explicit_chapter = _CHAPTER_NUMBER.search(prompt)
        if explicit_chapter:
            pages = {
                int(page["page"]): str(page["markdown"])
                for page in self.db.list_pages(book_id, included_only=True)
            }
            return _match_explicit_chapter(int(explicit_chapter.group(1)), chapter_groups, pages)
        if _THIS_CHAPTER.search(prompt) or chip_lower in {
            "summarize_chapter",
            "summarize this chapter",
        }:
            return ChatRoute("chapter", _current_chapter_idx(chapter_groups, current_page), "rule")
        if _BOOK_RULE.search(prompt):
            return ChatRoute("book", None, "rule")
        return None

    async def _classify_route(
        self,
        book_id: str,
        question: str,
        model_id: str,
        current_page: int,
        chapter_groups: Mapping[int, list[Mapping[str, Any]]],
        *,
        selection_page: int | None,
    ) -> ChatRoute:
        payload = _routing_payload(question, current_page, chapter_groups)
        router_model = _select_router_model(self.provider, model_id)
        task = "chat_router_v5" if model_id == "gpt-6-luna" else "chat_router"
        try:
            result = await self.provider.complete(
                router_model,
                task,
                [
                    {"role": "system", "content": (PROMPTS / "router-v1.txt").read_text(encoding="utf-8")},
                    {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
                ],
                book_id=book_id,
                response_model=_RouteJSON,
                max_output_tokens=_router_output_limit(self.provider, router_model),
            )
            classified = result.parsed
            if classified.scope == "chapter":
                if classified.chapter_idx not in chapter_groups:
                    return ChatRoute("book", None, "fallback")
                return ChatRoute("chapter", classified.chapter_idx, "classifier")
            if classified.scope == "selection" and selection_page is not None:
                return ChatRoute("selection", None, "classifier")
            if classified.scope == "book":
                return ChatRoute("book", None, "classifier")
        except (OutputTruncated, SpendCapExceeded):
            raise
        except Exception:
            pass  # An unavailable or invalid classifier must not block the reader.
        return ChatRoute("book", None, "fallback")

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
        chapter_groups = _logical_chapter_groups(self.db.list_chapters(book_id))
        prompt = f"{question} {chip or ''}".strip()
        ruled = self._rule_route(
            book_id,
            prompt,
            current_page,
            chapter_groups,
            selection=selection,
            chip=chip,
        )
        if ruled is not None:
            return ruled
        return await self._classify_route(
            book_id,
            question,
            model_id,
            current_page,
            chapter_groups,
            selection_page=selection_page,
        )
