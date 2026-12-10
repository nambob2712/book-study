"""Offline contract tests for the chapter comprehension-check demo."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from decimal import Decimal
import json
import sqlite3
from types import SimpleNamespace

import pytest

from app import db as db_module
from app.citations import book_document
from app.config import ModelConfig
from app.db import Database
from app.model_catalog import MODELS
from app.providers import FakeProvider, FakeReply, LLMProvider, SpendCapExceeded, Usage, calculate_cost
from app.quiz import (
    _chapter_source,
    _generation_messages,
    _possible_generation_calls,
    _support_messages,
    choose_supported_citation,
    generate_quiz,
    generation_estimate,
    grade_answer,
    grade_quiz_response,
    parse_question,
    quiz_ui,
)


SOURCE = "A loop repeats instructions while its condition is true."
EXPLAIN_SOURCE = "The condition is checked before each repetition."
APPLY_SOURCE = "If the condition becomes false, the loop stops."
CHAPTER_TEXT = "\n\n".join((SOURCE, EXPLAIN_SOURCE, APPLY_SOURCE))
EXCLUDED = "The excluded page says a secret word is zephyr."
OTHER_CHAPTER = "A function returns a value to its caller."


@pytest.fixture
def database(tmp_path):
    db = Database(tmp_path / "data")
    db.initialize()
    for book_id in ("book-a", "book-b"):
        db.upsert_book(book_id, book_id, 3, "1-3")
        db.replace_pages(
            book_id,
            [
                {"page": 1, "markdown": CHAPTER_TEXT, "included": True},
                {"page": 2, "markdown": EXCLUDED, "included": False},
                {"page": 3, "markdown": OTHER_CHAPTER, "included": True},
            ],
        )
        db.replace_chapters(
            book_id,
            [
                {"idx": 1, "title": "Loops", "page_start": 1, "page_end": 2},
                {"idx": 2, "title": "Functions", "page_start": 3, "page_end": 3},
            ],
        )
    return db


def provider_for(db: Database, responses=None):
    fake = FakeProvider(responses)
    models = {
        model_id: ModelConfig(model_id, "fake", json_mode=True)
        for model_id in ("claude-sonnet-5-5", "claude-haiku-5-5")
    }
    return LLMProvider(db, models, fake=fake), fake


def draft(level: str) -> str:
    passage = {"recall": SOURCE, "explain": EXPLAIN_SOURCE, "apply": APPLY_SOURCE}[level]
    return json.dumps(
        {
            "question": f"What does the loop demonstrate in this {level} case?",
            "model_answer": passage,
            "rubric": "Credit the repeated instructions and true condition.",
        }
    )


def cited_reply(level: str, *, citation=True) -> FakeReply:
    passage = {"recall": SOURCE, "explain": EXPLAIN_SOURCE, "apply": APPLY_SOURCE}[level]
    start = CHAPTER_TEXT.index(passage)
    citations = (
        (
            {
                "type": "char_location",
                "document_index": 0,
                "start_char_index": start,
                "end_char_index": start + len(passage),
                "cited_text": passage,
            },
        )
        if citation
        else ()
    )
    return FakeReply(draft(level), citations=citations)


def generation_responses(*, support=None):
    responses = {f"quiz_generate:{level}": cited_reply(level) for level in ("recall", "explain", "apply")}
    responses["quiz_support"] = support or '{"supported":true}'
    return responses


def run(awaitable):
    return asyncio.run(awaitable)


def test_sonnet_catalog_and_cache_rates_match_verified_pricing():
    model = MODELS["claude-sonnet-5-5"]
    assert model.provider == "anthropic" and model.allow_ingest is False
    assert calculate_cost(model, Usage(tokens_in=1_000_000)) == 2
    assert calculate_cost(model, Usage(tokens_in=1_000_000, tokens_cache_write=1_000_000)) == 2.5
    assert (
        calculate_cost(model, Usage(tokens_in=1_000_000, tokens_cache_write=1_000_000), cache_ttl="1h") == 4
    )
    assert calculate_cost(model, Usage(tokens_in=1_000_000, tokens_cached=1_000_000)) == Decimal("0.10")
    assert calculate_cost(model, Usage(tokens_out=1_000_000)) == 10


@pytest.mark.parametrize(
    "payload",
    [
        "not JSON",
        json.dumps({"question": "Short", "model_answer": "A loop", "rubric": "Credit repetition."}),
        json.dumps({"question": "What does the loop do?", "model_answer": "Repeats", "rubric": "Brief"}),
        json.dumps({"question": "What does the loop do?", "model_answer": "It repeats instructions."}),
    ],
)
def test_question_parser_rejects_malformed_or_incomplete_candidates(payload):
    assert parse_question(payload) is None


def test_question_parser_accepts_json_fence_and_preserves_fields():
    candidate = parse_question(f"```json\n{draft('recall')}\n```")
    assert candidate is not None
    assert candidate.question.startswith("What does the loop")
    assert candidate.model_answer == SOURCE
    assert candidate.rubric == "Credit the repeated instructions and true condition."


def test_chapter_source_and_citation_restrict_to_included_chapter_pages(database):
    _, source, allowed = _chapter_source(database, "book-a", 1)
    assert allowed == {1}
    assert source.document["source"]["data"] == CHAPTER_TEXT
    assert EXCLUDED not in source.document["source"]["data"]
    assert OTHER_CHAPTER not in source.document["source"]["data"]

    whole = book_document(
        [
            {"page": 1, "markdown": SOURCE, "included": True},
            {"page": 3, "markdown": OTHER_CHAPTER, "included": True},
        ],
        cache=False,
    )
    assert whole is not None
    second_page_start = len(SOURCE) + 2
    other_chapter_citation = {
        "type": "char_location",
        "document_index": 0,
        "start_char_index": second_page_start,
        "end_char_index": second_page_start + len(OTHER_CHAPTER),
        "cited_text": OTHER_CHAPTER,
    }
    assert choose_supported_citation((other_chapter_citation,), whole, {1}) is None
    assert choose_supported_citation((other_chapter_citation,), whole, {1, 3})["pages"] == [3]
    assert (
        choose_supported_citation(
            (
                {
                    "type": "char_location",
                    "document_index": 0,
                    "start_char_index": 0,
                    "end_char_index": len(SOURCE),
                    "cited_text": "A fabricated quote",
                },
            ),
            whole,
            {1},
        )
        is None
    )


def test_generation_drops_uncited_and_semantically_unsupported_candidates(database):
    responses = generation_responses(
        support=lambda **kwargs: json.dumps(
            {"supported": "apply" not in json.loads(kwargs["messages"][-1]["content"])["question"]}
        ),
    )
    responses["quiz_generate:explain"] = cited_reply("explain", citation=False)
    provider, fake = provider_for(database, responses)
    result = run(generate_quiz(database, provider, "book-a", 1, "en", regenerate=False))

    assert [question["level"] for question in result["questions"]] == ["recall"]
    assert result["dropped_count"] == 2
    assert result["questions"][0]["citation"]["cited_text"] == SOURCE
    assert [call["task"] for call in fake.calls].count("quiz_support") == 2
    assert {call["model_id"] for call in fake.calls if call["task"].startswith("quiz_generate:")} == {
        "claude-sonnet-5-5"
    }


def test_generation_drops_bad_question_and_mismatched_citation(database):
    responses = generation_responses()
    responses["quiz_generate:recall"] = FakeReply("not JSON", citations=cited_reply("recall").citations)
    responses["quiz_generate:explain"] = FakeReply(
        draft("explain"),
        citations=(
            {
                "type": "char_location",
                "document_index": 0,
                "start_char_index": 0,
                "end_char_index": len(SOURCE),
                "cited_text": EXCLUDED,
            },
        ),
    )
    provider, fake = provider_for(database, responses)
    result = run(generate_quiz(database, provider, "book-a", 1, "en", regenerate=False))
    assert [question["level"] for question in result["questions"]] == ["apply"]
    assert result["dropped_count"] == 2
    assert [call["task"] for call in fake.calls].count("quiz_support") == 1


def test_overlapping_candidate_is_retried_with_earlier_question_and_passage(database):
    responses = generation_responses()
    attempts = 0

    def explain(**_kwargs):
        nonlocal attempts
        attempts += 1
        return cited_reply("recall") if attempts == 1 else cited_reply("explain")

    responses["quiz_generate:explain"] = explain
    provider, fake = provider_for(database, responses)
    result = run(generate_quiz(database, provider, "book-a", 1, "en", regenerate=False))

    assert [question["level"] for question in result["questions"]] == ["recall", "explain", "apply"]
    assert result["dropped_count"] == 0
    calls = [call for call in fake.calls if call["task"].startswith("quiz_generate:")]
    assert [call["task"] for call in calls] == [
        "quiz_generate:recall",
        "quiz_generate:explain",
        "quiz_generate:explain",
        "quiz_generate:apply",
    ]
    assert "What does the loop demonstrate in this recall case?" in calls[1]["messages"][-1]["content"]
    assert SOURCE in calls[1]["messages"][-1]["content"]
    assert "overlapping" in calls[2]["messages"][-1]["content"]
    assert SOURCE in calls[2]["messages"][-1]["content"]
    assert EXPLAIN_SOURCE in calls[3]["messages"][-1]["content"]
    assert [call["task"] for call in fake.calls].count("quiz_support") == 3


def test_second_overlap_is_dropped_once_and_nonoverlapping_same_page_is_kept(database):
    responses = generation_responses()
    responses["quiz_generate:explain"] = cited_reply("recall")
    provider, fake = provider_for(database, responses)
    result = run(generate_quiz(database, provider, "book-a", 1, "en", regenerate=False))

    assert [question["level"] for question in result["questions"]] == ["recall", "apply"]
    assert result["dropped_count"] == 1
    assert all(question["citation"]["pages"] == [1] for question in result["questions"])
    assert [call["task"] for call in fake.calls].count("quiz_generate:explain") == 2
    assert [call["task"] for call in fake.calls].count("quiz_support") == 2


def test_distinct_passages_on_the_same_page_need_no_retry(database):
    provider, fake = provider_for(database, generation_responses())
    result = run(generate_quiz(database, provider, "book-a", 1, "en", regenerate=False))
    assert len(result["questions"]) == 3 and result["dropped_count"] == 0
    assert {tuple(question["citation"]["pages"]) for question in result["questions"]} == {(1,)}
    assert sum(call["task"].startswith("quiz_generate:") for call in fake.calls) == 3


@pytest.mark.parametrize("long_chapter", [False, True])
def test_generation_reuses_one_citable_document_and_only_caches_eligible_chapters(
    database, monkeypatch, long_chapter
):
    if long_chapter:
        database.replace_pages(
            "book-a",
            [
                {"page": 1, "markdown": CHAPTER_TEXT * 80, "included": True},
                {"page": 2, "markdown": EXCLUDED, "included": False},
                {"page": 3, "markdown": OTHER_CHAPTER, "included": True},
            ],
        )
    provider, _ = provider_for(database, generation_responses())
    original = provider.complete_cited
    documents = []

    async def captured(*args, **kwargs):
        documents.append(json.loads(json.dumps(args[3])))
        return await original(*args, **kwargs)

    monkeypatch.setattr(provider, "complete_cited", captured)
    result = run(generate_quiz(database, provider, "book-a", 1, "en", regenerate=False))
    assert len(result["questions"]) == 3
    assert all(question["citation"]["verified"] for question in result["questions"])
    assert len(documents) == 3 and documents[0] == documents[1] == documents[2]
    assert documents[0]["source"]["data"] == CHAPTER_TEXT * (80 if long_chapter else 1)
    assert documents[0].get("cache_control") == ({"type": "ephemeral", "ttl": "5m"} if long_chapter else None)


def test_generation_uses_only_tokens_before_cache_breakpoint_for_eligibility(database, monkeypatch):
    provider, _ = provider_for(database, generation_responses())
    original = provider.complete_cited
    documents = []
    counted_requests = []

    async def counted(_model, messages, document):
        counted_requests.append((messages, document))
        return 511

    async def captured(*args, **kwargs):
        documents.append(args[3])
        return await original(*args, **kwargs)

    monkeypatch.setattr(provider, "count_tokens", counted)
    monkeypatch.setattr(provider, "complete_cited", captured)
    book, source, _ = _chapter_source(database, "book-a", 1)
    run(generate_quiz(database, provider, "book-a", 1, "en", regenerate=False))
    assert len(counted_requests) == 1
    messages, document = counted_requests[0]
    assert messages == [
        _generation_messages("recall", "en", book["chapter_title"])[0],
        {"role": "user", "content": [source.document]},
    ]
    assert document == {}
    assert len(documents) == 3
    assert all("cache_control" not in item for item in documents)


def test_malformed_support_checks_fail_closed_and_persist_dropped_count(database):
    responses = generation_responses(support="not JSON")
    responses["quiz_support:json_repair"] = "still not JSON"
    provider, fake = provider_for(database, responses)
    result = run(generate_quiz(database, provider, "book-a", 1, "en", regenerate=False))
    assert result["questions"] == [] and result["dropped_count"] == 3
    assert database.latest_quiz_generation("book-a", 1)["id"] == result["id"]
    before = len(fake.calls)
    run(generate_quiz(database, provider, "book-a", 1, "en", regenerate=False))
    assert len(fake.calls) == before


def test_generation_preflights_possible_calls_before_first_paid_candidate(database, monkeypatch):
    provider = LLMProvider(
        database,
        {model_id: MODELS[model_id] for model_id in ("claude-sonnet-5-5", "claude-haiku-5-5")},
        max_spend_usd=Decimal("0.00001"),
    )

    async def unexpected(*args, **kwargs):
        pytest.fail("A paid candidate started before the batch budget was admitted")

    monkeypatch.setattr(provider, "complete_cited", unexpected)
    with pytest.raises(SpendCapExceeded):
        run(generate_quiz(database, provider, "book-a", 1, "en", regenerate=False))
    assert database.latest_quiz_generation("book-a", 1) is None
    assert database.list_llm_calls() == []


def test_estimate_and_spend_admission_include_possible_overlap_retries(database, monkeypatch):
    models = {model_id: MODELS[model_id] for model_id in ("claude-sonnet-5-5", "claude-haiku-5-5")}
    provider = LLMProvider(database, models)

    async def counted(*_args):
        return 100

    monkeypatch.setattr(provider, "count_tokens", counted)
    estimate = run(generation_estimate(database, provider, "book-a", 1, "en"))
    assert estimate["prompt_tokens"] == 300  # Three usual generation calls, without retries.

    book, source, _ = _chapter_source(database, "book-a", 1)
    possible = _possible_generation_calls("en", book["chapter_title"], "\x00")
    generation_bounds = [
        provider.reservation_bound(
            "claude-sonnet-5-5",
            f"quiz_generate:{level}",
            messages,
            max_output_tokens=700,
            document=source.document,
            prompt_tokens_estimate=len(
                json.dumps([messages, source.document], ensure_ascii=False).encode("utf-8")
            ),
        )
        for level, messages in possible
    ]
    base_generation_bound = sum((generation_bounds[index] for index in (0, 1, 3)), Decimal(0))
    full_generation_bound = sum(generation_bounds, Decimal(0))
    source_length = len(source.document["source"]["data"])
    support_bound = provider.reservation_bound(
        "claude-haiku-5-5",
        "quiz_support",
        _support_messages("\x00" * 1000, "\x00" * 3000, "\x00" * 1200, "\x00" * source_length),
        max_output_tokens=100,
    )
    plain_support_bound = provider.reservation_bound(
        "claude-haiku-5-5",
        "quiz_support",
        _support_messages("Q" * 1000, "A" * 3000, "R" * 1200, source.document["source"]["data"]),
        max_output_tokens=100,
    )
    assert support_bound > plain_support_bound
    old_estimate = sum(
        (
            provider.book_cost_estimate(
                "claude-sonnet-5-5",
                _generation_messages(level, "en", book["chapter_title"]),
                source.document,
                100,
                700,
                task=f"quiz_generate:{level}",
            )[0]
            for level in ("recall", "explain", "apply")
        ),
        Decimal(0),
    )
    assert Decimal(str(estimate["estimated_cost_usd"])) < old_estimate
    assert Decimal(str(estimate["reservation_bound_usd"])) == (
        full_generation_bound + support_bound * 2 * provider.max_attempts * 3
    )

    for cap in (
        base_generation_bound + support_bound * 2 * provider.max_attempts * 3,
        full_generation_bound + plain_support_bound * 2 * provider.max_attempts * 3,
    ):
        provider.max_spend_usd = cap
        with pytest.raises(SpendCapExceeded):
            run(generate_quiz(database, provider, "book-a", 1, "en", regenerate=False))
    assert database.latest_quiz_generation("book-a", 1) is None
    assert database.list_llm_calls() == []


def test_typical_estimate_prices_one_cache_write_two_reads_and_support(database, monkeypatch):
    models = {model_id: MODELS[model_id] for model_id in ("claude-sonnet-5-5", "claude-haiku-5-5")}
    provider = LLMProvider(database, models)

    async def counted(_model, messages, document):
        return 9_000 if not document and isinstance(messages[-1]["content"], list) else 9_300

    monkeypatch.setattr(provider, "count_tokens", counted)
    result = run(generation_estimate(database, provider, "book-a", 1, "en"))
    support = _support_messages("Q" * 240, "A" * 450, "R" * 180, "P" * 500)
    support_tokens = max(1, len(json.dumps(support, ensure_ascii=False).encode("utf-8")) // 4)
    expected = (
        calculate_cost(models["claude-sonnet-5-5"], Usage(9_300, 0, 700, 0, 9_000))
        + 2 * calculate_cost(models["claude-sonnet-5-5"], Usage(9_300, 9_000, 700))
        + 3 * calculate_cost(models["claude-haiku-5-5"], Usage(support_tokens, 0, 100))
    )
    assert result["prompt_tokens"] == 27_900
    assert Decimal(str(result["estimated_cost_usd"])) == expected
    assert Decimal(str(result["reservation_bound_usd"])) > expected


def test_fake_provider_estimate_reports_no_spend_for_both_figures(database):
    models = {
        model_id: replace(MODELS[model_id], provider="fake")
        for model_id in ("claude-sonnet-5-5", "claude-haiku-5-5")
    }
    provider = LLMProvider(database, models, fake=FakeProvider())

    result = run(generation_estimate(database, provider, "book-a", 1, "en"))

    assert result["prompt_tokens"] > 0
    assert result["estimated_cost_usd"] == result["reservation_bound_usd"] == 0


def test_mocked_anthropic_ledger_records_every_generation_and_support_call(database, monkeypatch):
    models = {model_id: MODELS[model_id] for model_id in ("claude-sonnet-5-5", "claude-haiku-5-5")}
    provider = LLMProvider(database, models, max_spend_usd=Decimal("10"))
    replies = [cited_reply("recall"), cited_reply("recall"), cited_reply("explain"), cited_reply("apply")]
    cited_documents = []
    generation_started = False

    class Messages:
        async def count_tokens(self, **_kwargs):
            assert not generation_started
            return SimpleNamespace(input_tokens=900)

        async def create(self, **kwargs):
            nonlocal generation_started
            support = "format" in kwargs["output_config"]
            if not support:
                generation_started = True
                cited_documents.append(kwargs["messages"][0]["content"][0])
            reply = FakeReply('{"supported":true}') if support else replies.pop(0)
            block = SimpleNamespace(type="text", text=reply.text, citations=reply.citations or ())
            usage = SimpleNamespace(
                input_tokens=100 if support else 50,
                output_tokens=50,
                cache_read_input_tokens=900 if not support and len(cited_documents) > 1 else 0,
                cache_creation_input_tokens=900 if not support and len(cited_documents) == 1 else 0,
            )
            return SimpleNamespace(content=[block], usage=usage, stop_reason="end_turn")

    client = SimpleNamespace(messages=Messages())
    monkeypatch.setattr(provider, "_client", lambda _model: client)
    monkeypatch.setattr(provider, "_api_key", lambda _model: "synthetic-test-key")
    result = run(generate_quiz(database, provider, "book-a", 1, "en", regenerate=False))
    assert len(result["questions"]) == 3 and result["dropped_count"] == 0
    assert [row["task"] for row in database.list_llm_calls("book-a")] == [
        "quiz_generate:recall",
        "quiz_support",
        "quiz_generate:explain",
        "quiz_generate:explain",
        "quiz_support",
        "quiz_generate:apply",
        "quiz_support",
    ]
    assert all(row["status"] == "ok" for row in database.list_llm_calls("book-a"))
    assert len(cited_documents) == 4 and all(document == cited_documents[0] for document in cited_documents)
    assert cited_documents[0]["cache_control"] == {"type": "ephemeral", "ttl": "5m"}
    generation_rows = [
        row for row in database.list_llm_calls("book-a") if row["task"].startswith("quiz_generate:")
    ]
    assert [
        (row["tokens_in"], row["tokens_cache_write"], row["tokens_cached"]) for row in generation_rows
    ] == [(950, 900, 0), (950, 0, 900), (950, 0, 900), (950, 0, 900)]
    assert [Decimal(row["cost_usd"]) for row in generation_rows] == [
        calculate_cost(MODELS["claude-sonnet-5-5"], Usage(950, 0, 50, 0, 900)),
        *[calculate_cost(MODELS["claude-sonnet-5-5"], Usage(950, 900, 50))] * 3,
    ]
    assert database.spent_usd() > 0


def test_support_check_receives_rubric_and_drops_unsupported_criterion(database):
    responses = generation_responses()
    bad = json.loads(draft("recall"))
    bad["rubric"] = "Require an undocumented secret word as well."
    responses["quiz_generate:recall"] = FakeReply(json.dumps(bad), citations=cited_reply("recall").citations)

    def support(**kwargs):
        payload = json.loads(kwargs["messages"][-1]["content"])
        assert "rubric" in payload
        return json.dumps({"supported": "undocumented" not in payload["rubric"]})

    responses["quiz_support"] = support
    provider, _ = provider_for(database, responses)
    result = run(generate_quiz(database, provider, "book-a", 1, "en", regenerate=False))
    assert [q["level"] for q in result["questions"]] == ["explain", "apply"]
    assert result["dropped_count"] == 1


def test_generation_persists_and_only_explicit_regeneration_calls_provider(database):
    provider, fake = provider_for(database, generation_responses())
    first = run(generate_quiz(database, provider, "book-a", 1, "vi", regenerate=False))
    assert [question["level"] for question in first["questions"]] == ["recall", "explain", "apply"]
    assert first["language"] == "vi" and first["dropped_count"] == 0
    assert len(fake.calls) == 6
    database.add_quiz_attempt(
        "book-a",
        first["questions"][0]["id"],
        "initial",
        "My earlier answer",
        "partly",
        "Review the condition.",
        None,
    )
    first = database.latest_quiz_generation("book-a", 1)
    db_reopened = Database(database.data_dir)
    db_reopened.initialize()
    provider_reopened, fake_reopened = provider_for(db_reopened, generation_responses())
    reopened = run(generate_quiz(db_reopened, provider_reopened, "book-a", 1, "en", regenerate=False))
    assert reopened == first
    assert fake_reopened.calls == []
    assert quiz_ui(db_reopened, "book-a", 1, "en")["generation"]["stale_reason"] == "language"

    regenerated = run(generate_quiz(db_reopened, provider_reopened, "book-a", 1, "en", regenerate=True))
    assert regenerated["id"] > first["id"]
    assert regenerated["language"] == "en"
    assert len(fake_reopened.calls) == 6
    with db_reopened.connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM quiz_generations").fetchone()[0] == 2
        assert connection.execute("SELECT COUNT(*) FROM quiz_questions").fetchone()[0] == 6
        assert connection.execute("SELECT COUNT(*) FROM quiz_attempts").fetchone()[0] == 1
    assert (
        db_reopened.get_quiz_question("book-a", first["questions"][0]["id"])["attempts"][0]["answer"]
        == "My earlier answer"
    )
    db_reopened.update_book("book-a", page_revision=1)
    stale = quiz_ui(db_reopened, "book-a", 1, "en")["generation"]
    assert stale["stale_reason"] == "pages" and stale["questions"] == []


def test_grading_initial_follow_up_once_and_chat_is_untouched(database):
    responses = generation_responses()

    def grade(**kwargs):
        request = json.loads(kwargs["messages"][-1]["content"])
        assert kwargs["model_id"] == "claude-haiku-5-5"
        if request["stage"] == "initial":
            assert request["rubric"] == "Credit the repeated instructions and true condition."
            assert request["cited_passage"] == SOURCE
            return '{"grade":"partly","feedback":"You mention repetition. First sentence only.","follow_up_question":"Why must the condition be true? How else?"}'
        assert request["prior_answer"] == "It repeats."
        return '{"grade":"correct","feedback":"The condition controls repetition.","follow_up_question":"Why ask again?"}'

    responses["quiz_grade"] = grade
    provider, fake = provider_for(database, responses)
    generation = run(generate_quiz(database, provider, "book-a", 1, "en", regenerate=False))
    question_id = generation["questions"][0]["id"]

    with pytest.raises(ValueError, match="No follow-up"):
        run(grade_answer(database, provider, "book-a", question_id, "Because it is true.", "follow_up", "en"))
    first = run(grade_answer(database, provider, "book-a", question_id, "It repeats.", "initial", "en"))
    first_attempt = first["questions"][0]["attempts"][0]
    assert (first_attempt["grade"], first_attempt["follow_up_question"]) == (
        "partly",
        "Why must the condition be true?",
    )
    assert first_attempt["feedback"] == "You mention repetition."
    another = run(grade_answer(database, provider, "book-a", question_id, "Changed", "initial", "en"))
    assert another["questions"][0]["attempts"][1]["answer"] == "Changed"
    second = run(
        grade_answer(
            database,
            provider,
            "book-a",
            question_id,
            "The condition remains true.",
            "follow_up",
            "en",
            first_attempt["id"],
        )
    )
    attempts = second["questions"][0]["attempts"]
    assert [attempt["grade"] for attempt in attempts] == ["partly", "partly", "correct"]
    assert attempts[2]["parent_attempt_id"] == first_attempt["id"]
    assert attempts[2]["follow_up_question"] is None
    with pytest.raises(ValueError, match="already graded"):
        run(
            grade_answer(
                database, provider, "book-a", question_id, "Again", "follow_up", "en", first_attempt["id"]
            )
        )
    assert [call["task"] for call in fake.calls].count("quiz_grade") == 3
    assert database.list_messages("book-a") == []


@pytest.mark.parametrize(
    "feedback, expected",
    [
        ("Use math.sqrt(x) rather than x ** 0.5. Add an example.", "Use math.sqrt(x) rather than x ** 0.5."),
        (
            "In Python 3.8 and later, explain the data type. Add an example.",
            "In Python 3.8 and later, explain the data type.",
        ),
        (
            "State that list.append() modifies the list in place. Try again.",
            "State that list.append() modifies the list in place.",
        ),
        (
            "Explain `math.sqrt(x). next` before comparing values. Add an example.",
            "Explain `math.sqrt(x). next` before comparing values.",
        ),
    ],
)
def test_grading_feedback_preserves_dotted_terms(database, feedback, expected):
    provider, _ = provider_for(
        database,
        {
            "quiz_grade": json.dumps(
                {
                    "grade": "partly",
                    "feedback": feedback,
                    "follow_up_question": None,
                }
            )
        },
    )
    grade = run(
        grade_quiz_response(
            provider,
            question="What does this do?",
            model_answer="It changes the value.",
            rubric="Credit the correct explanation.",
            cited_passage=SOURCE,
            learner_answer="It changes.",
            stage="initial",
            language="en",
        )
    )
    assert grade.feedback == expected


@pytest.mark.parametrize(
    "follow_up",
    [
        "Why does this happen?",
        "How would you verify this?",
        "Can you explain why this works?",
        "Can you show how this works?",
    ],
)
def test_grading_accepts_why_how_anywhere(database, follow_up):
    provider, _ = provider_for(
        database,
        {
            "quiz_grade": json.dumps(
                {
                    "grade": "partly",
                    "feedback": "Explain the condition.",
                    "follow_up_question": follow_up + " Another question?",
                },
                ensure_ascii=False,
            )
        },
    )
    grade = run(
        grade_quiz_response(
            provider,
            question="What does this do?",
            model_answer="It repeats instructions.",
            rubric="Credit the correct explanation.",
            cited_passage=SOURCE,
            learner_answer="It repeats.",
            stage="initial",
            language="en",
        )
    )
    assert grade.follow_up_question == follow_up


def test_grading_rejects_non_marker_and_never_follows_second_stage(database):
    provider, fake = provider_for(
        database,
        {
            "quiz_grade": json.dumps(
                {
                    "grade": "partly",
                    "feedback": "Explain the condition.",
                    "follow_up_question": "Can you show the result? Can you repeat?",
                }
            )
        },
    )
    args = dict(
        provider=provider,
        question="What does this do?",
        model_answer="It repeats instructions.",
        rubric="Credit the correct explanation.",
        cited_passage=SOURCE,
        learner_answer="It repeats.",
        language="en",
    )
    initial = run(grade_quiz_response(**args, stage="initial"))
    second = run(grade_quiz_response(**args, stage="follow_up", prior_answer="It repeats."))
    assert initial.follow_up_question is None
    assert second.follow_up_question is None
    assert json.loads(fake.calls[1]["messages"][-1]["content"])["prior_answer"] == "It repeats."


def test_quiz_answer_note_requires_current_answer_and_cited_page(database):
    responses = generation_responses()
    responses["quiz_grade"] = (
        '{"grade":"partly","feedback":"The condition is missing.","follow_up_question":null}'
    )
    provider, _ = provider_for(database, responses)
    generation = run(generate_quiz(database, provider, "book-a", 1, "en", regenerate=False))
    question_id = generation["questions"][0]["id"]
    result = run(grade_answer(database, provider, "book-a", question_id, "It repeats.", "initial", "en"))
    attempt_id = result["questions"][0]["attempts"][0]["id"]
    note_args = {
        "page": 1,
        "kind": "note",
        "color": "yellow",
        "quote": "It repeats.",
        "note_body": "Review my loop answer",
        "source": "quiz_answer",
        "quiz_attempt_id": attempt_id,
    }
    note = database.add_annotation("book-a", **note_args)
    assert note["source"] == "quiz_answer" and note["quiz_attempt_id"] == attempt_id
    assert Database(database.data_dir).list_annotations("book-a")[0]["quote"] == "It repeats."
    for wrong in ({"page": 3}, {"quote": "Altered learner answer"}, {"quiz_attempt_id": attempt_id + 100}):
        with pytest.raises(ValueError):
            database.add_annotation("book-a", **{**note_args, **wrong})
    with pytest.raises(ValueError):
        database.add_annotation("book-b", **note_args)
    correct_question_id = generation["questions"][1]["id"]
    correct_generation = database.add_quiz_attempt(
        "book-a",
        correct_question_id,
        "initial",
        "A complete answer",
        "correct",
        "This covers the rubric.",
        None,
    )
    correct_attempt_id = correct_generation["questions"][1]["attempts"][0]["id"]
    with pytest.raises(ValueError):
        database.add_annotation(
            "book-a",
            **{
                **note_args,
                "quote": "A complete answer",
                "quiz_attempt_id": correct_attempt_id,
            },
        )
    database.update_book("book-a", page_revision=1)
    with pytest.raises(ValueError):
        database.add_annotation("book-a", **note_args)


def test_quiz_migration_backs_up_existing_database_and_notes(tmp_path, monkeypatch):
    source = db_module.MIGRATIONS
    migration_dir = tmp_path / "migrations"
    migration_dir.mkdir()
    for migration in source.glob("[0-9][0-9][0-9]_*.sql"):
        if int(migration.name[:3]) <= 9:
            (migration_dir / migration.name).write_text(
                migration.read_text(encoding="utf-8"), encoding="utf-8"
            )
    monkeypatch.setattr(db_module, "MIGRATIONS", migration_dir)
    db = Database(tmp_path / "legacy-data")
    db.initialize()
    db.upsert_book("book-a", "Legacy", 3)
    # The current Database.add_annotation targets v10; seed the old schema as
    # an actual pre-upgrade installation would have stored this row.
    with db.connection() as connection:
        prior_note_id = connection.execute(
            """INSERT INTO annotations(book_id, page, kind, color, note_body, source)
               VALUES (?, ?, ?, ?, ?, ?)""",
            ("book-a", 1, "note", "yellow", "Keep this note", "reader"),
        ).lastrowid

    (migration_dir / "010_comprehension_checks.sql").write_text(
        (source / "010_comprehension_checks.sql").read_text(encoding="utf-8"), encoding="utf-8"
    )
    db.initialize()
    backup = db.data_dir / "app.db.bak-010"
    assert backup.exists()
    with sqlite3.connect(backup) as snapshot:
        assert snapshot.execute("PRAGMA user_version").fetchone()[0] == 9
        assert (
            snapshot.execute("SELECT name FROM sqlite_master WHERE name = 'quiz_generations'").fetchone()
            is None
        )
        assert (
            snapshot.execute("SELECT note_body FROM annotations WHERE id = ?", (prior_note_id,)).fetchone()[0]
            == "Keep this note"
        )
    with db.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 10
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    preserved = db.get_annotation("book-a", prior_note_id)
    assert preserved is not None
    assert preserved["note_body"] == "Keep this note" and preserved["quiz_attempt_id"] is None
