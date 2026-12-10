"""Book, page, annotation and health routes."""

from __future__ import annotations

import asyncio
from pathlib import Path
import re
import time
from typing import Annotated, Any
import uuid

from fastapi import File, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse

from .api_models import (
    AnnotationCreate,
    AnnotationUpdate,
    CreateBook,
    MAX_UPLOAD_BYTES,
    PagesUpdate,
    PendingUpload,
    ReaderUpdate,
    _claim_ui,
    _json_value,
    _message_ui,
)
from .book_questions import refresh_book_questions
from .library import (
    apply_page_choices,
    estimate_ingest,
    file_sha256,
    register_book,
    reopen_existing_book,
    selected_parse,
)
from .pdf_ingest import detect_chapters, parse_pdf


def _page_choice(
    page: int, label: str | None, reason: str | None, included: bool, label_uncertain: bool
) -> dict[str, Any]:
    return {
        "page": page,
        "label": label,
        "reason": reason,
        "suggested_exclude": not included,
        "label_uncertain": label_uncertain,
    }


def _prepared(
    token: str,
    title: str,
    page_count: int,
    pages: list[dict[str, Any]],
    *,
    existing: dict[str, Any] | None = None,
    estimate: dict[str, Any] | None = None,
    warning: str | None = None,
) -> dict[str, Any]:
    """Response of POST /api/books/prepare for a new upload or one already in the library."""
    return {
        "token": token,
        "existing_book_id": str(existing["id"]) if existing else None,
        "existing_title": str(existing["title"]) if existing else None,
        "title": title,
        "page_count": page_count,
        "pages": pages,
        "included_pages": sorted(p["page"] for p in pages if not p["suggested_exclude"]),
        "estimate": estimate,
        "warning": warning,
    }


