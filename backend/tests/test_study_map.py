from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from app.pdf_ingest import ChapterSpan, IndexTerm, ParsedBook, ParsedPage
from app.study_map import (
    build_book_request,
    build_chapter_request,
    cache_key,
    generate_book_result,
    generate_chapter_result,
    merge_chapter_parts,
    merge_glossary,
    validate_book_result,
    validate_chapter_result,
    validated_chapter_pages,
)


def _parsed() -> ParsedBook:
    return ParsedBook(
        pages=(
            ParsedPage(1, "i", "Contents", "Contents", included=False, exclusion_reason="Contents"),
            ParsedPage(2, "1", "Alpha is a method.", "Alpha is a method."),
            ParsedPage(3, "2", "Beta follows Alpha.", "Beta follows Alpha."),
            ParsedPage(4, "3", "Index", "Index", included=False, exclusion_reason="Index"),
        ),
        index_terms=(IndexTerm("Alphas", (2, 3)), IndexTerm("Gamma", (3,))),
    )


def test_chapter_input_and_cache_are_page_choice_sensitive() -> None:
    parsed = _parsed()
    chapter = ChapterSpan(1, "Chapter", 1, 4, "outline")
    request = build_chapter_request(parsed, chapter, model_id="fake")
    assert request.allowed_pages == frozenset({2, 3})
    assert "[p.2]" in request.prompt and "[p.1]" not in request.prompt
    assert request.payload["candidate_index_terms"] == ["Alphas", "Gamma"]
    assert request.cache_key == build_chapter_request(parsed, chapter, model_id="fake").cache_key
    assert request.cache_key != cache_key(request.payload, prompt_version="chapter-v1", model_id="other")


def test_casefold_equal_index_terms_have_stable_order_across_hash_seeds() -> None:
    script = """
import json
from app.pdf_ingest import ChapterSpan, IndexTerm, ParsedBook, ParsedPage
from app.study_map import build_chapter_request
book = ParsedBook(
    (ParsedPage(1, '1', 'Useful text.', 'Useful text.'),),
    index_terms=(
        IndexTerm('big-oh notation', (1,)), IndexTerm('Big-Oh notation', (1,)),
        IndexTerm('deck', (1,)), IndexTerm('Deck', (1,)),
    ),
)
request = build_chapter_request(book, ChapterSpan(1, 'One', 1, 1, 'outline'), model_id='fake')
print(json.dumps([request.payload['candidate_index_terms'], request.cache_key]))
"""
    results = [
        json.loads(
            subprocess.check_output(
                [sys.executable, "-c", script],
                text=True,
                env={
                    **os.environ,
                    "PYTHONHASHSEED": seed,
                    "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
                },
            )
        )
        for seed in ("0", "3")
    ]
    assert results[0] == results[1]
    assert results[0][0] == ["Big-Oh notation", "big-oh notation", "Deck", "deck"]


def test_invalid_and_excluded_citations_are_visible_as_unverified() -> None:
    chapter = validate_chapter_result(
        {
            "summary": {"text": "A point [p.2] [p.1]", "citations": [2, 1]},
            "key_points": [{"text": "Unsupported [p.99]", "citations": [99]}],
            "terms": [{"term": "Alpha", "definition": "Defined [p.3]", "page": 3}],
        },
        {2, 3},
    )
    assert chapter["summary"]["citation_status"] == "unverified"
    assert chapter["summary"]["citations"] == [{"page": 2, "verified": True}, {"page": 1, "verified": False}]
    assert chapter["key_points"][0]["citations"][0]["verified"] is False
    assert chapter["terms"][0]["citation_status"] == "verified"

    book = validate_book_result(
        {
            "topic": {"text": "Alpha [p.2]", "citations": [2]},
            "central_problem": {"text": "Term-only page [p.3]", "citations": [3]},
            "thesis": {"text": "Unsupported [p.4]", "citations": [4]},
            "key_ideas": [],
        },
        [chapter],
    )
    assert book["topic"]["citation_status"] == "unverified"
    assert book["central_problem"]["citation_status"] == "unverified"
    assert book["thesis"]["citation_status"] == "unverified"


