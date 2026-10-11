"""Loopback-only API and static reader for the local book study workspace."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path
import re
import time
import uuid
from typing import Any, Literal

from fastapi import FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import ModelConfig, Settings
from .db import Database
from .library import (
    apply_page_choices, estimate_ingest, file_sha256, index_book, register_book, selected_parse,
)
from .model_catalog import LABELS, MODELS, PROVIDERS
from .pdf_ingest import ParsedBook, detect_chapters, parse_pdf
from .providers import LLMProvider, MissingProviderKey, ProviderError, SpendCapExceeded
from .quiz import generation_estimate, generate_quiz, grade_answer, quiz_ui


MAX_UPLOAD_BYTES = 150 * 1024 * 1024
FRONTEND_OUT = Path(__file__).resolve().parents[2] / "frontend" / "web-out"


class CreateBook(BaseModel):
    token: str
    included_pages: list[int]
    ingest_model: str


class ReaderUpdate(BaseModel):
    last_page: int | None = None
    chat_model: str | None = None


class ChatRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)
    page: int = Field(ge=1)
    selection: str | None = Field(default=None, max_length=10_000)
    action: str | None = None
    think_deeper: bool = False


class RetryChatRequest(BaseModel):
    think_deeper: bool = False


class SettingsUpdate(BaseModel):
    default_ingest_model: str
    default_chat_model: str
    app_language: Literal["vi", "en"] | None = None


class ReprocessRequest(BaseModel):
    model: str


class PagesUpdate(BaseModel):
    included_pages: list[int]


class QuizGenerateRequest(BaseModel):
    regenerate: bool = False


class QuizGradeRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=10000)
    stage: Literal["initial", "follow_up"] = "initial"


class NormalizedRect(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: float = Field(ge=0, le=1, allow_inf_nan=False)
    y: float = Field(ge=0, le=1, allow_inf_nan=False)
    width: float = Field(gt=0, le=1, allow_inf_nan=False)
    height: float = Field(gt=0, le=1, allow_inf_nan=False)

    @model_validator(mode="after")
    def inside_page(self) -> NormalizedRect:
        if self.x + self.width > 1 + 1e-9 or self.y + self.height > 1 + 1e-9:
            raise ValueError("Rectangle must fit within its page")
        return self


class AnnotationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int = Field(ge=1)
    kind: Literal["highlight", "note"]
    color: Literal["yellow", "green", "blue"] = "yellow"
    quote: str = Field(default="", max_length=20_000)
    rects: list[NormalizedRect] = Field(default_factory=list, max_length=500)
    note_body: str = Field(default="", max_length=40_000)
    source: Literal["reader", "chat_answer", "quiz_answer"] = "reader"
    message_id: int | None = Field(default=None, ge=1)
    quiz_attempt_id: int | None = Field(default=None, ge=1)


class AnnotationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    color: Literal["yellow", "green", "blue"] | None = None
    note_body: str | None = Field(default=None, max_length=40_000)


@dataclass
class PendingUpload:
    path: Path
    parsed: ParsedBook
    title: str
    book_id: str
    created_at: float


def _json_value(value: Any, fallback: Any) -> Any:
    if value is None:
        return fallback
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


def _citations_for_ui(value: Any) -> tuple[list[int], list[int]]:
    valid: list[int] = []
    invalid: list[int] = []
    for item in value if isinstance(value, list) else []:
        if isinstance(item, int) and not isinstance(item, bool):
            valid.append(item)
        elif isinstance(item, dict) and isinstance(item.get("page"), int):
            (valid if item.get("verified") is True else invalid).append(item["page"])
    return list(dict.fromkeys(valid)), list(dict.fromkeys(invalid))


def _claim_ui(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    valid, invalid = _citations_for_ui(value.get("citations", []))
    return {"text": value.get("text", ""), "citations": valid,
            "unverified_citations": invalid, "citation_status": value.get("citation_status")}


def _message_ui(row: dict[str, Any], included: set[int] | None = None) -> dict[str, Any]:
    raw_citations = _json_value(row.get("citations_json"), [])
    valid, invalid = _citations_for_ui(raw_citations)
    details = [item for item in raw_citations if isinstance(item, dict)
               and isinstance(item.get("cited_text"), str)]
    if included is not None:
        invalid.extend(page for page in valid if page not in included)
        valid = [page for page in valid if page in included]
        details = [item for item in details if set(item.get("pages") or [item.get("page_start"), item.get("page_end")]).issubset(included)]
    return {"id": row["id"], "role": row["role"], "content": row["content"],
            "citations": valid, "unverified_citations": list(dict.fromkeys(invalid)),
            "citation_details": details,
            "model_id": row.get("model_id"), "scope": row.get("scope"),
            "source_page": row.get("source_page"), "selection_text": row.get("selection_text"),
            "action": row.get("action"),
            "status": row["status"], "created_at": row["created_at"]}


def _event(name: str, payload: dict[str, Any]) -> str:
    return f"event: {name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def create_app(
    *, settings: Settings | None = None, db: Database | None = None,
    provider: LLMProvider | None = None, models: dict[str, ModelConfig] | None = None,
    embedder: Any = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    db = db or Database(settings.data_dir)
    db.initialize()
    models = models or MODELS
    provider = provider or LLMProvider(db, models, settings.max_spend_usd, settings=settings)
    app = FastAPI(title="Book Study Assistant", docs_url=None, redoc_url=None)
    app.add_middleware(CORSMiddleware, allow_origins=[f"http://127.0.0.1:{settings.app_port}"],
                       allow_credentials=False, allow_methods=["GET", "POST", "PATCH", "DELETE"],
                       allow_headers=["Content-Type", "Accept"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.mount("/assets", StaticFiles(directory=FRONTEND_OUT / "assets", check_dir=False), name="assets")
    app.state.jobs = {}
    app.state.active_chat_streams = {}
    app.state.active_quiz = {}
    app.state.quiz_locks = {}
    app.state.pending = {}
    pending_dir = db.data_dir / "pending"
    pending_dir.mkdir(parents=True, exist_ok=True)
    # Pending tokens live only in memory; files from a prior process cannot be used.
    for orphan in pending_dir.glob("*.pdf"):
        orphan.unlink(missing_ok=True)

    def _expire_pending() -> None:
        now = time.monotonic()
        for token, pending in list(app.state.pending.items()):
            if now - pending.created_at > 30 * 60:
                pending.path.unlink(missing_ok=True)
                app.state.pending.pop(token, None)

    for prior in db.list_books():
        if prior["status"] in {"indexing", "processing"}:
            db.update_book(prior["id"], status="paused", error="Processing was interrupted; resume it.")

    def _book_or_404(book_id: str) -> dict[str, Any]:
        book = db.get_book(book_id)
        if book is None:
            raise HTTPException(404, "Book not found")
        return book

    def _default_ingest() -> str:
        choice = db.get_setting("default_ingest_model") or settings.default_ingest_model
        if choice in models and provider.model_available(choice):
            return choice
        return next((name for name in models if provider.model_available(name)),
                    choice if choice in models else next(iter(models)))

    def _default_chat() -> str:
        choice = db.get_setting("default_chat_model") or settings.default_chat_model
        if choice in models and provider.model_available(choice):
            return choice
        return next((name for name in models if provider.model_available(name)),
                    choice if choice in models else next(iter(models)))

    def _model(model_id: str, *, ingest: bool = False) -> ModelConfig:
        model = models.get(model_id)
        if model is None or (ingest and not model.allow_ingest):
            raise HTTPException(400, "Unknown or unsupported model")
        return model

    def _cost_for_book(book_id: str) -> float:
        return float(sum((Decimal(row["cost_usd"]) for row in db.list_llm_calls(book_id)), Decimal(0)))

    def _begin_chat_stream(book_id: str) -> None:
        app.state.active_chat_streams[book_id] = app.state.active_chat_streams.get(book_id, 0) + 1

    def _end_chat_stream(book_id: str) -> None:
        remaining = app.state.active_chat_streams[book_id] - 1
        if remaining:
            app.state.active_chat_streams[book_id] = remaining
        else:
            app.state.active_chat_streams.pop(book_id, None)

    class _TrackedChatResponse(StreamingResponse):
        def __init__(self, content: Any, *, book_id: str, assistant_id: int | None = None):
            super().__init__(content, media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
            self.book_id = book_id
            self.assistant_id = assistant_id

        async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
            try:
                await super().__call__(scope, receive, send)
            finally:
                try:
                    # The generator may never start if the connection closes at
                    # response headers, leaving the saved answer in streaming state.
                    if self.assistant_id is not None:
                        row = db.get_message(self.assistant_id)
                        if row is not None and row["status"] == "streaming":
                            db.update_message(self.assistant_id, status="interrupted")
                finally:
                    _end_chat_stream(self.book_id)

    def _book_ui(book: dict[str, Any], *, details: bool = True) -> dict[str, Any]:
        with db.connection() as connection:
            progress_row = connection.execute(
                "SELECT COUNT(*), SUM(status = 'ready') FROM chapters WHERE book_id = ?",
                (book["id"],),
            ).fetchone()
            chat_ready = bool(connection.execute(
                "SELECT EXISTS(SELECT 1 FROM chunks WHERE book_id = ?)", (book["id"],),
            ).fetchone()[0])
            page_rows = (connection.execute(
                "SELECT page, label, included, label_uncertain FROM pages WHERE book_id = ? ORDER BY page",
                (book["id"],),
            ).fetchall() if details else [])
        total, done = int(progress_row[0]), int(progress_row[1] or 0)
        result = {**book, "progress": round(100 * done / total) if total else 0,
                  "chat_ready": chat_ready, "warning": book.get("error"),
                  "cost_usd": _cost_for_book(book["id"])}
        if result["chat_model"] not in models or not provider.model_available(result["chat_model"]):
            result["chat_model"] = _default_chat()
        result["ingest_model_unavailable"] = result["ingest_model"] not in models
        if result["ingest_model_unavailable"]:
            # Keep historical provenance in SQLite, but never expose a retired
            # provider as a current selectable model in the workspace.
            result["ingest_model"] = None
        if details:
            result["page_labels"] = {str(p["page"]): p["label"] or str(p["page"]) for p in page_rows}
            result["included_pages"] = [p["page"] for p in page_rows if p["included"]]
            result["label_uncertain_pages"] = [p["page"] for p in page_rows if p["label_uncertain"]]
        return result

    async def _process(book_id: str, *, index_needed: bool) -> None:
        try:
            if index_needed:
                await asyncio.to_thread(index_book, db, book_id, embedder=embedder)
            book = db.get_book(book_id)
            if book is None:
                return
            if not provider.model_available(book["ingest_model"]):
                db.update_book(book_id, status="paused", error="Ingest model key is not set. Add it to backend/.env and restart, then Resume.")
                return
            from .study_jobs import run_study
            await run_study(db, provider, book_id, book["ingest_model"], embedder=embedder)
        except Exception as exc:
            db.update_book(book_id, status="error", error=str(exc)[:300])
        finally:
            app.state.jobs.pop(book_id, None)

    def _launch(book_id: str, *, index_needed: bool) -> None:
        active = app.state.jobs.get(book_id)
        if active and not active.done():
            raise HTTPException(409, "This book is already processing")
        app.state.jobs[book_id] = asyncio.create_task(_process(book_id, index_needed=index_needed))

    @app.on_event("shutdown")
    async def _shutdown() -> None:
        tasks = list(app.state.jobs.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        for pending in app.state.pending.values():
            pending.path.unlink(missing_ok=True)
        app.state.pending.clear()

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/books")
    async def list_books() -> list[dict[str, Any]]:
        return [_book_ui(book, details=False) for book in db.list_books()]

    @app.post("/api/books/prepare")
    async def prepare_book(file: UploadFile = File(...)) -> dict[str, Any]:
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
            parsed = await asyncio.to_thread(parse_pdf, destination)
        except HTTPException:
            destination.unlink(missing_ok=True)
            raise
        except Exception as exc:
            destination.unlink(missing_ok=True)
            raise HTTPException(400, f"Could not read this PDF: {str(exc)[:180]}") from None
        book_id = file_sha256(destination)
        title = Path(file.filename).stem[:240]
        app.state.pending[token] = PendingUpload(destination, parsed, title, book_id, time.monotonic())
        selected = sorted(parsed.included_pages)
        model = models.get(_default_ingest())
        estimate = (estimate_ingest(parsed, model, db=db,
                                    reasoning_effort=settings.reasoning_effort_for("ingest_chapter"))
                    if model and selected else None)
        return {
            "token": token, "existing_book_id": book_id if db.get_book(book_id) else None,
            "title": title, "page_count": parsed.page_count,
            "pages": [{"page": p.page, "label": p.label,
                       "reason": p.exclusion_reason, "suggested_exclude": not p.included,
                       "label_uncertain": p.label_uncertain}
                      for p in parsed.pages],
            "included_pages": selected, "estimate": estimate,
            "warning": " ".join(parsed.warnings) or None,
        }

    @app.post("/api/books")
    async def create_book(body: CreateBook) -> dict[str, Any]:
        _expire_pending()
        _model(body.ingest_model, ingest=True)
        pending: PendingUpload | None = app.state.pending.get(body.token)
        if pending is None or not pending.path.exists():
            raise HTTPException(410, "Upload expired. Add the PDF again")
        try:
            book, duplicate = register_book(
                db, pending.path, pending.parsed,
                included_pages=body.included_pages, ingest_model=body.ingest_model,
                chat_model=_default_chat(), title=pending.title,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        app.state.pending.pop(body.token, None)
        pending.path.unlink(missing_ok=True)
        if not duplicate:
            _launch(str(book["id"]), index_needed=True)
        return {"id": book["id"], "existing": duplicate}

    @app.get("/api/books/prepare/{token}/estimate")
    async def estimate_pending(token: str, model_id: str = Query(...),
                               included_pages: str | None = None) -> dict[str, Any]:
        _expire_pending()
        pending: PendingUpload | None = app.state.pending.get(token)
        if pending is None:
            raise HTTPException(410, "Upload expired. Add the PDF again")
        model = _model(model_id, ingest=True)
        try:
            pages = (sorted(pending.parsed.included_pages) if included_pages is None else
                     [int(item) for item in included_pages.split(",") if item])
            selected = apply_page_choices(pending.parsed, pages)
        except ValueError:
            raise HTTPException(400, "Invalid page selection") from None
        return estimate_ingest(selected, model, db=db,
                               reasoning_effort=settings.reasoning_effort_for("ingest_chapter"))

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
        return FileResponse(path, media_type="application/pdf", filename=f"{book_id}.pdf",
                            content_disposition_type="inline")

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
        return {"page_count": book["page_count"],
                "pages": [{"page": p["page"], "label": p["label"],
                           "reason": p["exclusion_reason"], "suggested_exclude": not bool(p["included"]),
                           "label_uncertain": bool(p["label_uncertain"])}
                          for p in pages],
                "included_pages": [p["page"] for p in pages if p["included"]]}

    @app.get("/api/books/{book_id}/estimate")
    async def estimate_book(book_id: str, model_id: str = Query(...),
                            included_pages: str | None = None) -> dict[str, Any]:
        _book_or_404(book_id)
        model = _model(model_id, ingest=True)
        parsed, _ = await asyncio.to_thread(selected_parse, db, book_id)
        if included_pages is not None:
            try:
                numbers = [int(item) for item in included_pages.split(",") if item]
                parsed = apply_page_choices(parsed, numbers)
            except ValueError:
                raise HTTPException(400, "Invalid page selection") from None
        return estimate_ingest(parsed, model, db=db,
                               reasoning_effort=settings.reasoning_effort_for("ingest_chapter"))

    @app.patch("/api/books/{book_id}/pages")
    async def update_pages(book_id: str, body: PagesUpdate) -> dict[str, Any]:
        book = _book_or_404(book_id)
        if app.state.active_quiz.get(book_id, 0):
            raise HTTPException(409, "Wait for comprehension check to finish before editing pages")
        active = app.state.jobs.get(book_id)
        if active and not active.done():
            raise HTTPException(409, "Wait for current processing to finish before editing pages")
        parsed = await asyncio.to_thread(parse_pdf, db.data_dir / "books" / f"{book_id}.pdf")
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
            if (prior["status"] == "ready" and isinstance(meta, dict)
                    and meta.get("model_id") == book["ingest_model"]
                    and isinstance(meta.get("fingerprint"), str)):
                reusable[meta["fingerprint"]] = prior["summary_json"]
        replacement = []
        for chapter in chapters:
            request = build_chapter_request(selected, chapter, model_id=book["ingest_model"])
            fingerprint = _chapter_fingerprint(request, book["ingest_model"])
            kept = reusable.get(fingerprint)
            replacement.append({
                "idx": chapter.idx, "title": chapter.title,
                "page_start": chapter.page_start, "page_end": chapter.page_end,
                "method": chapter.method, "parent_idx": chapter.parent_idx,
                "part": chapter.part, "parts": chapter.parts,
                "summary_json": kept, "status": "ready" if kept else "pending",
            })
        db.update_book(book_id, status="indexing", overview_json=None, error=None,
                       page_revision=int(book["page_revision"]) + 1,
                       page_range=f"{min(selected.included_pages)}-{max(selected.included_pages)}",
                       chapter_method=chapters[0].method)
        db.replace_pages(book_id, ({"page": p.page, "label": p.label,
                                    "markdown": p.markdown, "included": p.included,
                                    "exclusion_reason": p.exclusion_reason,
                                    "label_uncertain": p.label_uncertain}
                                   for p in selected.pages))
        db.replace_chapters(book_id, replacement)
        db.replace_glossary(book_id, [])
        _launch(book_id, index_needed=True)
        return _book_ui(_book_or_404(book_id))

    @app.get("/api/books/{book_id}/study")
    async def get_study(book_id: str) -> dict[str, Any]:
        book = _book_or_404(book_id)
        overview = _json_value(book.get("overview_json"), None)
        study_language = (overview.get("_study", {}).get("language", "en")
                          if isinstance(overview, dict) else None)
        if isinstance(overview, dict):
            overview = {key: _claim_ui(value) if key in {"topic", "central_problem", "thesis"}
                        else [_claim_ui(item) for item in value] if key == "key_ideas" and isinstance(value, list)
                        else value for key, value in overview.items() if key != "_study"}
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
            merged = (part_value.get("_study", {}).get("merged")
                      if isinstance(part_value, dict) else None)
            summary = merged if len(group) > 1 and isinstance(merged, dict) else part_value
            statuses = {row["status"] for row in group}
            status = ("ready" if statuses == {"ready"} and (len(group) == 1 or merged)
                      else "error" if "error" in statuses else "paused" if "paused" in statuses
                      else "processing" if "processing" in statuses or merged is None and statuses == {"ready"}
                      else "pending")
            visible = {key: value for key, value in first.items()
                       if key not in {"summary_json", "part", "parts", "parent_idx"}}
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
            glossary.append({**row, "also_pages": _json_value(row["also_pages"], []),
                             "status": "defined" if row["definition"] else "no definition found"})
        return {"overview": overview, "chapters": chapters, "glossary": glossary,
                "language": study_language}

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
    async def update_annotation(book_id: str, annotation_id: int,
                                body: AnnotationUpdate) -> dict[str, Any]:
        _book_or_404(book_id)
        try:
            return db.update_annotation(book_id, annotation_id,
                                        **body.model_dump(exclude_unset=True))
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

    @app.get("/api/models")
    async def get_models() -> dict[str, Any]:
        return {"models": [
            {"id": model.id, "label": LABELS.get(model.id, model.id),
             "provider": model.provider, "enabled": provider.model_available(model.id),
             "reason": None if provider.model_available(model.id) else "Add its key to backend/.env and restart",
             "can_ingest": model.allow_ingest, "can_chat": True}
            for model in models.values()],
            "default_ingest_model": _default_ingest(), "default_chat_model": _default_chat()}

    @app.get("/api/settings")
    async def get_settings() -> dict[str, Any]:
        return {"providers": [{"id": name, "key_set": settings.key_is_set(env)}
                              for name, env in PROVIDERS.items()],
                "default_ingest_model": _default_ingest(), "default_chat_model": _default_chat(),
                "app_language": db.get_setting("app_language") or "vi",
                "reasoning_effort": {
                    "ingest": settings.reasoning_effort_for("ingest_chapter"),
                    "chat": settings.reasoning_effort_for("chat_answer"),
                    "deep": settings.reasoning_effort_for("chat_deep"),
                    "router": settings.reasoning_effort_for("chat_router"),
                },
                "anthropic_effort": {
                    "ingest": settings.anthropic_effort_for("ingest_chapter"),
                    "chat": settings.anthropic_effort_for("chat_answer"),
                    "deep": settings.anthropic_effort_for("chat_deep"),
                    "router": settings.anthropic_effort_for("chat_router"),
                },
                "service_tier_chat": settings.service_tier_for("chat_answer"),
                "prices": [{"model_id": m.id, "input": float(m.price_input_per_million),
                            "cached_input": float(m.price_cached_input_per_million),
                            "output": float(m.price_output_per_million),
                            "cache_write_5m": float(m.price_input_per_million * Decimal("1.25")),
                            "cache_write_1h": float(m.price_cache_write_1h_per_million),
                            "long_input": float(m.price_input_long_per_million),
                            "long_cached_input": float(m.price_cached_input_long_per_million),
                            "long_cache_write_5m": float(m.price_input_long_per_million * Decimal("1.25")),
                            "long_cache_write_1h": float(m.price_cache_write_1h_long_per_million),
                            "long_output": float(m.price_output_long_per_million)} for m in models.values()],
                "total_cost_usd": float(db.spent_usd()),
                "max_spend_usd": float(settings.max_spend_usd)}

    @app.patch("/api/settings")
    async def patch_settings(body: SettingsUpdate) -> dict[str, Any]:
        _model(body.default_ingest_model, ingest=True)
        _model(body.default_chat_model)
        db.put_setting("default_ingest_model", body.default_ingest_model)
        db.put_setting("default_chat_model", body.default_chat_model)
        if body.app_language is not None:
            db.put_setting("app_language", body.app_language)
        return await get_settings()

    @app.post("/api/books/{book_id}/resume")
    async def resume_book(book_id: str) -> dict[str, Any]:
        book = _book_or_404(book_id)
        if book["status"] == "ready":
            return _book_ui(book)
        if book["ingest_model"] not in models:
            raise HTTPException(409, "The previous ingest model is unavailable. Choose an OpenAI model in Settings and confirm reprocessing.")
        db.update_book(book_id, status="processing", error=None)
        _launch(book_id, index_needed=not bool(db.list_chunks(book_id)))
        return _book_ui(_book_or_404(book_id))

    @app.post("/api/books/{book_id}/chapters/{chapter_idx}/retry")
    async def retry_chapter(book_id: str, chapter_idx: int) -> dict[str, str]:
        book = _book_or_404(book_id)
        if book["ingest_model"] not in models:
            raise HTTPException(409, "The previous ingest model is unavailable. Choose an OpenAI model in Settings and confirm reprocessing.")
        active = app.state.jobs.get(book_id)
        if active and not active.done():
            raise HTTPException(409, "Wait for current processing to finish")
        from .study_jobs import retry_chapter as reset_chapter
        reset_chapter(db, book_id, chapter_idx)
        db.update_book(book_id, status="processing", overview_json=None, error=None)
        _launch(book_id, index_needed=False)
        return {"status": "processing"}

    def _quiz_chapter(book_id: str, chapter_idx: int) -> None:
        _book_or_404(book_id)
        if not any(row["idx"] == chapter_idx for row in db.list_chapters(book_id)):
            raise HTTPException(404, "Chapter was not found")

    def _quiz_language() -> str:
        value = db.get_setting("app_language") or "vi"
        return value if value in {"vi", "en"} else "vi"

    @app.get("/api/books/{book_id}/chapters/{chapter_idx}/quiz")
    async def get_quiz(book_id: str, chapter_idx: int) -> dict[str, Any]:
        _quiz_chapter(book_id, chapter_idx)
        return quiz_ui(db, book_id, chapter_idx, _quiz_language())

    @app.get("/api/books/{book_id}/chapters/{chapter_idx}/quiz/estimate")
    async def estimate_quiz(book_id: str, chapter_idx: int) -> dict[str, Any]:
        _quiz_chapter(book_id, chapter_idx)
        try:
            return await generation_estimate(db, provider, book_id, chapter_idx, _quiz_language())
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        except ProviderError as exc:
            raise HTTPException(503, str(exc)) from None

    @app.post("/api/books/{book_id}/chapters/{chapter_idx}/quiz/generate")
    async def generate_chapter_quiz(book_id: str, chapter_idx: int,
                                    body: QuizGenerateRequest) -> dict[str, Any]:
        _quiz_chapter(book_id, chapter_idx)
        lock = app.state.quiz_locks.setdefault((book_id, chapter_idx), asyncio.Lock())
        async with lock:
            prior = db.latest_quiz_generation(book_id, chapter_idx)
            if prior and not body.regenerate:
                return quiz_ui(db, book_id, chapter_idx, _quiz_language())
            app.state.active_quiz[book_id] = app.state.active_quiz.get(book_id, 0) + 1
            try:
                await generate_quiz(db, provider, book_id, chapter_idx,
                                    _quiz_language(), regenerate=body.regenerate)
                return quiz_ui(db, book_id, chapter_idx, _quiz_language())
            except SpendCapExceeded as exc:
                raise HTTPException(402, str(exc)) from None
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from None
            except ProviderError as exc:
                raise HTTPException(503, str(exc)) from None
            finally:
                count = app.state.active_quiz[book_id] - 1
                if count:
                    app.state.active_quiz[book_id] = count
                else:
                    app.state.active_quiz.pop(book_id, None)

    @app.post("/api/books/{book_id}/chapters/{chapter_idx}/quiz/questions/{question_id}/grade")
    async def grade_quiz_answer(book_id: str, chapter_idx: int, question_id: int,
                                body: QuizGradeRequest) -> dict[str, Any]:
        _quiz_chapter(book_id, chapter_idx)
        question = db.get_quiz_question(book_id, question_id)
        if question is None or question["chapter_idx"] != chapter_idx:
            raise HTTPException(404, "Quiz question was not found in this chapter")
        lock = app.state.quiz_locks.setdefault((book_id, chapter_idx), asyncio.Lock())
        async with lock:
            app.state.active_quiz[book_id] = app.state.active_quiz.get(book_id, 0) + 1
            try:
                await grade_answer(db, provider, book_id, question_id, body.answer,
                                   body.stage, _quiz_language())
                return quiz_ui(db, book_id, chapter_idx, _quiz_language())
            except SpendCapExceeded as exc:
                raise HTTPException(402, str(exc)) from None
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from None
            except ProviderError as exc:
                raise HTTPException(503, str(exc)) from None
            finally:
                count = app.state.active_quiz[book_id] - 1
                if count:
                    app.state.active_quiz[book_id] = count
                else:
                    app.state.active_quiz.pop(book_id, None)

    @app.post("/api/books/{book_id}/reprocess")
    async def reprocess_book(book_id: str, body: ReprocessRequest) -> dict[str, Any]:
        _book_or_404(book_id)
        _model(body.model, ingest=True)
        active = app.state.jobs.get(book_id)
        if active and not active.done():
            raise HTTPException(409, "Wait for current processing to finish")
        from .study_jobs import reset_study
        reset_study(db, book_id)
        db.update_book(book_id, ingest_model=body.model, status="processing", error=None)
        _launch(book_id, index_needed=not bool(db.list_chunks(book_id)))
        return _book_ui(_book_or_404(book_id))

    def _chat_stream(book_id: str, user: dict[str, Any], assistant_id: int,
                     model_id: str, think_deeper: bool, request: Request) -> StreamingResponse:
        async def events():
            content = ""
            streamed_citations: list[dict[str, Any]] = []
            finished = False
            try:
                from .chat import ChatService, unsupported_answer
                yield _event("status", {"phase": "finding_pages"})
                language = db.get_setting("app_language") or "vi"
                service = ChatService(db, provider, embedder=embedder, language_override=language)
                page = int(user["source_page"] or 1)
                prepared = await service.prepare(
                    book_id, user["content"], model_id, page,
                    selection=user["selection_text"], selection_page=page,
                    chip=user["action"], exclude_message_id=user["id"],
                    task="chat_deep" if think_deeper else "chat_answer",
                )
                db.update_message(assistant_id, scope=prepared.scope_label)
                if prepared.unsupported:
                    content = unsupported_answer(language)
                    db.update_message(assistant_id, content=content, status="complete")
                    finished = True
                    yield _event("delta", {"text": content})
                else:
                    yield _event("status", {"phase": "thinking",
                                            "scope_label": prepared.scope_label,
                                            "estimated_cost_usd": prepared.estimated_cost_usd,
                                            "cache_status": prepared.cache_status})
                    task = "chat_deep" if think_deeper else "chat_answer"
                    stream = provider.stream(
                        model_id, task, prepared.messages, book_id=book_id,
                        max_output_tokens=settings.chat_max_output_tokens,
                        document=prepared.document.document if prepared.document else None,
                        branch=prepared.branch,
                        prompt_tokens_estimate=prepared.prompt_tokens,
                    )
                    answering = False
                    try:
                        async for delta in stream:
                            if isinstance(delta, dict):
                                citation = service.citation_from_delta(delta.get("citation", {}), prepared)
                                if citation and citation not in streamed_citations:
                                    streamed_citations.append(citation)
                                    db.update_message(assistant_id, citations=streamed_citations)
                                    yield _event("citation", {"citation": citation})
                                if await request.is_disconnected():
                                    return
                                continue
                            content += delta
                            db.update_message(assistant_id, content=content)
                            if not answering:
                                answering = True
                                yield _event("status", {"phase": "answering"})
                            yield _event("delta", {"text": delta})
                            if await request.is_disconnected():
                                return
                    finally:
                        await stream.aclose()
                    citations = (streamed_citations if prepared.document
                                 else service.citations_for_answer(content, prepared))
                    if content.strip() == unsupported_answer(language):
                        citations = []
                    db.update_message(assistant_id, content=content,
                                      citations=citations, status="complete")
                    finished = True
                included = {p["page"] for p in db.list_pages(book_id, included_only=True)}
                row = db.get_message(assistant_id)
                assert row is not None
                yield _event("done", {"message": _message_ui(row, included)})
            except (ProviderError, SpendCapExceeded, MissingProviderKey, ValueError) as exc:
                db.update_message(assistant_id, content=content, status="interrupted")
                yield _event("error", {"message": str(exc)[:220]})
            finally:
                if not finished:
                    db.update_message(assistant_id, content=content, status="interrupted")

        response = _TrackedChatResponse(events(), book_id=book_id, assistant_id=assistant_id)
        _begin_chat_stream(book_id)
        return response

    @app.post("/api/books/{book_id}/chat")
    async def chat(book_id: str, body: ChatRequest, request: Request) -> StreamingResponse:
        book = _book_or_404(book_id)
        if body.page > book["page_count"]:
            raise HTTPException(400, "Page is outside this PDF")
        from .chat import ChatService, StudyMapLanguageMismatch
        if body.action in {"study_map_chapter", "study_map_problem"}:
            try:
                instant = ChatService(db, provider, embedder=embedder).study_map_answer(
                    book_id, body.action, body.page,
                )
            except StudyMapLanguageMismatch as exc:
                raise HTTPException(409, str(exc)) from exc
            if instant is None:
                raise HTTPException(409, "This study-map answer is not ready yet")
            content, citations = instant
            user = db.add_message(book_id, "user", body.text, source_page=body.page,
                                  selection_text=body.selection, action=body.action)
            language = db.get_setting("app_language") or "vi"
            assistant = db.add_message(book_id, "assistant", content,
                                       citations=citations,
                                       scope="Từ bản đồ học" if language == "vi" else "From study map")

            async def instant_events():
                yield _event("delta", {"text": content})
                included = {p["page"] for p in db.list_pages(book_id, included_only=True)}
                yield _event("done", {"message": _message_ui(assistant, included)})

            response = _TrackedChatResponse(instant_events(), book_id=book_id)
            _begin_chat_stream(book_id)
            return response
        if book["status"] == "indexing":
            raise HTTPException(409, "Page choices are being indexed. Try again shortly")
        if not db.list_chunks(book_id):
            raise HTTPException(409, "Book indexing is not finished yet")
        model_id = (book["chat_model"] if book["chat_model"] in models
                    and provider.model_available(book["chat_model"]) else _default_chat())
        _model(model_id)
        if not provider.model_available(model_id):
            raise HTTPException(409, "This model has no key. Add it to backend/.env and restart")
        user = db.add_message(book_id, "user", body.text, source_page=body.page,
                              selection_text=body.selection, action=body.action)
        assistant = db.add_message(book_id, "assistant", "", model_id=model_id, status="streaming")
        return _chat_stream(book_id, user, int(assistant["id"]), model_id, body.think_deeper, request)

    @app.post("/api/books/{book_id}/messages/{assistant_id}/retry")
    async def retry_chat(book_id: str, assistant_id: int, body: RetryChatRequest,
                         request: Request) -> StreamingResponse:
        book = _book_or_404(book_id)
        messages = db.list_messages(book_id)
        position = next((i for i, item in enumerate(messages) if item["id"] == assistant_id), None)
        if position is None or position == 0:
            raise HTTPException(404, "Interrupted answer was not found in this book")
        assistant, user = messages[position], messages[position - 1]
        if assistant["role"] != "assistant" or assistant["status"] != "interrupted" or user["role"] != "user":
            raise HTTPException(409, "Only an interrupted answer can be retried")
        if int(user["page_revision"]) != int(book["page_revision"]):
            raise HTTPException(409, "Page choices changed; send the question again")
        if book["status"] == "indexing" or not db.list_chunks(book_id):
            raise HTTPException(409, "Book indexing is not finished yet")
        model_id = book["chat_model"] if book["chat_model"] in models else _default_chat()
        if not provider.model_available(model_id):
            raise HTTPException(409, "This model has no key. Add it to backend/.env and restart")
        db.update_message(assistant_id, content="", citations=[], status="streaming",
                          model_id=model_id, scope=None)
        return _chat_stream(book_id, user, assistant_id, model_id, body.think_deeper, request)

    @app.get("/")
    @app.get("/books/{book_id}")
    async def frontend(book_id: str | None = None) -> Any:
        index = FRONTEND_OUT / "index.html"
        if not index.exists():
            return HTMLResponse("Frontend is not built. Run scripts/start.sh again.", status_code=503)
        return FileResponse(index)

    @app.get("/pdf.worker.min.mjs")
    async def pdf_worker() -> FileResponse:
        worker = FRONTEND_OUT / "pdf.worker.min.mjs"
        if not worker.exists():
            raise HTTPException(503, "PDF viewer worker is not built")
        return FileResponse(worker, media_type="text/javascript")

    return app


app = create_app()
