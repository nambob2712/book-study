"""Annotations stay attached to one PDF and never enlarge chat citation scope."""

from __future__ import annotations

import asyncio
from decimal import Decimal

from fastapi.testclient import TestClient

from app.chat import ChatService
from app.config import ModelConfig, Settings
from app.db import Database
from app.providers import FakeProvider, LLMProvider


def _database(tmp_path):
    db = Database(tmp_path / "data")
    db.initialize()
    for book_id in ("book-a", "book-b"):
        db.upsert_book(book_id, book_id, 4, "1-4", chat_model="fake")
        db.replace_pages(
            book_id,
            [
                {"page": 1, "markdown": "Alpha text on page one.", "included": True},
                {"page": 2, "markdown": "Excluded page two.", "included": False},
                {"page": 3, "markdown": "Beta text on page three.", "included": True},
                {"page": 4, "markdown": "Gamma text on page four.", "included": True},
            ],
        )
    return db


def _app(tmp_path, monkeypatch, db):
    # api.py creates its production app on import; isolate that import as well.
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "import-data"))
    from app.api import create_app

    settings = Settings(
        project_root=tmp_path,
        data_dir=db.data_dir,
        app_port=8765,
        default_ingest_model="fake",
        default_chat_model="fake",
        max_spend_usd=Decimal("2.00"),
        env_values={},
    )
    models = {"fake": ModelConfig("fake", "fake", json_mode=True)}
    provider = LLMProvider(db, models, settings.max_spend_usd, settings=settings, fake=FakeProvider())
    return create_app(settings=settings, db=db, provider=provider, models=models), provider


def test_annotation_api_crud_normalized_round_trip_and_restart(tmp_path, monkeypatch):
    db = _database(tmp_path)
    app, _provider = _app(tmp_path, monkeypatch, db)
    rect = {"x": 0.125, "y": 0.2, "width": 0.4, "height": 0.15}
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        created = client.post(
            "/api/books/book-a/annotations",
            json={
                "page": 1,
                "kind": "highlight",
                "color": "yellow",
                "quote": "Alpha text",
                "rects": [rect],
                "note_body": "",
                "source": "reader",
                "message_id": None,
            },
        )
        assert created.status_code == 201, created.text
        highlight = created.json()
        assert highlight["rects"] == [rect]
        assert highlight["book_id"] == "book-a"
        assert highlight["created_at"] and highlight["updated_at"]
        note = client.post(
            "/api/books/book-a/annotations",
            json={
                "page": 3,
                "kind": "note",
                "color": "green",
                "quote": "Beta text",
                "rects": [],
                "note_body": "My reading note",
                "source": "reader",
            },
        )
        assert note.status_code == 201, note.text
        note_id = note.json()["id"]
        edited = client.patch(
            f"/api/books/book-a/annotations/{note_id}",
            json={
                "color": "blue",
                "note_body": "Revised reading note",
            },
        )
        assert edited.status_code == 200, edited.text
        assert (edited.json()["color"], edited.json()["note_body"]) == (
            "blue",
            "Revised reading note",
        )
        listed = client.get("/api/books/book-a/annotations")
        assert listed.status_code == 200
        assert {item["id"] for item in listed.json()["annotations"]} == {highlight["id"], note_id}
        assert client.get("/api/books/book-b/annotations").json() == {"annotations": []}
        assert (
            client.patch(f"/api/books/book-b/annotations/{note_id}", json={"color": "yellow"}).status_code
            == 404
        )
        assert client.delete(f"/api/books/book-b/annotations/{note_id}").status_code == 404

    reopened = Database(db.data_dir)
    reopened.initialize()
    persisted = {item["id"]: item for item in reopened.list_annotations("book-a")}
    assert persisted[highlight["id"]]["rects"] == [rect]
    assert persisted[note_id]["note_body"] == "Revised reading note"
    assert reopened.list_annotations("book-b") == []
    reopened_app, _provider = _app(tmp_path, monkeypatch, reopened)
    with TestClient(reopened_app, base_url="http://127.0.0.1:8765") as client:
        assert len(client.get("/api/books/book-a/annotations").json()["annotations"]) == 2
        deleted = client.delete(f"/api/books/book-a/annotations/{highlight['id']}")
        assert deleted.status_code == 204 and deleted.content == b""
        assert client.delete(f"/api/books/book-a/annotations/{highlight['id']}").status_code == 404
    assert reopened.get_annotation("book-a", highlight["id"]) is None


