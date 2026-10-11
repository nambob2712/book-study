"""Page-aware PDF ingestion. All page numbers in this module are physical, 1-based.

The original PDF remains outside this module. Callers decide which pages to keep
and persist the resulting plain text, labels, and inclusion decisions.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from pathlib import Path
import math
import re
from typing import Iterable, Sequence


_EXCLUDED_TITLES = re.compile(
    r"^(?:cover|title(?:\s+page)?|copyright|"
    # "Contents", "Brief Contents", "Contents in Detail", "Table of Contents", …
    r"(?:table\s+of\s+|(?:brief|detailed|short|full|expanded)\s+)?contents"
    r"(?:\s+(?:in\s+detail|in\s+brief|at\s+a\s+glance|overview))?|"
    r"dedication|praise(?:\s+for\b.*)?|acknowledg(?:e)?ments?|"
    r"about\s+the\s+(?:authors?|technical\s+reviewers?|contributors?)|also\s+by\b.*|"
    r"index|bibliography|references|notes)(?:\s*[:\-].*)?$",
    re.I,
)
# Top-level outline entries that group chapters ("Part I: …", "Book 2", …).
_CONTAINER_TITLE = re.compile(
    r"^(?:part|book|unit|volume)\s+(?:[ivxlcdm]+|\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b",
    re.I,
)
_INDEX_LINE = re.compile(r"^\s*(?P<term>[^,\d]{2,80}),\s*(?P<refs>\d+(?:\s*[-–]\s*\d+)?(?:\s*[,;]\s*\d+(?:\s*[-–]\s*\d+)?)*)\s*$")
# Leaders may be packed ("....") or spaced (". . . ."), as typeset TOCs often are.
_TOC_LINE = re.compile(
    r"^\s*(?P<title>\S.{2,150}?)\s*(?:(?:\s?\.){2,}|\s{2,})\s*(?P<label>[ivxlcdm]+|\d+)\s*$", re.I
)
_HEADING = re.compile(r"^\s*#{1,2}\s+(.+?)\s*$", re.M)
_PAGE_NUM = re.compile(r"^\s*(?:p(?:age)?\.?\s*)?(?P<number>\d{1,5}|[ivxlcdm]{1,10})\s*$", re.I)
_WORD = re.compile(r"\S+")
_CODE_START = re.compile(
    r"^(?:>>>|\.\.\.|(?:async\s+)?def\s|class\s|for\s|if\s|elif\s|else\s*:|"
    r"while\s|return\b|print\s*\(|import\s|from\s|assert\s|with\s|try\s*:|except\b|"
    r"[A-Za-z_]\w*(?:\[[^]]+\])?\s*(?:=|\+=|-=)|#\s*\w)"
)
_MARKDOWN_EMPHASIS = re.compile(r"(?<![\w*])(\*{1,2})(?=\S)(.+?)(?<=\S)\1(?![\w*])")
_MARKDOWN_CODE = re.compile(r"`([^`]+)`")
_CLEAR_CODE_LINE = re.compile(r"^(?:>>>|#!|#\s|import\s)")


@dataclass(frozen=True)
class OutlineEntry:
    level: int
    title: str
    page: int


@dataclass(frozen=True)
class TocEntry:
    title: str
    printed_label: str
    page: int | None = None


@dataclass(frozen=True)
class IndexTerm:
    term: str
    pages: tuple[int, ...]
    printed_labels: tuple[str, ...] = ()


@dataclass(frozen=True)
class ParsedPage:
    page: int
    label: str
    markdown: str
    raw_markdown: str
    printed_number: str | None = None
    label_uncertain: bool = False
    included: bool = True
    exclusion_reason: str | None = None


@dataclass(frozen=True)
class ParsedBook:
    pages: tuple[ParsedPage, ...]
    outline: tuple[OutlineEntry, ...] = ()
    toc_entries: tuple[TocEntry, ...] = ()
    index_terms: tuple[IndexTerm, ...] = ()
    warnings: tuple[str, ...] = ()
    chapter_method: str | None = None

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def included_pages(self) -> frozenset[int]:
        return frozenset(p.page for p in self.pages if p.included)

    def physical_for_label(self, label: str) -> int | None:
        matches = [p.page for p in self.pages if p.label.casefold() == label.strip().casefold()]
        return matches[0] if len(matches) == 1 else None


@dataclass(frozen=True)
class RangeSuggestion:
    start: int
    end: int
    included_pages: frozenset[int]
    excluded_reasons: dict[int, str]
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class ChapterSpan:
    idx: int
    title: str
    page_start: int
    page_end: int
    method: str
    parent_idx: int | None = None
    part: int = 1
    parts: int = 1
    # Character slices are needed only when a single PDF page exceeds the
    # chapter-call token budget. They keep split parts disjoint on that page.
    slices: tuple[tuple[int, int, int], ...] = ()


@dataclass(frozen=True)
class Chunk:
    chapter_idx: int
    page_start: int
    page_end: int
    text: str


def estimate_tokens(text: str) -> int:
    """Conservative English-text estimate used for bounds and UI estimates."""
    return max(1, math.ceil(len(text) / 3.5)) if text else 0


def _normal_header(line: str) -> str:
    return re.sub(r"\d+|[ivxlcdm]{2,}", "#", line.strip().casefold())


def _edge_lines(text: str) -> tuple[str, str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return (lines[0], lines[-1]) if lines else ("", "")


def capture_printed_number(text: str) -> str | None:
    """Read printed folios before removing repeated running matter."""
    first, last = _edge_lines(text)
    for line in (last, first):
        match = _PAGE_NUM.fullmatch(line)
        if match:
            return match.group("number")
    return None


def strip_running_matter(texts: Iterable[str]) -> list[str]:
    """Remove repeated first/last lines while preserving each page's body."""
    pages = list(texts)
    if len(pages) < 3:
        return pages
    edge_counts: Counter[tuple[int, str]] = Counter()
    for text in pages:
        for edge, line in enumerate(_edge_lines(text)):
            if line:
                edge_counts[(edge, _normal_header(line))] += 1
    threshold = max(3, math.ceil(len(pages) * 0.45))
    repeats = {key for key, n in edge_counts.items() if n >= threshold}
    cleaned: list[str] = []
    for text in pages:
        lines = text.splitlines()
        nonempty = [i for i, line in enumerate(lines) if line.strip()]
        remove: set[int] = set()
        if nonempty:
            for edge, index in ((0, nonempty[0]), (1, nonempty[-1])):
                if (edge, _normal_header(lines[index])) in repeats:
                    remove.add(index)
            if len(remove) == len(nonempty):
                # Preserve repeated-looking body lines when no other text remains.
                remove = {index for index in remove if _PAGE_NUM.fullmatch(lines[index])}
        retained = [line for i, line in enumerate(lines) if i not in remove]
        while retained and not retained[0].strip():
            retained.pop(0)
        while retained and not retained[-1].strip():
            retained.pop()
        cleaned.append("\n".join(retained))
    return cleaned


