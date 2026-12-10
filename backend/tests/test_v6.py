from __future__ import annotations

import asyncio
from decimal import Decimal
import json
from types import SimpleNamespace as NS

from fastapi.testclient import TestClient
import pytest

from app.api import create_app
from app.chat import ChatRoute, ChatService, selected_chapter_pages, unsupported_answer
from app.citations import book_document, citation_to_page, retrieved_document
from app.config import ModelConfig, Settings
from app.db import Database
from app.model_catalog import MODELS
from app.providers import (
    FakeProvider,
    FakeReply,
    LLMProvider,
    OutputTruncated,
    SpendCapExceeded,
    Usage,
    calculate_cost,
)


class Embedder:
    def embed(self, texts):
        for text in texts:
            yield [1.0 if "alpha" in text.casefold() else 0.2, 0.5]


def make_claude_service(tmp_path, *, max_tokens="800000", responses=None):
    db = Database(tmp_path)
    db.initialize()
    db.upsert_book("book-a", "Sample", 3, chat_model="claude-haiku-5-5")
    db.replace_pages(
        "book-a",
        [
            {"page": 1, "markdown": "Alpha sentence. More text.", "included": True},
            {"page": 2, "markdown": "EXCLUDED PRIVATE PAGE", "included": False},
            {"page": 3, "markdown": "Beta sentence. Last text.", "included": True},
        ],
    )
    db.replace_chapters(
        "book-a",
        [
            {
                "idx": 1,
                "title": "1 Alpha",
                "page_start": 1,
                "page_end": 1,
                "summary_json": json.dumps({"summary": {"text": "Alpha summary [p.1]", "citations": [1]}}),
            },
            {"idx": 2, "title": "2 Beta", "page_start": 3, "page_end": 3},
        ],
    )
    db.replace_chunks(
        "book-a",
        [
            {"chapter_idx": 1, "page_start": 1, "page_end": 1, "text": "[p.1] Alpha sentence."},
            {"chapter_idx": 2, "page_start": 3, "page_end": 3, "text": "[p.3] Beta sentence."},
        ],
    )
    db.put_setting("app_language", "vi")
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path,
        app_port=8765,
        default_ingest_model="claude-haiku-5-5",
        default_chat_model="claude-haiku-5-5",
        max_spend_usd=Decimal("2"),
        env_values={"BOOK_CONTEXT_MAX_TOKENS": max_tokens, "BOOK_BRANCH_MODE": "whole"},
    )
    fake = FakeProvider(responses)
    provider = LLMProvider(
        db,
        {"claude-haiku-5-5": ModelConfig("claude-haiku-5-5", "fake", json_mode=True)},
        settings=settings,
        fake=fake,
    )
    return db, ChatService(db, provider, embedder=Embedder()), fake


def test_citable_locations_and_excluded_pages():
    retrieved = retrieved_document(["[p.1] First. [p.3] Third."], {1, 3})
    assert retrieved is not None
    assert retrieved.block_pages == (1, 3)
    assert (
        citation_to_page(
            {
                "type": "content_block_location",
                "document_index": 0,
                "start_block_index": 1,
                "end_block_index": 2,
                "cited_text": "Third.",
            },
            retrieved,
        )["page_start"]
        == 3
    )
    assert (
        citation_to_page(
            {
                "type": "content_block_location",
                "document_index": 0,
                "start_block_index": 2,
                "end_block_index": 3,
                "cited_text": "invalid",
            },
            retrieved,
        )
        is None
    )
    whole = book_document(
        [
            {"page": 1, "markdown": "First.", "included": 1},
            {"page": 2, "markdown": "SECRET", "included": 0},
            {"page": 3, "markdown": "Third.", "included": 1},
        ]
    )
    assert whole is not None
    assert whole.document["source"]["data"] == "First.\n\nThird."
    assert whole.page_starts == ((0, 1), (8, 3))
    assert whole.document["cache_control"]["ttl"] == "1h"
    reversed_pages = book_document(
        [
            {"page": 3, "markdown": "Third.", "included": 1},
            {"page": 1, "markdown": "First.", "included": 1},
        ]
    )
    assert reversed_pages is not None
    assert reversed_pages.document["source"]["data"] == "First.\n\nThird."
    assert (
        citation_to_page(
            {
                "type": "char_location",
                "document_index": 0,
                "start_char_index": 8,
                "end_char_index": 14,
                "cited_text": "Third.",
            },
            whole,
        )["page_start"]
        == 3
    )
    assert (
        citation_to_page(
            {
                "type": "char_location",
                "document_index": 0,
                "start_char_index": 5,
                "end_char_index": 9,
                "cited_text": ". T",
            },
            whole,
        )["page_end"]
        == 3
    )


def test_retrieved_citation_tracks_exact_pages_in_source_order():
    retrieved = retrieved_document(["[p.7] Seventh. [p.2] Second. [p.5] Fifth."], {2, 5, 7})
    assert retrieved is not None
    assert retrieved.block_pages == (7, 2, 5)
    citation = citation_to_page(
        {
            "type": "content_block_location",
            "document_index": 0,
            "start_block_index": 0,
            "end_block_index": 2,
            "cited_text": "Seventh. Second.",
        },
        retrieved,
    )
    assert citation is not None
    assert citation["pages"] == [2, 7]
    assert (citation["page_start"], citation["page_end"]) == (2, 7)


