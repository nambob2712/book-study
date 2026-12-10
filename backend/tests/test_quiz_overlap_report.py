"""Offline checks for the exported quiz passage-overlap report."""

from __future__ import annotations

from scripts.quiz_overlap_report import report


def test_report_counts_overlapping_passages_within_one_chapter():
    shared = "A concrete source passage explains the condition and its outcome in detail."
    rows = [
        {
            "chapter_idx": 3,
            "language": "en",
            "id": "first",
            "level": "recall",
            "cited_passage": "Prelude. " + shared,
            "pages": [44],
        },
        {
            "chapter_idx": 3,
            "language": "en",
            "id": "second",
            "level": "explain",
            "cited_passage": shared + " Later detail.",
            "pages": [44],
        },
    ]
    result = report(rows)
    assert result["question_count"] == 2 and result["pair_count"] == 1
    assert result["passage_overlap_pairs"] == 1
    assert result["same_page_pairs"] == 1


def test_report_distinguishes_same_page_from_shared_passage():
    base = {"chapter_idx": 2, "language": "en", "pages": [7]}
    rows = [
        {**base, "id": "first", "level": "recall", "cited_passage": "Alpha defines the first idea in full."},
        {
            **base,
            "id": "second",
            "level": "explain",
            "cited_passage": "Beta defines a separate idea in full.",
        },
    ]
    result = report(rows)
    assert result["passage_overlap_pairs"] == 0
    assert result["same_page_pairs"] == 1


def test_identical_quotes_on_different_pages_are_not_reported_as_overlapping():
    quote = "This repeated heading has exactly the same text on both pages."
    rows = [
        {
            "chapter_idx": 2,
            "language": "en",
            "id": "first",
            "level": "recall",
            "cited_passage": quote,
            "pages": [7],
        },
        {
            "chapter_idx": 2,
            "language": "en",
            "id": "second",
            "level": "explain",
            "cited_passage": quote,
            "pages": [8],
        },
    ]
    result = report(rows)
    assert result["passage_overlap_pairs"] == 0
    assert result["same_page_pairs"] == 0
