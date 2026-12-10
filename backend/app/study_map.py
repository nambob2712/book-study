"""Deterministic study-map requests, citation checks, and glossary merging.

LLM calls are injected callbacks. This module never reads keys or starts a
network request; the provider adapter owns retries, accounting, and caching.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any, Callable, Iterable, Mapping, Sequence

import numpy as np

from .pdf_ingest import ChapterSpan, IndexTerm, ParsedBook, estimate_tokens


_CITATION = re.compile(r"\[p\.(\d+)\]", re.I)
_PROMPTS = Path(__file__).resolve().parents[2] / "prompts"


@dataclass(frozen=True)
class StudyRequest:
    prompt: str
    cache_key: str
    allowed_pages: frozenset[int]
    payload: dict[str, Any]


def cache_key(payload: Mapping[str, Any], *, prompt_version: str, model_id: str) -> str:
    """Hash only stable, source-controlled inputs. Page choices affect the hash."""
    encoded = json.dumps(
        {"payload": payload, "prompt_version": prompt_version, "model_id": model_id},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


def _prompt(name: str) -> str:
    if name not in {"chapter-v1", "chapter-merge-v1", "book-v1"}:
        raise ValueError("Unknown prompt version")
    return (_PROMPTS / f"{name}.txt").read_text(encoding="utf-8")


def chapter_input(parsed: ParsedBook, chapter: ChapterSpan, *, max_tokens: int = 30_000) -> dict[str, Any]:
    """Include only selected pages and index candidates mapped into this part."""
    page_by_number = {page.page: page for page in parsed.pages}
    slices = chapter.slices or tuple(
        (page.page, 0, len(page.markdown))
        for page in parsed.pages
        if page.included and chapter.page_start <= page.page <= chapter.page_end
    )
    portions = [
        (physical, page_by_number[physical].markdown[start:end])
        for physical, start, end in slices
        if page_by_number[physical].included
    ]
    if not portions:
        raise ValueError("Chapter has no included pages")
    tagged = "\n\n".join(f"[p.{physical}]\n{text}" for physical, text in portions)
    if estimate_tokens(tagged) > max_tokens:
        raise ValueError("Chapter exceeds the model input limit; split it first")
    allowed = {physical for physical, _ in portions}
    candidates = sorted(
        {term.term for term in parsed.index_terms if allowed.intersection(term.pages)},
        key=lambda term: (term.casefold(), term),
    )
    return {
        "chapter_idx": chapter.idx,
        "title": chapter.title,
        "page_start": chapter.page_start,
        "page_end": chapter.page_end,
        "pages": sorted(allowed),
        "candidate_index_terms": candidates,
        "text": tagged,
    }


def build_chapter_request(
    parsed: ParsedBook, chapter: ChapterSpan, *, model_id: str, max_tokens: int = 30_000
) -> StudyRequest:
    payload = chapter_input(parsed, chapter, max_tokens=max_tokens)
    prompt = (
        _prompt("chapter-v1") + "\n\nINPUT JSON:\n" + json.dumps(payload, ensure_ascii=False, sort_keys=True)
    )
    return StudyRequest(
        prompt,
        cache_key(payload, prompt_version="chapter-v1", model_id=model_id),
        frozenset(payload["pages"]),
        payload,
    )


def _cited_pages(value: Any) -> list[int]:
    if value is None:
        return []
    if isinstance(value, int) and not isinstance(value, bool):
        return [value]
    if isinstance(value, dict):
        return _cited_pages(value.get("page"))
    if isinstance(value, (list, tuple)):
        pages: list[int] = []
        for item in value:
            pages.extend(_cited_pages(item))
        return pages
    return []


def validate_citations(
    text: str,
    allowed_pages: Iterable[int],
    cited_pages: Any = None,
) -> list[dict[str, Any]]:
    """Return every explicit/inline citation with validity, never hide invalids."""
    allowed = set(allowed_pages)
    ordered = list(dict.fromkeys(_cited_pages(cited_pages) + [int(p) for p in _CITATION.findall(text)]))
    return [{"page": p, "verified": p in allowed} for p in ordered]


def _claim(value: Any, allowed_pages: Iterable[int]) -> dict[str, Any]:
    if isinstance(value, str):
        value = {"text": value}
    if not isinstance(value, dict) or not isinstance(value.get("text"), str):
        raise ValueError("Each claim must have text")
    text = value["text"].strip()
    if not text:
        raise ValueError("Claim text is empty")
    citations = validate_citations(text, allowed_pages, value.get("citations"))
    return {
        "text": text,
        "citations": citations,
        "citation_status": "verified"
        if citations and all(c["verified"] for c in citations)
        else "unverified",
    }


def _as_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError("Model output is not JSON") from exc
    if not isinstance(value, dict):
        raise ValueError("Model output must be a JSON object")
    return value


def validate_chapter_result(value: Any, allowed_pages: Iterable[int]) -> dict[str, Any]:
    """Validate shape and every claim/term against pages actually sent."""
    data = _as_dict(value)
    allowed = frozenset(allowed_pages)
    points = data.get("key_points")
    terms = data.get("terms")
    if "summary" not in data or not isinstance(points, list) or not isinstance(terms, list):
        raise ValueError("Chapter output needs summary, key_points, and terms")
    normalized_terms: list[dict[str, Any]] = []
    for term in terms:
        if (
            not isinstance(term, dict)
            or not isinstance(term.get("term"), str)
            or not isinstance(term.get("definition"), str)
        ):
            raise ValueError("Term needs a name and definition")
        page = term.get("page")
        if not isinstance(page, int) or isinstance(page, bool):
            raise ValueError("Term page must be a physical page number")
        name, definition = term["term"].strip(), term["definition"].strip()
        if not name or not definition:
            raise ValueError("Term needs a nonempty name and definition")
        citations = validate_citations(definition, allowed, [page, *(_cited_pages(term.get("citations")))])
        normalized_terms.append(
            {
                "term": name,
                "definition": definition,
                "page": page,
                "citations": citations,
                "citation_status": "verified"
                if citations and all(c["verified"] for c in citations)
                else "unverified",
            }
        )
    return {
        "summary": _claim(data["summary"], allowed),
        "key_points": [_claim(point, allowed) for point in points],
        "terms": normalized_terms,
    }


def _verified_claim_pages(value: Any, *, text_key: str = "text") -> frozenset[int]:
    """Trust a claim only when all of its recorded and inline citations agree."""
    if not isinstance(value, Mapping) or value.get("citation_status") != "verified":
        return frozenset()
    text = value.get(text_key)
    citations = value.get("citations")
    if not isinstance(text, str) or not text.strip() or not isinstance(citations, list) or not citations:
        return frozenset()
    pages: set[int] = set()
    for citation in citations:
        if (
            not isinstance(citation, Mapping)
            or type(citation.get("page")) is not int
            or citation["page"] < 1
            or citation.get("verified") is not True
        ):
            return frozenset()
        pages.add(citation["page"])
    if any(int(page) not in pages for page in _CITATION.findall(text)):
        return frozenset()
    return frozenset(pages)


def validated_chapter_pages(
    chapters: Iterable[Mapping[str, Any]], *, include_terms: bool = True
) -> frozenset[int]:
    """Pages backed by validated claims actually sent to the next call."""
    pages: set[int] = set()
    for chapter in chapters:
        points = chapter.get("key_points")
        for claim in [chapter.get("summary"), *(points if isinstance(points, list) else [])]:
            pages.update(_verified_claim_pages(claim))
        if include_terms:
            terms = chapter.get("terms")
            for term in terms if isinstance(terms, list) else []:
                pages.update(_verified_claim_pages(term, text_key="definition"))
    return frozenset(pages)


def verified_chapter_content(chapter: Mapping[str, Any], *, include_terms: bool = False) -> dict[str, Any]:
    """Copy only fully verified claims for a downstream model prompt."""
    result: dict[str, Any] = {"key_points": []}
    summary = chapter.get("summary")
    if isinstance(summary, Mapping) and _verified_claim_pages(summary):
        result["summary"] = {key: summary[key] for key in ("text", "citations", "citation_status")}
    points = chapter.get("key_points")
    if isinstance(points, list):
        result["key_points"] = [
            {key: point[key] for key in ("text", "citations", "citation_status")}
            for point in points
            if _verified_claim_pages(point)
        ]
    if include_terms:
        terms = chapter.get("terms")
        result["terms"] = []
        if isinstance(terms, list):
            for term in terms:
                pages = _verified_claim_pages(term, text_key="definition")
                if (
                    pages
                    and isinstance(term.get("term"), str)
                    and term["term"].strip()
                    and type(term.get("page")) is int
                    and term["page"] in pages
                ):
                    result["terms"].append(
                        {
                            key: term[key]
                            for key in ("term", "definition", "page", "citations", "citation_status")
                        }
                    )
    return result


def _has_verified_content(chapter: Mapping[str, Any]) -> bool:
    return bool(chapter.get("summary") or chapter.get("key_points") or chapter.get("terms"))


def build_book_request(chapters: Sequence[Mapping[str, Any]], *, model_id: str) -> StudyRequest:
    """Send only verified chapter claims; book text never enters this prompt."""
    safe_chapters: list[dict[str, Any]] = []
    for i, chapter in enumerate(chapters):
        content = verified_chapter_content(chapter)
        if _has_verified_content(content):
            safe_chapters.append({"idx": i + 1, **content})
    allowed = validated_chapter_pages(safe_chapters, include_terms=False)
    if not safe_chapters or not allowed:
        raise ValueError("No verified chapter claim is available for the book overview")
    payload = {
        "chapters": safe_chapters,
        "allowed_citation_pages": sorted(allowed),
    }
    prompt = (
        _prompt("book-v1") + "\n\nINPUT JSON:\n" + json.dumps(payload, ensure_ascii=False, sort_keys=True)
    )
    return StudyRequest(
        prompt, cache_key(payload, prompt_version="book-v1", model_id=model_id), allowed, payload
    )


def validate_book_result(value: Any, validated_chapters: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Book-level citations must come from validated chapter citations."""
    data = _as_dict(value)
    allowed = validated_chapter_pages(validated_chapters, include_terms=False)
    ideas = data.get("key_ideas")
    if not all(name in data for name in ("topic", "central_problem", "thesis")) or not isinstance(
        ideas, list
    ):
        raise ValueError("Book output needs topic, central_problem, thesis, and key_ideas")
    return {
        "topic": _claim(data["topic"], allowed),
        "central_problem": _claim(data["central_problem"], allowed),
        "thesis": _claim(data["thesis"], allowed),
        "key_ideas": [_claim(idea, allowed) for idea in ideas],
    }