def test_annotation_rejects_bad_rects_pages_and_foreign_messages(tmp_path, monkeypatch):
    db = _database(tmp_path)
    app, _provider = _app(tmp_path, monkeypatch, db)
    valid = {
        "page": 1,
        "kind": "highlight",
        "color": "yellow",
        "quote": "Alpha",
        "rects": [{"x": 0.2, "y": 0.1, "width": 0.4, "height": 0.2}],
    }
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        for rect in (
            {"x": -0.1, "y": 0.1, "width": 0.4, "height": 0.2},
            {"x": 0.9, "y": 0.1, "width": 0.4, "height": 0.2},
            {"x": 0.2, "y": 0.1, "width": 0, "height": 0.2},
        ):
            assert (
                client.post("/api/books/book-a/annotations", json={**valid, "rects": [rect]}).status_code
                == 422
            )
        assert client.post("/api/books/book-a/annotations", json={**valid, "page": 5}).status_code == 400
        assert client.post("/api/books/book-a/annotations", json={**valid, "rects": []}).status_code == 400
        assert (
            client.post("/api/books/book-a/annotations", json={**valid, "source": "chat_answer"}).status_code
            == 400
        )
        assert client.post("/api/books/missing/annotations", json=valid).status_code == 404

        foreign = db.add_message(
            "book-b", "assistant", "Foreign [p.1]", citations=[{"page": 1, "verified": True}]
        )
        answer = db.add_message(
            "book-a",
            "assistant",
            "Own answer [p.3] [p.1]",
            citations=[{"page": 3, "verified": True}, {"page": 1, "verified": True}],
        )
        saved = {
            "page": 3,
            "kind": "note",
            "color": "yellow",
            "quote": "Own answer",
            "rects": [],
            "note_body": "Own answer",
            "source": "chat_answer",
            "message_id": answer["id"],
        }
        assert (
            client.post(
                "/api/books/book-a/annotations", json={**saved, "message_id": foreign["id"]}
            ).status_code
            == 400
        )
        assert client.post("/api/books/book-a/annotations", json={**saved, "page": 1}).status_code == 400
        assert client.post("/api/books/book-a/annotations", json=saved).status_code == 201


def test_notes_enter_only_source_page_context_and_never_expand_citations(tmp_path):
    db = _database(tmp_path)
    db.add_annotation(
        "book-a", 1, "note", "yellow", note_body="My speculation about [p.4] is not book evidence"
    )
    db.add_annotation("book-a", 2, "note", "green", note_body="EXCLUDED NOTE")
    db.add_annotation("book-a", 4, "note", "blue", note_body="OTHER PAGE NOTE")
    db.add_annotation("book-b", 1, "note", "blue", note_body="OTHER BOOK NOTE")
    model = ModelConfig("fake", "fake", json_mode=True)
    provider = LLMProvider(db, {"fake": model}, fake=FakeProvider())
    service = ChatService(db, provider)
    prepared = asyncio.run(
        service.prepare(
            "book-a",
            "Explain this selection",
            "fake",
            1,
            selection="Alpha text",
            selection_page=1,
        )
    )
    assert prepared.allowed_pages == frozenset({1})
    assert "User note (not book text), page 1" in prepared.context
    assert "My speculation" in prepared.context
    assert "[p.4]" not in prepared.context
    assert "EXCLUDED NOTE" not in prepared.context
    assert "OTHER PAGE NOTE" not in prepared.context
    assert "OTHER BOOK NOTE" not in prepared.context
    assert "never cite" in prepared.messages[-1]["content"]
    assert service.citations_for_answer("Claim [p.4] and fact [p.1].", prepared) == [
        {"page": 4, "verified": False},
        {"page": 1, "verified": True},
    ]


def test_old_answer_cannot_be_saved_after_page_selection_changes(tmp_path, monkeypatch):
    db = _database(tmp_path)
    app, _provider = _app(tmp_path, monkeypatch, db)
    old_answer = db.add_message(
        "book-a",
        "assistant",
        "EXCLUDED SECRET, see [p.1]",
        citations=[{"page": 1, "verified": True}],
    )
    db.update_book("book-a", page_revision=1)
    payload = {
        "page": 1,
        "kind": "note",
        "color": "yellow",
        "quote": old_answer["content"],
        "rects": [],
        "note_body": old_answer["content"],
        "source": "chat_answer",
        "message_id": old_answer["id"],
    }
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        response = client.post("/api/books/book-a/annotations", json=payload)
        assert response.status_code == 400
        assert "predates the current page selection" in response.json()["detail"]
    assert db.list_annotations("book-a") == []

    # A note made by an older build may carry the new annotation revision.
    # The source answer revision still protects subsequent chat context.
    with db.connection() as connection:
        connection.execute(
            """INSERT INTO annotations(book_id, page, kind, color, quote, rects_json,
                                       note_body, source, message_id, page_revision)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "book-a",
                1,
                "note",
                "yellow",
                old_answer["content"],
                "[]",
                old_answer["content"],
                "chat_answer",
                old_answer["id"],
                1,
            ),
        )
    model = ModelConfig("fake", "fake", json_mode=True)
    service = ChatService(db, LLMProvider(db, {"fake": model}, fake=FakeProvider()))
    prepared = asyncio.run(service.prepare("book-a", "overall", "fake", 1))
    assert "EXCLUDED SECRET" not in prepared.context


def test_llm_reasoning_audit_fields_persist(tmp_path):
    db = _database(tmp_path)
    call_id = db.record_llm_call(
        provider="fake",
        model="fake",
        task="chat_answer",
        book_id="book-a",
        tokens_out=10,
        tokens_reasoning=4,
        reasoning_effort="high",
        ttft_ms=125,
    )
    reopened = Database(db.data_dir)
    reopened.initialize()
    row = next(item for item in reopened.list_llm_calls("book-a") if item["id"] == call_id)
    assert (row["tokens_reasoning"], row["reasoning_effort"], row["ttft_ms"]) == (4, "high", 125)