def test_book_request_excludes_unverified_chapter_claims_and_their_pages() -> None:
    chapter = validate_chapter_result(
        {
            "summary": {"text": "Unsupported conclusion [p.99] with [p.2]", "citations": [99, 2]},
            "key_points": [
                {"text": "Grounded observation [p.3]", "citations": [3]},
                {"text": "Another unsupported point [p.99]", "citations": [99]},
            ],
            "terms": [],
        },
        {2, 3},
    )
    assert chapter["summary"]["citation_status"] == "unverified"
    request = build_book_request([chapter], model_id="fake")
    assert "Unsupported conclusion" in chapter["summary"]["text"]
    assert "Unsupported conclusion" not in request.prompt
    assert "Another unsupported point" not in request.prompt
    assert request.payload["chapters"] == [
        {
            "idx": 1,
            "key_points": [chapter["key_points"][0]],
        }
    ]
    assert request.allowed_pages == frozenset({3})
    assert validated_chapter_pages([chapter], include_terms=False) == frozenset({3})

    restated = validate_book_result(
        {
            "topic": {"text": "Unsupported conclusion [p.2]", "citations": [2]},
            "central_problem": {"text": "Grounded observation [p.3]", "citations": [3]},
            "thesis": {"text": "Grounded observation [p.3]", "citations": [3]},
            "key_ideas": [],
        },
        [chapter],
    )
    assert restated["topic"]["citation_status"] == "unverified"
    assert restated["central_problem"]["citation_status"] == "verified"


def test_book_request_requires_at_least_one_verified_claim() -> None:
    chapter = validate_chapter_result(
        {
            "summary": "Unsupported [p.99]",
            "key_points": [],
            "terms": [],
        },
        {2},
    )
    calls: list[str] = []
    with pytest.raises(ValueError, match="verified chapter claim"):
        generate_book_result([chapter], model_id="fake", call_json=lambda prompt: calls.append(prompt))
    assert calls == []


def test_split_merge_requires_verified_source_content() -> None:
    part = validate_chapter_result(
        {
            "summary": "Unsupported [p.99]",
            "key_points": [],
            "terms": [{"term": "Bogus", "definition": "Unsupported [p.99]", "page": 1}],
        },
        {1},
    )
    calls: list[str] = []
    with pytest.raises(ValueError, match="verified chapter claim"):
        merge_chapter_parts([part, part], model_id="fake", call_json=lambda prompt: calls.append(prompt))
    assert calls == []


def test_fake_provider_callback_and_book_request_use_summaries_only() -> None:
    parsed = _parsed()
    chapter = ChapterSpan(1, "Chapter", 2, 3, "outline")
    calls: list[str] = []

    def fake(prompt: str) -> dict:
        calls.append(prompt)
        if "chapter-v1" in prompt or "candidate_index_terms" in prompt:
            return {
                "summary": {"text": "Alpha matters [p.2]", "citations": [2]},
                "key_points": [],
                "terms": [{"term": "Alpha", "definition": "A method [p.2]", "page": 2}],
            }
        return {
            "topic": {"text": "Methods [p.2]", "citations": [2]},
            "central_problem": {"text": "Study [p.2]", "citations": [2]},
            "thesis": {"text": "Alpha [p.2]", "citations": [2]},
            "key_ideas": [],
        }

    result, request = generate_chapter_result(parsed, chapter, model_id="fake", call_json=fake)
    assert result["summary"]["citation_status"] == "verified"
    overview_request = build_book_request([result], model_id="fake")
    assert "Alpha is a method." not in overview_request.prompt
    overview, _ = generate_book_result([result], model_id="fake", call_json=fake)
    assert overview["topic"]["citation_status"] == "verified"
    assert len(calls) == 2


def test_glossary_merges_plural_index_seed_and_preserves_undefined() -> None:
    result = validate_chapter_result(
        {
            "summary": "Alpha [p.2]",
            "key_points": [],
            "terms": [{"term": "Alpha", "definition": "A method [p.2]", "page": 2}],
        },
        {2, 3},
    )
    glossary = merge_glossary([result], _parsed().index_terms, included_pages={2, 3}, semantic=False)
    assert glossary == [
        {"term": "Alpha", "definition": "A method [p.2]", "page": 2, "also_pages": [3], "note": None},
        {"term": "Gamma", "definition": None, "page": 3, "also_pages": [], "note": "no definition found"},
    ]