def generate_chapter_result(
    parsed: ParsedBook,
    chapter: ChapterSpan,
    *,
    model_id: str,
    call_json: Callable[[str], Any],
) -> tuple[dict[str, Any], StudyRequest]:
    """Small callback wrapper for fake providers and the production adapter."""
    request = build_chapter_request(parsed, chapter, model_id=model_id)
    result = validate_chapter_result(call_json(request.prompt), request.allowed_pages)
    return result, request


def generate_book_result(
    chapters: Sequence[Mapping[str, Any]], *, model_id: str, call_json: Callable[[str], Any]
) -> tuple[dict[str, Any], StudyRequest]:
    request = build_book_request(chapters, model_id=model_id)
    result = validate_book_result(call_json(request.prompt), chapters)
    return result, request


def merge_chapter_parts(
    parts: Sequence[Mapping[str, Any]], *, model_id: str, call_json: Callable[[str], Any]
) -> dict[str, Any]:
    """One extra call combines split-part summaries without re-sending pages."""
    if not parts:
        raise ValueError("At least one part is required")
    safe_parts = [verified_chapter_content(part, include_terms=True) for part in parts]
    safe_parts = [part for part in safe_parts if _has_verified_content(part)]
    if not safe_parts:
        raise ValueError("No verified chapter claim is available for the merged chapter")
    if len(safe_parts) == 1:
        return safe_parts[0]
    allowed = validated_chapter_pages(safe_parts)
    payload = {"parts": safe_parts, "allowed_citation_pages": sorted(allowed)}
    prompt = (
        _prompt("chapter-merge-v1")
        + "\n\nINPUT JSON:\n"
        + json.dumps(payload, ensure_ascii=False, sort_keys=True)
    )
    # The production adapter may cache by this stable key.
    _ = cache_key(payload, prompt_version="chapter-merge-v1", model_id=model_id)
    return validate_chapter_result(call_json(prompt), allowed)


