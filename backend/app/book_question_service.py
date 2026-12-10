"""Practice with printed book questions and their included answer-key passages."""

from __future__ import annotations

from typing import Any

from .db import Database
from .providers import LLMProvider
from .quiz import grade_quiz_response


def book_questions_ui(db: Database, book_id: str, chapter_idx: int) -> dict[str, Any]:
    reminders = db.list_practice_reminders(book_id)
    questions = []
    for row in db.list_book_questions(book_id, chapter_idx):
        question = {
            key: row[key] for key in ("id", "number", "question", "question_page", "model_answer", "attempts")
        }
        question["rubric"] = (
            f"Credit the same meaning and relevant details as the book answer: {row['model_answer']}"
        )
        question["citation"] = {
            "page": row["answer_page"],
            "page_start": row["answer_page"],
            "page_end": row["answer_page"],
            "pages": [row["answer_page"]],
            "cited_text": row["cited_text"],
            "branch": "book",
            "document_kind": "book",
            "verified": True,
        }
        question["remind_suppressed"] = ("book_question", row["id"]) in reminders
        questions.append(question)
    return {"chapter_idx": chapter_idx, "questions": questions}


async def grade_book_answer(
    db: Database,
    provider: LLMProvider,
    book_id: str,
    question_id: int,
    answer: str,
    stage: str,
    language: str = "en",
    parent_attempt_id: int | None = None,
) -> dict[str, Any]:
    question = db.get_book_question(book_id, question_id)
    if question is None:
        raise ValueError("Book question source pages changed")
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
    draft = await grade_quiz_response(
        provider,
        question=question["question"] if initial is None else initial["follow_up_question"],
        model_answer=question["model_answer"],
        rubric=f"Credit the same meaning and relevant details as the book answer: {question['model_answer']}",
        cited_passage=question["model_answer"],
        learner_answer=answer,
        stage=stage,
        language=language,
        prior_answer=initial["answer"] if initial else None,
        book_id=book_id,
    )
    db.add_book_question_attempt(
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
    return book_questions_ui(db, book_id, int(question["chapter_idx"]))
