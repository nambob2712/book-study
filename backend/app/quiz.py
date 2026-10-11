"""Chapter retrieval practice, isolated from the book's chat history."""

from __future__ import annotations

from decimal import Decimal
import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from .citations import CitableDocument, book_document, citation_to_page
from .db import Database
from .providers import InvalidJSON, LLMProvider, OutputTruncated


SONNET = "claude-sonnet-5-5"
HAIKU = "claude-haiku-5-5"
LEVELS = ("recall", "explain", "apply")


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
        elif (not in_backticks and char in ".!?。！？"
              and (index + 1 == len(text) or text[index + 1].isspace())):
            return text[:index + 1]
    return text


_WHY_HOW = re.compile(
    r"(?i)(?<!\w)(?:why|how|vì\s+sao|tại\s+sao|làm\s+thế\s+nào|"
    r"làm\s+sao|bằng\s+cách\s+nào|như\s+thế\s+nào|thế\s+nào)(?!\w)"
)


def _normalized_grade(draft: GradeDraft, stage: str) -> GradeDraft:
    follow = (draft.follow_up_question or "").strip() if stage == "initial" else ""
    if follow and not _WHY_HOW.search(follow):
        follow = ""
    if follow:
        question_end = re.search(r"[?？]", follow)
        follow = follow[:question_end.end()] if question_end else ""
    return draft.model_copy(update={"feedback": _one_sentence(draft.feedback),
                                    "follow_up_question": follow or None})


async def grade_quiz_response(provider: LLMProvider, *, question: str, model_answer: str,
                              rubric: str, cited_passage: str, learner_answer: str,
                              stage: str, language: str, prior_answer: str | None = None,
                              book_id: str | None = None) -> GradeDraft:
    prompt = {
        "question": question, "model_answer": model_answer, "rubric": rubric,
        "cited_passage": cited_passage, "learner_answer": learner_answer,
        "stage": stage, "prior_answer": prior_answer,
    }
    target = "Vietnamese" if language == "vi" else "English"
    result = await provider.complete(
        HAIKU, "quiz_grade",
        [{"role": "system", "content":
          "Grade the learner's meaning against the rubric and cited source, not exact wording. "
          "Use correct, partly or not_yet. Give exactly one sentence of constructive feedback in "
          f"{target}. On the initial answer only, you may ask ONE concise why/how follow-up "
          "question in the same language; otherwise set follow_up_question to null. "
          "Never ask a follow-up on the follow_up stage. Return only the required JSON."},
         {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)}],
        book_id=book_id, response_model=GradeDraft, max_output_tokens=250,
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


def choose_supported_citation(raw: tuple[dict[str, Any], ...], source: CitableDocument,
                              allowed_pages: set[int]) -> dict[str, Any] | None:
    for item in raw:
        citation = citation_to_page(item, source)
        if (citation and citation["verified"] and citation["cited_text"].strip()
                and set(citation["pages"]).issubset(allowed_pages)):
            return citation
    return None


def _chapter_source(db: Database, book_id: str, chapter_idx: int) -> tuple[dict[str, Any],
                                                                          CitableDocument, set[int]]:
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
    pages = [row for row in db.list_pages(book_id, included_only=True)
             if start <= row["page"] <= end]
    allowed = {row["page"] for row in pages if row.get("markdown", "").strip()}
    source = book_document(pages, cache=False)
    if not source or not allowed:
        raise ValueError("This chapter has no included text pages")
    return {**book, "chapter_title": first["title"]}, source, allowed


def _generation_messages(level: str, language: str, title: str) -> list[dict[str, str]]:
    target = "Vietnamese" if language == "vi" else "English"
    system = (
        "Create exactly ONE retrieval-practice question from the citable chapter document. "
        "Return only one JSON object with string keys question, model_answer, rubric. "
        "The answer must be directly supported by ONE short passage that you cite with the Citations API; "
        "cite the model_answer, not chapter metadata. Never invent an answer beyond that passage. "
        "The rubric is a short criterion for grading meaning, not wording. "
        f"Write all three fields in {target}."
    )
    focus = {
        "recall": "Recall: ask for one explicit fact or definition.",
        "explain": "Explain: ask the learner to explain why or how a concept works.",
        "apply": "Apply: give a small new situation answerable using a principle in the passage.",
    }[level]
    return [{"role": "system", "content": system},
            {"role": "user", "content": f"Chapter: {title}\n{focus}"}]


async def generation_estimate(db: Database, provider: LLMProvider, book_id: str,
                              chapter_idx: int, language: str) -> dict[str, Any]:
    book, source, _ = _chapter_source(db, book_id, chapter_idx)
    cost = Decimal(0)
    tokens = 0
    for level in LEVELS:
        messages = _generation_messages(level, language, book["chapter_title"])
        count = await provider.count_tokens(SONNET, messages, source.document)
        tokens += count
        part, _ = provider.book_cost_estimate(SONNET, messages, source.document, count,
                                              700, task=f"quiz_generate:{level}")
        cost += part
    return {"model_id": SONNET, "prompt_tokens": tokens,
            "estimated_cost_usd": float(cost)}


