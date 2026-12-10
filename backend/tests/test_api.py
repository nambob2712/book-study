"""Local HTTP contract checks with real PDF parsing, SQLite, and no network calls."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from decimal import Decimal
import io
import json
from pathlib import Path
from threading import Event, Thread
import time

from fastapi.testclient import TestClient
import pymupdf
from starlette.requests import ClientDisconnect

from app.config import ModelConfig, Settings
from app.db import Database
from app.providers import FakeProvider, LLMProvider


def _pdf_bytes(*, scanned: bool = False, suffix: str = "") -> bytes:
    document = pymupdf.open()
    if scanned:
        for _ in range(2):
            document.new_page()
    else:
        bodies = [
            "Cover\nSmall test book",
            "Chapter One\n" + "Alpha is a practical method for studying books. " * 15 + suffix,
            "Chapter Two\n" + "Beta extends the earlier Alpha method. " * 15,
            "Index\nAlpha, 1\nBeta, 2",
        ]
        for body in bodies:
            page = document.new_page()
            page.insert_text((50, 70), body, fontsize=9)
        document.set_toc(
            [
                [1, "Cover", 1],
                [1, "Chapter One", 2],
                [1, "Chapter Two", 3],
                [1, "Index", 4],
            ]
        )
    output = document.tobytes()
    document.close()
    return output


def _embed(texts):
    return [[1.0, 0.0, 0.1] if "alpha" in text.casefold() else [0.0, 1.0, 0.1] for text in texts]


def _app(tmp_path: Path, monkeypatch, *, fake: FakeProvider | None = None):
    # api.py constructs its production app at import; keep that side effect in a
    # temporary DB too, so this test never migrates the user's local data.
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "import-data"))
    from app.api import create_app

    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        app_port=8765,
        default_ingest_model="fake-a",
        default_chat_model="fake-a",
        max_spend_usd=Decimal("2.00"),
        env_values={"OPENAI_API_KEY": "synthetic-never-return-this-key"},
    )
    db = Database(settings.data_dir)
    db.initialize()
    models = {
        model_id: ModelConfig(id=model_id, provider="fake", json_mode=True)
        for model_id in ("fake-a", "fake-b")
    }
    fake = fake or FakeProvider(
        {"chat_answer": "Alpha is described on the selected page [p.2]. Unsupported claim [p.4]."}
    )
    provider = LLMProvider(db, models, settings.max_spend_usd, settings=settings, fake=fake)
    app = create_app(settings=settings, db=db, provider=provider, models=models, embedder=_embed)
    return app, db, fake


def test_local_host_is_required_for_api_and_reader(tmp_path: Path, monkeypatch):
    app, _db, _fake = _app(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/health", headers={"host": "localhost:8765"}).status_code == 200
        assert client.get("/api/books", headers={"host": "attacker.example"}).status_code == 400
        assert client.get("/", headers={"host": "attacker.example"}).status_code == 400


def _upload(client: TestClient, content: bytes, filename: str = "test-book.pdf") -> dict:
    response = client.post(
        "/api/books/prepare", files={"file": (filename, io.BytesIO(content), "application/pdf")}
    )
    assert response.status_code == 200, response.text
    return response.json()


def _wait_ready(client: TestClient, book_id: str, *, timeout: float = 10) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f"/api/books/{book_id}")
        assert response.status_code == 200, response.text
        book = response.json()
        if book["status"] == "ready":
            return book
        if book["status"] in {"error", "partial", "paused"}:
            raise AssertionError(f"Book processing ended as {book['status']}: {book.get('error')}")
        time.sleep(0.02)
    raise AssertionError("Book processing did not finish in time")


def _sse_events(body: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in body.strip().split("\n\n"):
        lines = block.splitlines()
        name = next((line[7:] for line in lines if line.startswith("event: ")), None)
        payload = next((line[6:] for line in lines if line.startswith("data: ")), None)
        if name and payload:
            events.append((name, json.loads(payload)))
    return events


def _seed_ready_chat(db: Database, book_id: str = "chat-book") -> str:
    db.upsert_book(book_id, "Chat book", 2, "1-2", status="ready", chat_model="fake-a")
    db.replace_pages(
        book_id,
        [
            {"page": 1, "markdown": "Alpha source text.", "included": True},
            {"page": 2, "markdown": "Beta source text.", "included": True},
        ],
    )
    db.replace_chapters(
        book_id,
        [
            {
                "idx": 1,
                "title": "Chapter One",
                "page_start": 1,
                "page_end": 2,
                "status": "ready",
                "summary_json": json.dumps(
                    {
                        "summary": {
                            "text": "Alpha summary [p.1]",
                            "citations": [{"page": 1, "verified": True}],
                        },
                        "key_points": [],
                        "_study": {"language": "en"},
                    }
                ),
            }
        ],
    )
    db.replace_chunks(
        book_id,
        [
            {
                "chapter_idx": 1,
                "page_start": 1,
                "page_end": 1,
                "text": "[p.1] Alpha source text.",
            }
        ],
    )
    db.update_book(
        book_id,
        overview_json=json.dumps(
            {
                "central_problem": {
                    "text": "Why Alpha matters [p.1]",
                    "citations": [{"page": 1, "verified": True}],
                },
                "_study": {"language": "en"},
            }
        ),
    )
    return book_id


def test_reprocess_same_model_refreshes_stored_pages_and_chunks(tmp_path: Path, monkeypatch):
    app, db, _fake = _app(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        prepared = _upload(client, _pdf_bytes())
        created = client.post(
            "/api/books",
            json={
                "token": prepared["token"],
                "included_pages": [2, 3],
                "ingest_model": "fake-a",
            },
        )
        book_id = created.json()["id"]
        original_book = _wait_ready(client, book_id)
        assert "Refreshed code layout" not in db.list_pages(book_id)[1]["markdown"]

        from app import library

        original_parse = library.parse_pdf

        def unreadable(_path):
            raise ValueError("unreadable text layer")

        monkeypatch.setattr(library, "parse_pdf", unreadable)
        failed = client.post(f"/api/books/{book_id}/reprocess", json={"model": "fake-a"})
        assert failed.status_code == 400
        assert db.get_book(book_id)["status"] == "ready"
        assert db.get_book(book_id)["page_revision"] == original_book["page_revision"]
        assert "Refreshed code layout" not in db.list_pages(book_id)[1]["markdown"]

        def revised_parse(path):
            parsed = original_parse(path)
            return replace(
                parsed,
                pages=tuple(
                    replace(page, markdown=page.markdown + "\nRefreshed code layout")
                    if page.page == 2
                    else page
                    for page in parsed.pages
                ),
            )

        monkeypatch.setattr(library, "parse_pdf", revised_parse)
        started = client.post(f"/api/books/{book_id}/reprocess", json={"model": "fake-a"})
        assert started.status_code == 200, started.text
        refreshed = _wait_ready(client, book_id)
        assert refreshed["page_revision"] == original_book["page_revision"] + 1
        assert refreshed["included_pages"] == [2, 3]
        assert "Refreshed code layout" in db.list_pages(book_id)[1]["markdown"]
        assert any("Refreshed code layout" in chunk["text"] for chunk in db.list_chunks(book_id))


def test_reprocess_index_failure_does_not_expose_old_chunks(tmp_path: Path, monkeypatch):
    app, db, _fake = _app(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        prepared = _upload(client, _pdf_bytes())
        created = client.post(
            "/api/books",
            json={
                "token": prepared["token"],
                "included_pages": [2, 3],
                "ingest_model": "fake-a",
            },
        )
        book_id = created.json()["id"]
        _wait_ready(client, book_id)
        assert db.list_chunks(book_id)

        from app import api

        original_index = api.index_book

        def broken_index(*_args, **_kwargs):
            raise RuntimeError("synthetic index failure")

        monkeypatch.setattr(api, "index_book", broken_index)
        started = client.post(f"/api/books/{book_id}/reprocess", json={"model": "fake-a"})
        assert started.status_code == 200, started.text
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            failed = client.get(f"/api/books/{book_id}").json()
            if failed["status"] == "error":
                break
            time.sleep(0.02)
        assert failed["status"] == "error"
        assert failed["chat_ready"] is False
        assert db.list_chunks(book_id) == []
        blocked = client.post(
            f"/api/books/{book_id}/chat",
            json={
                "text": "Explain the page",
                "page": 2,
                "action": "explain_page",
            },
        )
        assert blocked.status_code == 409

        monkeypatch.setattr(api, "index_book", original_index)
        resumed = client.post(f"/api/books/{book_id}/resume")
        assert resumed.status_code == 200, resumed.text
        assert _wait_ready(client, book_id)["chat_ready"] is True


def test_reprocess_write_failure_preserves_previous_book(tmp_path: Path, monkeypatch):
    app, db, _fake = _app(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://127.0.0.1:8765", raise_server_exceptions=False) as client:
        prepared = _upload(client, _pdf_bytes())
        created = client.post(
            "/api/books",
            json={
                "token": prepared["token"],
                "included_pages": [2, 3],
                "ingest_model": "fake-a",
            },
        )
        book_id = created.json()["id"]
        _wait_ready(client, book_id)
        prior = {
            "book": db.get_book(book_id),
            "pages": db.list_pages(book_id),
            "chapters": db.list_chapters(book_id),
            "chunks": db.list_chunks(book_id),
            "glossary": db.list_glossary(book_id),
        }
        assert prior["book"]["overview_json"]
        assert any(chapter["summary_json"] for chapter in prior["chapters"])
        with db.connection() as connection:
            connection.execute(
                """CREATE TRIGGER deny_reprocess_page BEFORE INSERT ON pages
                   BEGIN SELECT RAISE(ABORT, 'synthetic page write failure'); END"""
            )
        failed = client.post(f"/api/books/{book_id}/reprocess", json={"model": "fake-a"})
        assert failed.status_code == 500
        assert db.get_book(book_id) == prior["book"]
        assert db.list_pages(book_id) == prior["pages"]
        assert db.list_chapters(book_id) == prior["chapters"]
        assert db.list_chunks(book_id) == prior["chunks"]
        assert db.list_glossary(book_id) == prior["glossary"]
        assert book_id not in app.state.jobs


def test_page_choice_and_reprocess_do_not_overwrite_each_other(tmp_path: Path, monkeypatch):
    app, db, _fake = _app(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        prepared = _upload(client, _pdf_bytes())
        created = client.post(
            "/api/books",
            json={
                "token": prepared["token"],
                "included_pages": [2, 3],
                "ingest_model": "fake-a",
            },
        )
        book_id = created.json()["id"]
        original_revision = _wait_ready(client, book_id)["page_revision"]

        from app import api, api_books

        original_parse = api_books.parse_pdf
        original_index = api.index_book
        parse_entered, release_parse = Event(), Event()
        index_entered, release_index = Event(), Event()

        def held_parse(path):
            parse_entered.set()
            assert release_parse.wait(5)
            return original_parse(path)

        def held_index(*args, **kwargs):
            index_entered.set()
            assert release_index.wait(5)
            return original_index(*args, **kwargs)

        monkeypatch.setattr(api_books, "parse_pdf", held_parse)
        monkeypatch.setattr(api, "index_book", held_index)
        responses = {}
        page_thread = Thread(
            target=lambda: responses.setdefault(
                "pages", client.patch(f"/api/books/{book_id}/pages", json={"included_pages": [2]})
            )
        )
        reprocess_thread = Thread(
            target=lambda: responses.setdefault(
                "reprocess", client.post(f"/api/books/{book_id}/reprocess", json={"model": "fake-a"})
            )
        )
        try:
            page_thread.start()
            assert parse_entered.wait(5)
            reprocess_thread.start()
            release_parse.set()
            page_thread.join(5)
            reprocess_thread.join(5)
            assert not page_thread.is_alive() and not reprocess_thread.is_alive()
            assert index_entered.wait(5)
            assert responses["pages"].status_code == 200, responses["pages"].text
            assert responses["reprocess"].status_code == 409
            current = client.get(f"/api/books/{book_id}").json()
            assert current["included_pages"] == [2]
            assert current["page_revision"] == original_revision + 1
        finally:
            release_parse.set()
            release_index.set()
            page_thread.join(5)
            reprocess_thread.join(5)
        _wait_ready(client, book_id)


def test_upload_estimate_create_chat_citations_duplicate_and_reload(tmp_path: Path, monkeypatch):
    pdf = _pdf_bytes()
    app, db, fake = _app(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        prepared = _upload(client, pdf)
        assert prepared["page_count"] == 4
        assert prepared["existing_book_id"] is None
        assert prepared["existing_title"] is None
        assert prepared["token"]
        assert prepared["estimate"]["label"] == "estimate"
        assert any(page["suggested_exclude"] for page in prepared["pages"])
        estimate = client.get(
            f"/api/books/prepare/{prepared['token']}/estimate",
            params={"model_id": "fake-a", "included_pages": "2,3"},
        )
        assert estimate.status_code == 200
        assert estimate.json()["tokens"] > 0

        created = client.post(
            "/api/books",
            json={
                "token": prepared["token"],
                "included_pages": [2, 3],
                "ingest_model": "fake-a",
            },
        )
        assert created.status_code == 200, created.text
        book_id = created.json()["id"]
        assert created.json()["existing"] is False
        book = _wait_ready(client, book_id)
        assert book["chat_ready"] is True
        assert book["progress"] == 100
        assert book["included_pages"] == [2, 3]
        assert client.get(f"/api/books/{book_id}/pdf").content.startswith(b"%PDF")
        assert db.list_chunks(book_id)

        response = client.post(
            f"/api/books/{book_id}/chat",
            json={
                "text": "Explain this page",
                "page": 2,
                "selection": "Alpha is a practical method",
                "action": "explain_page",
            },
        )
        assert response.status_code == 200, response.text
        events = _sse_events(response.text)
        assert any(name == "delta" for name, _ in events)
        done = [payload for name, payload in events if name == "done"]
        assert len(done) == 1
        assert done[0]["message"]["citations"] == [2]
        assert done[0]["message"]["unverified_citations"] == [4]
        assert done[0]["message"]["scope"] == "Selection"
        messages = client.get(f"/api/books/{book_id}/messages").json()
        assert [message["role"] for message in messages] == ["user", "assistant"]
        assert messages[1]["status"] == "complete"

        duplicate_prepared = _upload(client, pdf, "renamed-copy.pdf")
        assert duplicate_prepared["existing_book_id"] == book_id
        assert duplicate_prepared["existing_title"] == "test-book"
        duplicate = client.post(
            "/api/books",
            json={
                "token": duplicate_prepared["token"],
                "included_pages": [2, 3],
                "ingest_model": "fake-a",
            },
        )
        assert duplicate.status_code == 200, duplicate.text
        assert duplicate.json() == {"id": book_id, "existing": True}
        assert len(client.get("/api/books").json()) == 1
        calls_before_restart = len(db.list_llm_calls(book_id))

    reopened_app, reopened_db, _ = _app(tmp_path, monkeypatch, fake=fake)
    with TestClient(reopened_app, base_url="http://127.0.0.1:8765") as client:
        assert len(client.get("/api/books").json()) == 1
        assert len(client.get(f"/api/books/{book_id}/messages").json()) == 2
        assert len(reopened_db.list_llm_calls(book_id)) == calls_before_restart


def test_model_settings_page_edit_and_no_key_value_in_api(tmp_path: Path, monkeypatch):
    app, db, _fake = _app(
        tmp_path, monkeypatch, fake=FakeProvider({"chat_answer": "Beta is discussed [p.3]."})
    )
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        prepared = _upload(client, _pdf_bytes())
        created = client.post(
            "/api/books",
            json={
                "token": prepared["token"],
                "included_pages": [2, 3],
                "ingest_model": "fake-a",
            },
        )
        assert created.status_code == 200, created.text
        book_id = created.json()["id"]
        _wait_ready(client, book_id)

        changed = client.patch(
            f"/api/books/{book_id}/reader",
            json={
                "last_page": 3,
                "chat_model": "fake-b",
            },
        )
        assert changed.status_code == 200
        assert (changed.json()["last_page"], changed.json()["chat_model"]) == (3, "fake-b")
        assert client.patch(f"/api/books/{book_id}/reader", json={"last_page": 5}).status_code == 400
        settings = client.patch(
            "/api/settings",
            json={
                "default_ingest_model": "fake-b",
                "default_chat_model": "fake-b",
            },
        )
        assert settings.status_code == 200
        assert settings.json()["default_chat_model"] == "fake-b"
        assert client.get("/api/models").json()["default_ingest_model"] == "fake-b"

        before_edit = client.post(
            f"/api/books/{book_id}/chat",
            json={
                "text": "Explain this page",
                "page": 3,
                "selection": "Beta extends the earlier Alpha method",
                "action": "explain_page",
            },
        )
        assert before_edit.status_code == 200
        assert [payload for name, payload in _sse_events(before_edit.text) if name == "done"][0]["message"][
            "citations"
        ] == [3]

        updated = client.patch(f"/api/books/{book_id}/pages", json={"included_pages": [2]})
        assert updated.status_code == 200, updated.text
        _wait_ready(client, book_id)
        assert client.get(f"/api/books/{book_id}").json()["included_pages"] == [2]
        assert {row["page"] for row in db.list_pages(book_id, included_only=True)} == {2}
        previous_answer = client.get(f"/api/books/{book_id}/messages").json()[-1]
        assert previous_answer["citations"] == []
        assert previous_answer["unverified_citations"] == [3]

        api_bodies = [
            client.get("/api/settings").text,
            client.get("/api/models").text,
            client.get("/api/books").text,
            client.get(f"/api/books/{book_id}").text,
        ]
        assert all("synthetic-never-return-this-key" not in body for body in api_bodies)
        providers = client.get("/api/settings").json()["providers"]
        assert [row["id"] for row in providers] == ["anthropic", "openai"]
        assert providers[0]["key_set"] is False
        assert providers[1]["key_set"] is True
        assert settings.json()["reasoning_effort"] == {
            "ingest": "high",
            "chat": "low",
            "deep": "high",
            "router": "none",
        }
        assert settings.json()["service_tier_chat"] == "default"
        assert settings.json()["max_spend_usd"] == 2.0
        assert settings.json()["total_cost_usd"] == float(db.spent_usd())

    reopened_app, _reopened_db, _ = _app(tmp_path, monkeypatch)
    with TestClient(reopened_app, base_url="http://127.0.0.1:8765") as client:
        book = client.get(f"/api/books/{book_id}").json()
        assert (book["last_page"], book["chat_model"]) == (3, "fake-b")
        assert client.get("/api/settings").json()["default_ingest_model"] == "fake-b"


def test_scanned_pdf_warns_and_start_rejects_empty_selection(tmp_path: Path, monkeypatch):
    app, db, fake = _app(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        prepared = _upload(client, _pdf_bytes(scanned=True), "scan.pdf")
        assert prepared["warning"]
        assert prepared["included_pages"] == []
        started = client.post(
            "/api/books",
            json={
                "token": prepared["token"],
                "included_pages": [],
                "ingest_model": "fake-a",
            },
        )
        assert started.status_code == 400
        assert db.list_books() == []
        assert fake.calls == []


def test_cancel_upload_removes_private_pending_pdf(tmp_path: Path, monkeypatch):
    app, db, _fake = _app(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        prepared = _upload(client, _pdf_bytes())
        pending = db.data_dir / "pending" / f"{prepared['token']}.pdf"
        assert pending.exists()
        cancelled = client.delete(f"/api/books/prepare/{prepared['token']}")
        assert cancelled.status_code == 200
        assert cancelled.json()["cancelled"] is True
        assert not pending.exists()


def test_chat_history_is_isolated_between_books(tmp_path: Path, monkeypatch):
    app, _db, _fake = _app(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        book_ids = []
        for suffix in (" First edition.", " Second edition."):
            prepared = _upload(client, _pdf_bytes(suffix=suffix))
            created = client.post(
                "/api/books",
                json={
                    "token": prepared["token"],
                    "included_pages": [2, 3],
                    "ingest_model": "fake-a",
                },
            )
            assert created.status_code == 200, created.text
            book_id = created.json()["id"]
            _wait_ready(client, book_id)
            book_ids.append(book_id)
        assert book_ids[0] != book_ids[1]
        answered = client.post(
            f"/api/books/{book_ids[0]}/chat",
            json={
                "text": "Explain this page",
                "page": 2,
                "action": "explain_page",
            },
        )
        assert answered.status_code == 200
        assert any(name == "done" for name, _ in _sse_events(answered.text))
        assert len(client.get(f"/api/books/{book_ids[0]}/messages").json()) == 2
        assert client.get(f"/api/books/{book_ids[1]}/messages").json() == []


def test_study_map_chips_answer_instantly_without_llm_calls(tmp_path: Path, monkeypatch):
    app, db, fake = _app(tmp_path, monkeypatch)
    book_id = _seed_ready_chat(db)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        chapter = client.post(
            f"/api/books/{book_id}/chat",
            json={
                "text": "Summarize this chapter",
                "page": 1,
                "action": "study_map_chapter",
            },
        )
        assert chapter.status_code == 200, chapter.text
        chapter_events = _sse_events(chapter.text)
        chapter_done = next(payload["message"] for name, payload in chapter_events if name == "done")
        assert chapter_done["scope"] == "From study map"
        assert chapter_done["model_id"] is None
        assert chapter_done["citations"] == [1]
        assert "Alpha summary" in chapter_done["content"]

        # Legacy non-English study map returns 409 until explicitly reprocessed.
        overview = json.loads(db.get_book(book_id)["overview_json"])
        overview["_study"]["language"] = "vi"
        db.update_book(book_id, overview_json=json.dumps(overview))
        mismatch = client.post(
            f"/api/books/{book_id}/chat",
            json={
                "text": "What problem does this book address?",
                "page": 1,
                "action": "study_map_problem",
            },
        )
        assert mismatch.status_code == 409
        assert "Reprocess it" in mismatch.json()["detail"]
        assert len(db.list_messages(book_id)) == 2
        overview["_study"]["language"] = "en"
        db.update_book(book_id, overview_json=json.dumps(overview))
        problem = client.post(
            f"/api/books/{book_id}/chat",
            json={
                "text": "What problem does this book address?",
                "page": 1,
                "action": "study_map_problem",
                "think_deeper": True,
            },
        )
        assert problem.status_code == 200, problem.text
        problem_done = next(
            payload["message"] for name, payload in _sse_events(problem.text) if name == "done"
        )
        assert problem_done["scope"] == "From study map"
        assert "Why Alpha matters" in problem_done["content"]
        assert fake.calls == [] and db.list_llm_calls(book_id) == []
        assert [row["role"] for row in db.list_messages(book_id)] == [
            "user",
            "assistant",
            "user",
            "assistant",
        ]
        db.update_chapter(book_id, 1, status="pending")
        unavailable = client.post(
            f"/api/books/{book_id}/chat",
            json={
                "text": "Summarize this chapter",
                "page": 1,
                "action": "study_map_chapter",
            },
        )
        assert unavailable.status_code == 409
        assert len(db.list_messages(book_id)) == 4
        assert fake.calls == []


def test_stop_saves_partial_answer_and_retry_reuses_question(tmp_path: Path, monkeypatch):
    fake = FakeProvider({"chat_answer": "Partial answer continues [p.1]."})
    app, db, _ = _app(tmp_path, monkeypatch, fake=fake)
    book_id = _seed_ready_chat(db)
    from app.api import ChatRequest

    class ConnectedRequest:
        async def is_disconnected(self):
            return False

    route = next(route for route in app.routes if getattr(route, "path", None) == "/api/books/{book_id}/chat")

    async def stop_after_first_delta():
        response = await route.endpoint(
            book_id,
            ChatRequest(
                text="Explain this page",
                page=1,
                action="explain_page",
            ),
            ConnectedRequest(),
        )
        stream = response.body_iterator
        events = [await anext(stream) for _ in range(4)]
        await stream.aclose()
        return events

    emitted = asyncio.run(stop_after_first_delta())
    assert '"phase": "finding_pages"' in emitted[0]
    assert '"phase": "thinking"' in emitted[1]
    assert '"phase": "answering"' in emitted[2]
    assert "event: delta" in emitted[3]
    before_retry = db.list_messages(book_id)
    assert len(before_retry) == 2
    assert before_retry[1]["status"] == "interrupted"
    assert before_retry[1]["content"] == "Partial "
    assistant_id = before_retry[1]["id"]

    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        retry = client.post(
            f"/api/books/{book_id}/messages/{assistant_id}/retry", json={"think_deeper": False}
        )
        assert retry.status_code == 200, retry.text
        done = next(payload["message"] for name, payload in _sse_events(retry.text) if name == "done")
        assert done["id"] == assistant_id
        assert done["status"] == "complete"
        assert done["citations"] == [1]
        assert len(client.get(f"/api/books/{book_id}/messages").json()) == 2
        assert (
            client.post(
                f"/api/books/{book_id}/messages/{assistant_id}/retry", json={"think_deeper": False}
            ).status_code
            == 409
        )


def test_think_deeper_uses_deep_task_and_sse_status(tmp_path: Path, monkeypatch):
    fake = FakeProvider({"chat_deep": "Deeper Alpha answer [p.1]."})
    app, db, _ = _app(tmp_path, monkeypatch, fake=fake)
    book_id = _seed_ready_chat(db)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        response = client.post(
            f"/api/books/{book_id}/chat",
            json={
                "text": "Explain this page",
                "page": 1,
                "action": "explain_page",
                "think_deeper": True,
            },
        )
        assert response.status_code == 200, response.text
        events = _sse_events(response.text)
        assert [payload["phase"] for name, payload in events if name == "status"] == [
            "finding_pages",
            "thinking",
            "answering",
        ]
        done = next(payload["message"] for name, payload in events if name == "done")
        assert done["citations"] == [1]
        assert fake.calls[-1]["task"] == "chat_deep"


def test_stale_saved_model_choices_fall_back_to_available_catalog(tmp_path: Path, monkeypatch):
    app, db, _fake = _app(tmp_path, monkeypatch)
    db.put_setting("default_ingest_model", "removed-model")
    db.put_setting("default_chat_model", "removed-model")
    book_id = _seed_ready_chat(db)
    db.update_book(book_id, chat_model="removed-model", ingest_model="removed-model")
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        choices = client.get("/api/models").json()
        assert choices["default_ingest_model"] == "fake-a"
        assert choices["default_chat_model"] == "fake-a"
        visible_book = client.get(f"/api/books/{book_id}").json()
        assert visible_book["chat_model"] == "fake-a"
        assert visible_book["ingest_model"] is None
        assert visible_book["ingest_model_unavailable"] is True
        answered = client.post(
            f"/api/books/{book_id}/chat",
            json={
                "text": "Explain this page",
                "page": 1,
                "action": "explain_page",
            },
        )
        assert answered.status_code == 200
        done = next(payload["message"] for name, payload in _sse_events(answered.text) if name == "done")
        assert done["model_id"] == "fake-a"
        db.update_book(book_id, status="paused")
        resume = client.post(f"/api/books/{book_id}/resume")
        assert resume.status_code == 409
        assert "Choose an OpenAI model in Settings" in resume.json()["detail"]


def test_remove_book_cascades_but_keeps_spend_log_and_original(tmp_path: Path, monkeypatch):
    pdf = _pdf_bytes()
    app, db, _fake = _app(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        prepared = _upload(client, pdf)
        created = client.post(
            "/api/books",
            json={
                "token": prepared["token"],
                "included_pages": [2, 3],
                "ingest_model": "fake-a",
            },
        )
        book_id = created.json()["id"]
        _wait_ready(client, book_id)
        chat = client.post(f"/api/books/{book_id}/chat", json={"text": "What is Alpha?", "page": 2})
        assert chat.status_code == 200, chat.text
        note = client.post(
            f"/api/books/{book_id}/annotations",
            json={
                "page": 2,
                "kind": "note",
                "color": "yellow",
                "quote": "Alpha",
                "rects": [],
                "note_body": "Remember Alpha",
                "source": "reader",
                "message_id": None,
            },
        )
        assert note.status_code == 201, note.text
        stored = db.data_dir / "books" / f"{book_id}.pdf"
        assert stored.exists()
        with db.connection() as connection:
            calls_before = connection.execute("SELECT COUNT(*) FROM llm_calls").fetchone()[0]
        assert calls_before > 0

        assert client.delete(f"/api/books/{book_id}").status_code == 204
        assert client.get(f"/api/books/{book_id}").status_code == 404
        assert all(book["id"] != book_id for book in client.get("/api/books").json())
        assert not stored.exists()
        with db.connection() as connection:
            for table in ("pages", "chapters", "chunks", "glossary", "messages", "annotations"):
                assert (
                    connection.execute(
                        f"SELECT COUNT(*) FROM {table} WHERE book_id = ?", (book_id,)
                    ).fetchone()[0]
                    == 0
                ), table
            assert (
                connection.execute(
                    "SELECT COUNT(*) FROM chunks_fts WHERE book_id = ?", (book_id,)
                ).fetchone()[0]
                == 0
            )
            # Spend history survives without the book reference.
            assert connection.execute("SELECT COUNT(*) FROM llm_calls").fetchone()[0] == calls_before
            assert (
                connection.execute("SELECT COUNT(*) FROM llm_calls WHERE book_id = ?", (book_id,)).fetchone()[
                    0
                ]
                == 0
            )
        assert client.delete(f"/api/books/{book_id}").status_code == 404


def test_remove_book_waits_for_active_chat_and_preserves_call_log(tmp_path: Path, monkeypatch):
    started, release = Event(), Event()

    async def delayed_answer(**_kwargs):
        started.set()
        await asyncio.to_thread(release.wait, 10)
        return "Alpha is explained on [p.2]."

    app, db, _fake = _app(tmp_path, monkeypatch, fake=FakeProvider({"chat_answer": delayed_answer}))
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        prepared = _upload(client, _pdf_bytes())
        created = client.post(
            "/api/books",
            json={
                "token": prepared["token"],
                "included_pages": [2, 3],
                "ingest_model": "fake-a",
            },
        )
        book_id = created.json()["id"]
        _wait_ready(client, book_id)
        result = {}

        def ask() -> None:
            try:
                result["response"] = client.post(
                    f"/api/books/{book_id}/chat", json={"text": "Explain Alpha", "page": 2}
                )
            except Exception as exc:
                result["error"] = exc

        worker = Thread(target=ask)
        worker.start()
        try:
            assert started.wait(5), "Chat did not reach the provider"
            blocked = client.delete(f"/api/books/{book_id}")
            assert blocked.status_code == 409
            assert db.get_book(book_id) is not None
        finally:
            release.set()
            worker.join(10)
        assert not worker.is_alive()
        assert "error" not in result, result.get("error")
        assert result["response"].status_code == 200
        calls_before = db.list_llm_calls()
        assert any(call["task"] == "chat_answer" and call["book_id"] == book_id for call in calls_before)
        assert client.delete(f"/api/books/{book_id}").status_code == 204
        assert len(db.list_llm_calls()) == len(calls_before)


def test_aborted_chat_response_does_not_block_book_removal(tmp_path: Path, monkeypatch):
    app, db, _fake = _app(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        prepared = _upload(client, _pdf_bytes())
        created = client.post(
            "/api/books",
            json={
                "token": prepared["token"],
                "included_pages": [2, 3],
                "ingest_model": "fake-a",
            },
        )
        book_id = created.json()["id"]
        _wait_ready(client, book_id)
        body = json.dumps({"text": "Explain Alpha", "page": 2}).encode()
        path = f"/api/books/{book_id}/chat".encode()
        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": path.decode(),
            "raw_path": path,
            "query_string": b"",
            "root_path": "",
            "headers": [
                (b"host", b"127.0.0.1:8765"),
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
            "client": ("testclient", 123),
            "server": ("127.0.0.1", 8765),
        }

        async def abort_before_body() -> None:
            delivered = False

            async def receive() -> dict:
                nonlocal delivered
                if not delivered:
                    delivered = True
                    return {"type": "http.request", "body": body, "more_body": False}
                return {"type": "http.disconnect"}

            async def send(message: dict) -> None:
                if message["type"] == "http.response.start":
                    raise OSError("Client left before the response body")

            try:
                await app(scope, receive, send)
            except ClientDisconnect:
                pass

        asyncio.run(abort_before_body())
        assert app.state.active_chat_streams == {}
        assert db.list_messages(book_id)[-1]["status"] == "interrupted"
        assert client.delete(f"/api/books/{book_id}").status_code == 204


def test_prepare_duplicate_book_skips_reparsing(tmp_path: Path, monkeypatch) -> None:
    app, _db, _fake = _app(tmp_path, monkeypatch)
    pdf = _pdf_bytes()
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        prepared = _upload(client, pdf)
        created = client.post(
            "/api/books",
            json={
                "token": prepared["token"],
                "included_pages": prepared["included_pages"],
                "ingest_model": "fake-a",
            },
        )
        assert created.status_code == 200
        book_id = created.json()["id"]
        _wait_ready(client, book_id)

        def fail_parse(_path: Path) -> None:
            raise AssertionError("parse_pdf should not run for an already-registered PDF")

        monkeypatch.setattr("app.api_books.parse_pdf", fail_parse)
        duplicate_prepared = _upload(client, pdf, "copy.pdf")
        assert duplicate_prepared["existing_book_id"] == book_id
        assert duplicate_prepared["existing_title"] == "test-book"
        assert duplicate_prepared["included_pages"] == prepared["included_pages"]
        duplicate = client.post(
            "/api/books",
            json={
                "token": duplicate_prepared["token"],
                "included_pages": duplicate_prepared["included_pages"],
                "ingest_model": "fake-a",
            },
        )
        assert duplicate.status_code == 200
        assert duplicate.json() == {"id": book_id, "existing": True}
