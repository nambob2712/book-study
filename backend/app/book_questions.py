"""Find printed chapter questions and keyed answers in stored, selected page text."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import re
from typing import Any, Mapping, Sequence

from .db import Database


LOG = logging.getLogger(__name__)
_QUESTION_HEADING = re.compile(r"(?:practice|review)\s+questions?", re.I)
_ANSWER_HEADING = re.compile(
    r"(?:answers?\s+to\s+(?:the\s+)?(?:practice|review)\s+questions?|"
    r"(?:appendix\s+\w+\s*:\s*)?(?:practice|review)\s+question\s+answers?)",
    re.I,
)
_NUMBERED = re.compile(r"^([ \t]*)(?:\*\*)?(\d{1,3})[.)](?:\*\*)?\s+(.+?)\s*$")
_CHAPTER = re.compile(
    r"^(?:chapter|ch\.)\s+(\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten)\b", re.I
)
_LEADING_NUMBER = re.compile(r"^(\d{1,3})\s+\S")
_WORDS = {
    word: str(number)
    for number, word in enumerate(
        ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"), 1
    )
}


@dataclass(frozen=True)
class FoundItem:
    text: str
    page: int


@dataclass(frozen=True)
class BookQuestionScan:
    pairs: tuple[dict[str, Any], ...]
    questions: dict[str, dict[int, FoundItem]]
    answers: dict[str, dict[int, FoundItem]]


def _clean(line: str) -> str:
    return re.sub(r"\s+", " ", line.strip().strip("# ").strip("* ").strip()).strip(": ")


def _is_answer_heading(lines: list[str], index: int) -> bool:
    clean = _clean(lines[index])
    if _ANSWER_HEADING.fullmatch(clean):
        return True
    folded = re.sub(r"[^a-z]", "", clean.casefold())
    next_folded = re.sub(r"[^a-z]", "", _clean(lines[index + 1]).casefold()) if index + 1 < len(lines) else ""
    return folded in {
        "answerstothepracticequestions",
        "answerstothereviewquestions",
        "practicequestionanswers",
        "reviewquestionanswers",
    } or (folded + next_folded in {"answerstothepracticequestions", "answerstothereviewquestions"})


def _page_furniture(line: str) -> bool:
    return bool(
        re.match(r"^\d+(?:\*\*)?\s+(?:Chapter|Appendix)\b", line, re.I) or re.search(r"\*\*\d+\*\*$", line)
    )


def _chapter_number(title: str) -> str | None:
    clean = _clean(title)
    match = _CHAPTER.match(clean)
    if match:
        return _WORDS.get(match[1].lower(), match[1])
    leading = _LEADING_NUMBER.match(clean)
    return leading[1] if leading else None


def _plain(text: str) -> str:
    text = re.sub(r"!?\[([^]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\*\*([A-Za-z][^*\n]{0,200}?)\*\*", r"\1", text)
    text = re.sub(r"(?<!\w)([*_])([A-Za-z][^*_\n]{0,200}?)\1(?!\w)", r"\2", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    return re.sub(r"\n(?:[ \t]*\n){2,}", "\n\n", text).strip()


def _citation_excerpt(text: str) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    compact = re.sub(r"(?<=[([{]) +| +(?=[)\]}])", "", compact)
    if len(compact) <= 40:
        return compact
    whole_words = compact[:40].rsplit(" ", 1)[0]
    return whole_words if len(whole_words) >= 24 else compact[:40]


def _finish(target: dict[int, FoundItem], number: int | None, parts: list[str], page: int) -> None:
    if number is None or number in target:
        return
    text = _plain("\n".join(parts))
    if 8 <= len(text) <= 4000:
        target[number] = FoundItem(text, page)


def _visible_chapters(chapters: Sequence[Mapping[str, Any]]) -> list[tuple[int, str, int, int]]:
    rows = list(chapters)
    visible = [row for row in rows if (row.get("parent_idx") or row["idx"]) == row["idx"]]
    result: list[tuple[int, str, int, int]] = []
    ordinal = 0
    for row in visible:
        title = str(row["title"])
        if re.search(r"\b(?:appendix|answers?|index|opening|introduction|front matter)\b", title, re.I):
            continue
        ordinal += 1
        number = _chapter_number(title) or str(ordinal)
        parent = int(row["idx"])
        group = [part for part in rows if (part.get("parent_idx") or part["idx"]) == parent]
        result.append(
            (
                parent,
                number,
                min(int(part["page_start"]) for part in group),
                max(int(part["page_end"]) for part in group),
            )
        )
    return result


def _questions_for_chapter(pages: Sequence[Mapping[str, Any]]) -> dict[int, FoundItem]:
    found: dict[int, FoundItem] = {}
    in_section = False
    number: int | None = None
    parts: list[str] = []
    item_page = 0
    previous_page = 0
    item_indent: int | None = None
    for page in pages:
        physical = int(page["page"])
        if previous_page and physical > previous_page + 1 and number is not None:
            number, parts = None, []
        previous_page = physical
        for line in str(page["markdown"]).splitlines():
            clean = _clean(line)
            if _page_furniture(clean):
                continue
            if _QUESTION_HEADING.fullmatch(clean):
                _finish(found, number, parts, item_page)
                in_section, number, parts, item_indent = True, None, [], None
                continue
            if not in_section:
                continue
            if (
                re.match(r"^(?:extra credit|practice projects?|further reading)\b", clean, re.I)
                or _ANSWER_HEADING.fullmatch(clean)
                or (line.lstrip().startswith("#") and clean and not _QUESTION_HEADING.fullmatch(clean))
            ):
                _finish(found, number, parts, item_page)
                in_section, number, parts = False, None, []
                continue
            match = _NUMBERED.match(line)
            indent = len(match[1].expandtabs(4)) if match else None
            if match and (item_indent is None or indent == item_indent):
                _finish(found, number, parts, item_page)
                item_indent = indent
                number, parts, item_page = int(match[2]), [match[3]], physical
            elif number is not None:
                parts.append(line.rstrip())
    _finish(found, number, parts, item_page)
    return found


def _answer_key(pages: Sequence[Mapping[str, Any]]) -> dict[str, dict[int, FoundItem]]:
    found: dict[str, dict[int, FoundItem]] = {}
    in_key = False
    chapter: str | None = None
    number: int | None = None
    parts: list[str] = []
    item_page = 0
    previous_page = 0
    item_indent: int | None = None

    def finish() -> None:
        if chapter is not None:
            _finish(found.setdefault(chapter, {}), number, parts, item_page)

    for page in pages:
        physical = int(page["page"])
        if previous_page and physical > previous_page + 1 and number is not None:
            number, parts = None, []
        previous_page = physical
        lines = str(page["markdown"]).splitlines()
        for index, line in enumerate(lines):
            clean = _clean(line)
            if _page_furniture(clean):
                continue
            if _is_answer_heading(lines, index):
                if not in_key:
                    in_key, chapter, number, parts, item_indent = True, None, None, [], None
                continue
            if not in_key:
                continue
            next_chapter = _chapter_number(clean)
            if next_chapter is not None and _CHAPTER.match(clean):
                finish()
                chapter, number, parts, item_indent = next_chapter, None, [], None
                continue
            if line.lstrip().startswith("#") and clean and not _ANSWER_HEADING.fullmatch(clean):
                finish()
                in_key, chapter, number, parts = False, None, None, []
                continue
            if chapter is None:
                continue
            match = _NUMBERED.match(line)
            indent = len(match[1].expandtabs(4)) if match else None
            if match and (item_indent is None or indent == item_indent):
                finish()
                item_indent = indent
                number, parts, item_page = int(match[2]), [match[3]], physical
            elif number is not None:
                parts.append(line.rstrip())
    finish()
    return found


def scan_book_questions(
    pages: Sequence[Mapping[str, Any]], chapters: Sequence[Mapping[str, Any]]
) -> BookQuestionScan:
    """Pair only numbered items with an included question and included keyed answer."""
    included = sorted((page for page in pages if page.get("included")), key=lambda row: int(row["page"]))
    answers = _answer_key(included)
    questions: dict[str, dict[int, FoundItem]] = {}
    pairs: list[dict[str, Any]] = []
    for chapter_idx, chapter_number, start, end in _visible_chapters(chapters):
        chapter_pages = [page for page in included if start <= int(page["page"]) <= end]
        found = _questions_for_chapter(chapter_pages)
        questions[chapter_number] = found
        for number, question in sorted(found.items()):
            answer = answers.get(chapter_number, {}).get(number)
            if answer is None:
                continue
            pairs.append(
                {
                    "chapter_idx": chapter_idx,
                    "chapter_number": chapter_number,
                    "number": number,
                    "question": question.text,
                    "question_page": question.page,
                    "model_answer": answer.text,
                    "answer_page": answer.page,
                    "cited_text": _citation_excerpt(answer.text),
                }
            )
    return BookQuestionScan(tuple(pairs), questions, answers)


def refresh_book_questions(db: Database, book_id: str) -> None:
    """Never let format detection or persistence stop a book's ingest."""
    try:
        scan = scan_book_questions(db.list_pages(book_id), db.list_chapters(book_id))
        db.sync_book_questions(book_id, scan.pairs)
    except Exception:
        try:
            db.sync_book_questions(book_id, [])
        except Exception:
            pass
        LOG.exception("Book question scan failed for %s", book_id)
