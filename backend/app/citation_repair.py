"""Conservative, local repairs for completed Claude chat citations."""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
import re
from typing import Any, Mapping, Sequence

from .citations import CitableDocument, _normalized


_WORD = re.compile(r"\w+", re.UNICODE)
_LIST_ITEM = re.compile(
    r"^\s*(?P<marker>\*\*|__|[-*]\s+)(?P<label>[A-Za-z][\w -]{1,32}):"
    r"(?:\*\*|__)?\s*",
    re.M,
)
_RUNNING_HEADER = re.compile(
    r"^(?:(?:\*\*|#\s*)?\d{1,4}(?:\*\*)?(?:\s+(?:\*\*)?Chapter\b.{0,80})?"
    r"|(?:\*\*)?Chapter\s+\d+.{0,80}\d{1,4}(?:\*\*)?)$",
    re.I,
)
_MIN_VERBATIM_WORDS = 8
_MAX_PAGE_END_DISTANCE = 120


def sentence_spans(answer: str) -> list[tuple[int, int]]:
    """Split prose on terminal punctuation and paragraph breaks, preserving offsets."""
    spans: list[tuple[int, int]] = []
    start = 0
    code_ticks = 0
    index = 0

    def append(end: int) -> None:
        nonlocal start
        left, right = start, end
        while left < right and answer[left].isspace():
            left += 1
        while right > left and answer[right - 1].isspace():
            right -= 1
        if left < right:
            spans.append((left, right))
        start = end

    while index < len(answer):
        char = answer[index]
        if char == "`":
            end = index + 1
            while end < len(answer) and answer[end] == "`":
                end += 1
            ticks = end - index
            if not code_ticks:
                code_ticks = ticks
            elif ticks == code_ticks:
                code_ticks = 0
            index = end
            continue
        if not code_ticks and answer.startswith("\n\n", index):
            append(index)
            index += 2
            start = index
            continue
        if not code_ticks and char in ".!?。！？":
            if char == "." and (
                (index > 0 and answer[index - 1] == ".")
                or (index + 1 < len(answer) and answer[index + 1] == ".")
            ):
                index += 1
                continue
            end = index + 1
            while end < len(answer) and answer[end] in "\"'”’)]}":
                end += 1
            if end == len(answer) or answer[end].isspace():
                append(end)
                index = end
                continue
        index += 1
    append(len(answer))
    return spans


def _source_segments(source: CitableDocument) -> list[tuple[int, str]]:
    if source.kind == "retrieved":
        return [
            (page, block["text"])
            for page, block in zip(source.block_pages, source.document["source"]["content"], strict=False)
        ]
    text = source.document["source"]["data"]
    return [
        (
            page,
            text[
                start : source.page_starts[index + 1][0] - 2
                if index + 1 < len(source.page_starts)
                else len(text)
            ],
        )
        for index, (start, page) in enumerate(source.page_starts)
    ]


def _page_index(pages: Mapping[int, str], allowed_pages: frozenset[int], answer: str):
    page_texts = {
        page: _normalized(text) for page, text in pages.items() if page in allowed_pages and text.strip()
    }
    answer_text = _normalized(answer)
    answer_words = list(_WORD.finditer(answer_text))
    wanted = {
        answer_text[answer_words[index].start() : answer_words[index + _MIN_VERBATIM_WORDS - 1].end()]
        for index in range(len(answer_words) - _MIN_VERBATIM_WORDS + 1)
    }
    page_words: dict[int, list[re.Match[str]]] = {}
    windows: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for page, text in page_texts.items():
        words = list(_WORD.finditer(text))
        for index in range(len(words) - _MIN_VERBATIM_WORDS + 1):
            key = text[words[index].start() : words[index + _MIN_VERBATIM_WORDS - 1].end()]
            if key in wanted:
                page_words[page] = words
                windows[key].append((page, index))
    return page_texts, {page: text.casefold() for page, text in page_texts.items()}, page_words, windows