def test_citation_text_mismatch_is_unverified_in_api(tmp_path):
    db, service, _ = make_claude_service(tmp_path)
    source = book_document(
        [
            {"page": 1, "markdown": "An opening sentence.", "included": True},
            {"page": 3, "markdown": "A distinct later sentence.", "included": True},
        ]
    )
    assert source is not None
    start = source.document["source"]["data"].index("later")
    wrong = citation_to_page(
        {
            "type": "char_location",
            "document_index": 0,
            "start_char_index": 0,
            "end_char_index": 7,
            "cited_text": "A distinct later sentence.",
        },
        source,
    )
    assert wrong is not None
    assert wrong["verified"] is False
    assert wrong["verification_error"] == "cited_text_mismatch"
    assert (
        citation_to_page(
            {
                "type": "char_location",
                "document_index": 0,
                "start_char_index": 0,
                "end_char_index": 999,
                "cited_text": "An opening sentence.",
            },
            source,
        )
        is None
    )
    correct = citation_to_page(
        {
            "type": "char_location",
            "document_index": 0,
            "start_char_index": start,
            "end_char_index": start + len("later"),
            "cited_text": "later",
        },
        source,
    )
    assert correct is not None and correct["verified"] is True and correct["page"] == 3
    retrieved = retrieved_document(["[p.1] An opening sentence."], {1})
    assert retrieved is not None
    block_wrong = citation_to_page(
        {
            "type": "content_block_location",
            "document_index": 0,
            "start_block_index": 0,
            "end_block_index": 1,
            "cited_text": "A distinct later sentence.",
        },
        retrieved,
    )
    assert block_wrong is not None and block_wrong["verified"] is False
    db.add_message("book-a", "assistant", "A claim", model_id="claude-haiku-5-5", citations=[wrong])
    app = create_app(
        settings=service.provider.settings,
        db=db,
        provider=service.provider,
        models=service.provider.models,
        embedder=Embedder(),
    )
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        answer = client.get("/api/books/book-a/messages").json()[-1]
    assert answer["citations"] == []
    assert answer["unverified_citations"] == [1]
    assert answer["citation_details"][0]["verified"] is False


def test_haiku_price_tiers_cache_and_reservation(tmp_path):
    model = MODELS["claude-haiku-5-5"]
    small = calculate_cost(model, Usage(1000, 200, 100, 0, 300), cache_ttl="1h")
    assert small == Decimal("0.000162")
    large = calculate_cost(model, Usage(100001, 200, 100, 0, 300), cache_ttl="1h")
    assert (
        large
        == (
            Decimal(99501) * Decimal("0.50")
            + Decimal(200) * Decimal("0.05")
            + Decimal(300) * Decimal("1.00")
            + Decimal(100) * Decimal("2.50")
        )
        / 1_000_000
    )
    short_reserve = LLMProvider._max_cost(
        model,
        [{"role": "user", "content": "small"}],
        100,
        document={"type": "document", "source": {"data": "a"}},
    )
    long_reserve = LLMProvider._max_cost(
        model,
        [{"role": "user", "content": "large"}],
        100,
        document={"type": "document", "source": {"data": "a" * 110_000}},
        cache_ttl="1h",
    )
    assert long_reserve > short_reserve * 100
    counted_reserve = LLMProvider._max_cost(
        model,
        [{"role": "user", "content": "book"}],
        4096,
        document={"type": "document", "source": {"data": "a" * 600_000}},
        cache_ttl="1h",
        prompt_tokens_estimate=224_006,
    )
    counted_bound = (224_006 * 11 + 9) // 10 + 512
    assert counted_reserve == (Decimal(counted_bound) + Decimal(4096) * Decimal("2.50")) / 1_000_000
    assert counted_reserve < LLMProvider._max_cost(
        model,
        [{"role": "user", "content": "book"}],
        4096,
        document={"type": "document", "source": {"data": "a" * 600_000}},
        cache_ttl="1h",
    )
    db = Database(tmp_path)
    db.initialize()
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path,
        app_port=8766,
        default_ingest_model=model.id,
        default_chat_model=model.id,
        max_spend_usd=Decimal("2"),
        env_values={},
    )
    provider = LLMProvider(db, {model.id: model}, settings=settings)
    selected = book_document([{"page": 1, "markdown": "One page", "included": True}], cache=False)
    assert selected is not None and "cache_control" not in selected.document
    estimate, status = provider.book_cost_estimate(
        model.id, [{"role": "user", "content": "Question"}], selected.document, 5_000, 500
    )
    assert status == "uncached"
    assert estimate == calculate_cost(model, Usage(5_000, 0, 4_096))


def test_english_router_rules_and_branch_guard(tmp_path):
    db, service, fake = make_claude_service(
        tmp_path,
        responses={
            "chat_router": '{"scope":"book","chapter_idx":null}',
        },
    )
    db.add_annotation("book-a", 1, "note", "yellow", note_body="My private note about Alpha")

    async def run():
        chapter = await service.route("book-a", "Explain this chapter", "claude-haiku-5-5", 1)
        numbered = await service.route("book-a", "What does Chapter 2 say?", "claude-haiku-5-5", 1)
        book_rule = await service.route(
            "book-a", "What is the author's main argument overall?", "claude-haiku-5-5", 1
        )
        classified = await service.route("book-a", "How are these ideas related?", "claude-haiku-5-5", 1)
        book = await service.prepare(
            "book-a", "What is the overall theme of the book?", "claude-haiku-5-5", 1
        )
        return chapter, numbered, book_rule, classified, book

    chapter, numbered, book_rule, classified, book = asyncio.run(run())
    assert (chapter.scope, chapter.chapter_idx, chapter.source) == ("chapter", 1, "rule")
    assert (numbered.scope, numbered.chapter_idx, numbered.source) == ("chapter", 2, "rule")
    assert (book_rule.scope, book_rule.source) == ("book", "rule")
    assert (classified.scope, classified.source) == ("book", "classifier")
    assert book.branch == "book" and book.document is not None
    assert "EXCLUDED PRIVATE PAGE" not in book.document.document["source"]["data"]
    assert "My private note" not in book.document.document["source"]["data"]
    assert any("My private note" in message["content"] for message in book.messages)
    assert [call["task"] for call in fake.calls] == ["chat_router"]
    db2, service2, _ = make_claude_service(
        tmp_path / "guard",
        max_tokens="1",
        responses={
            "chat_router": '{"scope":"book","chapter_idx":null}',
        },
    )
    guarded = asyncio.run(
        service2.prepare("book-a", "What does the book say about Alpha?", "claude-haiku-5-5", 1)
    )
    assert guarded.branch == "retrieved" and "retrieved pages only" in guarded.scope_label
    assert guarded.estimated_cost_usd is None
    assert unsupported_answer() == "The book does not appear to cover this question."


