"""Offline persistence, grading, and review checks for printed book questions."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import json
import sqlite3

from fastapi.testclient import TestClient
import pytest

from app import db as db_module
from app.book_question_service import book_questions_ui, grade_book_answer
from app.config import ModelConfig, Settings
from app.db import Database
from app.practice import REVIEW_INTERVAL, practice_again, update_reminder
from app.providers import FakeProvider, LLMProvider


def run(awaitable):
    return asyncio.run(awaitable)


def pair(**changes):
    return {
        "chapter_idx": 1,
        "chapter_number": 1,
        "number": 1,
        "question": "What does Alpha do?",
        "question_page": 2,
        "model_answer": "Alpha helps study.",
        "answer_page": 3,
        "cited_text": "Alpha helps study.",
        **changes,
    }


@pytest.fixture
def ready_book(tmp_path):
    db = Database(tmp_path / "data")
    db.initialize()
    db.upsert_book("book-a", "Printed questions", 3, "1-3", status="ready")
    db.replace_pages(
        "book-a",
        [
            {"page": 1, "markdown": "Chapter One", "included": True},
            {"page": 2, "markdown": "Practice Questions\n1. What does Alpha do?", "included": True},
            {"page": 3, "markdown": "1. Alpha helps study.", "included": True},
        ],
    )
    db.replace_chapters(
        "book-a", [{"idx": 1, "title": "One", "page_start": 1, "page_end": 3, "status": "ready"}]
    )
    db.put_setting("app_language", "en")
    db.sync_book_questions("book-a", [pair()])
    return db


def test_migration_preserves_prior_notes_reminders_and_backup(tmp_path, monkeypatch):
    source = db_module.MIGRATIONS
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    for path in source.glob("[0-9][0-9][0-9]_*.sql"):
        if int(path.name[:3]) <= 12:
            (migrations / path.name).write_bytes(path.read_bytes())
    monkeypatch.setattr(db_module, "MIGRATIONS", migrations)
    db = Database(tmp_path / "older-data")
    db.initialize()
    db.upsert_book("book-a", "Earlier work", 3)
    db.replace_pages(
        "book-a",
        [
            {"page": 1, "markdown": "Chapter 1: Alpha", "included": True},
            {"page": 2, "markdown": "Practice Questions\n1. What does Alpha do?", "included": True},
            {
                "page": 3,
                "markdown": "Answers to the Practice Questions\nChapter 1\n1. Alpha helps study.",
                "included": True,
            },
        ],
    )
    db.replace_chapters(
        "book-a",
        [
            {"idx": 1, "title": "Chapter 1: Alpha", "page_start": 1, "page_end": 2},
            {"idx": 2, "title": "Answers to the Practice Questions", "page_start": 3, "page_end": 3},
        ],
    )
    with db.connection() as connection:
        generation_id = connection.execute(
            "INSERT INTO quiz_generations(book_id, chapter_idx, page_revision, language) VALUES ('book-a', 1, 0, 'en')"
        ).lastrowid
        question_id = connection.execute(
            """INSERT INTO quiz_questions(generation_id, level, question, model_answer, rubric, citation_json)
               VALUES (?, 'recall', 'Prior question', 'Prior answer', 'Prior rubric', ?)""",
            (generation_id, json.dumps({"page_start": 2, "verified": True})),
        ).lastrowid
        attempt_id = connection.execute(
            """INSERT INTO quiz_attempts(question_id, stage, answer, grade, feedback)
               VALUES (?, 'initial', 'Prior response', 'partly', 'More detail')""",
            (question_id,),
        ).lastrowid
        note_id = connection.execute(
            """INSERT INTO annotations(book_id, page, kind, color, quote, note_body, source, quiz_attempt_id)
               VALUES ('book-a', 2, 'note', 'yellow', 'Prior response', 'Keep this', 'quiz_answer', ?)""",
            (attempt_id,),
        ).lastrowid
        connection.execute(
            "INSERT INTO practice_reminders(book_id, kind, item_id) VALUES ('book-a', 'question', ?)",
            (question_id,),
        )
    (migrations / "013_book_questions.sql").write_bytes((source / "013_book_questions.sql").read_bytes())
    db.initialize()
    with sqlite3.connect(db.data_dir / "app.db.bak-013") as snapshot:
        assert snapshot.execute("PRAGMA user_version").fetchone()[0] == 12
        assert (
            snapshot.execute("SELECT answer FROM quiz_attempts WHERE id = ?", (attempt_id,)).fetchone()[0]
            == "Prior response"
        )
    with db.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 13
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    assert db.get_annotation("book-a", note_id)["quiz_attempt_id"] == attempt_id
    assert ("question", question_id) in db.list_practice_reminders("book-a")
    assert db.book_questions_scan_needed("book-a")
    from app.api import create_app

    model = ModelConfig("claude-haiku-5-5", "fake", json_mode=True)
    settings = Settings(
        project_root=tmp_path,
        data_dir=db.data_dir,
        app_port=8765,
        default_ingest_model=model.id,
        default_chat_model=model.id,
        max_spend_usd=2,
        env_values={},
    )
    provider = LLMProvider(db, {model.id: model}, fake=FakeProvider({}))
    app = create_app(
        settings=settings,
        db=db,
        provider=provider,
        models={model.id: model},
        embedder=lambda texts: [[0.0] for _ in texts],
    )
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        route = "/api/books/book-a/chapters/1/book-questions"
        first = client.get(route)
        assert first.status_code == 200 and len(first.json()["questions"]) == 1
        found_id = first.json()["questions"][0]["id"]
        assert client.get(route).json()["questions"][0]["id"] == found_id
    assert not db.book_questions_scan_needed("book-a")
    db.initialize()
    assert db.get_annotation("book-a", note_id)["note_body"] == "Keep this"


def test_sync_keeps_identity_and_hides_removed_or_excluded_pairs(ready_book):
    db = ready_book
    original = db.list_book_questions("book-a", 1)[0]
    question_id = original["id"]
    db.add_book_question_attempt("book-a", question_id, "initial", "Maybe", "partly", "Review", None)
    db.sync_book_questions("book-a", [pair(chapter_idx=2)])
    shifted = db.list_book_questions("book-a", 2)[0]
    assert shifted["id"] == question_id and len(shifted["attempts"]) == 1
    db.sync_book_questions("book-a", [])
    assert db.get_book_question("book-a", question_id) is None
    db.sync_book_questions("book-a", [pair()])
    assert db.list_book_questions("book-a", 1)[0]["id"] == question_id
    db.replace_pages(
        "book-a",
        [
            {"page": 1, "included": True},
            {"page": 2, "included": True},
            {"page": 3, "included": False},
        ],
    )
    assert book_questions_ui(db, "book-a", 1)["questions"] == []
    with pytest.raises(ValueError, match="both be included"):
        db.sync_book_questions("book-a", [pair()])
    assert db.get_book_question("book-a", question_id) is None


def test_grading_repeats_followups_notes_and_review_timing(ready_book):
    db = ready_book
    question_id = db.list_book_questions("book-a", 1)[0]["id"]

    def grade(**kwargs):
        request = json.loads(kwargs["messages"][-1]["content"])
        assert request["model_answer"] == "Alpha helps study."
        assert request["cited_passage"] == "Alpha helps study."
        assert "book answer" in request["rubric"]
        return json.dumps(
            {
                "grade": "partly" if request["stage"] == "initial" else "correct",
                "feedback": "Review the source.",
                "follow_up_question": "Why does Alpha help?" if request["stage"] == "initial" else None,
            }
        )

    fake = FakeProvider({"quiz_grade": grade})
    model = ModelConfig("claude-haiku-5-5", "fake", json_mode=True)
    provider = LLMProvider(db, {model.id: model}, fake=fake)
    first = run(grade_book_answer(db, provider, "book-a", question_id, "Maybe", "initial", "en"))
    first_id = first["questions"][0]["attempts"][0]["id"]
    note = db.add_annotation(
        "book-a",
        3,
        "note",
        "yellow",
        quote="Maybe",
        note_body="Review",
        source="book_question_answer",
        book_question_attempt_id=first_id,
    )
    assert note["book_question_attempt_id"] == first_id
    assert {row["kind"] for row in practice_again(db, "book-a", "en")["not_solid"]} == {"book_question"}
    second = run(grade_book_answer(db, provider, "book-a", question_id, "Better", "initial", "en"))
    second_id = second["questions"][0]["attempts"][-1]["id"]
    final = run(
        grade_book_answer(db, provider, "book-a", question_id, "Because", "follow_up", "en", first_id)
    )
    assert [row["parent_attempt_id"] for row in final["questions"][0]["attempts"]] == [None, None, first_id]
    with pytest.raises(ValueError, match="already graded"):
        run(grade_book_answer(db, provider, "book-a", question_id, "Again", "follow_up", "en", first_id))
    assert len(fake.calls) == 3
    assert [row["task"] for row in db.list_llm_calls()] == ["quiz_grade"] * 3
    assert db.list_messages("book-a") == []
    with pytest.raises(ValueError, match="current answer"):
        db.add_annotation(
            "book-a",
            2,
            "note",
            "yellow",
            quote="Better",
            note_body="Wrong page",
            source="book_question_answer",
            book_question_attempt_id=second_id,
        )

    when = "2026-10-01T12:00:00.000Z"
    with db.connection() as connection:
        connection.execute(
            "UPDATE book_question_attempts SET created_at = ? WHERE id = ?",
            (when, final["questions"][0]["attempts"][-1]["id"]),
        )
    start = datetime(2026, 10, 1, 12, tzinfo=timezone.utc)
    assert REVIEW_INTERVAL == timedelta(days=3)
    before = practice_again(db, "book-a", "en", now=start + REVIEW_INTERVAL - timedelta(microseconds=1))
    assert before["due"] == []
    at = practice_again(db, "book-a", "en", now=start + REVIEW_INTERVAL)
    assert [(row["kind"], row["question_id"]) for row in at["due"]] == [("book_question", question_id)]
    update_reminder(db, "book-a", "book_question", 1, question_id, True)
    assert (
        practice_again(db, "book-a", "en", now=start + REVIEW_INTERVAL)["suppressed"][0]["kind"]
        == "book_question"
    )
    db.add_book_question_attempt("book-a", question_id, "initial", "Weak", "partly", "Review", None)
    assert ("book_question", question_id) not in db.list_practice_reminders("book-a")
    assert practice_again(db, "book-a", "en")["not_solid"][0]["kind"] == "book_question"


def test_grading_rechecks_both_pages_after_model_call(ready_book):
    db = ready_book
    question_id = db.list_book_questions("book-a", 1)[0]["id"]

    def change_pages(**_kwargs):
        db.replace_pages(
            "book-a",
            [
                {"page": 1, "included": True},
                {"page": 2, "included": True},
                {"page": 3, "included": False},
            ],
        )
        return '{"grade":"correct","feedback":"Good.","follow_up_question":null}'

    fake = FakeProvider({"quiz_grade": change_pages})
    model = ModelConfig("claude-haiku-5-5", "fake", json_mode=True)
    provider = LLMProvider(db, {model.id: model}, fake=fake)
    with pytest.raises(ValueError, match="source pages changed"):
        run(grade_book_answer(db, provider, "book-a", question_id, "Alpha", "initial", "en"))
    assert len(fake.calls) == 1 and len(db.list_llm_calls()) == 1
    with db.connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM book_question_attempts").fetchone()[0] == 0


def test_page_edit_rechecks_grading_after_pdf_parse(ready_book, tmp_path, monkeypatch):
    from app.api import create_app
    from app import api_books
    from app.pdf_ingest import ChapterSpan, ParsedBook, ParsedPage

    db = ready_book
    model = ModelConfig("claude-haiku-5-5", "fake", json_mode=True)
    settings = Settings(
        project_root=tmp_path,
        data_dir=db.data_dir,
        app_port=8765,
        default_ingest_model=model.id,
        default_chat_model=model.id,
        max_spend_usd=2,
        env_values={},
    )
    provider = LLMProvider(db, {model.id: model}, fake=FakeProvider({}))
    app = create_app(
        settings=settings,
        db=db,
        provider=provider,
        models={model.id: model},
        embedder=lambda texts: [[0.0] for _ in texts],
    )

    def parse_then_start_grading(_path):
        app.state.active_quiz["book-a"] = 1
        return ParsedBook(
            tuple(ParsedPage(page, str(page), f"Chapter One page {page}", "") for page in (1, 2, 3))
        )

    monkeypatch.setattr(api_books, "parse_pdf", parse_then_start_grading)
    monkeypatch.setattr(
        api_books, "detect_chapters", lambda _parsed: [ChapterSpan(1, "Chapter One", 1, 2, "heading")]
    )
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        response = client.patch("/api/books/book-a/pages", json={"included_pages": [1, 2]})
    assert response.status_code == 409
    assert db.get_book("book-a")["page_revision"] == 0
    assert [row["page"] for row in db.list_pages("book-a", included_only=True)] == [1, 2, 3]


def test_http_question_grade_note_and_reminder_contract(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "import-data"))
    from app.api import create_app

    db = Database(tmp_path / "data")
    db.initialize()
    db.upsert_book("book-a", "Book", 3, status="ready")
    db.replace_pages("book-a", [{"page": page, "included": True} for page in (1, 2, 3)])
    db.replace_chapters(
        "book-a", [{"idx": 1, "title": "One", "page_start": 1, "page_end": 3, "status": "ready"}]
    )
    db.sync_book_questions(
        "book-a",
        [pair(model_answer="Alpha helps study by focusing attention.", cited_text="focusing attention.")],
    )
    db.put_setting("app_language", "vi")
    fake = FakeProvider(
        {"quiz_grade": '{"grade":"partly","feedback":"Review the answer.","follow_up_question":null}'}
    )
    model = ModelConfig("claude-haiku-5-5", "fake", json_mode=True)
    settings = Settings(
        project_root=tmp_path,
        data_dir=db.data_dir,
        app_port=8765,
        default_ingest_model=model.id,
        default_chat_model=model.id,
        max_spend_usd=2,
        env_values={},
    )
    provider = LLMProvider(db, {model.id: model}, fake=fake)
    app = create_app(
        settings=settings,
        db=db,
        provider=provider,
        models={model.id: model},
        embedder=lambda texts: [[0.0] for _ in texts],
    )
    root = "/api/books/book-a/chapters/1/book-questions"
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        listing = client.get(root)
        assert listing.status_code == 200
        item = listing.json()["questions"][0]
        assert item["citation"] == {
            "page": 3,
            "page_start": 3,
            "page_end": 3,
            "pages": [3],
            "cited_text": "focusing attention.",
            "branch": "book",
            "document_kind": "book",
            "verified": True,
        }
        assert item["attempts"] == [] and item["question_page"] == 2
        graded = client.post(f"{root}/{item['id']}/grade", json={"answer": "Perhaps Alpha"})
        assert graded.status_code == 200, graded.text
        attempt = graded.json()["questions"][0]["attempts"][0]
        assert attempt["grade"] == "partly"
        note = client.post(
            "/api/books/book-a/annotations",
            json={
                "page": 3,
                "kind": "note",
                "quote": "Perhaps Alpha",
                "note_body": "Read this again",
                "source": "book_question_answer",
                "book_question_attempt_id": attempt["id"],
            },
        )
        assert note.status_code == 201, note.text
        assert note.json()["book_question_attempt_id"] == attempt["id"]
        practice = client.get("/api/books/book-a/practice")
        assert practice.status_code == 200 and practice.json()["not_solid"][0]["kind"] == "book_question"
        assert len(fake.calls) == 1 and len(db.list_llm_calls()) == 1
        graded_source = json.loads(fake.calls[0]["messages"][-1]["content"])
        assert graded_source["cited_passage"] == "Alpha helps study by focusing attention."