def _occurs_once(quote: str, pages: Mapping[int, str]) -> bool:
    found = False
    for text in pages.values():
        position = text.find(quote)
        while position >= 0:
            if found:
                return False
            found = True
            position = text.find(quote, position + 1)
    return found


def _verbatim_match(
    sentence: str,
    passages: Sequence[str],
    page_index,
    source_segments: Sequence[tuple[int, str]],
    allowed_pages: frozenset[int],
) -> list[tuple[int, str]]:
    answer = _normalized(sentence)
    answer_words = list(_WORD.finditer(answer))
    if len(answer_words) < _MIN_VERBATIM_WORDS:
        return []
    page_texts, folded_pages, page_words, windows = page_index
    source_texts: dict[int, list[str]] = defaultdict(list)
    for page, text in source_segments:
        if page in allowed_pages:
            source_texts[page].append(_normalized(text))
    candidates: set[tuple[int, str, int, int]] = set()
    cited = [_normalized(passage).casefold() for passage in passages]
    for index in range(len(answer_words) - _MIN_VERBATIM_WORDS + 1):
        key = answer[answer_words[index].start() : answer_words[index + _MIN_VERBATIM_WORDS - 1].end()]
        for page, word_index in windows.get(key, []):
            words = page_words[page]
            left, right = index, index + _MIN_VERBATIM_WORDS - 1
            source_left, source_right = word_index, word_index + _MIN_VERBATIM_WORDS - 1
            while (
                left > 0
                and source_left > 0
                and (
                    answer[answer_words[left - 1].start() : answer_words[right].end()]
                    == page_texts[page][words[source_left - 1].start() : words[source_right].end()]
                )
            ):
                left -= 1
                source_left -= 1
            while (
                right + 1 < len(answer_words)
                and source_right + 1 < len(words)
                and (
                    answer[answer_words[left].start() : answer_words[right + 1].end()]
                    == page_texts[page][words[source_left].start() : words[source_right + 1].end()]
                )
            ):
                right += 1
                source_right += 1
            quote = page_texts[page][words[source_left].start() : words[source_right].end()]
            if (
                words[source_right].end() < len(page_texts[page])
                and answer_words[right].end() < len(answer)
                and page_texts[page][words[source_right].end()] == answer[answer_words[right].end()]
                and page_texts[page][words[source_right].end()] in ".!?。！？"
            ):
                quote += page_texts[page][words[source_right].end()]
            folded_quote = quote.casefold()
            if any(folded_quote in passage for passage in cited) or not any(
                quote in text for text in source_texts[page]
            ):
                continue
            if not _occurs_once(folded_quote, folded_pages):
                continue
            candidates.add((page, quote, left, right))
    if not candidates:
        return []
    selected: list[tuple[int, str, int, int]] = []
    for candidate in sorted(
        candidates, key=lambda item: (-(item[3] - item[2] + 1), -len(item[1]), item[2], item[0], item[1])
    ):
        if not any(candidate[2] <= other[3] and other[2] <= candidate[3] for other in selected):
            selected.append(candidate)
    return [
        (page, quote) for page, quote, _, _ in sorted(selected, key=lambda item: (item[2], item[0], item[1]))
    ]