def register_routes(
    app,
    db,
    settings,
    provider,
    models,
    embedder,
    pending_dir,
    _expire_pending,
    _book_or_404,
    _book_ui,
    _default_ingest,
    _default_chat,
    _model,
    _launch,
) -> None:
    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/books")
    async def list_books() -> list[dict[str, Any]]:
        return [_book_ui(book, details=False) for book in db.list_books()]

    @app.post("/api/books/prepare")
    async def prepare_book(file: Annotated[UploadFile, File()]) -> dict[str, Any]:
        if not file.filename or Path(file.filename).suffix.lower() != ".pdf":
            raise HTTPException(400, "Choose a PDF file")
        _expire_pending()
        token = uuid.uuid4().hex
        destination = pending_dir / f"{token}.pdf"
        size = 0
        try:
            with destination.open("xb") as output:
                destination.chmod(0o600)
                while block := await file.read(1024 * 1024):
                    size += len(block)
                    if size > MAX_UPLOAD_BYTES:
                        raise HTTPException(413, "PDF is larger than the 150 MB local limit")
                    output.write(block)
            book_id = file_sha256(destination)
            title = Path(file.filename).stem[:240]
            existing = db.get_book(book_id)
            if existing is not None:
                # Already in the library: the dialog reopens that book, so skip the slow
                # full parse. create_book parses later only if the book is deleted meanwhile.
                app.state.pending[token] = PendingUpload(destination, None, title, book_id, time.monotonic())
                stored_pages = db.list_pages(book_id)
                return _prepared(
                    token,
                    title,
                    int(existing["page_count"]),
                    [
                        _page_choice(
                            int(p["page"]),
                            p.get("label"),
                            p.get("exclusion_reason"),
                            bool(p["included"]),
                            bool(p.get("label_uncertain")),
                        )
                        for p in stored_pages
                    ],
                    existing=existing,
                )
            parsed = await asyncio.to_thread(parse_pdf, destination)
        except HTTPException:
            destination.unlink(missing_ok=True)
            raise
        except Exception as exc:
            destination.unlink(missing_ok=True)
            raise HTTPException(400, f"Could not read this PDF: {str(exc)[:180]}") from None
        app.state.pending[token] = PendingUpload(destination, parsed, title, book_id, time.monotonic())
        model = models.get(_default_ingest())
        estimate = (
            estimate_ingest(
                parsed, model, db=db, reasoning_effort=settings.reasoning_effort_for("ingest_chapter")
            )
            if model and parsed.included_pages
            else None
        )
        return _prepared(
            token,
            title,
            parsed.page_count,
            [
                _page_choice(p.page, p.label, p.exclusion_reason, p.included, p.label_uncertain)
                for p in parsed.pages
            ],
            estimate=estimate,
            warning=" ".join(parsed.warnings) or None,
        )

    @app.post("/api/books")
    async def create_book(body: CreateBook) -> dict[str, Any]:
        _expire_pending()
        _model(body.ingest_model, ingest=True)
        pending: PendingUpload | None = app.state.pending.get(body.token)
        if pending is None or not pending.path.exists():
            raise HTTPException(410, "Upload expired. Add the PDF again")
        if pending.parsed is None:
            refreshed = reopen_existing_book(db, pending.book_id)
            if refreshed is not None:
                app.state.pending.pop(body.token, None)
                pending.path.unlink(missing_ok=True)
                return {"id": refreshed["id"], "existing": True}
            pending.parsed = await asyncio.to_thread(parse_pdf, pending.path)
        try:
            book, duplicate = register_book(
                db,
                pending.path,
                pending.parsed,
                included_pages=body.included_pages,
                ingest_model=body.ingest_model,
                chat_model=_default_chat(),
                title=pending.title,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        app.state.pending.pop(body.token, None)
        pending.path.unlink(missing_ok=True)
        if not duplicate:
            _launch(str(book["id"]), index_needed=True)
        return {"id": book["id"], "existing": duplicate}

    @app.get("/api/books/prepare/{token}/estimate")
    async def estimate_pending(
        token: str, model_id: str = Query(...), included_pages: str | None = None
    ) -> dict[str, Any]:
        _expire_pending()
        pending: PendingUpload | None = app.state.pending.get(token)
        if pending is None:
            raise HTTPException(410, "Upload expired. Add the PDF again")
        if pending.parsed is None:
            pending.parsed = await asyncio.to_thread(parse_pdf, pending.path)
        model = _model(model_id, ingest=True)
        try:
            pages = (
                sorted(pending.parsed.included_pages)
                if included_pages is None
                else [int(item) for item in included_pages.split(",") if item]
            )
            selected = apply_page_choices(pending.parsed, pages)
        except ValueError:
            raise HTTPException(400, "Invalid page selection") from None
        return estimate_ingest(
            selected, model, db=db, reasoning_effort=settings.reasoning_effort_for("ingest_chapter")
        )

    @app.delete("/api/books/prepare/{token}")
    async def cancel_pending(token: str) -> dict[str, bool]:
        pending: PendingUpload | None = app.state.pending.pop(token, None)
        if pending is not None:
            pending.path.unlink(missing_ok=True)
        return {"cancelled": pending is not None}

    @app.get("/api/books/{book_id}")
    async def get_book(book_id: str) -> dict[str, Any]:
        return _book_ui(_book_or_404(book_id))

    @app.get("/api/books/{book_id}/pdf")
    async def get_pdf(book_id: str) -> FileResponse:
        _book_or_404(book_id)
        path = db.data_dir / "books" / f"{book_id}.pdf"
        if not path.exists():
            raise HTTPException(404, "PDF file is missing")
        return FileResponse(
            path, media_type="application/pdf", filename=f"{book_id}.pdf", content_disposition_type="inline"
        )

    @app.patch("/api/books/{book_id}/reader")
    async def update_reader(book_id: str, body: ReaderUpdate) -> dict[str, Any]:
        book = _book_or_404(book_id)
        fields: dict[str, Any] = {}
        if body.last_page is not None:
            if body.last_page > book["page_count"]:
                raise HTTPException(400, "Page is outside this PDF")
            fields["last_page"] = body.last_page
        if body.chat_model is not None:
            _model(body.chat_model)
            fields["chat_model"] = body.chat_model
        if fields:
            db.update_book(book_id, **fields)
        return _book_ui(_book_or_404(book_id))

    @app.get("/api/books/{book_id}/pages")
    async def get_pages(book_id: str) -> dict[str, Any]:
        book = _book_or_404(book_id)
        pages = db.list_pages(book_id)
        return {
            "page_count": book["page_count"],
            "pages": [
                {
                    "page": p["page"],
                    "label": p["label"],
                    "reason": p["exclusion_reason"],
                    "suggested_exclude": not bool(p["included"]),
                    "label_uncertain": bool(p["label_uncertain"]),
                }
                for p in pages
            ],
            "included_pages": [p["page"] for p in pages if p["included"]],
        }

    @app.get("/api/books/{book_id}/estimate")
    async def estimate_book(
        book_id: str, model_id: str = Query(...), included_pages: str | None = None
    ) -> dict[str, Any]:
        _book_or_404(book_id)
        model = _model(model_id, ingest=True)
        parsed, _ = await asyncio.to_thread(selected_parse, db, book_id)
        if included_pages is not None:
            try:
                numbers = [int(item) for item in included_pages.split(",") if item]
                parsed = apply_page_choices(parsed, numbers)
            except ValueError:
                raise HTTPException(400, "Invalid page selection") from None
        return estimate_ingest(
            parsed, model, db=db, reasoning_effort=settings.reasoning_effort_for("ingest_chapter")
        )

    @app.patch("/api/books/{book_id}/pages")
    async def update_pages(book_id: str, body: PagesUpdate) -> dict[str, Any]:
        lock = app.state.page_mutation_locks.setdefault(book_id, asyncio.Lock())
        scan_lock = app.state.quiz_locks.setdefault((book_id, 0), asyncio.Lock())
        async with lock, scan_lock:
            book = _book_or_404(book_id)
            if app.state.active_quiz.get(book_id, 0):
                raise HTTPException(409, "Wait for comprehension check to finish before editing pages")
            if app.state.active_chat_streams.get(book_id, 0):
                raise HTTPException(409, "Wait for active chat to finish before editing pages")
            active = app.state.jobs.get(book_id)
            if active and not active.done():
                raise HTTPException(409, "Wait for current processing to finish before editing pages")
            parsed = await asyncio.to_thread(parse_pdf, db.data_dir / "books" / f"{book_id}.pdf")
            if app.state.active_quiz.get(book_id, 0) or app.state.active_chat_streams.get(book_id, 0):
                raise HTTPException(409, "Wait for active chat or comprehension check to finish")
            active = app.state.jobs.get(book_id)
            if active and not active.done():
                raise HTTPException(409, "Wait for current processing to finish before editing pages")
            book = _book_or_404(book_id)
            try:
                selected = apply_page_choices(parsed, body.included_pages)
                chapters = detect_chapters(selected)
                if not chapters:
                    raise ValueError("The selected pages have no readable chapters")
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from None
            from .study_jobs import _chapter_fingerprint
            from .study_map import build_chapter_request

            reusable: dict[str, str] = {}
            for prior in db.list_chapters(book_id):
                value = _json_value(prior.get("summary_json"), None)
                meta = value.get("_study") if isinstance(value, dict) else None
                if (
                    prior["status"] == "ready"
                    and isinstance(meta, dict)
                    and meta.get("model_id") == book["ingest_model"]
                    and isinstance(meta.get("fingerprint"), str)
                ):
                    reusable[meta["fingerprint"]] = prior["summary_json"]
            replacement = []
            for chapter in chapters:
                request = build_chapter_request(selected, chapter, model_id=book["ingest_model"])
                fingerprint = _chapter_fingerprint(request, book["ingest_model"])
                kept = reusable.get(fingerprint)
                replacement.append(
                    {
                        "idx": chapter.idx,
                        "title": chapter.title,
                        "page_start": chapter.page_start,
                        "page_end": chapter.page_end,
                        "method": chapter.method,
                        "parent_idx": chapter.parent_idx,
                        "part": chapter.part,
                        "parts": chapter.parts,
                        "summary_json": kept,
                        "status": "ready" if kept else "pending",
                    }
                )
            db.update_book(
                book_id,
                status="indexing",
                overview_json=None,
                error=None,
                page_revision=int(book["page_revision"]) + 1,
                page_range=f"{min(selected.included_pages)}-{max(selected.included_pages)}",
                chapter_method=chapters[0].method,
            )
            db.replace_pages(
                book_id,
                (
                    {
                        "page": p.page,
                        "label": p.label,
                        "markdown": p.markdown,
                        "included": p.included,
                        "exclusion_reason": p.exclusion_reason,
                        "label_uncertain": p.label_uncertain,
                    }
                    for p in selected.pages
                ),
            )
            db.replace_chapters(book_id, replacement)
            refresh_book_questions(db, book_id)
            db.replace_glossary(book_id, [])
            _launch(book_id, index_needed=True)
            return _book_ui(_book_or_404(book_id))

    @app.get("/api/books/{book_id}/study")
    async def get_study(book_id: str) -> dict[str, Any]:
        book = _book_or_404(book_id)
        overview = _json_value(book.get("overview_json"), None)
        study_language = (
            overview.get("_study", {}).get("language", "en") if isinstance(overview, dict) else None
        )
        if isinstance(overview, dict):
            overview = {
                key: _claim_ui(value)
                if key in {"topic", "central_problem", "thesis"}
                else [_claim_ui(item) for item in value]
                if key == "key_ideas" and isinstance(value, list)
                else value
                for key, value in overview.items()
                if key != "_study"
            }
            overview["status"] = "complete"
        chapters: list[dict[str, Any]] = []
        groups: dict[int, list[dict[str, Any]]] = {}
        for row in db.list_chapters(book_id):
            groups.setdefault(int(row.get("parent_idx") or row["idx"]), []).append(row)
        for group in groups.values():
            first = group[0]
            part_value = _json_value(first.get("summary_json"), None)
            if study_language is None and isinstance(part_value, dict):
                study_language = part_value.get("_study", {}).get("language", "en")
            merged = part_value.get("_study", {}).get("merged") if isinstance(part_value, dict) else None
            summary = merged if len(group) > 1 and isinstance(merged, dict) else part_value
            statuses = {row["status"] for row in group}
            status = (
                "ready"
                if statuses == {"ready"} and (len(group) == 1 or merged)
                else "error"
                if "error" in statuses
                else "paused"
                if "paused" in statuses
                else "processing"
                if "processing" in statuses or merged is None and statuses == {"ready"}
                else "pending"
            )
            visible = {
                key: value
                for key, value in first.items()
                if key not in {"summary_json", "part", "parts", "parent_idx"}
            }
            visible["title"] = re.sub(r"\s*·\s*Part\s+\d+$", "", str(first["title"]))
            visible["page_end"] = group[-1]["page_end"]
            visible["status"] = status
            visible["error"] = next((row["error"] for row in group if row.get("error")), None)
            if isinstance(summary, dict) and (len(group) == 1 or merged):
                visible["summary"] = _claim_ui(summary.get("summary"))
                visible["key_points"] = [_claim_ui(point) for point in summary.get("key_points", [])]
                visible["terms"] = summary.get("terms", [])
            chapters.append(visible)
        glossary = []
        for row in db.list_glossary(book_id):
            glossary.append(
                {
                    **row,
                    "also_pages": _json_value(row["also_pages"], []),
                    "status": "defined" if row["definition"] else "no definition found",
                }
            )
        return {"overview": overview, "chapters": chapters, "glossary": glossary, "language": study_language}

    @app.get("/api/books/{book_id}/messages")
    async def get_messages(book_id: str) -> list[dict[str, Any]]:
        _book_or_404(book_id)
        included = {p["page"] for p in db.list_pages(book_id, included_only=True)}
        return [_message_ui(row, included) for row in db.list_messages(book_id)]

    @app.get("/api/books/{book_id}/annotations")
    async def get_annotations(book_id: str) -> dict[str, Any]:
        _book_or_404(book_id)
        return {"annotations": db.list_annotations(book_id)}

    @app.post("/api/books/{book_id}/annotations", status_code=201)
    async def create_annotation(book_id: str, body: AnnotationCreate) -> dict[str, Any]:
        _book_or_404(book_id)
        try:
            return db.add_annotation(book_id, **body.model_dump())
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @app.patch("/api/books/{book_id}/annotations/{annotation_id}")
    async def update_annotation(book_id: str, annotation_id: int, body: AnnotationUpdate) -> dict[str, Any]:
        _book_or_404(book_id)
        try:
            return db.update_annotation(book_id, annotation_id, **body.model_dump(exclude_unset=True))
        except KeyError:
            raise HTTPException(404, "Annotation was not found in this book") from None
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @app.delete("/api/books/{book_id}", status_code=204)
    async def delete_book(book_id: str) -> Response:
        _book_or_404(book_id)
        if app.state.active_quiz.get(book_id, 0):
            raise HTTPException(409, "Wait for comprehension check to finish before removing the book")
        active = app.state.jobs.get(book_id)
        if active and not active.done():
            raise HTTPException(409, "Wait for current processing to finish, then remove the book")
        if app.state.active_chat_streams.get(book_id, 0):
            raise HTTPException(409, "Wait for the current chat answer to finish, then remove the book")
        db.delete_book(book_id)
        app.state.jobs.pop(book_id, None)
        # Only the app's own copy is removed; the user's original PDF is untouched.
        (db.data_dir / "books" / f"{book_id}.pdf").unlink(missing_ok=True)
        return Response(status_code=204)

    @app.delete("/api/books/{book_id}/annotations/{annotation_id}", status_code=204)
    async def delete_annotation(book_id: str, annotation_id: int) -> Response:
        _book_or_404(book_id)
        try:
            db.delete_annotation(book_id, annotation_id)
        except KeyError:
            raise HTTPException(404, "Annotation was not found in this book") from None
        return Response(status_code=204)