def normalize_term(term: str) -> str:
    """Conservative singular/case normalization; avoid changing words like analysis."""
    value = re.sub(r"\s+", " ", re.sub(r"[^\w\s-]", "", term.casefold())).strip()
    words = value.split()
    if not words:
        return ""
    last = words[-1]
    if len(last) > 4 and last.endswith("ies"):
        last = last[:-3] + "y"
    elif len(last) > 4 and last.endswith(("ches", "shes", "xes", "zes")):
        last = last[:-2]
    elif len(last) > 3 and last.endswith("s") and not last.endswith(("ss", "is", "us")):
        last = last[:-1]
    words[-1] = last
    return " ".join(words)


def merge_glossary(
    chapters: Sequence[Mapping[str, Any]],
    index_terms: Iterable[IndexTerm],
    *,
    included_pages: Iterable[int],
    embedder: Any | None = None,
    semantic: bool = True,
    similarity_threshold: float = 0.92,
) -> list[dict[str, Any]]:
    """Merge grounded chapter terms with index seeds, preserving page evidence.

    Semantic merging uses the same local embedding model as retrieval. Tests can
    inject an embedder or set semantic=False; neither path calls a provider.
    """
    allowed = set(included_pages)
    records: list[dict[str, Any]] = []
    for chapter in chapters:
        for term in chapter.get("terms", []):
            if not isinstance(term, dict):
                continue
            page = term.get("page")
            if not isinstance(page, int) or page not in allowed or term.get("citation_status") != "verified":
                continue
            records.append(
                {"term": term["term"], "definition": term["definition"], "page": page, "pages": {page}}
            )
    for seed in index_terms:
        mapped = set(seed.pages) & allowed
        if mapped:
            records.append({"term": seed.term, "definition": None, "page": min(mapped), "pages": mapped})
    if not records:
        return []

    keys = [normalize_term(record["term"]) for record in records]
    parent = list(range(len(records)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def join(i: int, j: int) -> None:
        parent[root(j)] = root(i)

    for i in range(len(records)):
        for j in range(i):
            if keys[i] and keys[i] == keys[j]:
                join(j, i)

    if semantic and len(records) > 1:
        from .retrieval import _embed

        vectors = _embed([record["term"] for record in records], embedder)
        for i in range(len(records)):
            for j in range(i):
                if keys[i] and keys[j] and float(np.dot(vectors[i], vectors[j])) >= similarity_threshold:
                    join(j, i)

    groups: dict[int, list[dict[str, Any]]] = {}
    for i, record in enumerate(records):
        groups.setdefault(root(i), []).append(record)
    merged: list[dict[str, Any]] = []
    for group in groups.values():
        grounded = sorted(
            (r for r in group if r["definition"]), key=lambda r: (r["page"], r["term"].casefold())
        )
        chosen = grounded[0] if grounded else min(group, key=lambda r: (r["page"], r["term"].casefold()))
        pages = sorted(set().union(*(r["pages"] for r in group)))
        merged.append(
            {
                "term": chosen["term"],
                "definition": chosen["definition"],
                "page": chosen["page"],
                "also_pages": [page for page in pages if page != chosen["page"]],
                "note": None if grounded else "no definition found",
            }
        )
    return sorted(merged, key=lambda r: (r["term"].casefold(), r["page"]))
