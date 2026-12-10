"""Build citable Claude documents and map API locations to physical PDF pages."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Mapping, Sequence
import unicodedata


_TAG = re.compile(r"\[p\.(\d+)\]\s*", re.I)


def _normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


@dataclass(frozen=True)
class CitableDocument:
    document: dict[str, Any]
    kind: str
    block_pages: tuple[int, ...] = ()
    page_starts: tuple[tuple[int, int], ...] = ()


def retrieved_document(chunks: Sequence[str], included: set[int]) -> CitableDocument | None:
    segments: list[tuple[int, str]] = []
    for chunk in chunks:
        matches = list(_TAG.finditer(chunk))
        for index, match in enumerate(matches):
            page = int(match.group(1))
            text = chunk[
                match.end() : matches[index + 1].start() if index + 1 < len(matches) else len(chunk)
            ].strip()
            if page in included and text:
                segments.append((page, text))
    if not segments:
        return None
    blocks = [{"type": "text", "text": text} for _, text in segments]
    pages = [page for page, _ in segments]
    return CitableDocument(
        {
            "type": "document",
            "source": {"type": "content", "content": blocks},
            "citations": {"enabled": True},
        },
        "retrieved",
        tuple(pages),
    )


def book_document(pages: Sequence[Mapping[str, Any]], *, cache: bool = True) -> CitableDocument | None:
    pieces: list[str] = []
    starts: list[tuple[int, int]] = []
    length = 0
    for row in sorted(pages, key=lambda item: int(item["page"])):
        if not row.get("included"):
            continue
        markdown = str(row.get("markdown") or "").strip()
        if not markdown:
            continue
        if pieces:
            length += 2
        starts.append((length, int(row["page"])))
        pieces.append(markdown)
        length += len(markdown)
    if not pieces:
        return None
    document = {
        "type": "document",
        "source": {"type": "text", "media_type": "text/plain", "data": "\n\n".join(pieces)},
        "citations": {"enabled": True},
    }
    if cache:
        document["cache_control"] = {"type": "ephemeral", "ttl": "1h"}
    return CitableDocument(document, "book", page_starts=tuple(starts))


def citation_to_page(raw: Mapping[str, Any], source: CitableDocument) -> dict[str, Any] | None:
    if (
        raw.get("document_index") != 0
        or not isinstance(raw.get("cited_text"), str)
        or not raw["cited_text"].strip()
    ):
        return None
    if source.kind == "retrieved" and raw.get("type") == "content_block_location":
        start, end = raw.get("start_block_index"), raw.get("end_block_index")
        if (
            not isinstance(start, int)
            or not isinstance(end, int)
            or not 0 <= start < end <= len(source.block_pages)
        ):
            return None
        cited_pages = sorted(set(source.block_pages[start:end]))
        page_start, page_end = cited_pages[0], cited_pages[-1]
        blocks = source.document["source"]["content"][start:end]
        matches = _normalized(raw["cited_text"]) in _normalized(" ".join(block["text"] for block in blocks))
    elif source.kind == "book" and raw.get("type") == "char_location":
        start, end = raw.get("start_char_index"), raw.get("end_char_index")
        text = source.document["source"]["data"]
        if not isinstance(start, int) or not isinstance(end, int) or not 0 <= start < end <= len(text):
            return None
        cited_pages = []
        for index, (page_start_offset, page) in enumerate(source.page_starts):
            page_end_offset = (
                source.page_starts[index + 1][0] - 2 if index + 1 < len(source.page_starts) else len(text)
            )
            if start < page_end_offset and end > page_start_offset:
                cited_pages.append(page)
        if not cited_pages:
            return None
        page_start, page_end = cited_pages[0], cited_pages[-1]
        matches = _normalized(text[start:end]) == _normalized(raw["cited_text"])
    else:
        return None
    citation = {
        "page": page_start,
        "page_start": page_start,
        "page_end": page_end,
        "pages": cited_pages,
        "cited_text": raw["cited_text"],
        "branch": source.kind,
        "document_kind": source.kind,
        "verified": matches,
    }
    if not matches:
        citation["verification_error"] = "cited_text_mismatch"
    return citation