def make_selection_service(tmp_path, *, selection='{"chapter_indices":[2,3,5]}'):
    db, service, fake = make_claude_service(tmp_path, responses={"chat_chapter_select": selection})
    db.replace_pages(
        "book-a",
        [
            {"page": number, "markdown": f"Chapter {number} source text.", "included": number != 4}
            for number in range(1, 7)
        ],
    )
    db.replace_chapters(
        "book-a",
        [
            {
                "idx": number,
                "title": f"Chapter {number}",
                "page_start": number,
                "page_end": number + 1 if number == 3 else number,
                "summary_json": json.dumps(
                    {"summary": {"text": f"Chapter {number} summary [p.{number}]", "citations": [number]}}
                ),
            }
            for number in (1, 2, 3, 5, 6)
        ],
    )
    db.replace_chunks(
        "book-a",
        [
            {
                "chapter_idx": number,
                "page_start": number,
                "page_end": number,
                "text": f"[p.{number}] Chapter {number} source text.",
            }
            for number in (1, 2, 3, 5, 6)
        ],
    )
    service.provider.settings._env_values["BOOK_BRANCH_MODE"] = "select"
    return db, service, fake


def test_book_branch_defaults_to_select_but_allows_whole(tmp_path):
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path,
        app_port=8766,
        default_ingest_model="claude-haiku-5-5",
        default_chat_model="claude-haiku-5-5",
        max_spend_usd=Decimal("2"),
        env_values={},
    )
    assert settings.book_branch_mode == "select"
    assert settings.book_fallback_whole_max_tokens == 150_000
    settings._env_values["BOOK_BRANCH_MODE"] = "whole"
    assert settings.book_branch_mode == "whole"


def test_fallback_whole_limit_is_read_and_validated(tmp_path, monkeypatch):
    monkeypatch.delenv("BOOK_FALLBACK_WHOLE_MAX_TOKENS", raising=False)
    private_dir = tmp_path / "backend"
    private_dir.mkdir()
    env_file = private_dir / ".env"
    env_file.write_text("BOOK_FALLBACK_WHOLE_MAX_TOKENS=321\n", encoding="utf-8")
    assert Settings.from_env(tmp_path).book_fallback_whole_max_tokens == 321
    for invalid in ("0", "1000001", "not-a-number"):
        env_file.write_text(f"BOOK_FALLBACK_WHOLE_MAX_TOKENS={invalid}\n", encoding="utf-8")
        with pytest.raises(ValueError):
            Settings.from_env(tmp_path)


def test_selected_chapter_mapping_and_citable_document_exclude_pages(tmp_path):
    db, service, fake = make_selection_service(tmp_path)
    pages = selected_chapter_pages(db.list_chapters("book-a"), db.list_pages("book-a"), (2, 3, 5))
    assert [row["page"] for row in pages] == [2, 3, 5]
    prepared = asyncio.run(
        service.prepare(
            "book-a",
            "Compare these themes across the book",
            "claude-haiku-5-5",
            1,
            route=ChatRoute("book", None, "rule"),
        )
    )
    assert prepared.branch == "book" and prepared.selection_status == "selected"
    assert prepared.selected_chapters == (2, 3, 5)
    assert prepared.allowed_pages == {2, 3, 5}
    assert prepared.document is not None
    assert "Chapter 4 source text" not in prepared.document.document["source"]["data"]
    assert "Chapter 1 source text" not in prepared.document.document["source"]["data"]
    assert "cache_control" not in prepared.document.document
    assert prepared.cache_status == "uncached"
    assert "Selected chapters: 2, 3, 5" == prepared.scope_label
    assert [call["task"] for call in fake.calls] == ["chat_chapter_select"]


def test_two_usable_chapters_are_selected(tmp_path):
    db, service, _ = make_selection_service(tmp_path, selection='{"chapter_indices":[2,1]}')
    db.replace_chapters(
        "book-a",
        [
            {
                "idx": number,
                "title": f"Chapter {number}",
                "page_start": number,
                "page_end": number,
                "summary_json": json.dumps(
                    {"summary": {"text": f"Chapter {number} summary [p.{number}]", "citations": [number]}}
                ),
            }
            for number in (1, 2)
        ],
    )
    prepared = asyncio.run(
        service.prepare(
            "book-a", "Compare these chapters", "claude-haiku-5-5", 1, route=ChatRoute("book", None, "rule")
        )
    )
    assert prepared.branch == "book" and prepared.selection_status == "selected"
    assert prepared.selected_chapters == (2, 1)
    assert prepared.allowed_pages == {1, 2}
    assert prepared.scope_label == "Selected chapters: 2, 1"


def test_more_than_five_usable_chapters_keep_relevance_order(tmp_path):
    db, service, _ = make_selection_service(tmp_path, selection='{"chapter_indices":[7,2,6,1,5,3,4]}')
    db.replace_pages(
        "book-a",
        [
            {"page": number, "markdown": f"Chapter {number} source text.", "included": True}
            for number in range(1, 8)
        ],
    )
    db.replace_chapters(
        "book-a",
        [
            {
                "idx": number,
                "title": f"Chapter {number}",
                "page_start": number,
                "page_end": number,
                "summary_json": json.dumps(
                    {"summary": {"text": f"Chapter {number} summary [p.{number}]", "citations": [number]}}
                ),
            }
            for number in range(1, 8)
        ],
    )
    prepared = asyncio.run(
        service.prepare(
            "book-a", "Compare these chapters", "claude-haiku-5-5", 1, route=ChatRoute("book", None, "rule")
        )
    )
    assert prepared.branch == "book" and prepared.selection_status == "selected"
    assert prepared.selected_chapters == (7, 2, 6, 1, 5)
    assert prepared.allowed_pages == {1, 2, 5, 6, 7}