def _continuation(
    sentence: str,
    citation: Mapping[str, Any],
    pages: Mapping[int, str],
    source_segments: Sequence[tuple[int, str]],
    allowed_pages: frozenset[int],
) -> tuple[int, str] | None:
    cited_pages = citation.get("pages")
    if citation.get("verified") is not True or not isinstance(cited_pages, list) or len(cited_pages) != 1:
        return None
    page = cited_pages[0]
    next_page = page + 1
    if page not in allowed_pages or next_page not in allowed_pages:
        return None
    current = _normalized(pages.get(page, ""))
    quoted = _normalized(str(citation.get("cited_text") or ""))
    next_text = pages.get(next_page, "").strip()
    if not current or not quoted or not next_text:
        return None
    tail = quoted[-min(80, len(quoted)) :]
    location = current.find(tail)
    if location < 0 or current.find(tail, location + 1) >= 0:
        return None
    remainder = current[location + len(tail) :].strip()
    if len(remainder) > _MAX_PAGE_END_DISTANCE or (
        remainder and not re.fullmatch(r"(?:\d{1,5}|[ivxlcdm]{1,8})", remainder, re.I)
    ):
        return None
    next_segments = [_normalized(text) for number, text in source_segments if number == next_page]
    lines = next_text.splitlines()
    while lines and not lines[0].strip():
        lines.pop(0)
    if lines and _RUNNING_HEADER.fullmatch(lines[0].strip()):
        lines.pop(0)
    while lines and not lines[0].strip():
        lines.pop(0)
    first_paragraph = "\n".join(lines).split("\n\n", 1)[0].strip()
    if not first_paragraph or not any(_normalized(first_paragraph) in text for text in next_segments):
        return None

    old_items = list(_LIST_ITEM.finditer(str(citation["cited_text"])))
    new_item = _LIST_ITEM.match(first_paragraph)
    continues_list = (
        len(old_items) >= 2
        and new_item is not None
        and old_items[-1].group("marker") == old_items[-2].group("marker") == new_item.group("marker")
        and len(str(citation["cited_text"])) - old_items[-1].start() <= 400
        and re.search(r"(?<!\w)" + re.escape(new_item.group("label")) + r"(?!\w)", sentence, re.I)
    )
    last_line = str(citation["cited_text"]).strip().splitlines()[-1].strip()
    joined = _normalized(last_line + " " + first_paragraph)
    continues_sentence = (
        not re.search(r"[.!?。！？][\s\"'”’)]*$", last_line)
        and not first_paragraph.startswith(("#", "-", "*"))
        and bool(re.match(r"[a-z]", first_paragraph))
        and len(_WORD.findall(joined)) >= _MIN_VERBATIM_WORDS
        and joined in _normalized(sentence)
    )
    if not (continues_list or continues_sentence):
        return None
    return next_page, first_paragraph


def repair_chat_citations(
    answer: str,
    citations: Sequence[Mapping[str, Any]],
    attachments: Sequence[tuple[int, int, int]],
    source: CitableDocument,
    page_texts: Mapping[int, str],
    allowed_pages: frozenset[int],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return repaired copies and an audit trail; never alter the answer or original citations."""
    repaired = [deepcopy(dict(item)) for item in citations]
    changes: list[dict[str, Any]] = []
    segments = _source_segments(source)
    page_index = _page_index(page_texts, allowed_pages, answer)
    spans = sentence_spans(answer)
    for left, right in spans:
        sentence = answer[left:right]
        indices = list(
            dict.fromkeys(
                index
                for index, start, end in attachments
                if 0 <= index < len(citations)
                and start < right
                and end > left
                and citations[index].get("verified") is True
            )
        )
        if not indices:
            continue
        passages = [str(citations[index].get("cited_text") or "") for index in indices]
        for page, quote in _verbatim_match(sentence, passages, page_index, segments, allowed_pages):
            addition = {
                "page": page,
                "page_start": page,
                "page_end": page,
                "pages": [page],
                "cited_text": quote,
                "branch": source.kind,
                "document_kind": source.kind,
                "verified": True,
            }
            if addition not in repaired:
                repaired.append(addition)
                changes.append(
                    {
                        "action": "added",
                        "sentence": sentence,
                        "old_pages": sorted(
                            {p for index in indices for p in citations[index].get("pages", [])}
                        ),
                        "new_pages": [page],
                        "quoted_text": quote,
                    }
                )
        for index in indices:
            continuation = _continuation(sentence, repaired[index], page_texts, segments, allowed_pages)
            if continuation:
                page, continuation_text = continuation
                old_pages = list(repaired[index]["pages"])
                quote = str(repaired[index]["cited_text"]).rstrip() + "\n\n" + continuation_text
                repaired[index].update(page_end=page, pages=[*old_pages, page])
                changes.append(
                    {
                        "action": "extended",
                        "citation_index": index,
                        "sentence": sentence,
                        "old_pages": old_pages,
                        "new_pages": repaired[index]["pages"],
                        "quoted_text": quote,
                    }
                )
    return repaired, changes
