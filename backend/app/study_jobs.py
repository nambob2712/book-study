"""Resumable, page-grounded study-map jobs for one stored PDF book."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from .book_questions import refresh_book_questions
from .db import Database
from .library import index_book, selected_parse
from .pdf_ingest import ChapterSpan, ParsedBook, make_chunks
from .providers import LLMProvider, MissingProviderKey, ProviderError, SpendCapExceeded
from .study_map import (
    StudyRequest,
    build_book_request,
    build_chapter_request,
    merge_glossary,
    validate_book_result,
    validate_chapter_result,
    validated_chapter_pages,
    verified_chapter_content,
)


_PROMPTS = Path(__file__).resolve().parents[2] / "prompts"


@dataclass(frozen=True)
class StudyRunResult:
    status: str
    chapters_done: int
    chapters_total: int
    error: str | None = None


class _ChapterJSON:
    @classmethod
    def model_validate_json(cls, text: str) -> dict[str, Any]:
        raw = json.loads(text)
        validate_chapter_result(raw, ())  # shape check; page validity follows the call
        return raw


class _BookJSON:
    @classmethod
    def model_validate_json(cls, text: str) -> dict[str, Any]:
        raw = json.loads(text)
        validate_book_result(raw, ())
        return raw


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _fingerprint(payload: Mapping[str, Any], *, template: str, model_id: str) -> str:
    return sha256(
        _json({"payload": payload, "template": template, "model_id": model_id}).encode()
    ).hexdigest()


def _chapter_fingerprint(request: StudyRequest, model_id: str, language: str = "en") -> str:
    # An inserted earlier chapter can change idx while this chapter's own text
    # and page evidence remain identical. Keep that cache reusable.
    payload = {key: value for key, value in request.payload.items() if key != "chapter_idx"}
    template = request.prompt.split("\n\nINPUT JSON:\n", 1)[0]
    return _fingerprint({**payload, "app_language": language}, template=template, model_id=model_id)


def _stored(value: str | None) -> dict[str, Any] | None:
    if not value:
        return None
    try:
        parsed = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _meta_matches(value: dict[str, Any] | None, fingerprint: str, model_id: str) -> bool:
    meta = value.get("_study") if value else None
    return (
        isinstance(meta, dict) and meta.get("fingerprint") == fingerprint and meta.get("model_id") == model_id
    )


def _wrap(value: Mapping[str, Any], *, fingerprint: str, model_id: str, language: str) -> dict[str, Any]:
    return {**value, "_study": {"fingerprint": fingerprint, "model_id": model_id, "language": language}}


def _plain(value: Mapping[str, Any]) -> dict[str, Any]:
    return {key: item for key, item in value.items() if key != "_study"}


def _chapter_row(chapter: ChapterSpan, *, existing: Mapping[str, Any] | None = None) -> dict[str, Any]:
    return {
        "idx": chapter.idx,
        "title": chapter.title,
        "page_start": chapter.page_start,
        "page_end": chapter.page_end,
        "method": chapter.method,
        "parent_idx": chapter.parent_idx,
        "part": chapter.part,
        "parts": chapter.parts,
        "summary_json": existing.get("summary_json") if existing else None,
        "status": existing.get("status", "pending") if existing else "pending",
        "error": existing.get("error") if existing else None,
    }


def _sync_chapters(
    db: Database,
    book_id: str,
    parsed: ParsedBook,
    chapters: Sequence[ChapterSpan],
    *,
    model_id: str,
    language: str,
    embedder: Any,
) -> list[dict[str, Any]]:
    """Keep ready results whose exact model/prompt/pages are unchanged."""
    stored = db.list_chapters(book_id)
    same_boundaries = [
        (int(row["idx"]), row["title"], int(row["page_start"]), int(row["page_end"])) for row in stored
    ] == [(c.idx, c.title, c.page_start, c.page_end) for c in chapters]
    if not same_boundaries:
        reusable: dict[str, dict[str, Any]] = {}
        for row in stored:
            value = _stored(row.get("summary_json"))
            if value and isinstance(value.get("_study"), dict):
                fingerprint = value["_study"].get("fingerprint")
                if isinstance(fingerprint, str):
                    reusable[fingerprint] = row
        replacement: list[dict[str, Any]] = []
        for chapter in chapters:
            fingerprint = _chapter_fingerprint(
                build_chapter_request(parsed, chapter, model_id=model_id), model_id, language
            )
            prior = reusable.get(fingerprint)
            if prior and _meta_matches(_stored(prior.get("summary_json")), fingerprint, model_id):
                replacement.append(_chapter_row(chapter, existing=prior))
            else:
                replacement.append(_chapter_row(chapter))
        db.replace_chapters(book_id, replacement)
        # Replacing chapters cascades to chunks. Rebuild before chat can read them.
        index_book(db, book_id, embedder=embedder, parsed=parsed)
    else:
        for row, chapter in zip(stored, chapters, strict=True):
            if (row.get("parent_idx"), row.get("part"), row.get("parts"), row.get("method")) != (
                chapter.parent_idx,
                chapter.part,
                chapter.parts,
                chapter.method,
            ):
                db.update_chapter(
                    book_id,
                    chapter.idx,
                    parent_idx=chapter.parent_idx,
                    part=chapter.part,
                    parts=chapter.parts,
                    method=chapter.method,
                )

    # A range choice may change text while chapter endpoints stay fixed. Check
    # actual chunk content so excluded pages cannot remain in chat retrieval.
    expected = [(c.chapter_idx, c.page_start, c.page_end, c.text) for c in make_chunks(parsed, chapters)]
    actual = [
        (int(c["chapter_idx"]), int(c["page_start"]), int(c["page_end"]), c["text"])
        for c in db.list_chunks(book_id)
    ]
    if actual != expected:
        index_book(db, book_id, embedder=embedder, parsed=parsed)
    refresh_book_questions(db, book_id)
    return db.list_chapters(book_id)


async def _complete(
    provider: LLMProvider,
    *,
    model_id: str,
    book_id: str,
    task: str,
    prompt: str,
    fingerprint: str,
    prompt_version: str,
    response_model: Any,
    max_output_tokens: int,
) -> dict[str, Any]:
    instruction = (
        "Write summaries, key points, definitions and overview in English; keep book terms as written."
    )
    result = await provider.complete(
        model_id,
        task,
        [{"role": "user", "content": instruction + "\n\n" + prompt}],
        book_id=book_id,
        response_model=response_model,
        cache_key=fingerprint,
        prompt_version=prompt_version,
        max_output_tokens=max_output_tokens,
    )
    return result.parsed


def _error_text(exc: Exception) -> str:
    if isinstance(exc, MissingProviderKey):
        return "Provider key missing. Add it to backend/.env, then restart and resume."
    if isinstance(exc, SpendCapExceeded):
        return str(exc)
    if isinstance(exc, (ProviderError, ValueError)):
        return str(exc)
    return f"Study processing failed ({type(exc).__name__}). Retry this chapter."


def _group_chapters(chapters: Sequence[ChapterSpan]) -> list[list[ChapterSpan]]:
    groups: list[list[ChapterSpan]] = []
    for chapter in chapters:
        if not groups or groups[-1][0].parent_idx != chapter.parent_idx:
            groups.append([chapter])
        else:
            groups[-1].append(chapter)
    return groups


async def _merge_group(
    db: Database,
    provider: LLMProvider,
    book_id: str,
    model_id: str,
    group: Sequence[ChapterSpan],
    rows: Mapping[int, dict[str, Any]],
    language: str,
) -> dict[str, Any] | None:
    parts: list[dict[str, Any]] = []
    for chapter in group:
        row = rows[chapter.idx]
        value = _stored(row.get("summary_json"))
        if row["status"] != "ready" or value is None:
            return None
        parts.append(_plain(value))
    if len(parts) == 1:
        return parts[0]

    first = _stored(rows[group[0].idx].get("summary_json"))
    assert first is not None
    prior_meta = first.get("_study") if first else None
    safe_parts = [verified_chapter_content(part, include_terms=True) for part in parts]
    safe_parts = [part for part in safe_parts if part.get("summary") or part["key_points"] or part["terms"]]

    def clear_prior_merge() -> None:
        if isinstance(prior_meta, dict) and ("merged" in prior_meta or "merge_fingerprint" in prior_meta):
            prior_meta.pop("merged", None)
            prior_meta.pop("merge_fingerprint", None)
            db.update_chapter(book_id, group[0].idx, summary_json=_json(first))

    if not safe_parts:
        clear_prior_merge()
        raise ValueError("No verified chapter claim is available for the merged chapter")
    if len(safe_parts) == 1:
        clear_prior_merge()
        return safe_parts[0]

    allowed = validated_chapter_pages(safe_parts)
    payload = {"parts": safe_parts, "allowed_citation_pages": sorted(allowed)}
    template = (_PROMPTS / "chapter-merge-v1.txt").read_text(encoding="utf-8")
    fingerprint = _fingerprint({**payload, "app_language": language}, template=template, model_id=model_id)
    if isinstance(prior_meta, dict) and prior_meta.get("merge_fingerprint") == fingerprint:
        merged = prior_meta.get("merged")
        if isinstance(merged, dict):
            return merged
    clear_prior_merge()
    prompt = template + "\n\nINPUT JSON:\n" + _json(payload)
    try:
        raw = await _complete(
            provider,
            model_id=model_id,
            book_id=book_id,
            task="ingest_chapter_merge",
            prompt=prompt,
            fingerprint=fingerprint,
            prompt_version="chapter-merge-v1",
            response_model=_ChapterJSON,
            max_output_tokens=2400,
        )
        merged = validate_chapter_result(raw, allowed)
    except Exception as exc:
        db.update_chapter(book_id, group[0].idx, status="error", error=_error_text(exc))
        return None
    first["_study"]["merge_fingerprint"] = fingerprint
    first["_study"]["merged"] = merged
    db.update_chapter(book_id, group[0].idx, summary_json=_json(first), error=None)
    return merged


async def run_study(
    db: Database,
    provider: LLMProvider,
    book_id: str,
    model_id: str,
    *,
    embedder: Any = None,
) -> StudyRunResult:
    """Resume chapter calls, then build one overview and index-seeded glossary.

    Each finished part is persisted immediately. The selected model is the only
    one called; a missing key pauses the job rather than substituting a fake.
    """
    book = db.get_book(book_id)
    if book is None:
        raise KeyError(book_id)
    model = provider.models.get(model_id)
    language = "en"
    if model is None or not model.allow_ingest:
        reason = "The selected model is not available for study-map processing."
        db.update_book(book_id, status="paused", error=reason)
        return StudyRunResult("paused", 0, len(db.list_chapters(book_id)), reason)
    if not provider.model_available(model_id):
        reason = (
            f"No key is configured for {model.provider}. Add it to backend/.env, then restart and resume."
        )
        db.update_book(book_id, status="paused", error=reason)
        ready = sum(row["status"] == "ready" for row in db.list_chapters(book_id))
        return StudyRunResult("paused", ready, len(db.list_chapters(book_id)), reason)

    try:
        parsed, chapters = await asyncio.to_thread(selected_parse, db, book_id)
        if not chapters:
            raise ValueError("The selected pages have no usable text chapters")
        rows = await asyncio.to_thread(
            _sync_chapters,
            db,
            book_id,
            parsed,
            chapters,
            model_id=model_id,
            language=language,
            embedder=embedder,
        )
    except Exception as exc:
        reason = _error_text(exc)
        db.update_book(book_id, status="paused", error=reason)
        return StudyRunResult("paused", 0, len(db.list_chapters(book_id)), reason)

    stale_chapter = False
    for chapter, row in zip(chapters, rows, strict=True):
        try:
            fingerprint = _chapter_fingerprint(
                build_chapter_request(parsed, chapter, model_id=model_id), model_id, language
            )
        except ValueError:
            stale_chapter = True
            break
        if row["status"] != "ready" or not _meta_matches(
            _stored(row.get("summary_json")), fingerprint, model_id
        ):
            stale_chapter = True
            break
    if book.get("ingest_model") != model_id or stale_chapter:
        db.update_book(book_id, overview_json=None)
        db.replace_glossary(book_id, [])
    db.update_book(book_id, status="processing", ingest_model=model_id, error=None)
    by_idx = {int(row["idx"]): row for row in rows}
    semaphore = asyncio.Semaphore(4)

    async def process(chapter: ChapterSpan) -> None:
        try:
            request = build_chapter_request(parsed, chapter, model_id=model_id)
            fingerprint = _chapter_fingerprint(request, model_id, language)
            stored = _stored(by_idx[chapter.idx].get("summary_json"))
            if by_idx[chapter.idx]["status"] == "ready" and _meta_matches(stored, fingerprint, model_id):
                return
            db.update_chapter(book_id, chapter.idx, status="processing", summary_json=None, error=None)
            async with semaphore:
                raw = await _complete(
                    provider,
                    model_id=model_id,
                    book_id=book_id,
                    task="ingest_chapter",
                    prompt=request.prompt,
                    fingerprint=fingerprint,
                    prompt_version="chapter-v1",
                    response_model=_ChapterJSON,
                    max_output_tokens=2400,
                )
                validated = validate_chapter_result(raw, request.allowed_pages)
                db.update_chapter(
                    book_id,
                    chapter.idx,
                    summary_json=_json(
                        _wrap(validated, fingerprint=fingerprint, model_id=model_id, language=language)
                    ),
                    status="ready",
                    error=None,
                )
        except Exception as exc:
            status = "paused" if isinstance(exc, (MissingProviderKey, SpendCapExceeded)) else "error"
            db.update_chapter(book_id, chapter.idx, status=status, error=_error_text(exc))

    try:
        await asyncio.gather(*(process(chapter) for chapter in chapters))
        rows_by_idx = {int(row["idx"]): row for row in db.list_chapters(book_id)}
        logical: list[dict[str, Any]] = []
        for group in _group_chapters(chapters):
            merged = await _merge_group(db, provider, book_id, model_id, group, rows_by_idx, language)
            if merged is not None:
                logical.append(merged)
        rows_by_idx = {int(row["idx"]): row for row in db.list_chapters(book_id)}
        # Terms from ready parts remain useful even if another part failed.
        ready_parts = [
            _plain(value)
            for row in rows_by_idx.values()
            if row["status"] == "ready"
            if (value := _stored(row.get("summary_json"))) is not None
        ]
        glossary_error: str | None = None
        try:
            glossary = await asyncio.to_thread(
                merge_glossary,
                ready_parts,
                parsed.index_terms,
                included_pages=parsed.included_pages,
                embedder=embedder,
            )
            db.replace_glossary(book_id, glossary)
        except Exception as exc:
            glossary_error = _error_text(exc)

        if len(logical) == len(_group_chapters(chapters)):
            request = build_book_request(logical, model_id=model_id)
            fingerprint = _fingerprint(
                {**request.payload, "app_language": language},
                template=request.prompt.split("\n\nINPUT JSON:\n", 1)[0],
                model_id=model_id,
            )
            existing = _stored(db.get_book(book_id).get("overview_json"))  # type: ignore[union-attr]
            if not _meta_matches(existing, fingerprint, model_id):
                raw = await _complete(
                    provider,
                    model_id=model_id,
                    book_id=book_id,
                    task="ingest_book",
                    prompt=request.prompt,
                    fingerprint=fingerprint,
                    prompt_version="book-v1",
                    response_model=_BookJSON,
                    max_output_tokens=2400,
                )
                overview = validate_book_result(raw, logical)
                db.update_book(
                    book_id,
                    overview_json=_json(
                        _wrap(overview, fingerprint=fingerprint, model_id=model_id, language=language)
                    ),
                )
            status = "partial" if glossary_error else "ready"
            db.update_book(book_id, status=status, error=glossary_error)
            return StudyRunResult(status, len(chapters), len(chapters), glossary_error)

        ready = sum(row["status"] == "ready" for row in rows_by_idx.values())
        paused = any(row["status"] == "paused" for row in rows_by_idx.values())
        error = next((str(row["error"]) for row in rows_by_idx.values() if row.get("error")), glossary_error)
        status = "paused" if paused else "partial"
        db.update_book(book_id, status=status, overview_json=None, error=error)
        return StudyRunResult(status, ready, len(chapters), error)
    except asyncio.CancelledError:
        for row in db.list_chapters(book_id):
            if row["status"] == "processing":
                db.update_chapter(
                    book_id,
                    int(row["idx"]),
                    status="paused",
                    error="Study processing was interrupted. Resume to continue.",
                )
        db.update_book(
            book_id, status="paused", error="Study processing was interrupted. Resume to continue."
        )
        raise
    except Exception as exc:
        reason = _error_text(exc)
        ready = sum(row["status"] == "ready" for row in db.list_chapters(book_id))
        status = "paused" if isinstance(exc, (MissingProviderKey, SpendCapExceeded)) else "partial"
        db.update_book(book_id, status=status, error=reason)
        return StudyRunResult(status, ready, len(chapters), reason)


def retry_chapter(db: Database, book_id: str, idx: int) -> None:
    """Retry one logical chapter group; completed calls still hit the cache."""
    rows = db.list_chapters(book_id)
    target = next((row for row in rows if int(row["idx"]) == idx), None)
    if target is None:
        raise KeyError((book_id, idx))
    parent = target.get("parent_idx") or idx
    for row in rows:
        if (row.get("parent_idx") or row["idx"]) == parent:
            db.update_chapter(book_id, int(row["idx"]), status="pending", summary_json=None, error=None)
    db.update_book(book_id, status="processing", overview_json=None, error=None)


def reset_study(db: Database, book_id: str) -> None:
    """Invalidate displayed results while preserving provider cache for reuse."""
    if db.get_book(book_id) is None:
        raise KeyError(book_id)
    for row in db.list_chapters(book_id):
        db.update_chapter(book_id, int(row["idx"]), status="pending", summary_json=None, error=None)
    db.replace_glossary(book_id, [])
    db.update_book(book_id, status="processing", overview_json=None, error=None)