def _normalize_layout_spacing(text: str) -> str:
    """Discard variable blank-line padding emitted around PDF figures."""
    return re.sub(r"\n{3,}", "\n\n", text)


def _quoted_positions(text: str) -> set[int]:
    """Locate quoted characters so layout and Markdown normalization leave literals intact."""
    quoted: set[int] = set()
    quote = None
    escaped = False
    for index, char in enumerate(text):
        if quote is not None:
            quoted.add(index)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char in {"'", '"'}:
            quoted.add(index)
            quote = char
    return quoted


def _code_line_key(text: str, *, markdown: bool = False) -> str:
    """Ignore layout whitespace and Markdown marks without merging distinct code."""
    if markdown:
        for pattern, content_group in ((_MARKDOWN_CODE, 1), (_MARKDOWN_EMPHASIS, 2)):
            quoted = _quoted_positions(text)
            text = pattern.sub(
                lambda match: match.group(content_group)
                if match.start() not in quoted and match.end() - 1 not in quoted else match.group(),
                text,
            )
    quoted = _quoted_positions(text)
    key: list[str] = []
    for index, char in enumerate(text):
        if not char.isspace() or index in quoted:
            key.append(char)
        elif key and (key[-1].isalnum() or key[-1] == "_"):
            following = next((value for value in text[index + 1:] if not value.isspace()), "")
            if following.isalnum() or following == "_":
                if key[-1] != " ":
                    key.append(" ")
    return "".join(key)


