"""Deterministic examples of printed questions and a keyed appendix."""

import pytest

from app.book_questions import refresh_book_questions, scan_book_questions


CHAPTERS = [
    {"idx": 1, "title": "Chapter 1: Alpha", "page_start": 1, "page_end": 2, "parent_idx": None},
    {
        "idx": 2,
        "title": "Answers to the Practice Questions",
        "page_start": 3,
        "page_end": 4,
        "parent_idx": None,
    },
]


def pages(*, with_key=True, missing_answer=False, excluded=()):
    rows = [
        {"page": 1, "markdown": "# Chapter 1: Alpha\nText before the exercises.", "included": True},
        {
            "page": 2,
            "markdown": "## Practice Questions\n1. What does Alpha do?\n2. Why is Beta useful?",
            "included": True,
        },
        {
            "page": 3,
            "markdown": "# Answers to the Practice Questions\n## Chapter 1\n"
            "1. Alpha stores a source passage." + ("" if missing_answer else "\n2. Beta helps review."),
            "included": True,
        },
        {"page": 4, "markdown": "# Index", "included": True},
    ]
    if not with_key:
        rows[2]["markdown"] = "# Further Reading\n1. This is another list."
    for row in rows:
        if row["page"] in excluded:
            row["included"] = False
    return rows


def test_numbered_questions_pair_with_same_chapter_and_number():
    scan = scan_book_questions(pages(), CHAPTERS)
    assert [(pair["number"], pair["question_page"], pair["answer_page"]) for pair in scan.pairs] == [
        (1, 2, 3),
        (2, 2, 3),
    ]
    assert scan.pairs[0]["chapter_idx"] == 1
    assert scan.pairs[0]["model_answer"] == "Alpha stores a source passage."


def test_missing_answer_drops_only_its_pair():
    scan = scan_book_questions(pages(missing_answer=True), CHAPTERS)
    assert len(scan.questions["1"]) == 2
    assert len(scan.answers["1"]) == 1
    assert [pair["number"] for pair in scan.pairs] == [1]


def test_excluded_question_or_answer_page_drops_pair():
    assert not scan_book_questions(pages(excluded=(2,)), CHAPTERS).pairs
    assert not scan_book_questions(pages(excluded=(3,)), CHAPTERS).pairs


def test_book_without_key_offers_nothing():
    scan = scan_book_questions(pages(with_key=False), CHAPTERS)
    assert scan.questions["1"]
    assert scan.answers == {}
    assert not scan.pairs


def test_letter_spaced_appendix_heading_and_operators_are_preserved():
    rows = pages()
    rows[2]["markdown"] = (
        "# **C**\n**A n s w e r s t o t h e**\n"
        "**Pr ac t ice Q u e s t ion s**\n**Chapter 1**\n"
        "1. Alpha uses + and * operators.\n"
        "2. Beta uses ** for powers."
    )
    scan = scan_book_questions(rows, CHAPTERS)
    assert [pair["model_answer"] for pair in scan.pairs] == [
        "Alpha uses + and * operators.",
        "Beta uses ** for powers.",
    ]


@pytest.mark.parametrize("indent", ["  ", "    "])
def test_nested_numbered_example_is_not_a_keyed_answer(indent):
    rows = pages(missing_answer=True)
    rows[2]["markdown"] += f"\n{indent}2. This is a numbered step inside answer one."
    scan = scan_book_questions(rows, CHAPTERS)
    assert [pair["number"] for pair in scan.pairs] == [1]
    assert f"\n{indent}2. This is a numbered step" in scan.pairs[0]["model_answer"]


def test_indented_top_level_numbered_items_pair():
    rows = pages()
    rows[1]["markdown"] = "## Practice Questions\n    1. What does Alpha do?\n    2. Why is Beta useful?"
    rows[2]["markdown"] = (
        "# Answers to the Practice Questions\n## Chapter 1\n"
        "    1. Alpha stores a source passage.\n"
        "    2. Beta helps review."
    )
    scan = scan_book_questions(rows, CHAPTERS)
    assert [pair["number"] for pair in scan.pairs] == [1, 2]


def test_citation_excerpt_tightens_layout_spaces_inside_parentheses():
    rows = pages(missing_answer=True)
    rows[2]["markdown"] = "# Answers to the Practice Questions\n## Chapter 1\n1. A method has ( one value)."
    scan = scan_book_questions(rows, CHAPTERS)
    assert scan.pairs[0]["cited_text"] == "A method has (one value)."


def test_malformed_scan_cannot_fail_ingest_and_clears_old_pairs(caplog):
    class BrokenBook:
        def list_pages(self, book_id):
            raise TypeError("bad section")

        def sync_book_questions(self, book_id, rows):
            self.rows = rows

    book = BrokenBook()
    refresh_book_questions(book, "synthetic")
    assert book.rows == []
    assert caplog.text.count("Book question scan failed") == 1
