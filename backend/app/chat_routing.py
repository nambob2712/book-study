"""Question scope selection for one book."""

from __future__ import annotations

from .chat_types import *


class ChatRoutingMixin:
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
