"""Generate and grade a cited backward walk through a finished example."""

from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from .citations import citation_to_page
from .db import Database
from .deconstruct_candidates import find_candidates, selection_on_page
from .deconstruct_store import add_attempt, add_session, get_session, get_step
from .providers import InvalidJSON, LLMProvider, OutputTruncated
from .quiz import HAIKU, SONNET, SupportVerdict, _chapter_source, _support_messages, grade_quiz_response


KINDS = ("result", "parts", "basis", "change")
PROMPT = (Path(__file__).resolve().parents[2] / "prompts" / "deconstruct-generate-v2.txt").read_text(
    encoding="utf-8"
)


class StepDraft(BaseModel):
    kind: Literal["result", "parts", "basis", "change"]
    question: str = Field(min_length=8, max_length=1000)
    model_answer: str = Field(min_length=8, max_length=3000)
    rubric: str = Field(min_length=12, max_length=1200)
    source_quote: str = Field(min_length=12, max_length=3000)


def _normalized(value: str) -> str:
    return " ".join(value.split()).casefold()


def _example_source(
    db: Database, book_id: str, chapter_idx: int, page: int, text: str
) -> tuple[dict[str, Any], Any, set[int]]:
    book, source, allowed = _chapter_source(db, book_id, chapter_idx)
    if page not in allowed or not 8 <= len(text.strip()) <= 3000:
        raise ValueError("The example must be on an included page in this chapter")
    page_row = next((row for row in db.list_pages(book_id, included_only=True) if row["page"] == page), None)
    if page_row is None or not selection_on_page(text, page_row["markdown"]):
        raise ValueError("The selected example was not found on that PDF page")
    return book, source, allowed


def candidates(db: Database, book_id: str, chapter_idx: int) -> list[dict[str, Any]]:
    _, _, allowed = _chapter_source(db, book_id, chapter_idx)
    return find_candidates(db.list_pages(book_id, included_only=True), allowed)


def _messages(title: str, example: str, page: int) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": PROMPT},
        {
            "role": "user",
            "content": json.dumps(
                {"chapter": title, "example": example, "example_pdf_page": page}, ensure_ascii=False
            ),
        },
    ]


def _drafts(text: str) -> tuple[list[StepDraft], int]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    try:
        raw = json.loads(cleaned)
    except (ValueError, TypeError):
        return [], 4
    items = raw.get("steps") if isinstance(raw, dict) else None
    if not isinstance(items, list) or not 3 <= len(items) <= 4:
        return [], 4
    valid: list[StepDraft] = []
    dropped = 0
    previous = -1
    for item in items:
        try:
            draft = StepDraft.model_validate(item)
        except (ValueError, TypeError):
            dropped += 1
            continue
        order = KINDS.index(draft.kind)
        if order <= previous:
            dropped += 1
            continue
        valid.append(draft)
        previous = order
    return valid, dropped


def _citation(
    quote: str, raw: tuple[dict[str, Any], ...], source: Any, allowed: set[int]
) -> dict[str, Any] | None:
    expected = _normalized(quote)
    for item in raw:
        citation = citation_to_page(item, source)
        if (
            not citation
            or not citation["verified"]
            or len(citation["cited_text"]) > 3000
            or not set(citation["pages"]).issubset(allowed)
        ):
            continue
        cited = _normalized(citation["cited_text"])
        if expected == cited or (len(expected) >= 24 and expected in cited):
            return citation
    return None


def _batch_bound(provider: LLMProvider, messages: list[dict[str, str]], source: Any, tokens: int) -> Decimal:
    bound = provider.reservation_bound(
        SONNET,
        "deconstruct_generate",
        messages,
        max_output_tokens=2200,
        document=source.document,
        prompt_tokens_estimate=tokens,
    )
    worst_support = _support_messages("Q" * 1000, "A" * 3000, "R" * 1200, "P" * 3000)
    return bound + (
        provider.reservation_bound(HAIKU, "quiz_support", worst_support, max_output_tokens=100)
        * 2
        * provider.max_attempts
        * 4
    )