def _restore_code_layout(page: object, markdown: str, plain_text: str) -> str:
    """Restore fixed-pitch source lines where Markdown lost Python indentation.

    Only lines matched to a positioned PDF text block are replaced. Other
    Markdown, including prose headings and tables, remains as extracted.
    """
    rendered = markdown.splitlines(keepends=True)
    reference_indents: dict[str, list[int]] = defaultdict(list)
    for line in plain_text.splitlines():
        reference_indents[_code_line_key(line)].append(len(line) - len(line.lstrip(" ")))
    reference_has_margin = {key for key, indents in reference_indents.items()
                            if any(indent >= 2 for indent in indents)}
    blocks = page.get_text("dict", sort=True)["blocks"]
    source_counts: Counter[str] = Counter()
    fixed_source_counts: Counter[str] = Counter()
    for block in blocks:
        for line in block.get("lines", []):
            source = "".join(span["text"] for span in line["spans"]
                             if "wingding" not in span["font"].casefold()
                             and "dingbat" not in span["font"].casefold())
            if _CODE_START.match(source.lstrip()):
                key = _code_line_key(source)
                source_counts[key] += 1
                fixed_chars = sum(len(span["text"]) for span in line["spans"]
                                  if "mono" in span["font"].casefold() or span["flags"] & 8)
                if fixed_chars >= 3 * (len(source) - fixed_chars):
                    fixed_source_counts[key] += 1
    rendered_counts = Counter(_code_line_key(line) for line in rendered)
    rendered_markdown_counts = Counter(_code_line_key(line, markdown=True) for line in rendered)
    search_from = 0
    run_x = None
    previous_code_bottom = None
    for block in blocks:
        source_lines: list[tuple[str, str, float, float]] = []
        fixed_chars = other_chars = 0
        for line in block.get("lines", []):
            fragments: list[str] = []
            callout_glyph = ""
            code_x = None
            code_width = None
            for span in line["spans"]:
                font = span["font"].casefold()
                content = span["text"]
                if ("wingding" in font or "dingbat" in font) and len(content.strip()) == 1:
                    callout_glyph = content.strip()
                    continue
                fragments.append(content)
                if "mono" in font or span["flags"] & 8:
                    fixed_chars += len(content)
                    if code_x is None and content.strip():
                        code_width = span["size"] * 0.6
                        code_x = span["bbox"][0] + (len(content) - len(content.lstrip(" "))) * code_width
                else:
                    other_chars += len(content)
            source = "".join(fragments).rstrip()
            if source and code_x is not None and code_width is not None:
                source_lines.append((source, callout_glyph, code_x, code_width))
        if not source_lines or fixed_chars < 3 * other_chars:
            run_x = previous_code_bottom = None
            continue
        # A one-space column gap separates callouts from code in some books.
        # Trim it only when other lines in the same block establish that gap.
        callout_indents = [len(source) - len(source.lstrip(" "))
                           for source, callout, _, _ in source_lines if callout]
        if (any(not callout for _, callout, _, _ in source_lines)
                and callout_indents and min(callout_indents) == 1):
            source_lines = [
                (source[1:], callout, x, width) if callout and source.startswith(" ")
                else (source, callout, x, width)
                for source, callout, x, width in source_lines
            ]
        anchor = next(
            (index for index, (source, _, _, _) in enumerate(source_lines)
             if _CODE_START.match(source.lstrip()) and len(_code_line_key(source)) >= 8),
            None,
        )
        if anchor is None:
            run_x = previous_code_bottom = None
            continue
        block_x = min(item[2] for item in source_lines)
        if (previous_code_bottom is not None and run_x is not None
                and 0 <= block["bbox"][1] - previous_code_bottom <= 16):
            block_x = min(block_x, run_x)
        run_x = block_x
        previous_code_bottom = block["bbox"][3]

        def matching_line(source: str, callout: bool, index: int) -> bool:
            expected = _code_line_key(source)
            rendered_line = rendered[index].rstrip("\r\n")
            actuals = [_code_line_key(rendered_line)]
            if "*" not in source:
                actuals.append(_code_line_key(rendered_line, markdown=True))
            return any(actual == expected or (callout and actual.startswith(callout + " ")
                                              and actual[len(callout) + 1:] == expected)
                       for actual in actuals)

        def match_block(first: int) -> tuple[list[tuple[int, tuple[str, bool, float, float]]], int, int]:
            replacements = [(first, source_lines[anchor])]
            cursor = first + 1
            gaps = 0
            for source_line in source_lines[anchor + 1:]:
                source, callout, _, _ = source_line
                stop = min(len(rendered), cursor + max(8, len(source_lines) * 3))
                found = next(
                    (index for index in range(cursor, stop) if matching_line(source, callout, index)),
                    None,
                )
                if found is not None:
                    gaps += found - cursor
                    replacements.append((found, source_line))
                    cursor = found + 1
            return replacements, cursor, gaps

        candidates = [
            match_block(index) for index in range(search_from, len(rendered))
            if matching_line(source_lines[anchor][0], source_lines[anchor][1], index)
        ]
        if not candidates:
            continue
        best_score = max((len(matches), -gaps) for matches, _, gaps in candidates)
        best = [(matches, cursor) for matches, cursor, gaps in candidates
                if (len(matches), -gaps) == best_score]
        if len(best) != 1:
            continue
        replacements, cursor = best[0]
        for index, (source, _, code_x, code_width) in replacements:
            key = _code_line_key(source)
            if (source_counts[key] > 1 and
                    max(rendered_counts[key], rendered_markdown_counts[key]) < source_counts[key]):
                continue
            newline = "\r\n" if rendered[index].endswith("\r\n") else "\n" if rendered[index].endswith("\n") else ""
            source_indent = len(source) - len(source.lstrip(" "))
            rendered_indent = len(rendered[index]) - len(rendered[index].lstrip(" "))
            ref_indent = reference_indents[key].pop(0) if reference_indents[key] else 0
            positioned_indent = round((code_x - block_x) / code_width)
            if not 2 <= positioned_indent <= 16 or rendered_indent >= 2:
                positioned_indent = 0
            # Text-layer leading spaces signal flattened lines, but may include
            # page-column padding. Use a small floor only if no other source
            # layout already establishes indentation.
            reference_floor = 2 if (ref_indent >= 2 and rendered_indent < 2
                                    and source_indent < 2 and positioned_indent < 2) else 0
            indent = max(rendered_indent, positioned_indent, source_indent, reference_floor)
            rendered[index] = " " * indent + source.lstrip(" ") + newline
        search_from = cursor
    for index, line in enumerate(rendered):
        stripped = line.lstrip(" ")
        key = _code_line_key(line)
        if (len(line) - len(stripped) < 2 and _CLEAR_CODE_LINE.match(stripped)
                and fixed_source_counts[key] == rendered_counts[key] == 1
                and key in reference_has_margin):
            rendered[index] = "  " + stripped
    return "".join(rendered)


