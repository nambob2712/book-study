from __future__ import annotations

import asyncio
import json

from app.chat import ChatService, UNSUPPORTED_ANSWER, format_recent_turns
from app.config import ModelConfig
from app.db import Database
from app.providers import FakeProvider, LLMProvider


class DummyEmbedder:
    def embed(self, texts):
        for text in texts:
            lowered = text.casefold()
            yield [1.0 if "alpha" in lowered else 0.2, 1.0 if "beta" in lowered else 0.2]


def make_service(tmp_path, responses=None):
    database = Database(tmp_path)
    database.initialize()
    database.put_setting("app_language", "en")
    database.upsert_book("book-a", "Book A", 5, "1-5", chat_model="fake")
    database.replace_pages(
        "book-a",
        [
            {"page": 1, "markdown": "Alpha text on page one.", "included": True},
            {"page": 2, "markdown": "EXCLUDED SECRET TEXT", "included": False},
            {"page": 3, "markdown": "Alpha continuation.", "included": True},
            {"page": 4, "markdown": "Beta chapter text.", "included": True},
            {"page": 5, "markdown": "Beta ending.", "included": True},
        ],
    )
    database.replace_chapters(
        "book-a",
        [
            {
                "idx": 1,
                "title": "Alpha",
                "page_start": 1,
                "page_end": 3,
                "summary_json": json.dumps(
                    {
                        "summary": {"text": "Alpha idea [p.1]", "citations": [{"page": 1, "verified": True}]},
                        "key_points": [
                            {
                                "text": "Invalid secret idea [p.2]",
                                "citations": [{"page": 2, "verified": False}],
                            },
                        ],
                    }
                ),
            },
            {
                "idx": 2,
                "title": "Beta",
                "page_start": 4,
                "page_end": 5,
                "summary_json": json.dumps(
                    {
                        "summary": {"text": "Beta idea [p.4]", "citations": [{"page": 4, "verified": True}]},
                        "key_points": [],
                    }
                ),
            },
        ],
    )
    database.replace_chunks(
        "book-a",
        [
            {"chapter_idx": 1, "page_start": 1, "page_end": 1, "text": "[p.1] Alpha chunk."},
            {"chapter_idx": 1, "page_start": 2, "page_end": 2, "text": "[p.2] EXCLUDED SECRET TEXT"},
            {"chapter_idx": 2, "page_start": 4, "page_end": 4, "text": "[p.4] Beta chunk."},
        ],
    )
    database.update_book(
        "book-a",
        overview_json=json.dumps(
            {
                "topic": {
                    "text": "The Alpha and Beta book [p.1]",
                    "citations": [{"page": 1, "verified": True}],
                },
                "central_problem": {"text": "Bad page [p.2]", "citations": [{"page": 2, "verified": False}]},
            }
        ),
    )
    fake = FakeProvider(responses)
    provider = LLMProvider(database, {"fake": ModelConfig("fake", "fake", json_mode=True)}, fake=fake)
    return database, ChatService(database, provider, embedder=DummyEmbedder()), fake


def test_selection_then_rules_then_classifier(tmp_path):
    _db, service, fake = make_service(tmp_path, {"chat_router": '{"scope":"chapter","chapter_idx":2}'})

    async def run():
        selected = await service.route("book-a", "overall chapter 2", "fake", 1, selection="Alpha")
        chapter = await service.route("book-a", "summarize this chapter", "fake", 4)
        explicit = await service.route("book-a", "overall chapter 1", "fake", 4)
        book = await service.route("book-a", "the book", "fake", 1)
        classified = await service.route("book-a", "What is Beta?", "fake", 4)
        return selected, chapter, explicit, book, classified

    selected, chapter, explicit, book, classified = asyncio.run(run())
    assert (selected.scope, selected.source) == ("selection", "selection")
    assert (chapter.scope, chapter.chapter_idx) == ("chapter", 2)
    assert (explicit.scope, explicit.chapter_idx) == ("chapter", 1)
    assert book.scope == "book"
    assert (classified.scope, classified.chapter_idx, classified.source) == ("chapter", 2, "classifier")
    assert len(fake.calls) == 1


def test_classifier_failure_falls_back_to_book(tmp_path):
    _db, service, fake = make_service(
        tmp_path, {"chat_router": "bad JSON", "chat_router:json_repair": "still bad"}
    )
    route = asyncio.run(service.route("book-a", "What matters?", "fake", 1))
    assert (route.scope, route.source) == ("book", "fallback")
    assert len(fake.calls) == 2


def test_context_uses_only_included_pages_and_citations_keep_invalid(tmp_path):
    database, service, _fake = make_service(tmp_path)
    current = database.add_message("book-a", "user", "Summarize this chapter")
    prepared = asyncio.run(
        service.prepare(
            "book-a",
            "Summarize this chapter",
            "fake",
            1,
            exclude_message_id=current["id"],
        )
    )
    assert prepared.scope == "chapter"
    assert prepared.allowed_pages == frozenset({1})
    assert "Alpha idea" in prepared.context
    assert "EXCLUDED SECRET" not in prepared.context
    assert "Invalid secret idea" not in prepared.context
    assert all("EXCLUDED SECRET" not in message["content"] for message in prepared.messages)
    citations = service.citations_for_answer("Grounded [p.1], invalid [p.2], absent [p.99].", prepared)
    assert citations == [
        {"page": 1, "verified": True},
        {"page": 2, "verified": False},
        {"page": 99, "verified": False},
    ]


