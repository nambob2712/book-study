from __future__ import annotations

from pathlib import Path
import tempfile

import pymupdf
import pytest
from hypothesis import given, settings, strategies as st

from app.pdf_ingest import (
    OutlineEntry,
    ParsedBook,
    ParsedPage,
    TocEntry,
    _infer_labels,
    detect_chapters,
    detect_toc_page,
    make_chunks,
    parse_pdf,
    select_pages,
    strip_running_matter,
    suggest_page_range,
)


@settings(max_examples=12, deadline=None, derandomize=True)
@given(
    count=st.integers(min_value=3, max_value=12),
    blank_pages=st.sets(st.integers(min_value=1, max_value=12), max_size=3),
)
def test_synthetic_pdfs_keep_physical_pages_and_blank_exclusions(count: int, blank_pages: set[int]) -> None:
    blanks = blank_pages & set(range(1, count + 1))
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "generated.pdf"
        doc = pymupdf.open()
        for physical in range(1, count + 1):
            page = doc.new_page()
            if physical not in blanks:
                page.insert_text(
                    (72, 90),
                    f"Physical page {physical}. A useful explanation of the subject with enough text to read.",
                )
        doc.save(path)
        doc.close()
        parsed = parse_pdf(path)
    assert parsed.page_count == count
    assert tuple(page.page for page in parsed.pages) == tuple(range(1, count + 1))
    assert not parsed.outline
    assert all(not parsed.pages[physical - 1].included for physical in blanks)
    assert all(parsed.pages[physical - 1].raw_markdown for physical in set(range(1, count + 1)) - blanks)