def test_selection_counts_logical_chapters_and_includes_all_their_parts(tmp_path):
    db, service, fake = make_claude_service(
        tmp_path,
        responses={
            "chat_chapter_select": '{"chapter_indices":[1,2,3]}',
        },
    )
    pages = [{"page": number, "markdown": f"Part {number}.", "included": True} for number in range(1, 5)]
    db.replace_pages("book-a", pages)
    chapters = [
        {
            "idx": 1,
            "parent_idx": 1,
            "title": "A · Part 1",
            "page_start": 1,
            "page_end": 1,
            "summary_json": json.dumps(
                {
                    "summary": {"text": "A first [p.1]", "citations": [1]},
                    "_study": {
                        "merged": {"summary": {"text": "A combined [p.1] [p.2]", "citations": [1, 2]}}
                    },
                }
            ),
        },
        {
            "idx": 2,
            "parent_idx": 1,
            "title": "A · Part 2",
            "page_start": 2,
            "page_end": 2,
            "summary_json": json.dumps({"summary": {"text": "A second [p.2]", "citations": [2]}}),
        },
        {
            "idx": 3,
            "parent_idx": 2,
            "title": "B",
            "page_start": 3,
            "page_end": 3,
            "summary_json": json.dumps({"summary": {"text": "B [p.3]", "citations": [3]}}),
        },
        {
            "idx": 4,
            "parent_idx": 3,
            "title": "C",
            "page_start": 4,
            "page_end": 4,
            "summary_json": json.dumps({"summary": {"text": "C [p.4]", "citations": [4]}}),
        },
    ]
    db.replace_chapters("book-a", chapters)
    db.replace_chunks(
        "book-a",
        [
            {
                "chapter_idx": number,
                "page_start": number,
                "page_end": number,
                "text": f"[p.{number}] Part {number}.",
            }
            for number in range(1, 5)
        ],
    )
    with pytest.raises(ValueError, match="absent"):
        selected_chapter_pages(chapters[:2], pages, (1, 2, 3))
    assert [row["page"] for row in selected_chapter_pages(chapters, pages, (1, 2, 3))] == [1, 2, 3, 4]
    assert asyncio.run(service._select_chapters("book-a", "Compare A, B and C", "claude-haiku-5-5")) == (
        1,
        2,
        3,
    )
    candidates = json.loads(fake.calls[0]["messages"][1]["content"].split("INPUT JSON:\n", 1)[1])["chapters"]
    assert [item["idx"] for item in candidates] == [1, 2, 3]
    assert candidates[0]["title"] == "A" and "A combined" in candidates[0]["summary"]
    route = asyncio.run(service.route("book-a", "Chapter 1 has which parts?", "claude-haiku-5-5", 2))
    assert route.scope == "chapter" and route.chapter_idx == 1
    sections, _ = service._context_sections("book-a", "Part 2", route, 2)
    assert "A combined" in sections["chapters"] and "A second" not in sections["chapters"]
    source = service._citable_document(
        "book-a", "Part 2", route, 2, selection=None, selection_page=None, book_scope=False
    )
    assert source is not None and 2 in source.block_pages
    prepared = asyncio.run(
        service.prepare(
            "book-a", "Compare A, B and C", "claude-haiku-5-5", 2, route=ChatRoute("book", None, "rule")
        )
    )
    summary_context = "\n".join(
        message["content"] for message in prepared.messages if "CHAPTER SUMMARIES" in message["content"]
    )
    assert "A combined" in summary_context and "B [p.3]" in summary_context and "C [p.4]" in summary_context
    assert "A second" not in summary_context


def test_selected_prompt_has_strict_100k_cap_and_retrieval_fallback(tmp_path):
    _, service, _ = make_selection_service(tmp_path)

    async def at_limit(*_args):
        return 100_000

    service.provider.count_tokens = at_limit
    prepared = asyncio.run(
        service.prepare(
            "book-a",
            "Compare Chapter topics across the book",
            "claude-haiku-5-5",
            2,
            route=ChatRoute("book", None, "rule"),
        )
    )
    assert prepared.branch == "retrieved" and prepared.selection_status == "fallback_retrieved"
    assert prepared.prompt_tokens is None
    assert "retrieved pages only" in prepared.scope_label
    assert "Selected chapters" not in prepared.scope_label
    assert prepared.document is not None and prepared.document.kind == "retrieved"
    assert "Chapter 4 source text" not in str(prepared.document.document)
    assert prepared.allowed_pages == {1, 2, 3, 5, 6}

    async def below_limit(*_args):
        return 97_999

    service.provider.count_tokens = below_limit
    prepared = asyncio.run(
        service.prepare(
            "book-a",
            "Compare Chapter topics across the book",
            "claude-haiku-5-5",
            2,
            route=ChatRoute("book", None, "rule"),
        )
    )
    assert prepared.branch == "book" and prepared.prompt_tokens == 97_999


def test_partial_chapter_selection_uses_known_unique_chapters(tmp_path):
    _, service, _ = make_selection_service(tmp_path, selection='{"chapter_indices":[2,2,99]}')
    prepared = asyncio.run(
        service.prepare(
            "book-a",
            "Compare topics across the book",
            "claude-haiku-5-5",
            2,
            route=ChatRoute("book", None, "rule"),
        )
    )
    assert prepared.branch == "book" and prepared.selection_status == "selected"
    assert prepared.selected_chapters == (2,)
    assert prepared.allowed_pages == {2}
    assert prepared.document is not None
    assert "cache_control" not in prepared.document.document
    assert "Chapter 4 source text" not in prepared.document.document["source"]["data"]
    assert prepared.scope_label == "Selected chapters: 2"


