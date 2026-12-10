"""Deterministic examples from the included text of one chapter."""

from __future__ import annotations

import re
from typing import Any, Mapping, Sequence


_FENCE = re.compile(r"(?ms)^\s*```[^\n]*\n(.*?)\n\s*```\s*$")
_SHELL = re.compile(r"(?m)^\s*(?:>>>|\.\.\.|[$%]|In \[\d+\]:)\s*\S.*$")
_WORKED = re.compile(r"(?im)^\s*(?:example|worked example)\s*\d+\s*[.:)]\s*\S.*$")
_NUMBERED = re.compile(r"(?m)^\s*\d{1,2}[.)]\s+\S.*$")
_WORKED_DETAIL = re.compile(r"(?:\b\d+\s*[+*/=×÷^-]\s*\d+\b|\b\w+\s*=\s*\d+\b)")


def _trim(text: str) -> str:
    return text.strip()[:3000].strip()


def find_candidates(pages: Sequence[Mapping[str, Any]], allowed: set[int]) -> list[dict[str, Any]]:
    found: list[tuple[int, int, dict[str, Any]]] = []
    seen: set[str] = set()
    for row in pages:
        page = int(row["page"])
        if page not in allowed:
            continue
        markdown = str(row.get("markdown") or "")
        matches: list[tuple[int, str, str]] = []
        for match in _FENCE.finditer(markdown):
            matches.append((match.start(), "code", _trim(match.group(1))))
        shell_lines = list(_SHELL.finditer(markdown))
        for match in shell_lines:
            matches.append((match.start(), "shell", _trim(match.group())))
        for match in _WORKED.finditer(markdown):
            end = markdown.find("\n\n", match.end())
            matches.append(
                (
                    match.start(),
                    "worked",
                    _trim(markdown[match.start() : end if end >= 0 else match.end() + 300]),
                )
            )
        numbered = list(_NUMBERED.finditer(markdown))
        if len(numbered) >= 2 and any(_WORKED_DETAIL.search(match.group()) for match in numbered):
            for match in numbered:
                matches.append((match.start(), "worked", _trim(match.group())))
        for offset, kind, text in matches:
            key = re.sub(r"\s+", " ", text).casefold()
            if len(text) < 8 or key in seen:
                continue
            seen.add(key)
            found.append((page, offset, {"page": page, "kind": kind, "text": text}))
    found.sort(key=lambda item: (item[0], item[1]))
    return [candidate for _, _, candidate in found[:3]]


def selection_on_page(text: str, page_markdown: str) -> bool:
    """Allow PDF whitespace and prose Markdown without changing code operators."""

    def compact(value: str) -> str:
        return re.sub(r"\s+", "", value).casefold()

    selected = compact(text)
    if len(selected) < 8:
        return False
    lines: list[str] = []
    in_code = False
    for line in page_markdown.splitlines():
        if re.match(r"^\s*```", line):
            in_code = not in_code
            continue
        if not in_code:
            line = re.sub(r"^\s*#{1,6}\s+", "", line)
            line = re.sub(r"(?<!\w)(\*\*|__)(\S(?:.*?\S)?)\1(?!\w)", r"\2", line)
            line = re.sub(r"(?<!\w)(\*|_)(\S(?:.*?\S)?)\1(?!\w)", r"\2", line)
            line = re.sub(r"`([^`]+)`", r"\1", line)
        lines.append(line)
    return selected in compact("\n".join(lines))