def _support_messages(question: str, answer: str, rubric: str,
                      passage: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content":
         "Decide whether the cited passage directly supports the model answer AND every grading "
         "criterion in the rubric. Reject if either adds an unsupported claim, or if the passage "
         "is merely on the same topic. Return only the required JSON."},
        {"role": "user", "content": json.dumps({
            "question": question, "model_answer": answer, "rubric": rubric,
            "cited_passage": passage}, ensure_ascii=False)},
    ]


async def generate_quiz(db: Database, provider: LLMProvider, book_id: str, chapter_idx: int,
                        language: str, *, regenerate: bool) -> dict[str, Any]:
    prior = db.latest_quiz_generation(book_id, chapter_idx)
    if prior and not regenerate:
        return prior
    book, source, allowed = _chapter_source(db, book_id, chapter_idx)
    prepared: list[tuple[str, list[dict[str, str]], int]] = []
    batch_bound = Decimal(0)
    for level in LEVELS:
        messages = _generation_messages(level, language, book["chapter_title"])
        count = await provider.count_tokens(SONNET, messages, source.document)
        prepared.append((level, messages, count))
        batch_bound += provider.reservation_bound(
            SONNET, f"quiz_generate:{level}", messages, max_output_tokens=700,
            document=source.document, prompt_tokens_estimate=count,
        )
    # The support prompt can include an answer/rubric at their validation limits
    # and as much as the whole chapter as one cited passage. Include JSON repair
    # and provider retries, so the entire generation is admitted before Sonnet.
    worst_support = _support_messages("Q" * 1000, "A" * 3000, "R" * 1200,
                                      source.document["source"]["data"])
    batch_bound += (provider.reservation_bound(
        HAIKU, "quiz_support", worst_support, max_output_tokens=100,
    ) * 2 * provider.max_attempts * len(LEVELS))
    questions: list[dict[str, Any]] = []
    dropped = 0
    async with provider.reserve_batch(batch_bound):
        for level, messages, count in prepared:
            try:
                result = await provider.complete_cited(
                    SONNET, f"quiz_generate:{level}", messages, source.document,
                    book_id=book_id, prompt_tokens_estimate=count, max_output_tokens=700,
                )
            except OutputTruncated:
                dropped += 1
                continue
            draft = parse_question(result.text)
            citation = choose_supported_citation(result.citations, source, allowed)
            if not draft or not citation:
                dropped += 1
                continue
            try:
                check = await provider.complete(
                    HAIKU, "quiz_support",
                    _support_messages(draft.question, draft.model_answer,
                                      draft.rubric, citation["cited_text"]),
                    book_id=book_id, response_model=SupportVerdict, max_output_tokens=100,
                )
            except (InvalidJSON, OutputTruncated):
                dropped += 1
                continue
            if not check.parsed.supported:
                dropped += 1
                continue
            questions.append({"level": level, **draft.model_dump(), "citation": citation})
        return db.add_quiz_generation(book_id, chapter_idx, int(book["page_revision"]),
                                      language, dropped, questions)


def quiz_ui(db: Database, book_id: str, chapter_idx: int, language: str) -> dict[str, Any]:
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


async def grade_answer(db: Database, provider: LLMProvider, book_id: str,
                       question_id: int, answer: str, stage: str,
                       language: str, parent_attempt_id: int | None = None) -> dict[str, Any]:
    question = db.get_quiz_question(book_id, question_id)
    if question is None:
        raise KeyError(question_id)
    current = db.latest_quiz_generation(book_id, question["chapter_idx"])
    book = db.get_book(book_id)
    if (book is None or current is None or current["id"] != question["generation_id"]
            or int(book["page_revision"]) != int(question["page_revision"])
            or question["language"] != language):
        raise ValueError("This check needs regeneration for current pages or language")
    prior = question["attempts"]
    initial = None
    if stage == "follow_up":
        if parent_attempt_id is None:
            initial = next((row for row in reversed(prior) if row["stage"] == "initial"), None)
        else:
            initial = next((row for row in prior if row["id"] == parent_attempt_id
                            and row["stage"] == "initial"), None)
        if not initial or not initial["follow_up_question"]:
            raise ValueError("No follow-up question is available")
        if any(row["parent_attempt_id"] == initial["id"] for row in prior):
            raise ValueError("This follow-up was already graded")
    elif stage != "initial" or parent_attempt_id is not None:
        raise ValueError("Invalid answer stage")
    draft = await grade_quiz_response(
        provider,
        question=question["question"] if stage == "initial" else initial["follow_up_question"],
        model_answer=question["model_answer"], rubric=question["rubric"],
        cited_passage=question["citation"]["cited_text"], learner_answer=answer,
        stage=stage, language=language, prior_answer=initial["answer"] if initial else None,
        book_id=book_id,
    )
    return db.add_quiz_attempt(book_id, question_id, stage, answer, draft.grade,
                               draft.feedback, draft.follow_up_question,
                               initial["id"] if initial else None, expected_language=language)
