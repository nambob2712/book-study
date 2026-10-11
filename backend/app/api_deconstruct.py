"""Chapter example practice routes."""

from __future__ import annotations

import asyncio
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .db import Database
from .deconstruct import candidates, estimate, generate, grade, session_ui
from .deconstruct_store import list_sessions
from .providers import LLMProvider, ProviderError, SpendCapExceeded


class ExampleRequest(BaseModel):
    page: int = Field(ge=1)
    example: str = Field(min_length=8, max_length=3000)
    source_kind: Literal["selection", "candidate"]
    language: Literal["vi", "en"]


class GenerateRequest(ExampleRequest):
    confirmed_revision: int = Field(ge=0)


class AnswerRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=10000)


def register_routes(app: FastAPI, db: Database, provider: LLMProvider) -> None:
    def language() -> str:
        value = db.get_setting("app_language") or "vi"
        return value if value in {"vi", "en"} else "vi"

    def chapter(book_id: str, chapter_idx: int) -> dict[str, Any]:
        book = db.get_book(book_id)
        if book is None:
            raise HTTPException(404, "Book was not found")
        rows = db.list_chapters(book_id)
        first = next((row for row in rows if row["idx"] == chapter_idx), None)
        if first is None or first.get("parent_idx") not in (None, 0, chapter_idx):
            raise HTTPException(404, "Visible chapter was not found")
        return book

    def current_request(body: ExampleRequest) -> None:
        if body.language != language():
            raise HTTPException(409, "App language changed; get a new estimate")

    @app.get("/api/books/{book_id}/chapters/{chapter_idx}/deconstruct")
    async def overview(book_id: str, chapter_idx: int) -> dict[str, Any]:
        chapter(book_id, chapter_idx)
        try:
            found = candidates(db, book_id, chapter_idx)
        except ValueError as exc:
            if str(exc) != "This chapter has no included text pages":
                raise HTTPException(409, str(exc)) from None
            found = []
        return {"candidates": found, "sessions": list_sessions(db, book_id, chapter_idx)}

    @app.post("/api/books/{book_id}/chapters/{chapter_idx}/deconstruct/estimate")
    async def cost_estimate(book_id: str, chapter_idx: int, body: ExampleRequest) -> dict[str, Any]:
        book = chapter(book_id, chapter_idx)
        current_request(body)
        try:
            result = await estimate(db, provider, book_id, chapter_idx,
                                    body.page, body.example, body.language)
            return {**result, "page_revision": int(book["page_revision"]), "language": body.language}
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        except ProviderError as exc:
            raise HTTPException(503, str(exc)) from None

    @app.post("/api/books/{book_id}/chapters/{chapter_idx}/deconstruct/generate")
    async def start(book_id: str, chapter_idx: int, body: GenerateRequest) -> dict[str, Any]:
        book = chapter(book_id, chapter_idx)
        current_request(body)
        if int(book["page_revision"]) != body.confirmed_revision:
            raise HTTPException(409, "Selected pages changed; get a new estimate")
        lock = app.state.deconstruct_locks.setdefault((book_id, chapter_idx), asyncio.Lock())
        async with lock:
            app.state.active_quiz[book_id] = app.state.active_quiz.get(book_id, 0) + 1
            try:
                return await generate(db, provider, book_id, chapter_idx, body.page,
                                      body.example, body.source_kind, body.language)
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

    @app.get("/api/books/{book_id}/chapters/{chapter_idx}/deconstruct/sessions/{session_id}")
    async def open_session(book_id: str, chapter_idx: int, session_id: int) -> dict[str, Any]:
        chapter(book_id, chapter_idx)
        session = session_ui(db, book_id, session_id, language())
        if session is None or session["chapter_idx"] != chapter_idx:
            raise HTTPException(404, "Session was not found in this chapter")
        return session

    @app.post("/api/books/{book_id}/chapters/{chapter_idx}/deconstruct/sessions/{session_id}/steps/{step_id}/grade")
    async def grade_step(book_id: str, chapter_idx: int, session_id: int, step_id: int,
                         body: AnswerRequest) -> dict[str, Any]:
        chapter(book_id, chapter_idx)
        lock = app.state.deconstruct_locks.setdefault((book_id, chapter_idx), asyncio.Lock())
        async with lock:
            app.state.active_quiz[book_id] = app.state.active_quiz.get(book_id, 0) + 1
            try:
                session = session_ui(db, book_id, session_id, language())
                if session is None or session["chapter_idx"] != chapter_idx:
                    raise HTTPException(404, "Session was not found in this chapter")
                return await grade(db, provider, book_id, session_id, step_id,
                                   body.answer, language())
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
