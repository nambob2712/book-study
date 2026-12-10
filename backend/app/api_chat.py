"""Chat streaming and reader asset routes."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse

from .api_models import (
    ChatRequest,
    FRONTEND_OUT,
    RetryChatRequest,
    _event,
    _message_ui,
)
from .providers import MissingProviderKey, ProviderError, SpendCapExceeded


def register_routes(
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
) -> None:
    def _chat_stream(
        book_id: str,
        user: dict[str, Any],
        assistant_id: int,
        model_id: str,
        think_deeper: bool,
        request: Request,
    ) -> StreamingResponse:
        async def events():
            content = ""
            streamed_citations: list[dict[str, Any]] = []
            citation_blocks: list[tuple[int, int | None]] = []
            block_starts: dict[int, int] = {}
            block_spans: dict[int, tuple[int, int]] = {}
            finished = False
            try:
                from .chat import ChatService, UNSUPPORTED_ANSWER

                yield _event("status", {"phase": "finding_pages"})
                service = ChatService(db, provider, embedder=embedder)
                page = int(user["source_page"] or 1)
                prepared = await service.prepare(
                    book_id,
                    user["content"],
                    model_id,
                    page,
                    selection=user["selection_text"],
                    selection_page=page,
                    chip=user["action"],
                    exclude_message_id=user["id"],
                    task="chat_deep" if think_deeper else "chat_answer",
                )
                db.update_message(assistant_id, scope=prepared.scope_label)
                if prepared.unsupported:
                    content = UNSUPPORTED_ANSWER
                    db.update_message(assistant_id, content=content, status="complete")
                    finished = True
                    yield _event("delta", {"text": content})
                else:
                    yield _event(
                        "status",
                        {
                            "phase": "thinking",
                            "scope_label": prepared.scope_label,
                            "estimated_cost_usd": prepared.estimated_cost_usd,
                            "cache_status": prepared.cache_status,
                        },
                    )
                    task = "chat_deep" if think_deeper else "chat_answer"
                    stream = provider.stream(
                        model_id,
                        task,
                        prepared.messages,
                        book_id=book_id,
                        max_output_tokens=settings.chat_max_output_tokens,
                        document=prepared.document.document if prepared.document else None,
                        branch=prepared.branch,
                        prompt_tokens_estimate=prepared.prompt_tokens,
                        include_text_blocks=bool(prepared.document),
                    )
                    answering = False
                    try:
                        async for delta in stream:
                            if isinstance(delta, dict):
                                if delta.get("type") == "text_block_start":
                                    block_starts[int(delta["index"])] = len(content)
                                    continue
                                if delta.get("type") == "text_block_stop":
                                    index = int(delta["index"])
                                    block_spans[index] = (block_starts.pop(index, len(content)), len(content))
                                    continue
                                if delta.get("type") != "citation":
                                    continue
                                citation = service.citation_from_delta(delta.get("citation", {}), prepared)
                                if citation:
                                    if citation not in streamed_citations:
                                        streamed_citations.append(citation)
                                        db.update_message(assistant_id, citations=streamed_citations)
                                        yield _event("citation", {"citation": citation})
                                    citation_blocks.append(
                                        (streamed_citations.index(citation), delta.get("index"))
                                    )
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
                    citations = (
                        streamed_citations
                        if prepared.document
                        else service.citations_for_answer(content, prepared)
                    )
                    if content.strip() == UNSUPPORTED_ANSWER:
                        citations = []
                    elif prepared.document and citations:
                        from .citation_repair import repair_chat_citations

                        attachments = [
                            (index, *block_spans.get(block, (block_starts.get(block, 0), len(content))))
                            for index, block in citation_blocks
                        ]
                        page_texts = {
                            int(row["page"]): str(row.get("markdown") or "")
                            for row in db.list_pages(book_id, included_only=True)
                            if int(row["page"]) in prepared.allowed_pages
                        }
                        citations, _ = repair_chat_citations(
                            content,
                            citations,
                            attachments,
                            prepared.document,
                            page_texts,
                            prepared.allowed_pages,
                        )
                    db.update_message(assistant_id, content=content, citations=citations, status="complete")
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
                    book_id,
                    body.action,
                    body.page,
                )
            except StudyMapLanguageMismatch as exc:
                raise HTTPException(409, str(exc)) from exc
            if instant is None:
                raise HTTPException(409, "This study-map answer is not ready yet")
            content, citations = instant
            user = db.add_message(
                book_id,
                "user",
                body.text,
                source_page=body.page,
                selection_text=body.selection,
                action=body.action,
            )
            assistant = db.add_message(
                book_id, "assistant", content, citations=citations, scope="From study map"
            )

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
        model_id = (
            book["chat_model"]
            if book["chat_model"] in models and provider.model_available(book["chat_model"])
            else _default_chat()
        )
        _model(model_id)
        if not provider.model_available(model_id):
            raise HTTPException(409, "This model has no key. Add it to backend/.env and restart")
        user = db.add_message(
            book_id,
            "user",
            body.text,
            source_page=body.page,
            selection_text=body.selection,
            action=body.action,
        )
        assistant = db.add_message(book_id, "assistant", "", model_id=model_id, status="streaming")
        return _chat_stream(book_id, user, int(assistant["id"]), model_id, body.think_deeper, request)

    @app.post("/api/books/{book_id}/messages/{assistant_id}/retry")
    async def retry_chat(
        book_id: str, assistant_id: int, body: RetryChatRequest, request: Request
    ) -> StreamingResponse:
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
        db.update_message(
            assistant_id, content="", citations=[], status="streaming", model_id=model_id, scope=None
        )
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