def is_excluded_title(title: str) -> bool:
    """Front/back-matter outline titles (cover, contents, index, …)."""
    return bool(_EXCLUDED_TITLES.fullmatch(re.sub(r"\s+", " ", title).strip()))


def _toc_line(line: str) -> re.Match[str] | None:
    # Markdown bold markers wrap some TOC lines ("**Part I . . .** **11**").
    return _TOC_LINE.fullmatch(line.replace("*", ""))


def detect_toc_page(text: str) -> bool:
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return False
    matches = sum(bool(_toc_line(line)) for line in lines)
    return matches >= 2 and matches / len(lines) >= 0.25


def parse_toc_page(text: str) -> list[TocEntry]:
    return [
        TocEntry(m.group("title").strip(), m.group("label"))
        for line in text.splitlines()
        if (m := _toc_line(line))
    ]


def detect_index_page(text: str) -> bool:
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return False
    matches = sum(bool(_INDEX_LINE.fullmatch(line)) for line in lines)
    return matches >= 3 and matches / len(lines) >= 0.35


def parse_index_page(text: str) -> list[tuple[str, tuple[str, ...]]]:
    result: list[tuple[str, tuple[str, ...]]] = []
    for line in text.splitlines():
        match = _INDEX_LINE.fullmatch(line)
        if not match:
            continue
        labels: list[str] = []
        for value in re.split(r"[,;]", match.group("refs")):
            ends = re.split(r"[-–]", value.strip())
            if len(ends) == 2 and int(ends[1]) - int(ends[0]) <= 20:
                labels.extend(str(n) for n in range(int(ends[0]), int(ends[1]) + 1))
            elif len(ends) == 1:
                labels.append(ends[0].strip())
        result.append((match.group("term").strip(), tuple(labels)))
    return result