def test_selection_neighbor_filter_and_no_context_fallback(tmp_path):
    _db, service, _fake = make_service(tmp_path)

    async def run():
        selected = await service.prepare(
            "book-a",
            "Explain this",
            "fake",
            1,
            selection="Alpha text [p.4]",
            selection_page=1,
        )
        excluded = await service.prepare(
            "book-a",
            "Explain this",
            "fake",
            2,
            selection="EXCLUDED SECRET",
            selection_page=2,
        )
        neighboring = await service.prepare(
            "book-a",
            "Explain Beta",
            "fake",
            4,
            selection="Beta chapter text",
            selection_page=4,
        )
        return selected, excluded, neighboring

    selected, excluded, neighboring = asyncio.run(run())
    assert selected.scope == "selection"
    assert selected.allowed_pages == frozenset({1})
    assert "Selected text" not in selected.context
    assert service.citations_for_answer("Unsent page [p.4]", selected) == [{"page": 4, "verified": False}]
    assert "EXCLUDED SECRET" not in selected.context
    assert excluded.unsupported is True
    assert excluded.messages == ()
    assert neighboring.allowed_pages == frozenset({3, 4, 5})
    assert UNSUPPORTED_ANSWER == "The book does not appear to cover this question."


def test_book_scope_sends_overview_and_chapter_summaries_without_exclusions(tmp_path):
    database, service, _fake = make_service(tmp_path)
    prepared = asyncio.run(service.prepare("book-a", "overall", "fake", 1))
    assert prepared.scope == "book"
    assert "Book overview" in prepared.context
    assert "Chapter 1: Alpha" in prepared.context
    assert "Chapter 2: Beta" in prepared.context
    assert "Bad page" not in prepared.context
    assert "EXCLUDED SECRET" not in prepared.context
    assert 2 not in prepared.allowed_pages

    database.update_book("book-a", overview_json=None)
    database.update_chapter("book-a", 1, summary_json=None)
    database.update_chapter("book-a", 2, summary_json=None)
    database.replace_chunks("book-a", [])
    unsupported = asyncio.run(service.prepare("book-a", "overall", "fake", 1))
    assert unsupported.unsupported is True


def test_last_six_turns_excludes_current_and_partial():
    history = []
    for number in range(8):
        history.extend(
            [
                {"id": number * 2 + 1, "role": "user", "content": f"Question {number}", "status": "complete"},
                {
                    "id": number * 2 + 2,
                    "role": "assistant",
                    "content": f"Answer {number}",
                    "status": "complete",
                },
            ]
        )
    history.append({"id": 17, "role": "assistant", "content": "partial", "status": "streaming"})
    history.append({"id": 18, "role": "user", "content": "current", "status": "complete"})
    turns = format_recent_turns(history, exclude_message_id=18)
    assert len(turns) == 12
    assert turns[0]["content"] == "Question 2"
    assert turns[-1]["content"] == "Answer 7"


def test_page_revision_keeps_old_chat_visible_but_out_of_new_context(tmp_path):
    database, service, _fake = make_service(tmp_path)
    database.add_message("book-a", "user", "Tell me the secret on page 2", source_page=2)
    database.add_message(
        "book-a", "assistant", "EXCLUDED SECRET TEXT [p.2]", citations=[{"page": 2, "verified": True}]
    )
    database.update_book("book-a", page_revision=1)
    current = database.add_message("book-a", "user", "Summarize this chapter", source_page=1)
    prepared = asyncio.run(
        service.prepare(
            "book-a",
            "Summarize this chapter",
            "fake",
            1,
            exclude_message_id=current["id"],
        )
    )
    assert len(database.list_messages("book-a")) == 3
    assert "EXCLUDED SECRET TEXT" not in str(prepared.messages)
    assert "Tell me the secret" not in str(prepared.messages)
    assert prepared.allowed_pages == frozenset({1})


def test_explicit_chapter_number_uses_pdf_heading_not_database_position(tmp_path):
    database, service, _fake = make_service(tmp_path)
    database.replace_pages(
        "book-a",
        [
            {"page": 1, "markdown": "Preface", "included": True},
            {"page": 2, "markdown": "## Chapter 1\nFirst real chapter", "included": True},
            {"page": 3, "markdown": "Continuation", "included": True},
            {"page": 4, "markdown": "## Chapter 2\nSecond real chapter", "included": True},
            {"page": 5, "markdown": "Continuation", "included": True},
        ],
    )
    database.replace_chapters(
        "book-a",
        [
            {"idx": 1, "title": "Preface", "page_start": 1, "page_end": 1},
            {"idx": 2, "title": "First real chapter", "page_start": 2, "page_end": 3},
            {"idx": 3, "title": "Second real chapter", "page_start": 4, "page_end": 5},
        ],
    )
    route = asyncio.run(service.route("book-a", "Summarize chapter 1", "fake", 4))
    assert (route.scope, route.chapter_idx) == ("chapter", 2)


