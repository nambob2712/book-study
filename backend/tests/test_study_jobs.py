from __future__ import annotations

import asyncio
from decimal import Decimal
import json
from pathlib import Path

import pymupdf

from app.config import ModelConfig
from app.db import Database
from app.library import index_book, register_book
from app.pdf_ingest import OutlineEntry, ParsedBook, ParsedPage, detect_chapters, make_chunks, parse_pdf
from app.providers import FakeProvider, LLMProvider, SpendCapExceeded
from app.study_jobs import retry_chapter, run_study
from app.retrieval import index_chunks


def _pdf(path: Path) -> Path:
    doc = pymupdf.open()
    bodies = [
        "Contents\nChapter One ........ 1\nChapter Two ........ 3",
        "Chapter One\nAlpha is a defined method. " * 15,
        "Alpha has a practical use. " * 16,
        "Chapter Two\nBeta extends Alpha. " * 16,
        "Beta appears in examples. " * 16,
        "Index\nAlpha, 1, 2\nBeta, 3, 4\nGamma, 4",
    ]
    for i, body in enumerate(bodies, 1):
        page = doc.new_page()
        page.insert_text((50, 70), body, fontsize=9)
        if 2 <= i <= 5:
            page.insert_text((300, 760), str(i - 1), fontsize=9)
    doc.set_toc([[1, "Contents", 1], [1, "Chapter One", 2], [1, "Chapter Two", 4], [1, "Index", 6]])
    doc.save(path)
    doc.close()
    return path


def _embed(texts):
    return [
        [0.0, 0.0, 1.0] if "Gamma" in text else [1.0, 0.0, 0.0] if "Alpha" in text else [0.0, 1.0, 0.0]
        for text in texts
    ]


def _setup(tmp_path: Path) -> tuple[Database, str]:
    db = Database(tmp_path / "data")
    db.initialize()
    source = _pdf(tmp_path / "temporary.pdf")
    parsed = parse_pdf(source)
    book, duplicate = register_book(
        db,
        source,
        parsed,
        included_pages={2, 3, 4, 5},
        ingest_model="fake-a",
        chat_model="fake-a",
    )
    assert not duplicate
    book_id = str(book["id"])
    index_book(db, book_id, embedder=_embed)
    return db, book_id


def _responder(**kwargs):
    prompt = kwargs["messages"][0]["content"]
    payload = json.loads(prompt.split("INPUT JSON:\n", 1)[1])
    if kwargs["task"] == "ingest_chapter":
        page = payload["pages"][0]
        term = "Alpha" if page < 4 else "Beta"
        return json.dumps(
            {
                "summary": {"text": f"{term} is explained [p.{page}]", "citations": [page]},
                "key_points": [{"text": f"Important idea [p.{page}]", "citations": [page]}],
                "terms": [{"term": term, "definition": f"A grounded term [p.{page}]", "page": page}],
            }
        )
    page = payload["allowed_citation_pages"][0]
    return json.dumps(
        {
            "topic": {"text": f"A book topic [p.{page}]", "citations": [page]},
            "central_problem": {"text": f"A problem [p.{page}]", "citations": [page]},
            "thesis": {"text": f"A thesis [p.{page}]", "citations": [page]},
            "key_ideas": [{"text": f"One idea [p.{page}]", "citations": [page]}],
        }
    )


def _provider(db: Database, fake: FakeProvider) -> LLMProvider:
    models = {
        model_id: ModelConfig(id=model_id, provider="fake", json_mode=True)
        for model_id in ("fake-a", "fake-b")
    }
    return LLMProvider(db, models, fake=fake)


def test_ready_resume_and_model_cache_reuse(tmp_path: Path) -> None:
    db, book_id = _setup(tmp_path)
    fake = FakeProvider({"ingest_chapter": _responder, "ingest_book": _responder})
    provider = _provider(db, fake)

    first = asyncio.run(run_study(db, provider, book_id, "fake-a", embedder=_embed))
    assert first.status == "ready" and first.chapters_done == first.chapters_total == 2
    assert len(fake.calls) == 3  # two chapters, one overview
    assert db.get_book(book_id)["status"] == "ready"
    chapters = db.list_chapters(book_id)
    assert all(row["status"] == "ready" for row in chapters)
    assert all(
        json.loads(row["summary_json"])["summary"]["citation_status"] == "verified" for row in chapters
    )
    overview = json.loads(db.get_book(book_id)["overview_json"])
    assert overview["topic"]["citation_status"] == "verified"
    glossary = db.list_glossary(book_id)
    assert {entry["term"] for entry in glossary} >= {"Alpha", "Beta", "Gamma"}
    assert next(entry for entry in glossary if entry["term"] == "Gamma")["definition"] is None
    assert all("[p.1]" not in call["messages"][0]["content"] for call in fake.calls)

    before = len(db.list_llm_calls(book_id))
    second = asyncio.run(run_study(db, provider, book_id, "fake-a", embedder=_embed))
    assert second.status == "ready" and len(fake.calls) == 3
    assert len(db.list_llm_calls(book_id)) == before

    switched = asyncio.run(run_study(db, provider, book_id, "fake-b", embedder=_embed))
    assert switched.status == "ready" and len(fake.calls) == 6
    back = asyncio.run(run_study(db, provider, book_id, "fake-a", embedder=_embed))
    assert back.status == "ready" and len(fake.calls) == 6  # adapter cache, no real call