def _infer_labels(
    raw_pages: list[str], outline: tuple[OutlineEntry, ...], pdf_labels: list[str] | None
) -> tuple[list[str], list[bool], list[str | None]]:
    printed = [capture_printed_number(text) for text in raw_pages]
    if pdf_labels:
        return pdf_labels, [False] * len(raw_pages), printed

    offsets: list[int] = []
    for physical, label in enumerate(printed, 1):
        if label and label.isdecimal():
            offsets.append(physical - int(label))

    # The TOC's printed pages can establish the offset when running folios are absent.
    by_title = {re.sub(r"\W+", "", e.title.casefold()): e.page for e in outline}
    for text in raw_pages:
        if not detect_toc_page(text):
            continue
        for entry in parse_toc_page(text):
            physical = by_title.get(re.sub(r"\W+", "", entry.title.casefold()))
            if physical and entry.printed_label.isdecimal():
                offsets.append(physical - int(entry.printed_label))

    selected_offset: int | None = None
    reliable = False
    if offsets:
        counts = Counter(offsets)
        selected_offset, hits = counts.most_common(1)[0]
        reliable = hits >= 2 and hits / len(offsets) >= 0.6

    labels: list[str] = []
    uncertain: list[bool] = []
    for physical, observed in enumerate(printed, 1):
        if observed:
            labels.append(observed)
            uncertain.append(False)
        elif selected_offset is not None and physical - selected_offset > 0:
            labels.append(str(physical - selected_offset))
            uncertain.append(not reliable)
        else:
            labels.append(str(physical))
            uncertain.append(True)
    return labels, uncertain, printed


def parse_pdf(path: str | Path) -> ParsedBook:
    """Parse a text PDF page by page; warn rather than fail for scans.

    PyMuPDF supplies labels/outline and a text-layer check. pymupdf4llm
    supplies Markdown headings; a PyMuPDF text fallback keeps malformed layout
    pages readable. It never performs OCR.
    """
    import pymupdf as fitz

    source = Path(path)
    warnings: list[str] = []
    with fitz.open(source) as doc:
        if not doc.is_pdf or doc.page_count == 0:
            raise ValueError("A nonempty PDF is required")
        plain = [page.get_text("text", sort=True) for page in doc]
        markdown = list(plain)
        try:
            import pymupdf4llm

            blocks = pymupdf4llm.to_markdown(str(source), page_chunks=True)
            if isinstance(blocks, list) and len(blocks) == len(plain):
                markdown = [
                    _restore_code_layout(page, _normalize_layout_spacing(str(block.get("text", ""))), text)
                    for page, block, text in zip(doc, blocks, plain, strict=True)
                ]
            else:
                warnings.append("Markdown layout extraction fell back to the PDF text layer.")
        except (ImportError, RuntimeError, ValueError, TypeError, KeyError):
            warnings.append("Markdown layout extraction fell back to the PDF text layer.")

        toc = tuple(
            OutlineEntry(int(level), str(title).strip(), int(page))
            for level, title, page, *_ in doc.get_toc()
            if 1 <= int(page) <= doc.page_count
        )
        has_pdf_labels = bool(doc.get_page_labels())
        pdf_labels = [page.get_label() or str(i) for i, page in enumerate(doc, 1)] if has_pdf_labels else None

    textful = sum(len(re.sub(r"\s+", "", text)) >= 40 for text in plain)
    if textful < math.ceil(len(plain) * 0.5):
        warnings.append("Most pages lack a usable text layer. This may be a scanned PDF; OCR is not available.")

    labels, uncertain, printed = _infer_labels(plain, toc, pdf_labels)
    cleaned = strip_running_matter(markdown)
    pages = tuple(
        ParsedPage(i, labels[i - 1], cleaned[i - 1], markdown[i - 1], printed[i - 1], uncertain[i - 1])
        for i in range(1, len(markdown) + 1)
    )
    certain_labels = [page for page in pages if not page.label_uncertain]
    label_counts = Counter(page.label.casefold() for page in certain_labels)
    label_lookup = {
        page.label.casefold(): page.page for page in certain_labels
        if label_counts[page.label.casefold()] == 1
    }
    toc_entries = tuple(
        replace(entry, page=label_lookup.get(entry.printed_label.casefold()))
        for page in pages if detect_toc_page(page.raw_markdown)
        for entry in parse_toc_page(page.raw_markdown)
    )
    index_terms = tuple(
        IndexTerm(term, tuple(p for label in refs if (p := label_lookup.get(label.casefold())) is not None), refs)
        for page in pages if detect_index_page(page.raw_markdown)
        for term, refs in parse_index_page(page.raw_markdown)
    )
    parsed = ParsedBook(pages, toc, toc_entries, index_terms, tuple(warnings))
    suggestion = suggest_page_range(parsed)
    return select_pages(parsed, suggestion.start, suggestion.end, exclude_overrides=suggestion.excluded_reasons)


