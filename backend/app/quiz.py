"""Chapter retrieval practice, isolated from the book's chat history."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
import json
import re
from typing import Any, Literal, Sequence

from pydantic import BaseModel, Field

from .citations import CitableDocument, book_document, citation_to_page
from .db import Database
from .providers import InvalidJSON, LLMProvider, OutputTruncated, Usage, calculate_cost


SONNET = "claude-sonnet-5-5"
HAIKU = "claude-haiku-5-5"
LEVELS = ("recall", "explain", "apply")
_PROMPT_PASSAGE_CHARS = 600
_SONNET_CACHE_MIN_TOKENS = 512
_TYPICAL_GENERATION_OUTPUT_TOKENS = 700
_TYPICAL_SUPPORT_OUTPUT_TOKENS = 100


class QuestionDraft(BaseModel):
    question: str = Field(min_length=8, max_length=1000)
    model_answer: str = Field(min_length=8, max_length=3000)
    rubric: str = Field(min_length=12, max_length=1200)


class SupportVerdict(BaseModel):
    supported: bool


class GradeDraft(BaseModel):
    grade: Literal["correct", "partly", "not_yet"]
    feedback: str = Field(min_length=3, max_length=1000)
    follow_up_question: str | None = Field(default=None, max_length=500)


def _one_sentence(feedback: str) -> str:
    text = feedback.strip()
    in_backticks = False
    for index, char in enumerate(text):
        if char == "`" and (index == 0 or text[index - 1] != "\\"):
            in_backticks = not in_backticks
        elif (
            not in_backticks and char in ".!?。！？" and (index + 1 == len(text) or text[index + 1].isspace())
        ):
            return text[: index + 1]
    return text


_WHY_HOW = re.compile(r"(?i)(?<!\w)(?:why|how)(?!\w)")


def _normalized_grade(draft: GradeDraft, stage: str) -> GradeDraft:
    follow = (draft.follow_up_question or "").strip() if stage == "initial" else ""
    if follow and not _WHY_HOW.search(follow):
        follow = ""
    if follow:
        question_end = re.search(r"[?？]", follow)
        follow = follow[: question_end.end()] if question_end else ""
    return draft.model_copy(
        update={"feedback": _one_sentence(draft.feedback), "follow_up_question": follow or None}
    )


async def grade_quiz_response(
    provider: LLMProvider,
    *,
    question: str,
    model_answer: str,
    rubric: str,
    cited_passage: str,
    learner_answer: str,
    stage: str,
    language: str = "en",
    prior_answer: str | None = None,
    book_id: str | None = None,
) -> GradeDraft:
    prompt = {
        "question": question,
        "model_answer": model_answer,
        "rubric": rubric,
        "cited_passage": cited_passage,
        "learner_answer": learner_answer,
        "stage": stage,
        "prior_answer": prior_answer,
    }
    result = await provider.complete(
        HAIKU,
        "quiz_grade",
        [
            {
                "role": "system",
                "content": "Grade the learner's meaning against the rubric and cited source, not exact wording. "
                "Use correct, partly or not_yet. Give exactly one sentence of constructive feedback in "
                "English. On the initial answer only, you may ask ONE concise why/how follow-up "
                "question in English; otherwise set follow_up_question to null. "
                "Never ask a follow-up on the follow_up stage. Return only the required JSON.",
            },
            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
        ],
        book_id=book_id,
        response_model=GradeDraft,
        max_output_tokens=250,
    )
    return _normalized_grade(result.parsed, stage)


def parse_question(text: str) -> QuestionDraft | None:
    """Citation-enabled responses cannot use Anthropic's JSON schema mode."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.I).strip()
    try:
        payload = json.loads(cleaned)
        return QuestionDraft.model_validate(payload)
    except (ValueError, TypeError):
        return None


def choose_supported_citation(
    raw: tuple[dict[str, Any], ...], source: CitableDocument, allowed_pages: set[int]
) -> dict[str, Any] | None:
    for item in raw:
        citation = citation_to_page(item, source)
        if (
            citation
            and citation["verified"]
            and citation["cited_text"].strip()
            and set(citation["pages"]).issubset(allowed_pages)
        ):
            return citation
    return None


def _supported_citation_with_span(
    raw: tuple[dict[str, Any], ...], source: CitableDocument, allowed_pages: set[int]
) -> tuple[dict[str, Any], tuple[int, int]] | None:
    if source.kind != "book":
        return None
    source_length = len(source.document["source"]["data"])
    for item in raw:
        citation = choose_supported_citation((item,), source, allowed_pages)
        if citation and len(citation["cited_text"]) <= source_length:
            return citation, (item["start_char_index"], item["end_char_index"])
    return None


