"""Restore fixed-pitch code block indentation lost during PDF-to-Markdown conversion."""

from __future__ import annotations

from collections import Counter, defaultdict
import re
from typing import Any


_CODE_START = re.compile(
    r"^(?:>>>|\.\.\.|(?:async\s+)?def\s|class\s|for\s|if\s|elif\s|else\s*:|"
    r"while\s|return\b|print\s*\(|import\s|from\s|assert\s|with\s|try\s*:|except\b|"
    r"[A-Za-z_]\w*(?:\[[^]]+\])?\s*(?:=|\+=|-=)|#\s*\w)"
)
_MARKDOWN_EMPHASIS = re.compile(r"(?<![\w*])(\*{1,2})(?=\S)(.+?)(?<=\S)\1(?![\w*])")
_MARKDOWN_CODE = re.compile(r"`([^`]+)`")
_CLEAR_CODE_LINE = re.compile(r"^(?:>>>|#!|#\s|import\s)")

_SourceLine = tuple[str, str, float, float]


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

            def _replace(match: re.Match[str], grp: int = content_group, q: set[int] = quoted) -> str:
                if match.start() not in q and match.end() - 1 not in q:
                    return match.group(grp)
                return match.group()

            text = pattern.sub(_replace, text)
    quoted = _quoted_positions(text)
    key: list[str] = []
    for index, char in enumerate(text):
        if not char.isspace() or index in quoted:
            key.append(char)
        elif key and (key[-1].isalnum() or key[-1] == "_"):
            following = next((value for value in text[index + 1 :] if not value.isspace()), "")
            if following.isalnum() or following == "_":
                if key[-1] != " ":
                    key.append(" ")
    return "".join(key)


def _matching_line(rendered: list[str], source: str, callout: str, index: int) -> bool:
    expected = _code_line_key(source)
    rendered_line = rendered[index].rstrip("\r\n")
    actuals = [_code_line_key(rendered_line)]
    if "*" not in source:
        actuals.append(_code_line_key(rendered_line, markdown=True))
    return any(
        actual == expected
        or (bool(callout) and actual.startswith(callout + " ") and actual[len(callout) + 1 :] == expected)
        for actual in actuals
    )


def _match_block(
    rendered: list[str],
    source_lines: list[_SourceLine],
    anchor: int,
    first: int,
) -> tuple[list[tuple[int, _SourceLine]], int, int]:
    replacements: list[tuple[int, _SourceLine]] = [(first, source_lines[anchor])]
    cursor = first + 1
    gaps = 0
    for source_line in source_lines[anchor + 1 :]:
        source, callout, _, _ = source_line
        stop = min(len(rendered), cursor + max(8, len(source_lines) * 3))
        found = next(
            (index for index in range(cursor, stop) if _matching_line(rendered, source, callout, index)),
            None,
        )
        if found is not None:
            gaps += found - cursor
            replacements.append((found, source_line))
            cursor = found + 1
    return replacements, cursor, gaps


def _extract_block_code_lines(block: dict[str, Any]) -> tuple[list[_SourceLine], int, int]:
    source_lines: list[_SourceLine] = []
    fixed_chars = other_chars = 0
    for line in block.get("lines", []):
        fragments: list[str] = []
        callout_glyph = ""
        code_x: float | None = None
        code_width: float | None = None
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
    return source_lines, fixed_chars, other_chars


