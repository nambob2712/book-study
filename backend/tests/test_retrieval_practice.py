"""Offline acceptance checks for repeat answers, free recall, and review timing."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import sqlite3
from types import SimpleNamespace

import pytest

from app import db as db_module
from app.config import ModelConfig
from app.db import Database
from app.model_catalog import MODELS
from app.practice import REVIEW_INTERVAL, practice_again, update_reminder
from app.providers import FakeProvider, LLMProvider
from app.quiz import grade_answer
from app.recall import recall_ui, submit_recall
from app.study_map import validate_chapter_result


def run(awaitable):
    return asyncio.run(awaitable)


def provider_for(db, responses):
    fake = FakeProvider(responses)
    model = ModelConfig("claude-haiku-5-5", "fake", json_mode=True)
    return LLMProvider(db, {model.id: model}, fake=fake), fake


@pytest.fixture
def ready_book(tmp_path):
    db = Database(tmp_path / "data")
    db.initialize()
    db.upsert_book("book-a", "Study", 3, "1-3", status="ready")
    db.replace_pages(
        "book-a",
        [
            {"page": 1, "markdown": "Secret page text must not enter free recall.", "included": False},
            {"page": 2, "markdown": "Alpha is a study method.", "included": True},
            {"page": 3, "markdown": "Beta extends Alpha.", "included": True},
        ],
    )
    content = validate_chapter_result(
        {
            "summary": {"text": "Alpha is a study method [p.2]", "citations": [2]},
            "key_points": [
                {"text": "Alpha is a study method [p.2]", "citations": [2]},
                {"text": "Beta extends Alpha [p.3]", "citations": [3]},
            ],
            "terms": [],
        },
        {2, 3},
    )
    db.replace_chapters(
        "book-a",
        [
            {
                "idx": 1,
                "title": "Methods",
                "page_start": 2,
                "page_end": 3,
                "status": "ready",
                "summary_json": json.dumps({**content, "_study": {"language": "en"}}),
            }
        ],
    )
    db.put_setting("app_language", "en")
    generation = db.add_quiz_generation(
        "book-a",
        1,
        0,
        "en",
        0,
        [
            {
                "level": "recall",
                "question": "What is Alpha?",
                "model_answer": "A study method.",
                "rubric": "Credit a study method.",
                "citation": {"pages": [2], "verified": True, "cited_text": "Alpha is a study method."},
            },
            {
                "level": "explain",
                "question": "How does Beta relate?",
                "model_answer": "It extends Alpha.",
                "rubric": "Credit extension.",
                "citation": {"pages": [3], "verified": True, "cited_text": "Beta extends Alpha."},
            },
        ],
    )
    return db, [row["id"] for row in generation["questions"]]


def test_v10_upgrade_keeps_attempt_and_linked_note_and_writes_backup(tmp_path, monkeypatch):
    source = db_module.MIGRATIONS
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    for path in source.glob("[0-9][0-9][0-9]_*.sql"):
        if int(path.name[:3]) <= 10:
            (migrations / path.name).write_bytes(path.read_bytes())
    monkeypatch.setattr(db_module, "MIGRATIONS", migrations)
    db = Database(tmp_path / "old-data")
    db.initialize()
    db.upsert_book("book-a", "Old study", 2)
    with db.connection() as connection:
        generation_id = connection.execute(
            "INSERT INTO quiz_generations(book_id, chapter_idx, page_revision, language) VALUES ('book-a', 1, 0, 'en')"
        ).lastrowid
        question_id = connection.execute(
            """INSERT INTO quiz_questions(generation_id, level, question, model_answer, rubric, citation_json)
               VALUES (?, 'recall', 'Old question', 'Old model answer', 'Old rubric', ?)""",
            (generation_id, json.dumps({"pages": [2], "verified": True, "cited_text": "Old source"})),
        ).lastrowid
        attempt_id = connection.execute(
            """INSERT INTO quiz_attempts(question_id, stage, answer, grade, feedback, follow_up_question)
               VALUES (?, 'initial', 'Old answer', 'partly', 'Old feedback', 'Why?')""",
            (question_id,),
        ).lastrowid
        follow_up_id = connection.execute(
            """INSERT INTO quiz_attempts(question_id, stage, answer, grade, feedback)
               VALUES (?, 'follow_up', 'Old follow-up', 'partly', 'More detail needed')""",
            (question_id,),
        ).lastrowid
        note_id = connection.execute(
            """INSERT INTO annotations(book_id, page, kind, color, quote, note_body, source, quiz_attempt_id)
               VALUES ('book-a', 2, 'note', 'yellow', 'Old answer', 'Keep this note', 'quiz_answer', ?)""",
            (attempt_id,),
        ).lastrowid
        follow_up_note_id = connection.execute(
            """INSERT INTO annotations(book_id, page, kind, color, quote, note_body, source, quiz_attempt_id)
               VALUES ('book-a', 2, 'note', 'yellow', 'Old follow-up', 'Keep follow-up note', 'quiz_answer', ?)""",
            (follow_up_id,),
        ).lastrowid
    (migrations / "011_retrieval_practice.sql").write_bytes(
        (source / "011_retrieval_practice.sql").read_bytes()
    )
    db.initialize()
    backup = db.data_dir / "app.db.bak-011"
    assert backup.exists()
    with sqlite3.connect(backup) as snapshot:
        assert snapshot.execute("PRAGMA user_version").fetchone()[0] == 10
        assert (
            snapshot.execute("SELECT answer FROM quiz_attempts WHERE id = ?", (attempt_id,)).fetchone()[0]
            == "Old answer"
        )
        assert (
            snapshot.execute("SELECT quiz_attempt_id FROM annotations WHERE id = ?", (note_id,)).fetchone()[0]
            == attempt_id
        )
        assert (
            snapshot.execute(
                "SELECT quiz_attempt_id FROM annotations WHERE id = ?", (follow_up_note_id,)
            ).fetchone()[0]
            == follow_up_id
        )
    with db.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 11
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    old, follow_up = db.get_quiz_question("book-a", question_id)["attempts"]
    assert old["id"] == attempt_id and old["parent_attempt_id"] is None
    assert follow_up["id"] == follow_up_id and follow_up["parent_attempt_id"] == attempt_id
    assert db.get_annotation("book-a", note_id)["quiz_attempt_id"] == attempt_id
    assert db.get_annotation("book-a", follow_up_note_id)["quiz_attempt_id"] == follow_up_id
    db.add_quiz_attempt("book-a", question_id, "initial", "New answer", "correct", "Now solid", None)
    assert len(db.get_quiz_question("book-a", question_id)["attempts"]) == 3


def test_repeat_answers_and_each_follow_up_remain_linked(ready_book):
    db, (question_id, _) = ready_book

    def grade(**kwargs):
        request = json.loads(kwargs["messages"][-1]["content"])
        return json.dumps(
            {
                "grade": "partly" if request["stage"] == "initial" else "correct",
                "feedback": "Review the source.",
                "follow_up_question": "Why does this work?" if request["stage"] == "initial" else None,
            }
        )

    provider, fake = provider_for(db, {"quiz_grade": grade})
    first = run(grade_answer(db, provider, "book-a", question_id, "First", "initial", "en"))
    first_id = first["questions"][0]["attempts"][-1]["id"]
    second = run(grade_answer(db, provider, "book-a", question_id, "Second", "initial", "en"))
    second_id = second["questions"][0]["attempts"][-1]["id"]
    run(grade_answer(db, provider, "book-a", question_id, "First follow-up", "follow_up", "en", first_id))
    assert practice_again(db, "book-a", "en")["not_solid"] == []
    final = run(
        grade_answer(db, provider, "book-a", question_id, "Second follow-up", "follow_up", "en", second_id)
    )
    attempts = final["questions"][0]["attempts"]
    assert [row["stage"] for row in attempts] == ["initial", "initial", "follow_up", "follow_up"]
    assert [row["parent_attempt_id"] for row in attempts] == [None, None, first_id, second_id]
    assert all(row["created_at"] for row in attempts)
    with pytest.raises(ValueError, match="already graded"):
        run(grade_answer(db, provider, "book-a", question_id, "Duplicate", "follow_up", "en", first_id))
    with pytest.raises(ValueError, match="No follow-up"):
        run(grade_answer(db, provider, "book-a", question_id, "Wrong parent", "follow_up", "en", 99999))
    assert [call["task"] for call in fake.calls] == ["quiz_grade"] * 4
    assert db.list_messages("book-a") == []


def test_repeat_grading_refuses_stale_language_and_pages_without_model_call(ready_book):
    db, (question_id, _) = ready_book
    provider, fake = provider_for(
        db, {"quiz_grade": '{"grade":"correct","feedback":"Good.","follow_up_question":null}'}
    )
    run(grade_answer(db, provider, "book-a", question_id, "Good", "initial", "en"))
    with pytest.raises(ValueError, match="language"):
        run(grade_answer(db, provider, "book-a", question_id, "New", "initial", "vi"))
    db.update_book("book-a", page_revision=1)
    with pytest.raises(ValueError, match="pages or language"):
        run(grade_answer(db, provider, "book-a", question_id, "New", "initial", "en"))
    assert len(fake.calls) == 1


def test_free_recall_uses_only_saved_points_and_records_ledger(ready_book):
    db, _ = ready_book

    def reply(**kwargs):
        payload = json.loads(kwargs["messages"][-1]["content"])
        assert [point["citations"] for point in payload["key_points"]] == [[2], [3]]
        assert payload["learner_text"] == "Alpha helps study."
        assert "Secret page text" not in json.dumps(kwargs["messages"])
        assert "Alpha is a study method." not in json.dumps(payload.get("pages", []))
        return '{"points":[{"index":0,"status":"recalled"},{"index":1,"status":"missed"}],"contradictions":["Beta does not replace Alpha."]}'

    provider, fake = provider_for(db, {"chapter_free_recall": reply})
    assert recall_ui(db, "book-a", 1, "en")["available"] is True
    result = run(submit_recall(db, provider, "book-a", 1, "en", "Alpha helps study."))
    attempt = result["attempts"][0]
    assert attempt["answer"] == "Alpha helps study."
    assert [point["status"] for point in attempt["points"]] == ["recalled", "missed"]
    assert attempt["points"][1]["citations"] == [3]
    assert attempt["contradictions"] == ["Beta does not replace Alpha."]
    assert len(fake.calls) == 1 and fake.calls[0]["model_id"] == "claude-haiku-5-5"
    assert [call["task"] for call in db.list_llm_calls()] == ["chapter_free_recall"]
    assert db.list_messages("book-a") == []
    assert len(recall_ui(Database(db.data_dir), "book-a", 1, "en")["attempts"]) == 1


def test_free_recall_anthropic_json_schema_and_ledger_without_network(ready_book):
    db, _ = ready_book
    model = MODELS["claude-haiku-5-5"]
    provider = LLMProvider(db, {model.id: model}, max_spend_usd=Decimal("2"))
    seen = []

    async def create(**kwargs):
        seen.append(kwargs)
        return SimpleNamespace(
            content=[
                SimpleNamespace(
                    type="text",
                    text='{"points":[{"index":0,"status":"recalled"},'
                    '{"index":1,"status":"partly"}],"contradictions":[]}',
                )
            ],
            usage=SimpleNamespace(
                input_tokens=100, output_tokens=30, cache_read_input_tokens=0, cache_creation_input_tokens=0
            ),
            stop_reason="end_turn",
        )

    provider._api_key = lambda _model: "test-only"
    provider._client = lambda _model: SimpleNamespace(messages=SimpleNamespace(create=create))
    result = run(submit_recall(db, provider, "book-a", 1, "en", "I remember both points."))
    assert [point["status"] for point in result["attempts"][0]["points"]] == ["recalled", "partly"]
    assert len(seen) == 1
    schema = seen[0]["output_config"]["format"]
    assert schema["type"] == "json_schema"
    assert set(schema["schema"]["required"]) == {"points", "contradictions"}
    assert seen[0]["model"] == "claude-haiku-5-5"
    ledger = db.list_llm_calls()
    assert len(ledger) == 1 and ledger[0]["task"] == "chapter_free_recall"
    assert ledger[0]["provider"] == "anthropic" and ledger[0]["status"] == "ok"
    assert Decimal(ledger[0]["cost_usd"]) > 0


def test_free_recall_refuses_missing_points_and_language_without_model_call(ready_book):
    db, _ = ready_book
    provider, fake = provider_for(db, {"chapter_free_recall": "{}"})
    assert recall_ui(db, "book-a", 1, "vi")["reason"] == "language"
    with pytest.raises(ValueError, match="language"):
        run(submit_recall(db, provider, "book-a", 1, "vi", "I recall Alpha"))
    chapter = db.list_chapters("book-a")[0]
    source = json.loads(chapter["summary_json"])
    source["key_points"] = []
    db.update_chapter("book-a", 1, summary_json=json.dumps(source))
    assert recall_ui(db, "book-a", 1, "en")["reason"] == "no_points"
    with pytest.raises(ValueError, match="no_points"):
        run(submit_recall(db, provider, "book-a", 1, "en", "I recall Alpha"))
    assert fake.calls == [] and db.list_llm_calls() == []


def test_free_recall_does_not_store_incomplete_or_stale_result(ready_book):
    db, _ = ready_book
    incomplete, _ = provider_for(
        db, {"chapter_free_recall": '{"points":[{"index":0,"status":"recalled"}],"contradictions":[]}'}
    )
    with pytest.raises(ValueError, match="every key point"):
        run(submit_recall(db, incomplete, "book-a", 1, "en", "Only Alpha"))
    assert db.list_recall_attempts("book-a", 1) == []

    def change_source(**_kwargs):
        db.update_book("book-a", page_revision=1)
        return (
            '{"points":[{"index":0,"status":"recalled"},{"index":1,"status":"missed"}],"contradictions":[]}'
        )

    stale, _ = provider_for(db, {"chapter_free_recall": change_source})
    with pytest.raises(ValueError, match="study map changed"):
        run(submit_recall(db, stale, "book-a", 1, "en", "Alpha and Beta"))
    assert db.list_recall_attempts("book-a", 1) == []
    assert [row["task"] for row in db.list_llm_calls()] == ["chapter_free_recall"] * 2


def test_practice_groups_boundary_suppression_and_restore(ready_book):
    db, (weak_id, solid_id) = ready_book
    db.add_quiz_attempt("book-a", weak_id, "initial", "Partial", "partly", "Try again", None)
    db.add_quiz_attempt("book-a", solid_id, "initial", "Solid", "correct", "Good", None)
    source = db.list_chapters("book-a")[0]["summary_json"]
    from app.recall import chapter_source

    recall_source, _ = chapter_source(db, "book-a", 1, "en")
    assert recall_source is not None and source == recall_source.source_json
    db.add_recall_attempt(
        "book-a",
        1,
        0,
        "en",
        source,
        recall_source.fingerprint,
        "Both points",
        [{**point, "status": "recalled"} for point in recall_source.points],
        [],
    )
    latest = "2026-10-01T12:00:00.000Z"
    with db.connection() as connection:
        connection.execute("UPDATE quiz_attempts SET created_at = ?", (latest,))
        connection.execute("UPDATE chapter_recall_attempts SET created_at = ?", (latest,))
    start = datetime(2026, 10, 1, 12, tzinfo=timezone.utc)
    assert REVIEW_INTERVAL == timedelta(days=3)
    before = practice_again(db, "book-a", "en", now=start + REVIEW_INTERVAL - timedelta(microseconds=1))
    assert {(row["kind"], row["question_id"]) for row in before["not_solid"]} == {("question", weak_id)}
    assert before["due"] == [] and before["total_count"] == 1
    at = practice_again(db, "book-a", "en", now=start + REVIEW_INTERVAL)
    assert {(row["kind"], row["question_id"]) for row in at["due"]} == {
        ("question", solid_id),
        ("chapter", None),
    }
    after = practice_again(db, "book-a", "en", now=start + REVIEW_INTERVAL + timedelta(seconds=1))
    assert len(after["due"]) == 2 and after["total_count"] == 3
    update_reminder(db, "book-a", "question", 1, solid_id, True)
    update_reminder(db, "book-a", "chapter", 1, None, True)
    hidden = practice_again(db, "book-a", "en", now=start + REVIEW_INTERVAL)
    assert hidden["due"] == [] and len(hidden["suppressed"]) == 2
    update_reminder(db, "book-a", "question", 1, solid_id, False)
    assert len(practice_again(db, "book-a", "en", now=start + REVIEW_INTERVAL)["due"]) == 1
    db.add_quiz_attempt("book-a", solid_id, "initial", "Now partial", "partly", "Retry", None)
    db.add_recall_attempt(
        "book-a",
        1,
        0,
        "en",
        source,
        recall_source.fingerprint,
        "Missed Beta",
        [{**point, "status": "missed"} for point in recall_source.points],
        [],
    )
    restored = practice_again(db, "book-a", "en", now=start + REVIEW_INTERVAL)
    assert {(row["kind"], row["question_id"]) for row in restored["not_solid"]} == {
        ("question", weak_id),
        ("question", solid_id),
        ("chapter", None),
    }
    assert db.list_practice_reminders("book-a") == set()
    db.update_book("book-a", page_revision=1)
    stale = practice_again(db, "book-a", "en", now=start + REVIEW_INTERVAL)
    assert stale["not_solid"] == [] and stale["due"] == [] and stale["total_count"] == 0
    db.update_book("book-a", page_revision=0)
    language_stale = practice_again(db, "book-a", "vi", now=start + REVIEW_INTERVAL)
    assert language_stale["not_solid"] == [] and language_stale["total_count"] == 0
