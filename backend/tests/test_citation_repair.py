from __future__ import annotations

from copy import deepcopy

from app.citation_repair import repair_chat_citations
from app.citations import retrieved_document


def _repair(answer, pages, *, cited_page=1, allowed=None):
    allowed = frozenset(allowed if allowed is not None else pages)
    source = retrieved_document([f"[p.{page}] {text}" for page, text in pages.items()], set(allowed))
    assert source is not None
    citation = {
        "page": cited_page,
        "page_start": cited_page,
        "page_end": cited_page,
        "pages": [cited_page],
        "cited_text": pages[cited_page],
        "branch": "retrieved",
        "document_kind": "retrieved",
        "verified": True,
    }
    original = deepcopy(citation)
    repaired, changes = repair_chat_citations(
        answer,
        [citation],
        [(0, 0, len(answer))],
        source,
        pages,
        allowed,
    )
    assert citation == original
    assert repaired[0]["page"] == cited_page
    return repaired, changes


def test_unique_long_verbatim_run_adds_its_only_allowed_source():
    quote = "The amber otter catalogues eight carefully sorted river stones every morning."
    repaired, changes = _repair(quote, {1: "An unrelated opening passage.", 2: quote})
    assert [item["pages"] for item in repaired] == [[1], [2]]
    assert repaired[1]["verified"] is True
    assert repaired[1]["cited_text"] == quote
    assert changes[0]["action"] == "added"
    assert changes[0]["old_pages"] == [1] and changes[0]["new_pages"] == [2]


def test_duplicate_verbatim_run_stays_ambiguous():
    quote = "The amber otter catalogues eight carefully sorted river stones every morning."
    repaired, changes = _repair(quote, {1: "An unrelated opening passage.", 2: quote, 3: quote})
    assert len(repaired) == 1 and changes == []


def test_capitalized_cited_passage_prevents_lowercase_relocation():
    run = "to count the total number of words in the file"
    answer = "A histogram helps " + run + "."
    cited = "To count the total number of words in the file, add up the frequencies."
    other = "Exercise: modify the program " + run + " in another book."
    repaired, changes = _repair(answer, {1: cited, 2: other})
    assert [item["pages"] for item in repaired] == [[1]]
    assert changes == []


def test_differently_capitalized_source_occurrences_are_ambiguous():
    run = "to count the total number of words in the file"
    repaired, changes = _repair(
        run + ".",
        {
            1: "An unrelated opening passage.",
            2: run + ".",
            3: "To count the total number of words in the file.",
        },
    )
    assert [item["pages"] for item in repaired] == [[1]]
    assert changes == []


def test_overlapping_verbatim_occurrences_stay_ambiguous():
    quote = "red blue red blue red blue red blue"
    repeated = "red blue red blue red blue red blue red blue"
    repaired, changes = _repair(quote, {1: "An unrelated opening passage.", 2: repeated})
    assert len(repaired) == 1 and changes == []


def test_short_run_does_not_add_a_citation():
    repaired, changes = _repair(
        "The amber otter collects stones.",
        {1: "An unrelated opening passage.", 2: "The amber otter collects stones."},
    )
    assert len(repaired) == 1 and changes == []


def test_excluded_page_is_never_added_or_extended():
    quote = "The amber otter catalogues eight carefully sorted river stones every morning."
    repaired, changes = _repair(quote, {1: "An unrelated opening passage.", 2: quote}, allowed={1})
    assert len(repaired) == 1 and changes == []


def test_page_not_in_citable_document_is_not_added():
    quote = "The amber otter catalogues eight carefully sorted river stones every morning."
    source = retrieved_document(["[p.1] An unrelated opening passage."], {1, 2})
    assert source is not None
    old = {"page": 1, "pages": [1], "cited_text": "An unrelated opening passage.", "verified": True}
    repaired, changes = repair_chat_citations(
        quote,
        [old],
        [(0, 0, len(quote))],
        source,
        {1: old["cited_text"], 2: quote},
        frozenset({1, 2}),
    )
    assert repaired == [old] and changes == []