def suggest_page_range(parsed: ParsedBook) -> RangeSuggestion:
    """Give each excluded page one visible reason; keep prefaces/conclusions."""
    reasons: dict[int, str] = {}
    total = parsed.page_count
    if total == 0:
        return RangeSuggestion(0, 0, frozenset(), {}, parsed.warnings)

    top_level = [entry for entry in parsed.outline if entry.level == 1]
    for i, entry in enumerate(top_level):
        # Only top-level entries name front/back matter. Nested titles such as
        # "References" or "Notes" are ordinary sections inside a chapter.
        if entry.level != 1 or not is_excluded_title(entry.title):
            continue
        following = top_level[i + 1].page if i + 1 < len(top_level) else total + 1
        # Nested headings on the same page do not end a top-level section.
        for physical in range(entry.page, min(total + 1, following)):
            reasons[physical] = entry.title

    if top_level and top_level[0].page > 1 and is_excluded_title(top_level[0].title):
        # The outline opens with front matter, so the unbookmarked pages
        # before it are the cover, title and copyright pages.
        for physical in range(1, min(top_level[0].page, total + 1)):
            reasons.setdefault(physical, "Cover and title pages")

    for page in parsed.pages:
        if detect_toc_page(page.raw_markdown):
            reasons[page.page] = "Contents"
        elif detect_index_page(page.raw_markdown):
            reasons[page.page] = "Index"
        elif len(re.sub(r"\s+", "", page.markdown)) < 30:
            reasons.setdefault(page.page, "Blank or near-empty")

    if not reasons and total > 5 and not parsed.outline and not parsed.toc_entries:
        for physical in range(1, min(3, total) + 1):
            reasons[physical] = "Front matter (suggested)"
        for physical in range(max(1, total - 1), total + 1):
            reasons[physical] = "Back matter (suggested)"

    selected = frozenset(p for p in range(1, total + 1) if p not in reasons)
    if selected:
        start, end = min(selected), max(selected)
    else:
        start, end = 1, total
    return RangeSuggestion(start, end, selected, reasons, parsed.warnings)