def test_no_known_chapters_falls_back_to_whole_book(tmp_path):
    _, service, _ = make_selection_service(tmp_path, selection='{"chapter_indices":[99,99]}')
    prepared = asyncio.run(
        service.prepare(
            "book-a",
            "Compare topics across the book",
            "claude-haiku-5-5",
            2,
            route=ChatRoute("book", None, "rule"),
        )
    )
    assert prepared.branch == "book" and prepared.selection_status == "fallback_whole"
    assert prepared.selected_chapters == ()
    assert prepared.allowed_pages == {1, 2, 3, 5, 6}
    assert prepared.document is not None
    assert prepared.document.document["cache_control"]["ttl"] == "1h"
    assert "Chapter 4 source text" not in prepared.document.document["source"]["data"]
    assert prepared.scope_label == "Whole book (chapter selection failed)"


def test_selector_error_uses_counted_whole_or_retrieval(tmp_path):
    db, service, fake = make_selection_service(tmp_path)
    included = {1, 2, 3, 5, 6, 7, 8}
    db.replace_pages(
        "book-a",
        [
            {"page": number, "markdown": f"Chapter {number} source text.", "included": number in included}
            for number in range(1, 9)
        ],
    )
    db.replace_chapters(
        "book-a",
        [
            {
                "idx": number,
                "title": f"Chapter {number}",
                "page_start": number,
                "page_end": number,
                "summary_json": json.dumps(
                    {"summary": {"text": f"Chapter {number} summary [p.{number}]", "citations": [number]}}
                ),
            }
            for number in sorted(included)
        ],
    )
    db.replace_chunks(
        "book-a",
        [
            {
                "chapter_idx": number,
                "page_start": number,
                "page_end": number,
                "text": f"[p.{number}] Chapter {number} source text.",
            }
            for number in sorted(included)
        ],
    )
    fake.responses["chat_chapter_select"] = lambda **_kwargs: (_ for _ in ()).throw(ValueError("unavailable"))
    service.provider.settings._env_values["BOOK_FALLBACK_WHOLE_MAX_TOKENS"] = "500"

    async def at_limit(*_args):
        return 500

    service.provider.count_tokens = at_limit
    small = asyncio.run(
        service.prepare(
            "book-a",
            "Compare Chapter topics across the book",
            "claude-haiku-5-5",
            2,
            route=ChatRoute("book", None, "rule"),
        )
    )
    assert small.branch == "book" and small.selection_status == "fallback_whole"
    assert small.scope_label == "Whole book (chapter selection failed)" and small.prompt_tokens == 500
    assert small.allowed_pages == included

    async def above_limit(*_args):
        return 501

    service.provider.count_tokens = above_limit
    large = asyncio.run(
        service.prepare(
            "book-a",
            "Compare Chapter topics across the book",
            "claude-haiku-5-5",
            2,
            route=ChatRoute("book", None, "rule"),
        )
    )
    assert large.branch == "retrieved" and large.selection_status == "fallback_retrieved"
    assert large.scope_label == "Whole book (retrieved pages only)" and large.prompt_tokens is None
    assert large.document is not None and large.document.kind == "retrieved"
    assert large.allowed_pages < included
    assert len(large.allowed_pages) <= service.top_k


def test_failed_fallback_token_count_uses_retrieval(tmp_path):
    _, service, _ = make_selection_service(tmp_path, selection='{"chapter_indices":[99]}')

    async def failed_count(*_args):
        raise RuntimeError("counter unavailable")

    service.provider.count_tokens = failed_count
    prepared = asyncio.run(
        service.prepare(
            "book-a",
            "Compare Chapter topics across the book",
            "claude-haiku-5-5",
            2,
            route=ChatRoute("book", None, "rule"),
        )
    )
    assert prepared.branch == "retrieved" and prepared.selection_status == "fallback_retrieved"
    assert prepared.scope_label == "Whole book (retrieved pages only)"


def test_selector_spend_cap_is_not_hidden_as_fallback(tmp_path):
    _, service, fake = make_selection_service(tmp_path)
    fake.responses["chat_chapter_select"] = lambda **_kwargs: (_ for _ in ()).throw(SpendCapExceeded("cap"))
    with pytest.raises(SpendCapExceeded):
        asyncio.run(
            service.prepare(
                "book-a",
                "Compare topics across the book",
                "claude-haiku-5-5",
                2,
                route=ChatRoute("book", None, "rule"),
            )
        )


def test_count_spend_cap_is_not_hidden_as_fallback(tmp_path):
    _, service, _ = make_selection_service(tmp_path, selection='{"chapter_indices":[99]}')

    async def rejected_count(*_args):
        raise SpendCapExceeded("cap")

    service.provider.count_tokens = rejected_count
    with pytest.raises(SpendCapExceeded):
        asyncio.run(
            service.prepare(
                "book-a",
                "Compare Chapter topics across the book",
                "claude-haiku-5-5",
                2,
                route=ChatRoute("book", None, "rule"),
            )
        )


def test_explicit_whole_mode_keeps_its_existing_guard(tmp_path):
    _, service, fake = make_selection_service(tmp_path)
    service.provider.settings._env_values["BOOK_BRANCH_MODE"] = "whole"
    service.provider.settings._env_values["BOOK_FALLBACK_WHOLE_MAX_TOKENS"] = "500"

    async def above_fallback_limit(*_args):
        return 501

    service.provider.count_tokens = above_fallback_limit
    prepared = asyncio.run(
        service.prepare(
            "book-a",
            "Compare Chapter topics across the book",
            "claude-haiku-5-5",
            2,
            route=ChatRoute("book", None, "rule"),
        )
    )
    assert prepared.branch == "book" and prepared.selection_status is None
    assert prepared.allowed_pages == {1, 2, 3, 5, 6}
    assert prepared.prompt_tokens == 501
    assert fake.calls == []


