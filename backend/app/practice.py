"""Per-book retrieval practice queue with a fixed local three-day interval."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from .db import Database
from .recall import chapter_source


REVIEW_INTERVAL = timedelta(days=3)


def _is_due(created_at: str, now: datetime | None = None) -> bool:
    created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    if now is None:
        return datetime.now() >= datetime.fromtimestamp(created.timestamp()) + REVIEW_INTERVAL
    local = (
        created.astimezone(now.tzinfo)
        if now.tzinfo is not None
        else datetime.fromtimestamp(created.timestamp())
    )
    return now >= local + REVIEW_INTERVAL


def practice_again(
    db: Database, book_id: str, language: str = "en", *, now: datetime | None = None
) -> dict[str, Any]:
    book = db.get_book(book_id)
    if book is None:
        raise KeyError(book_id)
    reminders = db.list_practice_reminders(book_id)
    not_solid: list[dict[str, Any]] = []
    due: list[dict[str, Any]] = []
    suppressed: list[dict[str, Any]] = []
    chapters = db.list_chapters(book_id)
    visible = [row for row in chapters if (row.get("parent_idx") or row["idx"]) == row["idx"]]

    def append(item: dict[str, Any], weak: bool, stale: bool = False) -> None:
        if stale:
            return
        if weak:
            not_solid.append(item)
        elif item["suppressed"]:
            suppressed.append(item)
        elif _is_due(item["latest_at"], now):
            due.append(item)

    for chapter in visible:
        chapter_idx = int(chapter["idx"])
        generation = db.latest_quiz_generation(book_id, chapter_idx)
        if generation:
            stale = (
                int(generation["page_revision"]) != int(book["page_revision"])
                or generation["language"] != language
            )
            for question in generation["questions"]:
                if not question["attempts"]:
                    continue
                latest = question["attempts"][-1]
                item = {
                    "kind": "question",
                    "chapter_idx": chapter_idx,
                    "question_id": question["id"],
                    "title": question["question"],
                    "latest_at": latest["created_at"],
                    "grade": latest["grade"],
                    "suppressed": ("question", question["id"]) in reminders,
                    "stale": stale,
                }
                append(item, latest["grade"] != "correct", stale)
        for question in db.list_book_questions(book_id, chapter_idx):
            if not question["attempts"]:
                continue
            latest = question["attempts"][-1]
            item = {
                "kind": "book_question",
                "chapter_idx": chapter_idx,
                "question_id": question["id"],
                "title": question["question"],
                "latest_at": latest["created_at"],
                "grade": latest["grade"],
                "suppressed": ("book_question", question["id"]) in reminders,
                "stale": False,
            }
            append(item, latest["grade"] != "correct")
        source, _ = chapter_source(db, book_id, chapter_idx, language)
        if source is None:
            continue
        current = [
            row
            for row in db.list_recall_attempts(book_id, chapter_idx)
            if row["page_revision"] == source.page_revision
            and row["language"] == language
            and row["source_fingerprint"] == source.fingerprint
        ]
        if not current:
            continue
        latest = current[-1]
        weak = any(point["status"] == "missed" for point in latest["points"])
        item = {
            "kind": "chapter",
            "chapter_idx": chapter_idx,
            "question_id": None,
            "title": chapter["title"],
            "latest_at": latest["created_at"],
            "suppressed": ("chapter", chapter_idx) in reminders,
            "stale": False,
        }
        append(item, weak)

    not_solid.sort(key=lambda item: item["latest_at"], reverse=True)
    due.sort(key=lambda item: item["latest_at"])
    suppressed.sort(key=lambda item: item["latest_at"])
    return {
        "not_solid": not_solid,
        "due": due,
        "suppressed": suppressed,
        "total_count": len(not_solid) + len(due),
    }


def update_reminder(
    db: Database, book_id: str, kind: str, chapter_idx: int, question_id: int | None, suppressed: bool
) -> None:
    if kind == "question":
        if question_id is None:
            raise ValueError("A question ID is required")
        question = db.get_quiz_question(book_id, question_id)
        if question is None or question["chapter_idx"] != chapter_idx or not question["attempts"]:
            raise ValueError("Practised question was not found")
        item_id = question_id
    elif kind == "book_question":
        if question_id is None:
            raise ValueError("A question ID is required")
        question = db.get_book_question(book_id, question_id)
        if question is None or question["chapter_idx"] != chapter_idx or not question["attempts"]:
            raise ValueError("Practised book question was not found")
        item_id = question_id
    elif kind == "chapter":
        if question_id is not None or not db.list_recall_attempts(book_id, chapter_idx):
            raise ValueError("Practised chapter was not found")
        item_id = chapter_idx
    else:
        raise ValueError("Invalid practice item")
    db.set_practice_reminder(book_id, kind, item_id, suppressed)