def test_numbered_title_precedes_database_index_fallback(tmp_path):
    database, service, _fake = make_service(tmp_path)
    database.replace_chapters(
        "book-a",
        [
            {"idx": 1, "title": "Preface", "page_start": 1, "page_end": 1},
            {"idx": 2, "title": "1. Getting Started", "page_start": 3, "page_end": 3},
            {"idx": 3, "title": "2. Next Steps", "page_start": 4, "page_end": 5},
        ],
    )
    route = asyncio.run(service.route("book-a", "Summarize chapter 1", "fake", 4))
    assert (route.scope, route.chapter_idx, route.source) == ("chapter", 2, "rule")


def test_router_timeout_uses_luna_and_falls_back_to_book(tmp_path):
    _database, service, _fake = make_service(tmp_path)

    class TimedOutRouter:
        models = {"gpt-6-luna": object()}

        def __init__(self):
            self.call = None

        async def complete(self, model_id, task, messages, **kwargs):
            self.call = (model_id, task, kwargs["max_output_tokens"])
            raise TimeoutError("router timed out")

    router = TimedOutRouter()
    service.provider = router
    route = asyncio.run(service.route("book-a", "What matters here?", "fake", 1))
    assert router.call == ("gpt-6-luna", "chat_router", 64)
    assert (route.scope, route.source) == ("book", "fallback")
    router.settings = type(
        "HighRouterSettings",
        (),
        {
            "reasoning_effort_for": lambda self, task: "high",
        },
    )()
    route = asyncio.run(service.route("book-a", "What matters here?", "fake", 1))
    assert router.call == ("gpt-6-luna", "chat_router", 512)
    assert (route.scope, route.source) == ("book", "fallback")


def test_prompt_orders_stable_book_sources_before_notes_history_and_question(tmp_path):
    database, service, _fake = make_service(tmp_path)
    database.add_annotation("book-a", 1, "note", "yellow", note_body="Personal Alpha reminder")
    database.add_message("book-a", "user", "Earlier question")
    database.add_message("book-a", "assistant", "Earlier answer [p.1]")

    async def prepare_both():
        return (
            await service.prepare("book-a", "overall Alpha", "fake", 1),
            await service.prepare("book-a", "overall Beta", "fake", 1),
        )

    alpha, beta = asyncio.run(prepare_both())
    assert alpha.messages[:3] == beta.messages[:3]
    assert [item["role"] for item in alpha.messages] == [
        "system",
        "system",
        "system",
        "system",
        "system",
        "user",
        "assistant",
        "user",
    ]
    headings = [item["content"].splitlines()[0] for item in alpha.messages[:5]]
    assert headings[1].startswith("BOOK OVERVIEW")
    assert headings[2].startswith("CHAPTER SUMMARIES")
    assert headings[3].startswith("BOOK EXCERPTS")
    assert headings[4].startswith("USER NOTES")
    assert "Personal Alpha reminder" in alpha.messages[4]["content"]
    assert alpha.messages[-1]["content"].endswith("overall Alpha")
    assert beta.messages[-1]["content"].endswith("overall Beta")


def test_saved_answer_note_is_skipped_for_other_scope_or_page_revision(tmp_path):
    database, service, _fake = make_service(tmp_path)
    assistant = database.add_message(
        "book-a",
        "assistant",
        "Alpha and Beta combined [p.1] [p.4]",
        citations=[{"page": 1, "verified": True}, {"page": 4, "verified": True}],
    )
    database.add_annotation(
        "book-a",
        1,
        "note",
        "yellow",
        note_body="Saved answer includes Beta evidence",
        source="chat_answer",
        message_id=assistant["id"],
    )
    chapter = asyncio.run(service.prepare("book-a", "this chapter", "fake", 1))
    assert chapter.allowed_pages == frozenset({1})
    assert "Saved answer includes Beta" not in chapter.context
    whole_book = asyncio.run(service.prepare("book-a", "overall", "fake", 1))
    assert {1, 4}.issubset(whole_book.allowed_pages)
    assert "Saved answer includes Beta" in whole_book.context

    database.update_book("book-a", page_revision=1)
    database.replace_pages(
        "book-a",
        [
            {"page": 1, "markdown": "Alpha text on page one.", "included": True},
            {"page": 2, "markdown": "EXCLUDED SECRET TEXT", "included": False},
            {"page": 3, "markdown": "Alpha continuation.", "included": True},
            {"page": 4, "markdown": "Beta chapter text.", "included": False},
            {"page": 5, "markdown": "Beta ending.", "included": True},
        ],
    )
    after_range_change = asyncio.run(service.prepare("book-a", "overall", "fake", 1))
    assert "Saved answer includes Beta" not in after_range_change.context
    assert 4 not in after_range_change.allowed_pages
    assert len(database.list_annotations("book-a")) == 1
