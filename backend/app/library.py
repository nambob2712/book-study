"""Local book registration, page choices, estimates, and resumable indexing."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
import hashlib
from pathlib import Path
import shutil
from typing import Iterable

from .config import ModelConfig
from .book_questions import refresh_book_questions
from .db import Database
from .pdf_ingest import (
    ChapterSpan,
    ParsedBook,
    detect_chapters,
    estimate_tokens,
    make_chunks,
    parse_pdf,
)
from .retrieval import index_chunks


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def apply_page_choices(parsed: ParsedBook, included_pages: Iterable[int]) -> ParsedBook:
    selected = set(included_pages)
    if not selected or any(page < 1 or page > parsed.page_count for page in selected):
        raise ValueError("Choose at least one valid PDF page")
    return replace(
        parsed,
        pages=tuple(
            replace(
                page,
                included=page.page in selected,
                exclusion_reason=None
                if page.page in selected
                else page.exclusion_reason or "Excluded by user",
            )
            for page in parsed.pages
        ),
    )


def estimate_ingest(
    parsed: ParsedBook,
    model: ModelConfig,
    *,
    db: Database | None = None,
    reasoning_effort: str = "high",
) -> dict[str, object]:
    chapters = detect_chapters(parsed)
    text_tokens = sum(estimate_tokens(page.markdown) for page in parsed.pages if page.included)
    # Include per-chapter instruction overhead and one book-level synthesis call.
    input_tokens = int(text_tokens * 1.2) + len(chapters) * 300 + 2000
    chapter_output = len(chapters) * 1200
    book_output = 2400
    reasoning_tokens = 0
    reasoning_basis = "not_applicable"
    if model.reasoning_effort and reasoning_effort != "none":
        reasoning_basis = "assumed_3x_visible_output"
        observed = db.list_llm_calls() if db else []
        ratios: dict[str, float] = {}
        for task in ("ingest_chapter", "ingest_book"):
            matches = [
                row
                for row in observed
                if row["provider"] == model.provider
                and row["model"] == model.id
                and row["task"] == task
                and row.get("reasoning_effort") == reasoning_effort
                and row["status"] == "ok"
                and int(row.get("tokens_out") or 0) > int(row.get("tokens_reasoning") or 0)
            ]
            if matches:
                visible = sum(
                    int(row["tokens_out"]) - int(row.get("tokens_reasoning") or 0) for row in matches
                )
                reasoning = sum(int(row.get("tokens_reasoning") or 0) for row in matches)
                ratios[task] = reasoning / visible if visible else 3.0
        if ratios:
            reasoning_basis = "measured_task_average_with_3x_fallback"
        reasoning_tokens = round(
            chapter_output * ratios.get("ingest_chapter", 3.0) + book_output * ratios.get("ingest_book", 3.0)
        )
    output_tokens = chapter_output + book_output + reasoning_tokens
    estimated = (
        Decimal(input_tokens) * model.price_input_per_million
        + Decimal(output_tokens) * model.price_output_per_million
    ) / Decimal(1_000_000)
    return {
        "tokens": input_tokens + output_tokens,
        "reasoning_tokens": reasoning_tokens,
        "reasoning_basis": reasoning_basis,
        "cost_usd": float(estimated),
        "model_id": model.id,
        "reasoning_effort": reasoning_effort if model.reasoning_effort else None,
        "label": "estimate",
    }


def reopen_existing_book(db: Database, book_id: str) -> dict[str, object] | None:
    """Refresh and return an already-registered book, or None if the hash is new."""
    existing = db.get_book(book_id)
    if existing is None:
        return None
    return db.upsert_book(book_id, str(existing["title"]), int(existing["page_count"]))


def register_book(
    db: Database,
    source_pdf: str | Path,
    parsed: ParsedBook,
    *,
    included_pages: Iterable[int],
    ingest_model: str,
    chat_model: str,
    title: str | None = None,
) -> tuple[dict[str, object], bool]:
    """Register a PDF hash once. Returns (book, was_already_present)."""
    source = Path(source_pdf).resolve()
    selected = apply_page_choices(parsed, included_pages)
    book_id = file_sha256(source)
    refreshed = reopen_existing_book(db, book_id)
    if refreshed is not None:
        return refreshed, True
    chapters = detect_chapters(selected)
    if not chapters:
        raise ValueError("The selected pages have no usable chapters")
    destination = db.data_dir / "books" / f"{book_id}.pdf"
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists():
        temporary = destination.with_suffix(".pdf.partial")
        shutil.copyfile(source, temporary)
        temporary.chmod(0o600)
        temporary.replace(destination)
    display_title = (title or source.stem).strip() or source.stem
    display_title = display_title[:240]
    status = "indexing"
    db.upsert_book(
        book_id,
        display_title,
        selected.page_count,
        page_range=f"{min(selected.included_pages)}-{max(selected.included_pages)}",
        status=status,
        chat_model=chat_model,
        ingest_model=ingest_model,
    )
    db.replace_pages(
        book_id,
        (
            {
                "page": page.page,
                "label": page.label,
                "markdown": page.markdown,
                "included": page.included,
                "exclusion_reason": page.exclusion_reason,
                "label_uncertain": page.label_uncertain,
            }
            for page in selected.pages
        ),
    )
    db.replace_chapters(
        book_id,
        (
            {
                "idx": chapter.idx,
                "title": chapter.title,
                "page_start": chapter.page_start,
                "page_end": chapter.page_end,
                "status": "pending",
                "method": chapter.method,
                "parent_idx": chapter.parent_idx,
                "part": chapter.part,
                "parts": chapter.parts,
            }
            for chapter in chapters
        ),
    )
    refresh_book_questions(db, book_id)
    db.update_book(book_id, chapter_method=chapters[0].method)
    result = db.get_book(book_id)
    assert result is not None
    return result, False


def selected_parse(db: Database, book_id: str) -> tuple[ParsedBook, list[ChapterSpan]]:
    source = db.data_dir / "books" / f"{book_id}.pdf"
    parsed = parse_pdf(source)
    included = [row["page"] for row in db.list_pages(book_id, included_only=True)]
    selected = apply_page_choices(parsed, included)
    return selected, detect_chapters(selected)


def index_book(db: Database, book_id: str, *, embedder=None, parsed: ParsedBook | None = None) -> int:
    """Rebuild one book's FTS and vectors. The caller can resume after failure."""
    if parsed is None:
        parsed, chapters = selected_parse(db, book_id)
    else:
        chapters = detect_chapters(parsed)
    stored = db.list_chapters(book_id)
    if [(c.idx, c.page_start, c.page_end) for c in chapters] != [
        (int(row["idx"]), int(row["page_start"]), int(row["page_end"])) for row in stored
    ]:
        raise RuntimeError("Stored chapter boundaries differ from the selected PDF pages")
    chunks = make_chunks(parsed, chapters)
    with db.connection() as connection:
        index_chunks(connection, book_id, chunks, embedder=embedder)
    db.update_book(book_id, status="processing", error=None)
    return len(chunks)