def select_pages(
    parsed: ParsedBook,
    start: int,
    end: int,
    *,
    include_overrides: Iterable[int] = (),
    exclude_overrides: dict[int, str] | None = None,
) -> ParsedBook:
    """Apply a user range and per-page choices without mutating the parse result."""
    if parsed.page_count and not (1 <= start <= end <= parsed.page_count):
        raise ValueError("Page range must be within the PDF")
    included = set(include_overrides)
    excluded = (
        dict(exclude_overrides) if exclude_overrides is not None
        else {page.page: page.exclusion_reason for page in parsed.pages
              if not page.included and page.exclusion_reason}
    )
    if any(p < 1 or p > parsed.page_count for p in included | set(excluded)):
        raise ValueError("Page override is outside the PDF")
    pages = tuple(
        replace(
            page,
            included=(start <= page.page <= end and page.page not in excluded) or page.page in included,
            exclusion_reason=None if page.page in included else excluded.get(page.page) or (
                "Outside selected range" if not start <= page.page <= end else None
            ),
        )
        for page in parsed.pages
    )
    return replace(parsed, pages=pages)


def _outline_chapters(outline: Sequence[OutlineEntry]) -> list[tuple[int, str]]:
    """Top-level outline entries, opening "Part …" containers into their chapters.

    In a Part → Chapter book the top level holds only a few parts. Treating each
    part as one chapter yields 50–70-page "chapters" that are later cut at
    arbitrary token limits, so the study map and "chapter N" questions would not
    match the book. A part's own title pages open its first chapter.
    """
    result: list[tuple[int, str]] = []
    for i, entry in enumerate(outline):
        if entry.level != 1 or is_excluded_title(entry.title):
            continue
        children: list[OutlineEntry] = []
        for child in outline[i + 1:]:
            if child.level <= 1:
                break
            if child.level == 2 and not is_excluded_title(child.title):
                children.append(child)
        if children and _CONTAINER_TITLE.match(entry.title.strip()):
            result.append((entry.page, children[0].title))
            result.extend((child.page, child.title) for child in children[1:])
        else:
            result.append((entry.page, entry.title))
    return result


def _chapter_sources(parsed: ParsedBook) -> tuple[str, list[tuple[int, str]]]:
    selected = sorted(parsed.included_pages)

    def advance(entries: list[tuple[int, str]]) -> list[tuple[int, str]]:
        mapped: list[tuple[int, str]] = []
        for i, (start, title) in enumerate(entries):
            stop = entries[i + 1][0] if i + 1 < len(entries) else parsed.page_count + 1
            first = next((page for page in selected if start <= page < stop), None)
            if first is not None:
                mapped.append((first, title))
        return mapped

    outline = advance(_outline_chapters(parsed.outline))
    if outline:
        return "outline", outline
    toc_entries = [(int(e.page), e.title) for e in parsed.toc_entries if e.page is not None]
    toc = advance(sorted(toc_entries))
    if toc:
        return "toc", toc
    headings = [
        (p.page, m.group(1).strip()) for p in parsed.pages if p.included
        for m in list(_HEADING.finditer(p.markdown))[:1]
    ]
    if headings:
        return "headings", headings
    return "windows", [(p, f"Pages {p}–{min(p + 14, parsed.page_count)}") for p in sorted(selected)[::15]]


def detect_chapters(parsed: ParsedBook, *, max_tokens: int = 30_000) -> list[ChapterSpan]:
    """Outline → TOC → headings → 15-page windows, then split oversized spans."""
    if max_tokens < 200:
        raise ValueError("max_tokens must allow room for page tags")
    text_budget = max_tokens - 100
    selected = sorted(parsed.included_pages)
    if not selected:
        return []
    method, sources = _chapter_sources(parsed)
    sources = sorted({page: title for page, title in sources}.items())
    if not sources or sources[0][0] > selected[0]:
        sources.insert(0, (selected[0], "Opening"))
    spans: list[ChapterSpan] = []
    for i, (start, title) in enumerate(sources):
        end = sources[i + 1][0] - 1 if i + 1 < len(sources) else selected[-1]
        if any(start <= p <= end for p in selected):
            spans.append(ChapterSpan(len(spans) + 1, title, start, end, method))

    result: list[ChapterSpan] = []
    for span in spans:
        pages = [p for p in parsed.pages if p.included and span.page_start <= p.page <= span.page_end]
        groups: list[list[tuple[int, int, int]]] = []
        group: list[tuple[int, int, int]] = []
        tokens = 0
        for page in pages:
            for start, end in _split_ranges(page.markdown, text_budget):
                piece_tokens = estimate_tokens(page.markdown[start:end])
                if group and tokens + piece_tokens > text_budget:
                    groups.append(group)
                    group, tokens = [], 0
                group.append((page.page, start, end))
                tokens += piece_tokens
        if group:
            groups.append(group)
        for part, group in enumerate(groups, 1):
            result.append(ChapterSpan(
                idx=len(result) + 1,
                title=span.title if len(groups) == 1 else f"{span.title} · Part {part}",
                page_start=group[0][0],
                page_end=group[-1][0],
                method=method,
                parent_idx=span.idx,
                part=part,
                parts=len(groups),
                slices=tuple(group),
            ))
    return result