def test_layout_spacing_variation_does_not_repeat_study_calls(tmp_path: Path, monkeypatch) -> None:
    db, book_id = _setup(tmp_path)
    import pymupdf4llm

    original = pymupdf4llm.to_markdown
    attempts = 0

    def varying_layout(*args, **kwargs):
        nonlocal attempts
        blocks = original(*args, **kwargs)
        attempts += 1
        marker = "Alpha is a defined method"
        assert marker in blocks[1]["text"]
        gap = "\n" * (8 if attempts % 2 else 10)
        blocks[1]["text"] = blocks[1]["text"].replace(
            marker,
            marker + gap + "Figure 1.1: concept graph.",
            1,
        )
        return blocks

    monkeypatch.setattr(pymupdf4llm, "to_markdown", varying_layout)
    fake = FakeProvider({"ingest_chapter": _responder, "ingest_book": _responder})
    provider = _provider(db, fake)
    first = asyncio.run(run_study(db, provider, book_id, "fake-a", embedder=_embed))
    assert first.status == "ready"
    calls_after_first = len(db.list_llm_calls(book_id))

    second = asyncio.run(run_study(db, provider, book_id, "fake-a", embedder=_embed))
    assert second.status == "ready"
    assert attempts == 2
    assert len(db.list_llm_calls(book_id)) == calls_after_first


def test_missing_key_pauses_without_fake_substitution(tmp_path: Path) -> None:
    db, book_id = _setup(tmp_path)
    fake = FakeProvider({"ingest_chapter": _responder})
    model = ModelConfig(
        id="paid-test",
        provider="paid-test",
        api_key_env="BOOK_STUDY_TEST_KEY_UNLIKELY",
        price_input_per_million=Decimal("1"),
    )
    provider = LLMProvider(db, {model.id: model}, fake=fake)
    result = asyncio.run(run_study(db, provider, book_id, model.id, embedder=_embed))
    assert result.status == "paused"
    assert "No key" in (result.error or "")
    assert fake.calls == [] and db.list_llm_calls(book_id) == []
    assert db.get_book(book_id)["status"] == "paused"


def test_spend_reservation_warning_is_preserved_when_study_pauses(tmp_path: Path) -> None:
    db, book_id = _setup(tmp_path)
    provider = _provider(db, FakeProvider())
    warning = "This request exceeds the remaining API budget. Open Settings to review spend and limits."

    async def over_budget(*_args, **_kwargs):
        raise SpendCapExceeded(warning)

    provider.complete = over_budget
    result = asyncio.run(run_study(db, provider, book_id, "fake-a", embedder=_embed))
    assert result.status == "paused"
    assert result.error == warning
    assert db.get_book(book_id)["error"] == warning
    assert db.list_chapters(book_id)[0]["error"] == warning


def test_range_change_reuses_unchanged_chapter_and_removes_excluded_text(tmp_path: Path) -> None:
    db, book_id = _setup(tmp_path)
    fake = FakeProvider({"ingest_chapter": _responder, "ingest_book": _responder})
    provider = _provider(db, fake)
    assert asyncio.run(run_study(db, provider, book_id, "fake-a", embedder=_embed)).status == "ready"
    assert len(fake.calls) == 3

    pages = db.list_pages(book_id)
    for page in pages:
        if page["page"] == 3:
            page["included"] = False
            page["exclusion_reason"] = "User choice"
    db.replace_pages(book_id, pages)
    result = asyncio.run(run_study(db, provider, book_id, "fake-a", embedder=_embed))
    assert result.status == "ready"
    assert len([call for call in fake.calls if call["task"] == "ingest_chapter"]) == 3
    # The updated chapter yielded the same validated summary, so book synthesis
    # reuses its existing cache entry as well.
    assert len([call for call in fake.calls if call["task"] == "ingest_book"]) == 1
    assert all("[p.3]" not in chunk["text"] for chunk in db.list_chunks(book_id))
    assert "[p.3]" not in fake.calls[-1]["messages"][0]["content"]