def _chapter_source(
    db: Database, book_id: str, chapter_idx: int
) -> tuple[dict[str, Any], CitableDocument, set[int]]:
    book = db.get_book(book_id)
    if book is None:
        raise KeyError(book_id)
    chapters = db.list_chapters(book_id)
    first = next((row for row in chapters if row["idx"] == chapter_idx), None)
    if first is None:
        raise ValueError("Chapter was not found")
    parent = first.get("parent_idx") or first["idx"]
    group = [row for row in chapters if (row.get("parent_idx") or row["idx"]) == parent]
    if first["idx"] != group[0]["idx"]:
        raise ValueError("Use the visible chapter index")
    start = min(row["page_start"] for row in group)
    end = max(row["page_end"] for row in group)
    pages = [row for row in db.list_pages(book_id, included_only=True) if start <= row["page"] <= end]
    allowed = {row["page"] for row in pages if row.get("markdown", "").strip()}
    source = book_document(pages, cache=False)
    if not source or not allowed:
        raise ValueError("This chapter has no included text pages")
    return {**book, "chapter_title": first["title"]}, source, allowed


def _prompt_passage(text: str) -> str:
    return text[:_PROMPT_PASSAGE_CHARS] + ("…" if len(text) > _PROMPT_PASSAGE_CHARS else "")


def _prompt_context(question: dict[str, Any]) -> dict[str, str | int]:
    citation = question["citation"]
    return {
        "level": question["level"],
        "question": question["question"],
        "cited_passage": _prompt_passage(citation["cited_text"]),
        "page_start": citation["page_start"],
        "page_end": citation["page_end"],
    }