def test_router_spend_cap_is_not_hidden_as_fallback(tmp_path):
    _, service, fake = make_claude_service(
        tmp_path,
        responses={
            "chat_router": lambda **_kwargs: (_ for _ in ()).throw(SpendCapExceeded("cap")),
        },
    )
    with pytest.raises(SpendCapExceeded):
        asyncio.run(service.route("book-a", "What is the main theme?", "claude-haiku-5-5", 1))
    assert fake.calls[0]["task"] == "chat_router"


def test_settings_has_no_language_option_and_study_reports_provenance(tmp_path):
    db, service, _ = make_claude_service(tmp_path)
    app = create_app(
        settings=service.provider.settings,
        db=db,
        provider=service.provider,
        models=service.provider.models,
        embedder=Embedder(),
    )
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        settings = client.get("/api/settings").json()
        assert "app_language" not in settings
        assert client.get("/api/books/book-a/study").json()["language"] == "en"
        # Legacy stored non-English study map still exposes its language provenance.
        db.update_book(
            "book-a",
            overview_json=json.dumps(
                {
                    "topic": {"text": "Legacy topic [p.1]", "citations": [1]},
                    "_study": {"language": "vi"},
                }
            ),
        )
        assert client.get("/api/books/book-a/study").json()["language"] == "vi"


def test_luna_fallback_chat_uses_english_and_actual_branch_one_pages(tmp_path):
    db, claude_service, fake = make_claude_service(
        tmp_path,
        responses={
            "chat_router": '{"scope":"chapter","chapter_idx":1}',
        },
    )
    luna = LLMProvider(
        db,
        {"gpt-6-luna": ModelConfig("gpt-6-luna", "fake", json_mode=True)},
        settings=claude_service.provider.settings,
        fake=fake,
    )
    service = ChatService(db, luna, embedder=Embedder())
    question = "In this chapter, explain Alpha"
    prepared = asyncio.run(service.prepare("book-a", question, "gpt-6-luna", 1))
    assert "Write the answer in English" in prepared.messages[0]["content"]
    assert prepared.scope_label == "Chapter 1"
    assert prepared.retrieval_pages == (1,)


def test_fake_haiku_exercises_english_structured_ingest_and_answer():
    fake = FakeProvider()
    english = asyncio.run(
        fake.generate(
            model_id="claude-haiku-5-5",
            task="ingest_chapter",
            messages=[
                {
                    "role": "system",
                    "content": "Write summaries, key points, definitions and overview in English; keep book terms as written.",
                },
                {"role": "user", "content": 'INPUT JSON:\n{"pages":[23]}'},
            ],
        )
    )
    assert json.loads(english.text)["summary"] == {"text": "A chapter summary [p.23]", "citations": [23]}
    answer = asyncio.run(
        fake.generate(
            model_id="claude-haiku-5-5",
            task="chat_answer",
            messages=[
                {"role": "user", "content": "READER QUESTION:\nWhat does this chapter explain?"},
            ],
        )
    )
    assert "The provided pages discuss this topic" in answer.text


def test_fake_claude_chat_stream_persists_location_citation(tmp_path):
    db, service, _ = make_claude_service(tmp_path)
    db.put_setting("app_language", "en")
    app = create_app(
        settings=service.provider.settings,
        db=db,
        provider=service.provider,
        models=service.provider.models,
        embedder=Embedder(),
    )
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        response = client.post(
            "/api/books/book-a/chat", json={"text": "In this chapter, explain Alpha", "page": 1}
        )
        assert response.status_code == 200
        event_names = [line[7:] for line in response.text.splitlines() if line.startswith("event: ")]
        assert "citation" in event_names and "done" in event_names
        assistant = client.get("/api/books/book-a/messages").json()[-1]
        assert assistant["citation_details"][0]["page_start"] == 1
        assert assistant["citation_details"][0]["cited_text"] == "Alpha sentence."
        assert assistant["citations"] == [1]


def test_completed_claude_chat_adds_unique_quote_from_allowed_page(tmp_path):
    quote = "The amber otter catalogues eight carefully sorted river stones every morning."
    db, service, _ = make_claude_service(tmp_path, responses={"chat_answer": quote})
    db.replace_pages(
        "book-a",
        [
            {"page": 1, "markdown": "Alpha sentence. " * 20, "included": True},
            {"page": 2, "markdown": "EXCLUDED PRIVATE PAGE", "included": False},
            {"page": 3, "markdown": quote, "included": True},
        ],
    )
    app = create_app(
        settings=service.provider.settings,
        db=db,
        provider=service.provider,
        models=service.provider.models,
        embedder=Embedder(),
    )
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        response = client.post("/api/books/book-a/chat", json={"text": "overall summary", "page": 1})
        assert response.status_code == 200
        assistant = client.get("/api/books/book-a/messages").json()[-1]
        assert assistant["content"] == quote
        assert assistant["citations"] == [1, 3]
        assert assistant["citation_details"][1]["cited_text"] == quote
        assert all(2 not in detail["pages"] for detail in assistant["citation_details"])


