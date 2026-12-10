"""Model settings, processing and chapter quiz routes."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any

from fastapi import HTTPException

from .api_models import (
    PracticeReminderRequest,
    QuizGenerateRequest,
    QuizGradeRequest,
    RecallRequest,
    ReprocessRequest,
    SettingsUpdate,
)
from .book_question_service import book_questions_ui, grade_book_answer
from .book_questions import refresh_book_questions
from .library import selected_parse
from .model_catalog import LABELS, PROVIDERS
from .practice import practice_again, update_reminder
from .providers import ProviderError, SpendCapExceeded
from .quiz import generate_quiz, generation_estimate, grade_answer, quiz_ui
from .recall import recall_ui, submit_recall


def register_routes(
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
) -> None:
    @app.get("/api/models")
    async def get_models() -> dict[str, Any]:
        return {
            "models": [
                {
                    "id": model.id,
                    "label": LABELS.get(model.id, model.id),
                    "provider": model.provider,
                    "enabled": provider.model_available(model.id),
                    "reason": None
                    if provider.model_available(model.id)
                    else "Add its key to backend/.env and restart",
                    "can_ingest": model.allow_ingest,
                    "can_chat": True,
                }
                for model in models.values()
            ],
            "default_ingest_model": _default_ingest(),
            "default_chat_model": _default_chat(),
        }

    @app.get("/api/settings")
    async def get_settings() -> dict[str, Any]:
        return {
            "providers": [
                {"id": name, "key_set": settings.key_is_set(env)} for name, env in PROVIDERS.items()
            ],
            "default_ingest_model": _default_ingest(),
            "default_chat_model": _default_chat(),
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
            "prices": [
                {
                    "model_id": m.id,
                    "input": float(m.price_input_per_million),
                    "cached_input": float(m.price_cached_input_per_million),
                    "output": float(m.price_output_per_million),
                    "cache_write_5m": float(m.price_input_per_million * Decimal("1.25")),
                    "cache_write_1h": float(m.price_cache_write_1h_per_million),
                    "long_input": float(m.price_input_long_per_million),
                    "long_cached_input": float(m.price_cached_input_long_per_million),
                    "long_cache_write_5m": float(m.price_input_long_per_million * Decimal("1.25")),
                    "long_cache_write_1h": float(m.price_cache_write_1h_long_per_million),
                    "long_output": float(m.price_output_long_per_million),
                }
                for m in models.values()
            ],
            "total_cost_usd": float(db.spent_usd()),
            "max_spend_usd": float(settings.max_spend_usd),
        }

    @app.patch("/api/settings")
    async def patch_settings(body: SettingsUpdate) -> dict[str, Any]:
        _model(body.default_ingest_model, ingest=True)
        _model(body.default_chat_model)
        db.put_setting("default_ingest_model", body.default_ingest_model)
        db.put_setting("default_chat_model", body.default_chat_model)
        return await get_settings()

    @app.post("/api/books/{book_id}/resume")
    async def resume_book(book_id: str) -> dict[str, Any]:
        book = _book_or_404(book_id)
        if book["status"] == "ready":
            return _book_ui(book)
        if book["ingest_model"] not in models:
            raise HTTPException(
                409,
                "The previous ingest model is unavailable. Choose an OpenAI model in Settings and confirm reprocessing.",
            )
        db.update_book(book_id, status="processing", error=None)
        _launch(book_id, index_needed=not bool(db.list_chunks(book_id)))
        return _book_ui(_book_or_404(book_id))

    @app.post("/api/books/{book_id}/chapters/{chapter_idx}/retry")
    async def retry_chapter(book_id: str, chapter_idx: int) -> dict[str, str]:
        book = _book_or_404(book_id)
        if book["ingest_model"] not in models:
            raise HTTPException(
                409,
                "The previous ingest model is unavailable. Choose an OpenAI model in Settings and confirm reprocessing.",
            )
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
        return "en"

    @app.get("/api/books/{book_id}/chapters/{chapter_idx}/book-questions")
    async def get_book_questions(book_id: str, chapter_idx: int) -> dict[str, Any]:
        _quiz_chapter(book_id, chapter_idx)
        if db.book_questions_scan_needed(book_id):
            lock = app.state.quiz_locks.setdefault((book_id, 0), asyncio.Lock())
            async with lock:
                if db.book_questions_scan_needed(book_id):
                    await asyncio.to_thread(refresh_book_questions, db, book_id)
        return book_questions_ui(db, book_id, chapter_idx)

    @app.post("/api/books/{book_id}/chapters/{chapter_idx}/book-questions/{question_id}/grade")
    async def grade_book_question(
        book_id: str, chapter_idx: int, question_id: int, body: QuizGradeRequest
    ) -> dict[str, Any]:
        _quiz_chapter(book_id, chapter_idx)
        question = db.get_book_question(book_id, question_id)
        if question is None or question["chapter_idx"] != chapter_idx:
            raise HTTPException(404, "Book question was not found in this chapter")
        lock = app.state.quiz_locks.setdefault((book_id, chapter_idx), asyncio.Lock())
        async with lock:
            app.state.active_quiz[book_id] = app.state.active_quiz.get(book_id, 0) + 1
            try:
                return await grade_book_answer(
                    db,
                    provider,
                    book_id,
                    question_id,
                    body.answer,
                    body.stage,
                    _quiz_language(),
                    body.parent_attempt_id,
                )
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
    async def generate_chapter_quiz(
        book_id: str, chapter_idx: int, body: QuizGenerateRequest
    ) -> dict[str, Any]:
        _quiz_chapter(book_id, chapter_idx)
        lock = app.state.quiz_locks.setdefault((book_id, chapter_idx), asyncio.Lock())
        async with lock:
            prior = db.latest_quiz_generation(book_id, chapter_idx)
            if prior and not body.regenerate:
                return quiz_ui(db, book_id, chapter_idx, _quiz_language())
            app.state.active_quiz[book_id] = app.state.active_quiz.get(book_id, 0) + 1
            try:
                await generate_quiz(
                    db, provider, book_id, chapter_idx, _quiz_language(), regenerate=body.regenerate
                )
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
    async def grade_quiz_answer(
        book_id: str, chapter_idx: int, question_id: int, body: QuizGradeRequest
    ) -> dict[str, Any]:
        _quiz_chapter(book_id, chapter_idx)
        question = db.get_quiz_question(book_id, question_id)
        if question is None or question["chapter_idx"] != chapter_idx:
            raise HTTPException(404, "Quiz question was not found in this chapter")
        lock = app.state.quiz_locks.setdefault((book_id, chapter_idx), asyncio.Lock())
        async with lock:
            app.state.active_quiz[book_id] = app.state.active_quiz.get(book_id, 0) + 1
            try:
                await grade_answer(
                    db,
                    provider,
                    book_id,
                    question_id,
                    body.answer,
                    body.stage,
                    _quiz_language(),
                    body.parent_attempt_id,
                )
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

    @app.get("/api/books/{book_id}/chapters/{chapter_idx}/recall")
    async def get_chapter_recall(book_id: str, chapter_idx: int) -> dict[str, Any]:
        _quiz_chapter(book_id, chapter_idx)
        try:
            return recall_ui(db, book_id, chapter_idx, _quiz_language())
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @app.post("/api/books/{book_id}/chapters/{chapter_idx}/recall")
    async def post_chapter_recall(book_id: str, chapter_idx: int, body: RecallRequest) -> dict[str, Any]:
        _quiz_chapter(book_id, chapter_idx)
        lock = app.state.quiz_locks.setdefault((book_id, chapter_idx), asyncio.Lock())
        async with lock:
            app.state.active_quiz[book_id] = app.state.active_quiz.get(book_id, 0) + 1
            try:
                return await submit_recall(db, provider, book_id, chapter_idx, _quiz_language(), body.answer)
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

    @app.get("/api/books/{book_id}/practice")
    async def get_practice(book_id: str) -> dict[str, Any]:
        _book_or_404(book_id)
        return practice_again(db, book_id, _quiz_language())

    @app.post("/api/books/{book_id}/practice/reminders")
    async def set_practice_reminder(book_id: str, body: PracticeReminderRequest) -> dict[str, Any]:
        _book_or_404(book_id)
        try:
            update_reminder(db, book_id, body.kind, body.chapter_idx, body.question_id, body.suppressed)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        return practice_again(db, book_id, _quiz_language())

    @app.post("/api/books/{book_id}/reprocess")
    async def reprocess_book(book_id: str, body: ReprocessRequest) -> dict[str, Any]:
        lock = app.state.page_mutation_locks.setdefault(book_id, asyncio.Lock())
        async with lock:
            _book_or_404(book_id)
            _model(body.model, ingest=True)
            if app.state.active_quiz.get(book_id, 0) or app.state.active_chat_streams.get(book_id, 0):
                raise HTTPException(409, "Wait for active chat or comprehension check to finish")
            active = app.state.jobs.get(book_id)
            if active and not active.done():
                raise HTTPException(409, "Wait for current processing to finish")
            try:
                selected, chapters = await asyncio.to_thread(selected_parse, db, book_id)
            except (OSError, RuntimeError, ValueError) as exc:
                raise HTTPException(400, f"Could not reread this PDF: {str(exc)[:180]}") from None
            if not chapters:
                raise HTTPException(400, "The selected pages have no readable chapters")
            if app.state.active_quiz.get(book_id, 0) or app.state.active_chat_streams.get(book_id, 0):
                raise HTTPException(409, "Wait for active chat or comprehension check to finish")
            active = app.state.jobs.get(book_id)
            if active and not active.done():
                raise HTTPException(409, "Wait for current processing to finish")
            db.reprocess_book_pages(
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
                (
                    {
                        "idx": chapter.idx,
                        "title": chapter.title,
                        "page_start": chapter.page_start,
                        "page_end": chapter.page_end,
                        "method": chapter.method,
                        "parent_idx": chapter.parent_idx,
                        "part": chapter.part,
                        "parts": chapter.parts,
                    }
                    for chapter in chapters
                ),
                ingest_model=body.model,
                chapter_method=chapters[0].method,
            )
            _launch(book_id, index_needed=True)
            return _book_ui(_book_or_404(book_id))