async def estimate(
    db: Database,
    provider: LLMProvider,
    book_id: str,
    chapter_idx: int,
    page: int,
    example: str,
    language: str = "en",
) -> dict[str, Any]:
    book, source, _ = _example_source(db, book_id, chapter_idx, page, example)
    messages = _messages(book["chapter_title"], example, page)
    tokens = await provider.count_tokens(SONNET, messages, source.document)
    generation_cost = Decimal(0)
    if provider.models[SONNET].provider != "fake":
        generation_cost, _ = provider.book_cost_estimate(
            SONNET, messages, source.document, tokens, 2200, task="deconstruct_generate"
        )
    sample_support = _support_messages("Q" * 240, "A" * 450, "R" * 180, "P" * 500)
    support_tokens = max(1, len(json.dumps(sample_support).encode("utf-8")) // 4)
    support_cost = Decimal(0)
    if provider.models[HAIKU].provider != "fake":
        support_cost, _ = provider.book_cost_estimate(
            HAIKU, sample_support, {}, support_tokens, 100, task="quiz_support"
        )
    bound = _batch_bound(provider, messages, source, tokens)
    available = await provider.available_spend_usd()
    return {
        "model_id": SONNET,
        "prompt_tokens": tokens,
        "estimated_cost_usd": float(generation_cost + support_cost * 4),
        "reservation_bound_usd": float(bound),
        "available_spend_usd": float(available),
        "can_admit": bound <= available,
    }


async def generate(
    db: Database,
    provider: LLMProvider,
    book_id: str,
    chapter_idx: int,
    page: int,
    example: str,
    source_kind: str,
    language: str = "en",
) -> dict[str, Any]:
    if source_kind not in {"selection", "candidate"}:
        raise ValueError("Invalid example source")
    book, source, allowed = _example_source(db, book_id, chapter_idx, page, example)
    messages = _messages(book["chapter_title"], example, page)
    tokens = await provider.count_tokens(SONNET, messages, source.document)
    bound = _batch_bound(provider, messages, source, tokens)
    accepted: list[dict[str, Any]] = []
    async with provider.reserve_batch(bound):
        try:
            result = await provider.complete_cited(
                SONNET,
                "deconstruct_generate",
                messages,
                source.document,
                book_id=book_id,
                prompt_tokens_estimate=tokens,
                max_output_tokens=2200,
                branch="deconstruct",
            )
        except OutputTruncated:
            return {"session": None, "dropped_count": 4}
        drafts, dropped = _drafts(result.text)
        for draft in drafts:
            citation = _citation(draft.source_quote, result.citations, source, allowed)
            if citation is None:
                dropped += 1
                continue
            if draft.kind == "basis" and any(cited_page > page for cited_page in citation["pages"]):
                dropped += 1
                continue
            try:
                check = await provider.complete(
                    HAIKU,
                    "quiz_support",
                    _support_messages(
                        draft.question, draft.model_answer, draft.rubric, citation["cited_text"]
                    ),
                    book_id=book_id,
                    response_model=SupportVerdict,
                    max_output_tokens=100,
                )
            except (InvalidJSON, OutputTruncated):
                dropped += 1
                continue
            if not check.parsed.supported:
                dropped += 1
                continue
            accepted.append(
                {
                    "kind": draft.kind,
                    "question": draft.question,
                    "model_answer": draft.model_answer,
                    "rubric": draft.rubric,
                    "citation": citation,
                }
            )
        if len(accepted) < 2:
            return {"session": None, "dropped_count": dropped}
        session = add_session(
            db,
            book_id,
            chapter_idx,
            int(book["page_revision"]),
            language,
            example,
            page,
            source_kind,
            dropped,
            accepted,
        )
    return {"session": session_ui(db, book_id, session["id"], language), "dropped_count": dropped}


def session_ui(db: Database, book_id: str, session_id: int, language: str = "en") -> dict[str, Any] | None:
    session = get_session(db, book_id, session_id)
    book = db.get_book(book_id)
    if session is None or book is None:
        return None
    pages_stale = int(session["page_revision"]) != int(book["page_revision"])
    session["stale_reason"] = (
        "pages" if pages_stale else "language" if session["language"] != language else None
    )
    session["stale"] = bool(session["stale_reason"])
    if pages_stale:
        for step in session["steps"]:
            step["citation"] = None
        session["trail"] = []
    return session


async def grade(
    db: Database,
    provider: LLMProvider,
    book_id: str,
    session_id: int,
    step_id: int,
    answer: str,
    language: str = "en",
) -> dict[str, Any]:
    session = session_ui(db, book_id, session_id, language)
    step = get_step(db, book_id, step_id)
    if session is None or step is None or step["session_id"] != session_id or session["stale"]:
        raise ValueError("This session needs new pages or language")
    position = next((index for index, row in enumerate(session["steps"]) if row["id"] == step_id), -1)
    if position < 0 or any(not row["attempts"] for row in session["steps"][:position]):
        raise ValueError("Answer earlier steps first")
    draft = await grade_quiz_response(
        provider,
        question=step["question"],
        model_answer=step["model_answer"],
        rubric=step["rubric"],
        cited_passage=step["citation"]["cited_text"],
        learner_answer=answer,
        stage="initial",
        language=language,
        book_id=book_id,
    )
    add_attempt(db, book_id, step_id, answer, draft.grade, draft.feedback, language)
    result = session_ui(db, book_id, session_id, language)
    assert result is not None
    return result