@settings(max_examples=25, deadline=None, derandomize=True)
@given(data=st.data(), count=st.integers(min_value=1, max_value=50))
def test_selected_pages_and_chapter_slices_cover_only_selected_text(data: st.DataObject, count: int) -> None:
    included = data.draw(st.sets(st.integers(1, count), min_size=1), label="included")
    mode = data.draw(st.sampled_from(("outline", "toc", "headings", "windows")), label="mode")
    pages = tuple(
        ParsedPage(
            physical,
            str(physical),
            (f"# Chapter {physical}\n" if mode == "headings" else "")
            + f"Content on physical page {physical}. " * 4,
            "",
            included=physical in included,
        )
        for physical in range(1, count + 1)
    )
    outline = (
        (OutlineEntry(1, "First", 1), OutlineEntry(1, "Second", max(1, count // 2)))
        if mode == "outline"
        else ()
    )
    toc = (TocEntry("First", "1", 1), TocEntry("Second", str(count), count)) if mode == "toc" else ()
    chapters = detect_chapters(ParsedBook(pages, outline, toc), max_tokens=500)
    assert chapters
    assert {physical for chapter in chapters for physical, _, _ in chapter.slices} == included
    for physical in included:
        slices = sorted(
            (start, end) for chapter in chapters for page, start, end in chapter.slices if page == physical
        )
        assert slices[0][0] == 0
        assert slices[-1][1] == len(pages[physical - 1].markdown)
        assert all(left[1] == right[0] for left, right in zip(slices, slices[1:], strict=False))
    assert all(chapter.method == mode for chapter in chapters)


@settings(max_examples=25, deadline=None, derandomize=True)
@given(data=st.data(), count=st.integers(min_value=3, max_value=40))
def test_page_choices_match_range_and_overrides(data: st.DataObject, count: int) -> None:
    start = data.draw(st.integers(1, count), label="start")
    end = data.draw(st.integers(start, count), label="end")
    included = data.draw(st.sets(st.integers(1, count)), label="included")
    excluded = data.draw(st.sets(st.integers(1, count)), label="excluded") - included
    pages = tuple(ParsedPage(i, str(i), "Body text", "Body text") for i in range(1, count + 1))
    original = ParsedBook(pages)
    selected = select_pages(
        original,
        start,
        end,
        include_overrides=included,
        exclude_overrides={page: "Choice" for page in excluded},
    )
    expected = (set(range(start, end + 1)) - excluded) | included
    assert selected.included_pages == expected
    assert all(page.included for page in original.pages)
    assert all(selected.pages[page - 1].exclusion_reason == "Choice" for page in excluded)


@settings(max_examples=20, deadline=None, derandomize=True)
@given(offset=st.integers(min_value=1, max_value=5), count=st.integers(min_value=4, max_value=30))
def test_numeric_folios_infer_offset_after_roman_front_matter(offset: int, count: int) -> None:
    raw = [f"Foreword\n{label}" for label in ("i", "ii", "iii", "iv", "v")[:offset]]
    raw += [
        f"Body text\n{physical - offset}" if physical % 2 else "Body text without folio"
        for physical in range(offset + 1, offset + count + 1)
    ]
    labels, uncertain, printed = _infer_labels(raw, (), None)
    assert labels[:offset] == list(("i", "ii", "iii", "iv", "v")[:offset])
    assert labels[offset:] == [str(number) for number in range(1, count + 1)]
    assert not any(uncertain[offset:])
    assert printed[offset] in ("1", None)


def test_contents_and_outline_infer_offset_when_folios_are_absent() -> None:
    raw = ["Front matter", "Chapter One ........ 1\nChapter Two ........ 3", "Foreword"]
    raw += [f"Body text on physical page {physical}." for physical in range(4, 9)]
    outline = (OutlineEntry(1, "Chapter One", 4), OutlineEntry(1, "Chapter Two", 6))
    labels, uncertain, printed = _infer_labels(raw, outline, None)
    assert labels[3:] == ["1", "2", "3", "4", "5"]
    assert uncertain[3:] == [False] * 5
    assert printed == [None] * 8


def test_conflicting_folios_mark_inferred_labels_uncertain_at_confidence_boundary() -> None:
    conflicting = ["Body\n1", "Body without folio", "Body\n7"]
    labels, uncertain, _ = _infer_labels(conflicting, (), None)
    assert labels == ["1", "2", "7"]
    assert uncertain == [False, True, False]

    boundary = ["Body\n1", "Body\n2", "Body\n3", "Body\n10", "Body\n11", "Body without folio"]
    labels, uncertain, _ = _infer_labels(boundary, (), None)
    assert labels[-1] == "6"
    assert uncertain[-1] is False

    one_observation = ["Body\n1", "Body without folio"]
    labels, uncertain, _ = _infer_labels(one_observation, (), None)
    assert labels == ["1", "2"] and uncertain == [False, True]

    tied_offsets = ["Body\n1", "Body\n2", "Body\n10", "Body\n11", "Body without folio"]
    labels, uncertain, _ = _infer_labels(tied_offsets, (), None)
    assert labels[-1] == "5" and uncertain[-1] is True

    front_matter = ["Front", "Foreword", "Preface", "Body\n1", "Body\n2"]
    labels, uncertain, _ = _infer_labels(front_matter, (), None)
    assert labels[:3] == ["1", "2", "3"] and uncertain[:3] == [True] * 3

    no_signal = ["First body", "Second body"]
    labels, uncertain, _ = _infer_labels(no_signal, (), None)
    assert labels == ["1", "2"] and uncertain == [True, True]


def test_unmatched_contents_entries_do_not_corrupt_label_inference() -> None:
    raw = ["Chapter Unlisted ........ 1\nChapter Also Unlisted ........ 2", "Body without folio"]
    labels, uncertain, _ = _infer_labels(raw, (OutlineEntry(1, "Other chapter", 2),), None)
    assert labels == ["1", "2"] and uncertain == [True, True]


def test_repeated_single_line_body_is_not_removed_as_running_matter() -> None:
    pages = [
        f"Chapter body {physical}. A useful explanation of the same topic and its application."
        for physical in range(1, 6)
    ]
    assert strip_running_matter(pages) == pages


def test_repeated_two_line_body_is_not_removed_as_running_matter() -> None:
    pages = [f"Step {i}: first observation.\nStep {i}: second observation." for i in range(1, 6)]
    assert strip_running_matter(pages) == pages


def test_three_page_running_header_and_folio_are_removed() -> None:
    pages = [f"Running header\nUseful page {physical} body.\n{physical}" for physical in range(1, 4)]
    assert strip_running_matter(pages) == [f"Useful page {physical} body." for physical in range(1, 4)]


def test_header_seen_on_only_two_pages_is_not_treated_as_running_matter() -> None:
    pages = [
        "Shared header\nUnique apple content.",
        "Shared header\nUnique banana content.",
        "Other header\nUnique cherry content.",
        "Different heading\nUnique date content.",
        "Final heading\nUnique elderberry content.",
    ]
    assert strip_running_matter(pages) == pages


def test_repeated_body_with_folio_keeps_body_text() -> None:
    pages = [
        f"Chapter body {physical}. A useful explanation of the same topic and its application.\n{physical}"
        for physical in range(1, 6)
    ]
    cleaned = strip_running_matter(pages)
    assert all("A useful explanation" in page for page in cleaned)
    assert all(page.splitlines()[-1] != str(physical) for physical, page in enumerate(cleaned, 1))


def test_outlined_first_and_last_chapters_are_not_fallback_front_matter() -> None:
    pages = tuple(
        ParsedPage(i, str(i), "Useful chapter text. " * 4, "Useful chapter text. " * 4) for i in range(1, 9)
    )
    outlined = ParsedBook(pages, (OutlineEntry(1, "First", 1), OutlineEntry(1, "Last", 7)))
    assert suggest_page_range(outlined).included_pages == frozenset(range(1, 9))


def test_one_page_pdf_keeps_bookmark_and_printed_folio_in_layout_order(tmp_path: Path) -> None:
    path = tmp_path / "one-page.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 90), "First paragraph explains the central idea in enough detail to study.")
    page.insert_text((72, 700), "1")
    page.insert_text((72, 200), "Second paragraph develops the idea with a useful example.")
    doc.set_toc([[1, "Only chapter", 1]])
    doc.save(path)
    doc.close()

    parsed = parse_pdf(path)
    assert parsed.page_count == 1
    assert parsed.included_pages == frozenset({1})
    assert parsed.outline == (OutlineEntry(1, "Only chapter", 1),)
    assert parsed.pages[0].printed_number == "1"


def test_heading_only_pdf_uses_extracted_markdown_for_chapter_fallback(tmp_path: Path) -> None:
    path = tmp_path / "heading.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 90), "Chapter One", fontsize=22)
    page.insert_text(
        (72, 140), "A useful explanatory paragraph with enough text to study and cite.", fontsize=11
    )
    doc.save(path)
    doc.close()

    parsed = parse_pdf(path)
    assert parsed.pages[0].raw_markdown.startswith("# Chapter One\n")
    assert [(chapter.title, chapter.method) for chapter in detect_chapters(parsed)] == [
        ("Chapter One", "headings")
    ]


def test_non_pdf_text_file_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "not-a-pdf.txt"
    path.write_text("Plain text with content", encoding="utf-8")
    with pytest.raises(ValueError, match="nonempty PDF"):
        parse_pdf(path)


@pytest.mark.parametrize("failure", ("error", "wrong_page_count"))
def test_layout_extraction_failure_uses_pdf_text_layer(tmp_path: Path, monkeypatch, failure: str) -> None:
    import pymupdf4llm

    path = tmp_path / "fallback.pdf"
    doc = pymupdf.open()
    for physical in (1, 2):
        page = doc.new_page()
        page.insert_text((72, 90), f"Physical page {physical} has readable text for study and citation.")
    doc.save(path)
    plain = [page.get_text("text", sort=True) for page in doc]
    doc.close()

    def unavailable(*_args, **_kwargs):
        if failure == "error":
            raise RuntimeError("layout unavailable")
        return []

    monkeypatch.setattr(pymupdf4llm, "to_markdown", unavailable)
    parsed = parse_pdf(path)
    assert [page.raw_markdown for page in parsed.pages] == plain
    assert "Markdown layout extraction fell back to the PDF text layer." in parsed.warnings


def test_nested_outline_part_duplicate_titles_and_one_page_chapter(tmp_path: Path) -> None:
    path = tmp_path / "outlined.pdf"
    doc = pymupdf.open()
    for physical in range(1, 9):
        page = doc.new_page()
        body = (
            "Chapter A ........ 2\nChapter B ........ 4\nChapter C ........ 5"
            if physical == 2
            else f"Body of physical page {physical}. This page explains a useful concept in detail."
        )
        page.insert_text((72, 90), body)
        page.insert_text((72, 700), ("i", "ii")[physical - 1] if physical <= 2 else str(physical - 2))
    doc.set_toc(
        [
            [1, "Contents", 2],
            [1, "Part I: Basics", 3],
            [2, "Chapter A", 4],
            [3, "Deep Topic", 4],
            [2, "Chapter A", 5],
            [1, "Chapter B", 6],
            [1, "Chapter C", 7],
            [1, "Index", 8],
        ]
    )
    doc.save(path)
    doc.close()

    parsed = parse_pdf(path)
    assert [page.label for page in parsed.pages] == ["i", "ii", "1", "2", "3", "4", "5", "6"]
    assert [page.printed_number for page in parsed.pages] == ["i", "ii", "1", "2", "3", "4", "5", "6"]
    assert detect_toc_page(parsed.pages[1].raw_markdown)
    assert not parsed.pages[1].included and not parsed.pages[7].included
    chapters = detect_chapters(parsed)
    assert [(chapter.title, chapter.page_start, chapter.page_end) for chapter in chapters] == [
        ("Chapter A", 3, 4),
        ("Chapter A", 5, 5),
        ("Chapter B", 6, 6),
        ("Chapter C", 7, 7),
    ]


def test_hundreds_of_pages_keep_late_physical_chapter(tmp_path: Path) -> None:
    path = tmp_path / "large.pdf"
    doc = pymupdf.open()
    for physical in range(1, 241):
        page = doc.new_page()
        page.insert_text(
            (72, 90),
            f"Page {physical}. A useful explanation of the chapter topic and a second complete sentence.",
        )
    doc.set_toc([[1, "First", 1], [1, "Second", 121]])
    doc.save(path)
    doc.close()

    parsed = parse_pdf(path)
    assert parsed.page_count == 240
    assert parsed.outline == (OutlineEntry(1, "First", 1), OutlineEntry(1, "Second", 121))
    assert {1, 120, 121, 240} <= parsed.included_pages
    assert [(chapter.page_start, chapter.page_end) for chapter in detect_chapters(parsed)] == [
        (1, 120),
        (121, 240),
    ]


def test_fallback_windows_and_split_chapters_keep_titles_and_indices() -> None:
    two_headings = ParsedBook((ParsedPage(1, "1", "# First\nBody text.\n# Second\nMore body text.", ""),))
    assert [(chapter.title, chapter.method) for chapter in detect_chapters(two_headings)] == [
        ("First", "headings")
    ]
    plain_pages = tuple(ParsedPage(i, str(i), "Useful content. " * 20, "") for i in range(1, 33))
    windows = detect_chapters(ParsedBook(plain_pages))
    assert [(chapter.idx, chapter.title, chapter.page_start, chapter.page_end) for chapter in windows] == [
        (1, "Pages 1–15", 1, 15),
        (2, "Pages 16–30", 16, 30),
        (3, "Pages 31–32", 31, 32),
    ]

    long_pages = tuple(
        ParsedPage(i, str(i), f"Page {i} explains a useful idea. " * 10, "") for i in range(1, 7)
    )
    long_book = ParsedBook(long_pages, (OutlineEntry(1, "Long", 1),))
    assert detect_chapters(long_book, max_tokens=200)
    chapters = detect_chapters(long_book, max_tokens=300)
    assert [
        (
            chapter.idx,
            chapter.title,
            chapter.page_start,
            chapter.page_end,
            chapter.method,
            chapter.parent_idx,
            chapter.part,
            chapter.parts,
        )
        for chapter in chapters
    ] == [
        (1, "Long · Part 1", 1, 2, "outline", 1, 1, 3),
        (2, "Long · Part 2", 3, 4, "outline", 1, 2, 3),
        (3, "Long · Part 3", 5, 6, "outline", 1, 3, 3),
    ]


def test_chunks_keep_physical_page_bounds_and_omit_excluded_text() -> None:
    book = ParsedBook(
        (
            ParsedPage(1, "1", "Alpha concept.", ""),
            ParsedPage(2, "2", "Excluded text.", "", included=False),
            ParsedPage(3, "3", "Beta concept.", ""),
        ),
        (OutlineEntry(1, "Only", 1),),
    )
    chapters = detect_chapters(book, max_tokens=300)
    separate = make_chunks(book, chapters, target_tokens=1, max_tokens=100)
    assert [(chunk.chapter_idx, chunk.page_start, chunk.page_end, chunk.text) for chunk in separate] == [
        (1, 1, 1, "[p.1] Alpha concept."),
        (1, 3, 3, "[p.3] Beta concept."),
    ]
    combined = make_chunks(book, chapters, target_tokens=100, max_tokens=100)
    assert [(chunk.chapter_idx, chunk.page_start, chunk.page_end, chunk.text) for chunk in combined] == [
        (1, 1, 3, "[p.1] Alpha concept.\n\n[p.3] Beta concept."),
    ]


def test_range_reasons_and_page_override_validation() -> None:
    pages = tuple(ParsedPage(i, str(i), "Useful chapter text. " * 4, "") for i in range(1, 7))
    plain = ParsedBook(pages)
    suggestion = suggest_page_range(plain)
    assert suggestion.included_pages == frozenset({4})
    assert suggestion.excluded_reasons == {
        1: "Front matter (suggested)",
        2: "Front matter (suggested)",
        3: "Front matter (suggested)",
        5: "Back matter (suggested)",
        6: "Back matter (suggested)",
    }
    assert suggest_page_range(ParsedBook(pages[:5])).included_pages == frozenset(range(1, 6))
    near_empty = ParsedBook(
        (
            ParsedPage(1, "1", "a" * 29, ""),
            ParsedPage(2, "2", "b" * 30, ""),
        )
    )
    assert suggest_page_range(near_empty).excluded_reasons == {1: "Blank or near-empty"}
    all_empty = ParsedBook(
        (ParsedPage(1, "1", "", ""), ParsedPage(2, "2", "", "")), warnings=("Text layer missing",)
    )
    empty_suggestion = suggest_page_range(all_empty)
    assert (empty_suggestion.start, empty_suggestion.end) == (1, 2)
    assert empty_suggestion.warnings == ("Text layer missing",)
    with_front_matter = ParsedBook(
        pages,
        (
            OutlineEntry(1, "About the Author", 2),
            OutlineEntry(1, "Chapter One", 4),
            OutlineEntry(1, "Index", 6),
        ),
    )
    assert suggest_page_range(with_front_matter).excluded_reasons == {
        1: "Cover and title pages",
        2: "About the Author",
        3: "About the Author",
        6: "Index",
    }
    last_page_front_matter = ParsedBook(pages, (OutlineEntry(1, "Contents", 6),))
    assert suggest_page_range(last_page_front_matter).excluded_reasons == {
        **{page: "Cover and title pages" for page in range(1, 6)},
        6: "Contents",
    }
    for invalid in (0, 7):
        with pytest.raises(ValueError, match="outside the PDF"):
            select_pages(plain, 2, 5, include_overrides={invalid})
        with pytest.raises(ValueError, match="outside the PDF"):
            select_pages(plain, 2, 5, exclude_overrides={invalid: "Choice"})
    chosen = select_pages(plain, 2, 5, include_overrides={1}, exclude_overrides={3: "Choice"})
    assert [page.exclusion_reason for page in chosen.pages] == [
        None,
        None,
        "Choice",
        None,
        None,
        "Outside selected range",
    ]
    assert chosen.included_pages == frozenset({1, 2, 4, 5})


def test_duplicate_pdf_labels_do_not_resolve_contents_to_arbitrary_page(tmp_path: Path) -> None:
    path = tmp_path / "duplicate-labels.pdf"
    doc = pymupdf.open()
    for physical in range(1, 5):
        page = doc.new_page()
        body = (
            "Chapter One ........ 1\nChapter Two ........ 2"
            if physical == 1
            else f"Chapter body {physical}. A useful explanation of the topic and its application."
        )
        page.insert_text((72, 90), body)
    doc.set_page_labels(
        [
            {"startpage": 0, "prefix": "", "style": "r", "firstpagenum": 1},
            {"startpage": 1, "prefix": "", "style": "D", "firstpagenum": 1},
            {"startpage": 2, "prefix": "", "style": "D", "firstpagenum": 1},
            {"startpage": 3, "prefix": "", "style": "D", "firstpagenum": 2},
        ]
    )
    doc.save(path)
    doc.close()

    parsed = parse_pdf(path)
    assert parsed.physical_for_label("1") is None
    assert detect_toc_page(parsed.pages[0].raw_markdown)
    assert [(entry.printed_label, entry.page) for entry in parsed.toc_entries] == [("1", None), ("2", 4)]
