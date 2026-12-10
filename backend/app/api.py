"""Loopback-only API and static reader for the local book study workspace."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from threading import Lock
import time
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import api_books, api_chat, api_deconstruct, api_settings_quiz
from .api_models import ChatRequest, FRONTEND_OUT
from .config import ModelConfig, Settings
from .db import Database
from .library import index_book
from .model_catalog import MODELS
from .practice import practice_again
from .providers import LLMProvider

__all__ = ["ChatRequest", "app", "create_app", "practice_again"]


def create_app(
    *,
    settings: Settings | None = None,
    db: Database | None = None,
    provider: LLMProvider | None = None,
    models: dict[str, ModelConfig] | None = None,
    embedder: Any = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    db = db or Database(settings.data_dir)
    db.initialize()
    models = models or MODELS
    provider = provider or LLMProvider(db, models, settings.max_spend_usd, settings=settings)
    app = FastAPI(title="Book Study", docs_url=None, redoc_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[f"http://127.0.0.1:{settings.app_port}"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Accept"],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.mount("/assets", StaticFiles(directory=FRONTEND_OUT / "assets", check_dir=False), name="assets")
    app.state.jobs = {}
    app.state.active_chat_streams = {}
    app.state.active_quiz = {}
    app.state.quiz_locks = {}
    app.state.page_mutation_locks = {}
    app.state.deconstruct_locks = {}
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
        return next(
            (name for name in models if provider.model_available(name)),
            choice if choice in models else next(iter(models)),
        )

    def _default_chat() -> str:
        choice = db.get_setting("default_chat_model") or settings.default_chat_model
        if choice in models and provider.model_available(choice):
            return choice
        return next(
            (name for name in models if provider.model_available(name)),
            choice if choice in models else next(iter(models)),
        )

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
            super().__init__(
                content,
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            )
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
                        assert db is not None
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
            chat_ready = bool(
                connection.execute(
                    "SELECT EXISTS(SELECT 1 FROM chunks WHERE book_id = ?)",
                    (book["id"],),
                ).fetchone()[0]
            )
            page_rows = (
                connection.execute(
                    "SELECT page, label, included, label_uncertain FROM pages WHERE book_id = ? ORDER BY page",
                    (book["id"],),
                ).fetchall()
                if details
                else []
            )
        total, done = int(progress_row[0]), int(progress_row[1] or 0)
        result = {
            **book,
            "progress": round(100 * done / total) if total else 0,
            "chat_ready": chat_ready,
            "warning": book.get("error"),
            "cost_usd": _cost_for_book(book["id"]),
            "practice_count": practice_again(db, book["id"])["total_count"],
        }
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
                db.update_book(
                    book_id,
                    status="paused",
                    error="Ingest model key is not set. Add it to backend/.env and restart, then Resume.",
                )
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

    api_books.register_routes(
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
    )
    api_settings_quiz.register_routes(
        app,
        db,
        settings,
        provider,
        models,
        _book_or_404,
        _book_ui,
        _default_ingest,
        _default_chat,
        _model,
        _launch,
    )
    api_deconstruct.register_routes(app, db, provider)
    api_chat.register_routes(
        app,
        db,
        settings,
        provider,
        models,
        embedder,
        _book_or_404,
        _default_chat,
        _model,
        _TrackedChatResponse,
        _begin_chat_stream,
    )
    return app


class _LazyApp:
    """Build the default app on first ASGI use, not during module import."""

    def __init__(self) -> None:
        self._app: FastAPI | None = None
        self._lock = Lock()

    def _get_app(self) -> FastAPI:
        if self._app is None:
            with self._lock:
                if self._app is None:
                    self._app = create_app()
        return self._app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        await self._get_app()(scope, receive, send)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._get_app(), name)


app = _LazyApp()
