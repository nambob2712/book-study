"""Offline generation, persistence, spend, and grading checks."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from decimal import Decimal
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api_deconstruct import register_routes
from app.db import Database
from app.deconstruct import _drafts, candidates, estimate, generate, grade, session_ui
from app.deconstruct_store import get_session, list_sessions
from app.model_catalog import MODELS
from app.providers import FakeProvider, FakeReply, LLMProvider, SpendCapExceeded


BASIS = "A loop repeats its body while the condition remains true."
EXAMPLE = ">>> print(1 + 2)"


def run(awaitable):
    return asyncio.run(awaitable)


@pytest.fixture
def database(tmp_path):
    db = Database(tmp_path / "data")
    db.initialize()
    db.upsert_book("book-a", "Examples", 3, "1-2")
    db.replace_pages("book-a", [
        {"page": 1, "markdown": BASIS, "included": True},
        {"page": 2, "markdown": "```python\n" + EXAMPLE + "\n```\nThe output is 3.", "included": True},
        {"page": 3, "markdown": "Excluded secret answer.", "included": False},
    ])
    db.replace_chapters("book-a", [
        {"idx": 1, "title": "Loops", "page_start": 1, "page_end": 3},
    ])
    db.put_setting("app_language", "vi")
    return db


def provider_for(db, reply, *, support='{"supported":true}'):
    fake = FakeProvider({
        "deconstruct_generate": reply,
        "quiz_support": support,
        "quiz_grade": '{"grade":"partly","feedback":"Nhìn lại điều kiện.","follow_up_question":null}',
    })
    models = {name: replace(MODELS[name], provider="fake") for name in
              ("claude-sonnet-5-5", "claude-haiku-5-5")}
    return LLMProvider(db, models, fake=fake), fake


def raw_quote(quote: str, offset: int) -> dict:
    return {"type": "char_location", "document_index": 0,
            "start_char_index": offset, "end_char_index": offset + len(quote),
            "cited_text": quote}


def reply(*, kinds=("result", "parts", "basis", "change"), quote=BASIS,
          citations=True) -> FakeReply:
    steps = [{"kind": kind, "question": f"What does the {kind} show in this example?",
              "model_answer": f"The {kind} follows from the source passage.",
              "rubric": f"Credit the source-backed {kind} explanation.",
              "source_quote": quote} for kind in kinds]
    offset = 0 if quote == BASIS else len(BASIS) + 2 + len("```python\n")
    return FakeReply(json.dumps({"steps": steps}),
                     citations=(raw_quote(quote, offset),) if citations else ())


def test_parser_keeps_order_and_counts_invalid_steps():
    source = json.loads(reply().text)
    source["steps"][1]["question"] = "short"
    source["steps"][2]["kind"] = "result"
    drafts, dropped = _drafts(json.dumps(source))
    assert [row.kind for row in drafts] == ["result", "change"]
    assert dropped == 2
    assert _drafts("not JSON") == ([], 4)


def test_candidate_and_example_validation_uses_included_pages(database):
    found = candidates(database, "book-a", 1)
    assert any(item["page"] == 2 and EXAMPLE in item["text"] for item in found)
    provider, fake = provider_for(database, reply())
    with pytest.raises(ValueError, match="included page"):
        run(estimate(database, provider, "book-a", 1, 3, "Excluded secret answer.", "vi"))
    with pytest.raises(ValueError, match="not found"):
        run(estimate(database, provider, "book-a", 1, 2, "A fabricated example", "vi"))
    assert fake.calls == []


def test_one_sonnet_call_support_checks_estimate_and_trail(database):
    provider, fake = provider_for(database, reply())
    cost = run(estimate(database, provider, "book-a", 1, 2, EXAMPLE, "vi"))
    assert cost["model_id"] == "claude-sonnet-5-5"
    assert cost["prompt_tokens"] > 0
    assert cost["estimated_cost_usd"] == cost["reservation_bound_usd"] == 0
    result = run(generate(database, provider, "book-a", 1, 2, EXAMPLE, "selection", "vi"))
    session = result["session"]
    assert session is not None and result["dropped_count"] == 0
    assert [step["kind"] for step in session["steps"]] == ["result", "parts", "basis", "change"]
    assert session["trail"] == [{"concept": session["steps"][2]["model_answer"],
                                  "citation": session["steps"][2]["citation"]}]
    assert session["trail"][0]["citation"]["page_start"] == 1
    assert [call["task"] for call in fake.calls].count("deconstruct_generate") == 1
    assert [call["task"] for call in fake.calls].count("quiz_support") == 4
    assert list_sessions(database, "book-a", 1)[0]["step_count"] == 4


def test_drops_uncited_unsupported_and_fewer_than_two_without_session(database):
    provider, fake = provider_for(database, reply(citations=False))
    result = run(generate(database, provider, "book-a", 1, 2, EXAMPLE, "candidate", "vi"))
    assert result == {"session": None, "dropped_count": 4}
    assert list_sessions(database, "book-a", 1) == []
    assert [call["task"] for call in fake.calls].count("quiz_support") == 0

    provider, fake = provider_for(database, reply(), support='{"supported":false}')
    result = run(generate(database, provider, "book-a", 1, 2, EXAMPLE, "candidate", "vi"))
    assert result == {"session": None, "dropped_count": 4}
    assert [call["task"] for call in fake.calls].count("quiz_support") == 4


def test_quote_location_must_verify_and_remain_in_chapter(database):
    bad = FakeReply(reply().text, citations=(raw_quote("Excluded secret answer.", 0),))
    provider, _ = provider_for(database, bad)
    result = run(generate(database, provider, "book-a", 1, 2, EXAMPLE, "selection", "vi"))
    assert result["session"] is None and result["dropped_count"] == 4


def test_batch_admission_happens_before_paid_generation(database):
    provider, fake = provider_for(database, reply())
    provider.max_spend_usd = Decimal("0")
    provider.reservation_bound = lambda *args, **kwargs: Decimal("1")
    cost = run(estimate(database, provider, "book-a", 1, 2, EXAMPLE, "vi"))
    assert not cost["can_admit"] and cost["reservation_bound_usd"] > cost["available_spend_usd"]
    with pytest.raises(SpendCapExceeded):
        run(generate(database, provider, "book-a", 1, 2, EXAMPLE, "selection", "vi"))
    assert fake.calls == []
    assert list_sessions(database, "book-a", 1) == []


def test_repeated_attempts_order_staleness_and_reopen(database):
    provider, fake = provider_for(database, reply())
    session = run(generate(database, provider, "book-a", 1, 2, EXAMPLE, "selection", "vi"))["session"]
    assert session is not None
    first, second = session["steps"][:2]
    with pytest.raises(ValueError, match="earlier steps"):
        run(grade(database, provider, "book-a", session["id"], second["id"], "Too early", "vi"))
    first_result = run(grade(database, provider, "book-a", session["id"], first["id"], "A loop repeats", "vi"))
    repeated = run(grade(database, provider, "book-a", session["id"], first["id"], "It repeats while true", "vi"))
    assert len(repeated["steps"][0]["attempts"]) == 2
    assert repeated["steps"][0]["attempts"][0]["answer"] == "A loop repeats"
    assert first_result["steps"][0]["attempts"][0]["grade"] == "partly"
    for step in session["steps"][1:]:
        run(grade(database, provider, "book-a", session["id"], step["id"], "It follows the source", "vi"))
    reopened = get_session(database, "book-a", session["id"])
    assert reopened is not None and reopened["complete"] and len(reopened["trail"]) == 1
    assert [call["task"] for call in fake.calls].count("deconstruct_generate") == 1

    database.put_setting("app_language", "en")
    assert session_ui(database, "book-a", session["id"], "en")["stale_reason"] == "language"
    with pytest.raises(ValueError, match="new pages or language"):
        run(grade(database, provider, "book-a", session["id"], first["id"], "Again", "en"))
    database.update_book("book-a", page_revision=1)
    stale = session_ui(database, "book-a", session["id"], "en")
    assert stale["stale_reason"] == "pages" and stale["trail"] == []
    assert all(step["citation"] is None for step in stale["steps"])


def test_language_change_during_generation_does_not_save_a_stale_new_session(database):
    async def change_language(**_):
        database.put_setting("app_language", "en")
        return reply()

    provider, fake = provider_for(database, change_language)
    with pytest.raises(ValueError, match="language changed during generation"):
        run(generate(database, provider, "book-a", 1, 2, EXAMPLE, "selection", "vi"))
    assert list_sessions(database, "book-a", 1) == []
    assert [call["task"] for call in fake.calls].count("deconstruct_generate") == 1


def test_basis_citation_cannot_point_after_the_example(database):
    database.replace_pages("book-a", [
        {"page": 1, "markdown": BASIS, "included": True},
        {"page": 2, "markdown": EXAMPLE, "included": True},
        {"page": 3, "markdown": "A later principle explains the result.", "included": True},
    ])
    from app.quiz import _chapter_source
    _, source, _ = _chapter_source(database, "book-a", 1)
    quote = "A later principle explains the result."
    raw = raw_quote(quote, source.document["source"]["data"].index(quote))
    output = FakeReply(reply(quote=quote).text, citations=(raw,))
    provider, _ = provider_for(database, output)
    result = run(generate(database, provider, "book-a", 1, 2, EXAMPLE, "selection", "vi"))
    assert result["session"] is not None
    assert result["dropped_count"] == 1
    assert [step["kind"] for step in result["session"]["steps"]] == ["result", "parts", "change"]
    assert result["session"]["trail"] == []


def test_saved_sessions_remain_listed_when_chapter_has_no_included_text(database):
    provider, _ = provider_for(database, reply())
    session = run(generate(database, provider, "book-a", 1, 2, EXAMPLE, "selection", "vi"))["session"]
    assert session is not None
    database.replace_pages("book-a", [
        {"page": 1, "markdown": BASIS, "included": False},
        {"page": 2, "markdown": EXAMPLE, "included": False},
        {"page": 3, "markdown": "Excluded secret answer.", "included": False},
    ])
    database.update_book("book-a", page_revision=1)
    app = FastAPI()
    register_routes(app, database, provider)
    response = TestClient(app).get("/api/books/book-a/chapters/1/deconstruct")
    assert response.status_code == 200
    assert response.json()["candidates"] == []
    assert response.json()["sessions"][0]["id"] == session["id"]


def test_http_estimate_generate_grade_and_reopen(database):
    provider, fake = provider_for(database, reply())
    app = FastAPI()
    app.state.deconstruct_locks = {}
    app.state.active_quiz = {}
    register_routes(app, database, provider)
    client = TestClient(app)
    path = "/api/books/book-a/chapters/1/deconstruct"
    example = {"page": 2, "example": EXAMPLE, "source_kind": "selection", "language": "vi"}
    preview = client.post(path + "/estimate", json=example)
    assert preview.status_code == 200
    assert preview.json()["can_admit"]
    assert not fake.calls
    created = client.post(path + "/generate", json={
        **example, "confirmed_revision": preview.json()["page_revision"],
    })
    assert created.status_code == 200
    session = created.json()["session"]
    assert session is not None and not session["stale"]
    first = session["steps"][0]
    graded = client.post(path + f"/sessions/{session['id']}/steps/{first['id']}/grade",
                         json={"answer": "The example uses the rule."})
    assert graded.status_code == 200
    assert len(graded.json()["steps"][0]["attempts"]) == 1
    opened = client.get(path + f"/sessions/{session['id']}")
    assert opened.status_code == 200
    assert opened.json()["steps"][0]["attempts"] == graded.json()["steps"][0]["attempts"]