def test_canonical_unsupported_answer_never_persists_synthetic_citation(tmp_path):
    db, service, _ = make_claude_service(
        tmp_path,
        responses={
            "chat_answer": unsupported_answer(),
        },
    )
    app = create_app(
        settings=service.provider.settings,
        db=db,
        provider=service.provider,
        models=service.provider.models,
        embedder=Embedder(),
    )
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        response = client.post(
            "/api/books/book-a/chat", json={"text": "In this chapter, unknown topic", "page": 1}
        )
        assert response.status_code == 200
        assistant = client.get("/api/books/book-a/messages").json()[-1]
        assert assistant["content"] == unsupported_answer()
        assert assistant["citations"] == []
        assert assistant["citation_details"] == []


def test_anthropic_parameters_and_citation_deltas_without_network(tmp_path):
    db = Database(tmp_path)
    db.initialize()
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path,
        app_port=8765,
        default_ingest_model="claude-haiku-5-5",
        default_chat_model="claude-haiku-5-5",
        max_spend_usd=Decimal("2"),
        env_values={"ANTHROPIC_API_KEY": "synthetic-test-key"},
    )
    provider = LLMProvider(db, {"claude-haiku-5-5": MODELS["claude-haiku-5-5"]}, settings=settings)
    seen = []

    async def create(**kwargs):
        seen.append(kwargs)
        if kwargs.get("stream"):

            async def events():
                yield NS(
                    type="message_start",
                    message=NS(
                        usage=NS(
                            input_tokens=30,
                            cache_read_input_tokens=0,
                            cache_creation_input_tokens=0,
                            output_tokens=0,
                        )
                    ),
                )
                yield NS(type="content_block_delta", delta=NS(type="text_delta", text="Alpha"))
                yield NS(
                    type="content_block_delta",
                    delta=NS(
                        type="citations_delta",
                        citation=NS(
                            model_dump=lambda: {
                                "type": "content_block_location",
                                "document_index": 0,
                                "start_block_index": 0,
                                "end_block_index": 1,
                                "cited_text": "Alpha sentence.",
                            }
                        ),
                    ),
                )
                yield NS(
                    type="message_delta",
                    delta=NS(stop_reason="end_turn"),
                    usage=NS(
                        input_tokens=0,
                        cache_read_input_tokens=0,
                        cache_creation_input_tokens=0,
                        output_tokens=5,
                    ),
                )

            return events()
        return NS(
            stop_reason="end_turn",
            content=[NS(type="text", text='{"scope":"book","chapter_idx":null}')],
            usage=NS(
                input_tokens=30, cache_read_input_tokens=0, cache_creation_input_tokens=0, output_tokens=5
            ),
        )

    provider._client = lambda _model: NS(messages=NS(create=create))
    messages = [
        {"role": "system", "content": "Base instructions"},
        {"role": "system", "content": "Summary not citable"},
        {"role": "user", "content": "Question"},
    ]
    document = retrieved_document(["[p.1] Alpha sentence."], {1})
    assert document is not None

    async def run():
        result = await provider.complete(
            "claude-haiku-5-5",
            "chat_router",
            messages,
            response_model=NS(model_validate_json=lambda text: json.loads(text)),
        )
        deltas = [
            delta
            async for delta in provider.stream(
                "claude-haiku-5-5", "chat_answer", messages, document=document.document, branch="retrieved"
            )
        ]
        return result, deltas

    result, deltas = asyncio.run(run())
    assert result.parsed["scope"] == "book"
    assert seen[0]["output_config"]["format"]["type"] == "json_schema"
    assert seen[0]["output_config"]["effort"] == "high"
    assert "temperature" not in seen[0] and "top_p" not in seen[0]
    assert seen[1]["messages"][0]["content"][0]["type"] == "document"
    assert seen[1]["messages"][1]["content"] == "Summary not citable"
    assert deltas[0] == "Alpha" and deltas[1]["type"] == "citation"
    assert citation_to_page(deltas[1]["citation"], document)["page_start"] == 1
    assert db.list_llm_calls()[-1]["branch"] == "retrieved"
    assert [call["stop_reason"] for call in db.list_llm_calls()] == ["end_turn", "end_turn"]


def test_anthropic_refusal_is_charged_and_cache_effort_is_distinct(tmp_path):
    db = Database(tmp_path)
    db.initialize()
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path,
        app_port=8765,
        default_ingest_model="claude-haiku-5-5",
        default_chat_model="claude-haiku-5-5",
        max_spend_usd=Decimal("1"),
        env_values={"ANTHROPIC_API_KEY": "synthetic-test-key"},
    )
    provider = LLMProvider(db, {"claude-haiku-5-5": MODELS["claude-haiku-5-5"]}, settings=settings)

    async def refusal(**_kwargs):
        return NS(
            stop_reason="refusal",
            content=[],
            usage=NS(
                input_tokens=100, cache_read_input_tokens=0, cache_creation_input_tokens=0, output_tokens=10
            ),
        )

    provider._client = lambda _model: NS(messages=NS(create=refusal))
    from app.providers import ProviderError
    import pytest

    with pytest.raises(ProviderError, match="refused"):
        asyncio.run(
            provider.complete("claude-haiku-5-5", "chat_router", [{"role": "user", "content": "classify"}])
        )
    logged = db.list_llm_calls()
    assert len(logged) == 1 and logged[0]["status"] == "refusal"
    assert db.spent_usd() > 0
    source = book_document([{"page": 1, "markdown": "Alpha.", "included": True}])
    assert source is not None
    messages = [
        {"role": "system", "content": "Base"},
        {"role": "system", "content": "Summary one"},
        {"role": "user", "content": "Question"},
    ]
    first = provider._book_cache_key("claude-haiku-5-5", messages, source.document, "chat_answer")
    other_summary = [{**messages[0]}, {"role": "system", "content": "Summary two"}, messages[2]]
    assert (
        provider._book_cache_key("claude-haiku-5-5", other_summary, source.document, "chat_answer") == first
    )
    assert provider._book_cache_key("claude-haiku-5-5", messages, source.document, "chat_deep") != first