def _generation_messages(
    level: str,
    language: str,
    title: str,
    previous: Sequence[dict[str, Any]] = (),
    overlap: tuple[dict[str, Any], dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    system = (
        "Create exactly ONE retrieval-practice question from the citable chapter document. "
        "Return only one JSON object with string keys question, model_answer, rubric. "
        "The answer must be directly supported by ONE short passage that you cite with the Citations API; "
        "cite the model_answer, not chapter metadata. Never invent an answer beyond that passage. "
        "The rubric is a short criterion for grading meaning, not wording. "
        "Write all three fields in English."
    )
    focus = {
        "recall": "Recall: ask for one explicit fact or definition.",
        "explain": "Explain: ask the learner to explain why or how a concept works.",
        "apply": "Apply: give a small new situation answerable using a principle in the passage.",
    }[level]
    user = f"Chapter: {title}\n{focus}"
    if previous:
        user += (
            "\nQuestions already kept, with their source passages: "
            + json.dumps([_prompt_context(question) for question in previous], ensure_ascii=False)
            + "\nChoose a different idea from a different part of the chapter. "
            "Do not cite any of these passages again."
        )
    if overlap:
        kept, candidate = overlap
        user += (
            "\nYour previous candidate cited text overlapping the already kept "
            f"{kept['level']} question. Overlap with: "
            + json.dumps(_prompt_context(kept), ensure_ascii=False)
            + ". Your candidate's cited passage: "
            + json.dumps(_prompt_passage(candidate["cited_text"]), ensure_ascii=False)
            + ". Try once more with a passage outside that span and a different idea."
        )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _placeholder_question(level: str, character: str) -> dict[str, Any]:
    return {
        "level": level,
        "question": character * 1000,
        "citation": {
            "cited_text": character * (_PROMPT_PASSAGE_CHARS + 1),
            "page_start": 9999999999,
            "page_end": 9999999999,
        },
    }


def _possible_generation_calls(
    language: str,
    title: str,
    character: str,
) -> list[tuple[str, list[dict[str, str]]]]:
    calls = []
    for index, level in enumerate(LEVELS):
        previous = [_placeholder_question(item, character) for item in LEVELS[:index]]
        calls.append((level, _generation_messages(level, language, title, previous)))
        if previous:
            calls.append(
                (
                    level,
                    _generation_messages(
                        level,
                        language,
                        title,
                        previous,
                        (previous[-1], {"cited_text": character * (_PROMPT_PASSAGE_CHARS + 1)}),
                    ),
                )
            )
    return calls


def _overlapping_question(
    span: tuple[int, int],
    kept: Sequence[tuple[dict[str, Any], tuple[int, int]]],
) -> dict[str, Any] | None:
    return next((question for question, (start, end) in kept if span[0] < end and start < span[1]), None)


async def _quiz_source(
    provider: LLMProvider,
    source: CitableDocument,
    language: str,
    title: str,
) -> tuple[CitableDocument, int | None]:
    # The cache breakpoint follows the document, so count its stable prefix
    # with the same system prompt. A failed count only disables this cache.
    system = _generation_messages(LEVELS[0], language, title)[0]
    try:
        prefix_tokens = await provider.count_tokens(
            SONNET, [system, {"role": "user", "content": [source.document]}], {}
        )
    except Exception:
        return source, None
    if prefix_tokens < _SONNET_CACHE_MIN_TOKENS:
        return source, prefix_tokens
    document = {**source.document, "cache_control": {"type": "ephemeral", "ttl": "5m"}}
    return replace(source, document=document), prefix_tokens


def _generation_bound(provider: LLMProvider, source: CitableDocument, language: str, title: str) -> Decimal:
    bound = Decimal(0)
    # JSON escapes a control character to six ASCII bytes, at least as much as
    # any character in the bounded question and quoted-passage prompt fields.
    for level, messages in _possible_generation_calls(language, title, "\x00"):
        prompt_bytes = len(json.dumps([messages, source.document], ensure_ascii=False).encode("utf-8"))
        bound += provider.reservation_bound(
            SONNET,
            f"quiz_generate:{level}",
            messages,
            max_output_tokens=700,
            document=source.document,
            prompt_tokens_estimate=prompt_bytes,
        )
    # A support prompt may include the whole chapter. Include JSON repair and
    # provider retries so the entire batch is admitted before Sonnet is called.
    source_length = len(source.document["source"]["data"])
    worst_support = _support_messages("\x00" * 1000, "\x00" * 3000, "\x00" * 1200, "\x00" * source_length)
    bound += (
        provider.reservation_bound(
            HAIKU,
            "quiz_support",
            worst_support,
            max_output_tokens=100,
        )
        * 2
        * provider.max_attempts
        * len(LEVELS)
    )
    return bound


async def generation_estimate(
    db: Database, provider: LLMProvider, book_id: str, chapter_idx: int, language: str = "en"
) -> dict[str, Any]:
    book, source, _ = _chapter_source(db, book_id, chapter_idx)
    source, prefix_tokens = await _quiz_source(provider, source, language, book["chapter_title"])
    cost = Decimal(0)
    tokens = 0
    sonnet_model = provider.models[SONNET]
    haiku_model = provider.models[HAIKU]
    previous: list[dict[str, Any]] = []
    for index, level in enumerate(LEVELS):
        messages = _generation_messages(level, language, book["chapter_title"], previous)
        count = await provider.count_tokens(SONNET, messages, source.document)
        tokens += count
        prefix = min(count, prefix_tokens or 0) if "cache_control" in source.document else 0
        usage = Usage(
            tokens_in=count,
            tokens_cached=prefix if index else 0,
            tokens_cache_write=prefix if index == 0 else 0,
            tokens_out=_TYPICAL_GENERATION_OUTPUT_TOKENS,
        )
        if sonnet_model.provider != "fake":
            cost += calculate_cost(sonnet_model, usage)
        previous.append(
            {
                "level": level,
                "question": "Q" * 120,
                "citation": {"cited_text": "P" * 200, "page_start": 1, "page_end": 1},
            }
        )
    support_example = _support_messages("Q" * 240, "A" * 450, "R" * 180, "P" * 500)
    support_tokens = max(1, len(json.dumps(support_example, ensure_ascii=False).encode("utf-8")) // 4)
    if haiku_model.provider != "fake":
        support_cost = calculate_cost(
            haiku_model, Usage(tokens_in=support_tokens, tokens_out=_TYPICAL_SUPPORT_OUTPUT_TOKENS)
        )
        cost += support_cost * len(LEVELS)
    return {
        "model_id": SONNET,
        "prompt_tokens": tokens,
        "estimated_cost_usd": float(cost),
        "reservation_bound_usd": float(_generation_bound(provider, source, language, book["chapter_title"])),
    }


def _support_messages(question: str, answer: str, rubric: str, passage: str) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": "Decide whether the cited passage directly supports the model answer AND every grading "
            "criterion in the rubric. Reject if either adds an unsupported claim, or if the passage "
            "is merely on the same topic. Return only the required JSON.",
        },
        {
            "role": "user",
            "content": json.dumps(
                {"question": question, "model_answer": answer, "rubric": rubric, "cited_passage": passage},
                ensure_ascii=False,
            ),
        },
    ]


async def generate_quiz(
    db: Database,
    provider: LLMProvider,
    book_id: str,
    chapter_idx: int,
    language: str = "en",
    *,
    regenerate: bool,
) -> dict[str, Any]:
    prior = db.latest_quiz_generation(book_id, chapter_idx)
    if prior and not regenerate:
        return prior
    book, source, allowed = _chapter_source(db, book_id, chapter_idx)
    source, _ = await _quiz_source(provider, source, language, book["chapter_title"])
    batch_bound = _generation_bound(provider, source, language, book["chapter_title"])
    questions: list[dict[str, Any]] = []
    kept_spans: list[tuple[dict[str, Any], tuple[int, int]]] = []
    dropped = 0
    async with provider.reserve_batch(batch_bound):
        for level in LEVELS:
            overlap: tuple[dict[str, Any], dict[str, Any]] | None = None
            draft = None
            selected = None
            for attempt in range(2 if kept_spans else 1):
                draft = None
                selected = None
                messages = _generation_messages(level, language, book["chapter_title"], questions, overlap)
                # The batch already covers this request using a maximal prompt.
                # Counting tokens here could fail after earlier paid calls.
                prompt_bytes = len(
                    json.dumps([messages, source.document], ensure_ascii=False).encode("utf-8")
                )
                try:
                    result = await provider.complete_cited(
                        SONNET,
                        f"quiz_generate:{level}",
                        messages,
                        source.document,
                        book_id=book_id,
                        prompt_tokens_estimate=prompt_bytes,
                        max_output_tokens=700,
                    )
                except OutputTruncated:
                    break
                draft = parse_question(result.text)
                selected = _supported_citation_with_span(result.citations, source, allowed)
                if not draft or not selected:
                    break
                citation, span = selected
                repeated = _overlapping_question(span, kept_spans)
                if not repeated:
                    break
                if attempt == 1:
                    selected = None
                    break
                overlap = (repeated, citation)
            selected_citation = selected[0] if selected else None
            if not draft or not selected or not selected_citation:
                dropped += 1
                continue
            try:
                check = await provider.complete(
                    HAIKU,
                    "quiz_support",
                    _support_messages(
                        draft.question, draft.model_answer, draft.rubric, selected_citation["cited_text"]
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
            question = {"level": level, **draft.model_dump(), "citation": selected_citation}
            questions.append(question)
            kept_spans.append((question, selected[1]))
        return db.add_quiz_generation(
            book_id, chapter_idx, int(book["page_revision"]), language, dropped, questions
        )


def quiz_ui(db: Database, book_id: str, chapter_idx: int, language: str = "en") -> dict[str, Any]:
    book = db.get_book(book_id)
    if book is None:
        raise KeyError(book_id)
    generation = db.latest_quiz_generation(book_id, chapter_idx)
    if generation:
        suppressed = db.list_practice_reminders(book_id)
        for question in generation["questions"]:
            question["remind_suppressed"] = ("question", question["id"]) in suppressed
        generation["survived_count"] = len(generation["questions"])
        source_stale = int(generation["page_revision"]) != int(book["page_revision"])
        generation["stale"] = source_stale or generation["language"] != language
        generation["stale_reason"] = "pages" if source_stale else "language" if generation["stale"] else None
        if source_stale:
            generation["questions"] = []
    return {"chapter_idx": chapter_idx, "generation": generation}


async def grade_answer(
    db: Database,
    provider: LLMProvider,
    book_id: str,
    question_id: int,
    answer: str,
    stage: str,
    language: str = "en",
    parent_attempt_id: int | None = None,
) -> dict[str, Any]:
    question = db.get_quiz_question(book_id, question_id)
    if question is None:
        raise KeyError(question_id)
    current = db.latest_quiz_generation(book_id, question["chapter_idx"])
    book = db.get_book(book_id)
    if (
        book is None
        or current is None
        or current["id"] != question["generation_id"]
        or int(book["page_revision"]) != int(question["page_revision"])
        or question["language"] != language
    ):
        raise ValueError("This check needs regeneration for current pages or language")
    prior = question["attempts"]
    initial = None
    if stage == "follow_up":
        if parent_attempt_id is None:
            initial = next((row for row in reversed(prior) if row["stage"] == "initial"), None)
        else:
            initial = next(
                (row for row in prior if row["id"] == parent_attempt_id and row["stage"] == "initial"), None
            )
        if not initial or not initial["follow_up_question"]:
            raise ValueError("No follow-up question is available")
        if any(row["parent_attempt_id"] == initial["id"] for row in prior):
            raise ValueError("This follow-up was already graded")
    elif stage != "initial" or parent_attempt_id is not None:
        raise ValueError("Invalid answer stage")
    prompt_question = question["question"]
    if stage != "initial":
        assert initial is not None
        prompt_question = initial["follow_up_question"]
    draft = await grade_quiz_response(
        provider,
        question=prompt_question,
        model_answer=question["model_answer"],
        rubric=question["rubric"],
        cited_passage=question["citation"]["cited_text"],
        learner_answer=answer,
        stage=stage,
        language=language,
        prior_answer=initial["answer"] if initial else None,
        book_id=book_id,
    )
    return db.add_quiz_attempt(
        book_id,
        question_id,
        stage,
        answer,
        draft.grade,
        draft.feedback,
        draft.follow_up_question,
        initial["id"] if initial else None,
        expected_language=language,
    )