def _split_ranges(text: str, max_tokens: int) -> list[tuple[int, int]]:
    """Prefer headings, then paragraphs, then sentences for oversized pages."""
    if not text:
        return []
    if estimate_tokens(text) <= max_tokens:
        return [(0, len(text))]
    max_chars = max(1, int(max_tokens * 3.4))
    ranges: list[tuple[int, int]] = []
    start = 0
    while start < len(text):
        limit = min(len(text), start + max_chars)
        if limit == len(text):
            end = limit
        else:
            candidates: list[int] = []
            for pattern in (r"\n#{1,2}\s", r"\n\s*\n", r"[.!?]\s", r"\s"):
                candidates = [m.start() + 1 for m in re.finditer(pattern, text[start:limit])
                              if m.start() >= max_chars // 2]
                if candidates:
                    break
            end = start + candidates[-1] if candidates else limit
        ranges.append((start, end))
        start = end
    return ranges


def _split_text(text: str, max_tokens: int) -> list[str]:
    """Split very long pages at paragraph/sentence/word boundaries."""
    if estimate_tokens(text) <= max_tokens:
        return [text] if text.strip() else []
    paragraphs = re.split(r"\n\s*\n", text)
    pieces: list[str] = []
    for paragraph in paragraphs:
        if estimate_tokens(paragraph) <= max_tokens:
            pieces.append(paragraph)
            continue
        sentences = re.split(r"(?<=[.!?])\s+", paragraph)
        for sentence in sentences:
            if estimate_tokens(sentence) <= max_tokens:
                pieces.append(sentence)
                continue
            words = sentence.split()
            batch: list[str] = []
            for word in words:
                if batch and estimate_tokens(" ".join(batch + [word])) > max_tokens:
                    pieces.append(" ".join(batch))
                    batch = []
                batch.append(word)
            if batch:
                pieces.append(" ".join(batch))
    return [piece for piece in pieces if piece.strip()]


def make_chunks(
    parsed: ParsedBook,
    chapters: Iterable[ChapterSpan],
    *,
    target_tokens: int = 650,
    max_tokens: int = 800,
) -> list[Chunk]:
    """Create 500–800 token targets; never mix chapters or excluded pages."""
    if not 1 <= target_tokens <= max_tokens:
        raise ValueError("target_tokens must be between 1 and max_tokens")
    result: list[Chunk] = []
    for chapter in chapters:
        current: list[str] = []
        first = last = 0
        tokens = 0

        def flush() -> None:
            nonlocal current, first, last, tokens
            if current:
                result.append(Chunk(chapter.idx, first, last, "\n\n".join(current)))
                current, first, last, tokens = [], 0, 0, 0

        page_by_number = {page.page: page for page in parsed.pages}
        slices = chapter.slices or tuple(
            (page.page, 0, len(page.markdown)) for page in parsed.pages
            if page.included and chapter.page_start <= page.page <= chapter.page_end
        )
        for physical, start, end in slices:
            page = page_by_number[physical]
            if not page.included:
                continue
            for piece in _split_text(page.markdown[start:end], max_tokens - 8):
                tagged = f"[p.{physical}] {piece}"
                piece_tokens = estimate_tokens(tagged)
                if current and (tokens + piece_tokens > max_tokens or tokens >= target_tokens):
                    flush()
                if not current:
                    first = physical
                current.append(tagged)
                last = physical
                tokens += piece_tokens
        flush()
    return result
