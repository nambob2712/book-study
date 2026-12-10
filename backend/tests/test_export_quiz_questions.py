"""Offline export keeps cited questions stable across repeated reads."""

from __future__ import annotations

import json

import pytest

from app.db import Database
from scripts.export_quiz_questions import export_questions, load_manifest


def test_export_kept_questions_with_stable_ids_and_physical_pages(tmp_path):
    db = Database(tmp_path / "data")
    db.initialize()
    db.upsert_book("book", "Synthetic", 3)
    db.replace_pages(
        "book",
        [
            {"page": 1, "markdown": "Included", "included": True},
            {"page": 2, "markdown": "Excluded", "included": False},
            {"page": 3, "markdown": "Included", "included": True},
        ],
    )
    db.add_quiz_generation(
        "book",
        1,
        int(db.get_book("book")["page_revision"]),
        "en",
        2,
        [
            {
                "level": "recall",
                "question": "What does this chapter explain?",
                "model_answer": "It explains an included fact.",
                "rubric": "Credit the included fact.",
                "citation": {"verified": True, "pages": [3], "cited_text": "Included"},
            }
        ],
    )
    output = tmp_path / "questions.jsonl"
    first = export_questions(db, "book", ((1, "en"),), output)
    assert len(first) == 1
    assert first[0]["pages"] == [3]
    assert first[0]["id"].startswith("tp2-en-c01-recall-")
    first_bytes = output.read_bytes()
    second = export_questions(db, "book", ((1, "en"),), output)
    assert second == first and output.read_bytes() == first_bytes
    assert json.loads(first_bytes)["cited_passage"] == "Included"
    generation_id = db.latest_quiz_generation("book", 1)["id"]
    assert (
        export_questions(db, "book", ((1, "en"),), output, expected_generations={(1, "en"): generation_id})
        == first
    )
    with pytest.raises(ValueError, match="recorded current run"):
        export_questions(
            db, "book", ((1, "en"),), output, expected_generations={(1, "en"): generation_id + 1}
        )


def test_export_rejects_excluded_page_citation(tmp_path):
    db = Database(tmp_path / "data")
    db.initialize()
    db.upsert_book("book", "Synthetic", 2)
    db.replace_pages(
        "book",
        [
            {"page": 1, "markdown": "Included", "included": True},
            {"page": 2, "markdown": "Excluded", "included": False},
        ],
    )
    db.add_quiz_generation(
        "book",
        1,
        int(db.get_book("book")["page_revision"]),
        "en",
        0,
        [
            {
                "level": "recall",
                "question": "What does this chapter explain?",
                "model_answer": "This is a sample answer.",
                "rubric": "Credit stating the main idea of the passage.",
                "citation": {"verified": True, "pages": [2], "cited_text": "Excluded"},
            }
        ],
    )
    with pytest.raises(ValueError, match="valid included-page citation"):
        export_questions(db, "book", ((1, "en"),), tmp_path / "questions.jsonl")


def test_export_requires_all_recorded_generations(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "book_id": "book",
                "chapters": [
                    {"chapter_idx": 1, "language": "en", "generation_id": 3},
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="incomplete"):
        load_manifest(manifest, "book", ((1, "en"), (3, "en")))