def _restore_code_layout(page: Any, markdown: str, plain_text: str) -> str:
    """Restore fixed-pitch source lines where Markdown lost Python indentation.

    Only lines matched to a positioned PDF text block are replaced. Other
    Markdown, including prose headings and tables, remains as extracted.
    """
    rendered = markdown.splitlines(keepends=True)
    reference_indents: dict[str, list[int]] = defaultdict(list)
    for line in plain_text.splitlines():
        reference_indents[_code_line_key(line)].append(len(line) - len(line.lstrip(" ")))
    reference_has_margin = {
        key for key, indents in reference_indents.items() if any(indent >= 2 for indent in indents)
    }
    blocks = page.get_text("dict", sort=True)["blocks"]
    source_counts: Counter[str] = Counter()
    fixed_source_counts: Counter[str] = Counter()
    for block in blocks:
        for line in block.get("lines", []):
            source = "".join(
                span["text"]
                for span in line["spans"]
                if "wingding" not in span["font"].casefold() and "dingbat" not in span["font"].casefold()
            )
            if _CODE_START.match(source.lstrip()):
                key = _code_line_key(source)
                source_counts[key] += 1
                fixed_chars = sum(
                    len(span["text"])
                    for span in line["spans"]
                    if "mono" in span["font"].casefold() or span["flags"] & 8
                )
                if fixed_chars >= 3 * (len(source) - fixed_chars):
                    fixed_source_counts[key] += 1
    rendered_counts = Counter(_code_line_key(line) for line in rendered)
    rendered_markdown_counts = Counter(_code_line_key(line, markdown=True) for line in rendered)
    search_from = 0
    run_x: float | None = None
    previous_code_bottom: float | None = None
    for block in blocks:
        source_lines, fixed_chars, other_chars = _extract_block_code_lines(block)
        if not source_lines or fixed_chars < 3 * other_chars:
            run_x = previous_code_bottom = None
            continue
        # A one-space column gap separates callouts from code in some books.
        # Trim it only when other lines in the same block establish that gap.
        callout_indents = [
            len(source) - len(source.lstrip(" ")) for source, callout, _, _ in source_lines if callout
        ]
        if (
            any(not callout for _, callout, _, _ in source_lines)
            and callout_indents
            and min(callout_indents) == 1
        ):
            source_lines = [
                (source[1:], callout, x, width)
                if callout and source.startswith(" ")
                else (source, callout, x, width)
                for source, callout, x, width in source_lines
            ]
        anchor = next(
            (
                index
                for index, (source, _, _, _) in enumerate(source_lines)
                if _CODE_START.match(source.lstrip()) and len(_code_line_key(source)) >= 8
            ),
            None,
        )
        if anchor is None:
            run_x = previous_code_bottom = None
            continue
        block_x = min(item[2] for item in source_lines)
        if (
            previous_code_bottom is not None
            and run_x is not None
            and 0 <= block["bbox"][1] - previous_code_bottom <= 16
        ):
            block_x = min(block_x, run_x)
        run_x = block_x
        previous_code_bottom = block["bbox"][3]

        candidates = [
            _match_block(rendered, source_lines, anchor, index)
            for index in range(search_from, len(rendered))
            if _matching_line(rendered, source_lines[anchor][0], source_lines[anchor][1], index)
        ]
        if not candidates:
            continue
        best_score = max((len(matches), -gaps) for matches, _, gaps in candidates)
        best = [
            (matches, cursor) for matches, cursor, gaps in candidates if (len(matches), -gaps) == best_score
        ]
        if len(best) != 1:
            continue
        replacements, cursor = best[0]
        for index, (source, _, code_x, code_width) in replacements:
            key = _code_line_key(source)
            if (
                source_counts[key] > 1
                and max(rendered_counts[key], rendered_markdown_counts[key]) < source_counts[key]
            ):
                continue
            newline = (
                "\r\n" if rendered[index].endswith("\r\n") else "\n" if rendered[index].endswith("\n") else ""
            )
            source_indent = len(source) - len(source.lstrip(" "))
            rendered_indent = len(rendered[index]) - len(rendered[index].lstrip(" "))
            ref_indent = reference_indents[key].pop(0) if reference_indents[key] else 0
            positioned_indent = round((code_x - block_x) / code_width)
            if not 2 <= positioned_indent <= 16 or rendered_indent >= 2:
                positioned_indent = 0
            # Text-layer leading spaces signal flattened lines, but may include
            # page-column padding. Use a small floor only if no other source
            # layout already establishes indentation.
            reference_floor = (
                2
                if (ref_indent >= 2 and rendered_indent < 2 and source_indent < 2 and positioned_indent < 2)
                else 0
            )
            indent = max(rendered_indent, positioned_indent, source_indent, reference_floor)
            rendered[index] = " " * indent + source.lstrip(" ") + newline
        search_from = cursor
    for index, line in enumerate(rendered):
        stripped = line.lstrip(" ")
        key = _code_line_key(line)
        if (
            len(line) - len(stripped) < 2
            and _CLEAR_CODE_LINE.match(stripped)
            and fixed_source_counts[key] == rendered_counts[key] == 1
            and key in reference_has_margin
        ):
            rendered[index] = "  " + stripped
    return "".join(rendered)