def test_failed_chapter_is_retryable_and_other_chapter_stays_ready(tmp_path: Path) -> None:
    db, book_id = _setup(tmp_path)
    fail_once = True

    def responder(**kwargs):
        nonlocal fail_once
        prompt = kwargs["messages"][0]["content"]
        if kwargs["task"] == "ingest_chapter" and '"chapter_idx": 1' in prompt and fail_once:
            fail_once = False
            raise RuntimeError("Synthetic provider failure")
        return _responder(**kwargs)

    fake = FakeProvider({"ingest_chapter": responder, "ingest_book": _responder})
    provider = _provider(db, fake)
    first = asyncio.run(run_study(db, provider, book_id, "fake-a", embedder=_embed))
    assert first.status == "partial"
    assert [row["status"] for row in db.list_chapters(book_id)] == ["error", "ready"]
    assert not db.get_book(book_id)["overview_json"]

    retry_chapter(db, book_id, 1)
    second = asyncio.run(run_study(db, provider, book_id, "fake-a", embedder=_embed))
    assert second.status == "ready"
    assert all(row["status"] == "ready" for row in db.list_chapters(book_id))


def test_split_chapter_merges_only_verified_claims_and_resumes_without_calls(
    tmp_path: Path, monkeypatch
) -> None:
    db = Database(tmp_path / "data")
    db.initialize()
    book_id = "synthetic-split"
    text = "# A long chapter\n" + ("Alpha has a precise use. " * 12_000)
    parsed = ParsedBook((ParsedPage(1, "1", text, text),), (OutlineEntry(1, "A long chapter", 1),))
    chapters = detect_chapters(parsed)
    assert len(chapters) > 1
    db.upsert_book(
        book_id,
        "Synthetic split",
        1,
        page_range="1-1",
        status="processing",
        chat_model="fake-a",
        ingest_model="fake-a",
    )
    db.replace_pages(book_id, [{"page": 1, "label": "1", "markdown": text, "included": True}])
    db.replace_chapters(
        book_id,
        [
            {
                "idx": c.idx,
                "title": c.title,
                "page_start": c.page_start,
                "page_end": c.page_end,
                "method": c.method,
                "parent_idx": c.parent_idx,
                "part": c.part,
                "parts": c.parts,
            }
            for c in chapters
        ],
    )
    with db.connection() as conn:
        index_chunks(conn, book_id, make_chunks(parsed, chapters), embedder=_embed)
    monkeypatch.setattr("app.study_jobs.selected_parse", lambda *_args: (parsed, chapters))

    def responder(**kwargs):
        prompt = kwargs["messages"][0]["content"]
        if kwargs["task"] == "ingest_chapter":
            payload = json.loads(prompt.split("INPUT JSON:\n", 1)[1])
            if payload["chapter_idx"] == 1:
                return json.dumps(
                    {
                        "summary": {"text": "Unsupported conclusion [p.99]", "citations": [99]},
                        "key_points": [{"text": "Grounded point [p.1]", "citations": [1]}],
                        "terms": [
                            {"term": "Bogus term", "definition": "Not grounded [p.99]", "page": 1},
                            {"term": "Alpha", "definition": "Grounded [p.1]", "page": 1},
                        ],
                    }
                )
        if kwargs["task"] == "ingest_chapter_merge":
            echoed = "Unsupported conclusion" in prompt
            return json.dumps(
                {
                    "summary": ("Unsupported conclusion [p.1]" if echoed else "Merged chapter [p.1]"),
                    "key_points": ["Merged point [p.1]"],
                    "terms": [{"term": "Alpha", "definition": "A method [p.1]", "page": 1}],
                }
            )
        return _responder(**kwargs)

    fake = FakeProvider(
        {
            "ingest_chapter": responder,
            "ingest_chapter_merge": responder,
            "ingest_book": responder,
        }
    )
    provider = _provider(db, fake)
    first = asyncio.run(run_study(db, provider, book_id, "fake-a", embedder=_embed))
    assert first.status == "ready"
    assert len([call for call in fake.calls if call["task"] == "ingest_chapter"]) == len(chapters)
    assert len([call for call in fake.calls if call["task"] == "ingest_chapter_merge"]) == 1
    assert len([call for call in fake.calls if call["task"] == "ingest_book"]) == 1
    merge_prompt = next(
        call["messages"][0]["content"] for call in fake.calls if call["task"] == "ingest_chapter_merge"
    )
    book_prompt = next(call["messages"][0]["content"] for call in fake.calls if call["task"] == "ingest_book")
    for prompt in (merge_prompt, book_prompt):
        assert "Unsupported conclusion" not in prompt
        assert "Bogus term" not in prompt
        assert "[p.99]" not in prompt
    stored = json.loads(db.list_chapters(book_id)[0]["summary_json"])
    assert stored["summary"]["text"] == "Unsupported conclusion [p.99]"
    assert stored["summary"]["citation_status"] == "unverified"
    assert stored["terms"][0]["citation_status"] == "unverified"
    assert stored["_study"]["merged"]["summary"]["text"] == "Merged chapter [p.1]"
    calls = len(fake.calls)
    second = asyncio.run(run_study(db, provider, book_id, "fake-a", embedder=_embed))
    assert second.status == "ready" and len(fake.calls) == calls