def test_haiku_max_tokens_router_and_json_are_retryable_errors(tmp_path):
    db, _, _ = make_claude_service(tmp_path)
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path,
        app_port=8765,
        default_ingest_model="claude-haiku-5-5",
        default_chat_model="claude-haiku-5-5",
        max_spend_usd=Decimal("2"),
        env_values={"ANTHROPIC_API_KEY": "synthetic-test-key"},
    )
    provider = LLMProvider(db, {"claude-haiku-5-5": MODELS["claude-haiku-5-5"]}, settings=settings)
    requests = []

    async def truncated(_model, task, _messages, **kwargs):
        requests.append((task, kwargs["max_output_tokens"]))
        return FakeReply("partial JSON", Usage(60, 0, 40), stop_reason="max_tokens")

    provider._request_once = truncated
    service = ChatService(db, provider, embedder=Embedder())
    with pytest.raises(OutputTruncated, match="Retry"):
        asyncio.run(service.route("book-a", "Explain Alpha's method", "claude-haiku-5-5", 1))
    with pytest.raises(OutputTruncated, match="Retry"):
        asyncio.run(
            provider.complete(
                "claude-haiku-5-5",
                "ingest_chapter",
                [{"role": "user", "content": "Summarize"}],
                response_model=NS(model_validate_json=lambda text: json.loads(text)),
                max_output_tokens=2400,
            )
        )
    assert requests == [("chat_router", 2048), ("ingest_chapter", 8192)]
    calls = db.list_llm_calls()
    assert [row["stop_reason"] for row in calls] == ["max_tokens", "max_tokens"]
    assert [row["status"] for row in calls] == ["max_tokens", "max_tokens"]
    assert db.spent_usd() > 0


def test_haiku_max_tokens_stream_keeps_partial_chat_interrupted(tmp_path):
    db, _, _ = make_claude_service(tmp_path)
    db.put_setting("app_language", "en")
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path,
        app_port=8765,
        default_ingest_model="claude-haiku-5-5",
        default_chat_model="claude-haiku-5-5",
        max_spend_usd=Decimal("2"),
        env_values={"ANTHROPIC_API_KEY": "synthetic-test-key", "CHAT_MAX_OUTPUT_TOKENS": "1500"},
    )
    provider = LLMProvider(db, {"claude-haiku-5-5": MODELS["claude-haiku-5-5"]}, settings=settings)
    limits = []

    async def create(**kwargs):
        limits.append(kwargs["max_tokens"])

        async def events():
            yield NS(
                type="message_start",
                message=NS(
                    usage=NS(
                        input_tokens=40,
                        cache_read_input_tokens=0,
                        cache_creation_input_tokens=0,
                        output_tokens=0,
                    )
                ),
            )
            yield NS(type="content_block_delta", delta=NS(type="text_delta", text="Partial answer"))
            yield NS(type="message_delta", delta=NS(stop_reason="max_tokens"), usage=NS(output_tokens=4096))

        return events()

    provider._client = lambda _model: NS(messages=NS(create=create))
    app = create_app(settings=settings, db=db, provider=provider, models=provider.models, embedder=Embedder())
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        response = client.post(
            "/api/books/book-a/chat", json={"text": "In this chapter, explain Alpha", "page": 1}
        )
        assert response.status_code == 200
        assert "event: error" in response.text and "event: done" not in response.text
        answer = client.get("/api/books/book-a/messages").json()[-1]
    assert answer["content"] == "Partial answer"
    assert answer["status"] == "interrupted"
    assert limits == [4096]
    call = db.list_llm_calls()[-1]
    assert call["stop_reason"] == "max_tokens" and call["status"] == "interrupted"
    assert db.spent_usd() > 0


def test_book_cache_estimate_waits_for_reported_cache_tokens(tmp_path, monkeypatch):
    db = Database(tmp_path)
    db.initialize()
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path,
        app_port=8765,
        default_ingest_model="claude-haiku-5-5",
        default_chat_model="claude-haiku-5-5",
        max_spend_usd=Decimal("1"),
        env_values={"ANTHROPIC_API_KEY": "synthetic-test-key"},
    )
    provider = LLMProvider(db, {"claude-haiku-5-5": MODELS["claude-haiku-5-5"]}, settings=settings)
    source = book_document([{"page": 1, "markdown": "Alpha sentence.", "included": True}])
    assert source is not None
    messages = [
        {"role": "system", "content": "Answer from the document"},
        {"role": "user", "content": "What is Alpha?"},
    ]
    written = 0

    async def create(**_kwargs):
        async def events():
            yield NS(
                type="message_start",
                message=NS(
                    usage=NS(
                        input_tokens=100,
                        cache_read_input_tokens=0,
                        cache_creation_input_tokens=written,
                        output_tokens=0,
                    )
                ),
            )
            yield NS(type="content_block_delta", delta=NS(type="text_delta", text="Alpha"))
            yield NS(
                type="message_delta",
                delta=NS(stop_reason="end_turn"),
                usage=NS(
                    input_tokens=0, cache_read_input_tokens=0, cache_creation_input_tokens=0, output_tokens=5
                ),
            )

        return events()

    provider._client = lambda _model: NS(messages=NS(create=create))

    def estimate():
        return provider.book_cost_estimate("claude-haiku-5-5", messages, source.document, 150, 20)[1]

    with monkeypatch.context() as patch:
        patch.setattr("app.provider_core.time.monotonic", lambda: 100.0)
        assert estimate() == "first"
    assert estimate() == "first"

    async def run():
        return [
            delta
            async for delta in provider.stream(
                "claude-haiku-5-5", "chat_answer", messages, document=source.document, branch="book"
            )
        ]

    assert asyncio.run(run()) == ["Alpha"]
    assert estimate() == "first"
    written = 50
    assert asyncio.run(run()) == ["Alpha"]
    assert estimate() == "cached"