def test_unique_quote_elsewhere_on_already_cited_page_is_added():
    opening = "A different cited opening paragraph."
    quote = "The amber otter catalogues eight carefully sorted river stones every morning."
    source = retrieved_document([f"[p.1] {opening} {quote}"], {1})
    assert source is not None
    old = {"page": 1, "pages": [1], "cited_text": opening, "verified": True}
    repaired, changes = repair_chat_citations(
        quote,
        [old],
        [(0, 0, len(quote))],
        source,
        {1: opening + " " + quote},
        frozenset({1}),
    )
    assert len(repaired) == 2 and repaired[1]["page"] == 1
    assert repaired[1]["cited_text"] == quote
    assert changes[0]["action"] == "added"


def test_two_distinct_verbatim_runs_both_get_deterministic_citations():
    first = "amber otter river stone morning forest meadow willow"
    second = "silver heron coastal reed evening harbor orchard pine"
    answer = first + " and " + second + "."
    repaired, changes = _repair(answer, {1: "Unrelated cited paragraph.", 2: first, 3: second})
    assert [item["page"] for item in repaired] == [1, 2, 3]
    assert [item["new_pages"] for item in changes] == [[2], [3]]


def test_list_continuation_extends_citation_to_next_included_page():
    first = (
        "**input:** Read a value.\n\n**output:** Show a value.\n\n"
        "**math:** Add the values.\n\n**conditional execution:** Choose a branch."
    )
    second = "**repetition:** Repeat an instruction.\n\nA new paragraph begins here."
    answer = "The instructions include input, output, math, conditional execution and repetition."
    repaired, changes = _repair(answer, {23: first, 24: second}, cited_page=23)
    assert len(repaired) == 1
    assert repaired[0]["pages"] == [23, 24]
    assert repaired[0]["page_end"] == 24
    assert repaired[0]["cited_text"] == first
    assert "continuation_text" not in repaired[0]
    assert changes[0]["quoted_text"].endswith("**repetition:** Repeat an instruction.")
    assert changes[0]["action"] == "extended"
    assert changes[0]["old_pages"] == [23] and changes[0]["new_pages"] == [23, 24]


def test_complete_sentence_at_page_end_does_not_extend():
    repaired, changes = _repair(
        "A complete thought appears here.",
        {
            1: "A complete thought appears here.",
            2: "Another independent thought begins here.",
        },
    )
    assert repaired[0]["pages"] == [1]
    assert changes == []


def test_list_continuation_after_running_header_extends():
    first = (
        "**input:** Read a value.\n\n**output:** Show a value.\n\n"
        "**math:** Add the values.\n\n**conditional execution:** Choose a branch."
    )
    second = (
        "**24** **Chapter 1. The way of the program**\n\n"
        "**repetition:** Repeat an instruction.\n\nA new paragraph begins here."
    )
    answer = "The instructions include input, output, math, conditional execution and repetition."
    repaired, changes = _repair(answer, {23: first, 24: second}, cited_page=23)
    assert repaired[0]["pages"] == [23, 24]
    assert changes[0]["quoted_text"].endswith("**repetition:** Repeat an instruction.")


def test_list_does_not_skip_substantive_text_before_page_boundary():
    first = (
        "**input:** Read a value.\n\n**output:** Show a value.\n\n"
        "**math:** Add the values.\n\n**conditional execution:** Choose a branch."
    )
    second = "**repetition:** Repeat an instruction."
    pages = {1: first + "\n\nA footer line remains after the cited passage.", 2: second}
    source = retrieved_document([f"[p.{page}] {text}" for page, text in pages.items()], {1, 2})
    assert source is not None
    answer = "The list includes input, output, math, conditional execution and repetition."
    old = {"page": 1, "pages": [1], "cited_text": first, "verified": True}
    repaired, changes = repair_chat_citations(
        answer, [old], [(0, 0, len(answer))], source, pages, frozenset({1, 2})
    )
    assert repaired[0]["pages"] == [1]
    assert changes == []


def test_unfinished_sentence_continues_on_next_page():
    first = "The patient otter carries six carefully chosen river"
    second = "stones through the quiet marsh every morning."
    repaired, changes = _repair(first + " " + second, {1: first, 2: second})
    assert repaired[0]["pages"] == [1, 2]
    assert changes[0]["action"] == "extended"


def test_list_does_not_extend_into_excluded_next_page():
    first = "**input:** Read a value.\n\n**output:** Show a value."
    second = "**repetition:** Repeat an instruction."
    repaired, changes = _repair(
        "The list has input, output and repetition.", {1: first, 2: second}, allowed={1}
    )
    assert repaired[0]["pages"] == [1] and changes == []
