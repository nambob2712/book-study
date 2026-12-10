from __future__ import annotations

from pathlib import Path

import pymupdf

from app.pdf_ingest import (
    _restore_code_layout,
    OutlineEntry,
    ParsedBook,
    ParsedPage,
    TocEntry,
    capture_printed_number,
    detect_chapters,
    detect_index_page,
    detect_toc_page,
    is_excluded_title,
    make_chunks,
    parse_index_page,
    parse_pdf,
    parse_toc_page,
    select_pages,
    strip_running_matter,
    suggest_page_range,
)


def _book(path: Path) -> Path:
    doc = pymupdf.open()
    bodies = [
        "A study of chapter material and useful explanations. " * 4,
        "Chapter One ........ 1\nChapter Two ........ 3\nIndex ........ 5",
        "Chapter One\nAlpha is the first concept. " * 7,
        "Alpha has several examples and one careful definition. " * 7,
        "Chapter Two\nBeta builds on Alpha. " * 9,
        "Beta appears in practical examples. " * 8,
        "Alpha, 1, 2\nBeta, 3, 4\nExamples, 2, 4",
        "Copyright notice and publishing details. " * 5,
    ]
    for index, body in enumerate(bodies, 1):
        page = doc.new_page()
        page.insert_text((60, 50), "Learning Guide", fontsize=10)
        page.insert_text((60, 90), body, fontsize=10)
        if 3 <= index <= 7:
            page.insert_text((300, 760), str(index - 2), fontsize=10)
    doc.set_toc([[1, "Chapter One", 3], [1, "Chapter Two", 5], [1, "Index", 7]])
    doc.save(path)
    doc.close()
    return path


def test_parse_range_labels_toc_and_index(tmp_path: Path) -> None:
    parsed = parse_pdf(_book(tmp_path / "temporary.pdf"))
    assert parsed.page_count == 8
    assert parsed.pages[2].label == "1"
    assert parsed.pages[3].label == "2"
    assert parsed.physical_for_label("3") == 5
    assert any(entry.title == "Chapter Two" and entry.page == 5 for entry in parsed.toc_entries)
    assert any(term.term == "Alpha" and {3, 4} <= set(term.pages) for term in parsed.index_terms)
    assert not parsed.pages[1].included and parsed.pages[1].exclusion_reason == "Contents"
    assert not parsed.pages[6].included and parsed.pages[6].exclusion_reason == "Index"
    assert parsed.pages[2].included
    chapters = detect_chapters(parsed)
    assert [(c.title, c.page_start, c.page_end, c.method) for c in chapters] == [
        ("Opening", 1, 1, "outline"),
        ("Chapter One", 3, 4, "outline"),
        ("Chapter Two", 5, 6, "outline"),
    ]


def test_parse_preserves_indented_code_callouts_and_page_boundaries(tmp_path: Path) -> None:
    path = tmp_path / "code-layout.pdf"
    doc = pymupdf.open()
    first = doc.new_page()
    first.insert_text(
        (72, 72), "Example prose explains why indentation matters. Read the code below.", fontname="helv"
    )
    first.insert_text((72, 112), 'if ready:\n    print("ready")', fontname="cour")
    first.insert_text((63, 152), "u", fontname="zadb")
    first.insert_text((72, 152), ' print("next")', fontname="cour")
    second = doc.new_page()
    second.insert_text(
        (72, 72), '    print("continued on page two")\nelse:\n    print("wait")', fontname="cour"
    )
    second.insert_text(
        (72, 140), "Closing prose stays with its physical page and explains the example.", fontname="helv"
    )
    doc.save(path)
    doc.close()

    parsed = parse_pdf(path)
    assert parsed.page_count == 2
    first_lines = parsed.pages[0].markdown.splitlines()
    second_lines = parsed.pages[1].markdown.splitlines()
    if_indent = next(len(line) - len(line.lstrip(" ")) for line in first_lines if line.strip() == "if ready:")
    ready_indent = next(
        len(line) - len(line.lstrip(" ")) for line in first_lines if line.strip() == 'print("ready")'
    )
    else_indent = next(len(line) - len(line.lstrip(" ")) for line in second_lines if line.strip() == "else:")
    wait_indent = next(
        len(line) - len(line.lstrip(" ")) for line in second_lines if line.strip() == 'print("wait")'
    )
    assert ready_indent > if_indent
    assert wait_indent > else_indent
    assert any(line.strip() == 'print("next")' for line in first_lines)
    assert not any(line.strip().startswith('u print("next")') for line in first_lines)
    assert any(line.strip() == 'print("continued on page two")' for line in second_lines)
    assert "continued on page two" not in parsed.pages[0].markdown
    assert "Example prose explains why indentation matters." in parsed.pages[0].markdown
    assert "Closing prose stays with its physical page" in parsed.pages[1].markdown


def test_code_layout_recovers_nested_indentation_from_positions() -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "if outer:", fontname="cour")
    page.insert_text((96, 88), "if inner:", fontname="cour")
    page.insert_text((120, 104), 'print("nested")', fontname="cour")
    flattened = 'if outer:\nif inner:\nprint("nested")\n'

    lines = _restore_code_layout(page, flattened, page.get_text(sort=True)).splitlines()
    indents = [len(line) - len(line.lstrip(" ")) for line in lines]
    assert indents[0] == 0
    assert indents[1] >= 4
    assert indents[2] >= 7
    assert indents[2] > indents[1]
    doc.close()


def test_code_layout_preserves_multiplication_when_markdown_looks_emphasized() -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "if ready:\n    product = a *b* c", fontname="cour")
    flattened = "if ready:\nproduct = a *b* c\n"

    lines = _restore_code_layout(page, flattened, page.get_text(sort=True)).splitlines()
    assert lines[0] == "if ready:"
    assert lines[1] == "    product = a *b* c"
    doc.close()


def test_code_layout_does_not_swap_distinct_python_tokens() -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "result = foo_bar\nresult = foobar", fontname="cour")
    page.insert_text((72, 120), "product = a*b\nproduct = ab", fontname="cour")
    reordered = "result = foobar\nresult = foo_bar\nproduct = ab\nproduct = a*b\n"

    assert _restore_code_layout(page, reordered, page.get_text(sort=True)) == reordered
    doc.close()


def test_code_layout_leaves_ambiguous_prose_match_alone() -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), 'print("ready")', fontname="helv")
    page.insert_text((72, 112), '    print("ready")', fontname="cour")
    flattened = 'print("ready")\nprint("ready")\n'

    assert _restore_code_layout(page, flattened, page.get_text(sort=True)) == flattened
    doc.close()


def test_code_layout_leaves_an_omitted_duplicate_unassigned() -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), '    print("same")', fontname="cour")
    page.insert_text((72, 112), 'print("same")', fontname="cour")
    only_second_survived = 'print("same")\n'

    assert _restore_code_layout(page, only_second_survived, page.get_text(sort=True)) == only_second_survived
    doc.close()


def test_code_layout_leaves_an_omitted_nested_duplicate_unassigned() -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), 'if ready:\n    print("same")', fontname="cour")
    page.insert_text((72, 112), 'print("same")', fontname="cour")
    only_top_level_survived = 'if ready:\nprint("same")\n'

    assert (
        _restore_code_layout(page, only_top_level_survived, page.get_text(sort=True))
        == only_top_level_survived
    )
    doc.close()


def test_code_layout_keeps_literal_spaces_and_case_distinct() -> None:
    for omitted, surviving in [
        ('print("a b")', 'print("ab")'),
        ("Foo = value", "foo = value"),
        ("return value", "returnvalue"),
        ("import os", "importos"),
    ]:
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 72), omitted, fontname="cour")
        page.insert_text((72, 112), surviving, fontname="cour")
        assert _restore_code_layout(page, surviving + "\n", page.get_text(sort=True)) == surviving + "\n"
        doc.close()


def test_code_layout_preserves_indentation_on_isolated_callout() -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((63, 72), "u", fontname="zadb")
    page.insert_text((72, 72), '    print("next")', fontname="cour")

    assert (
        _restore_code_layout(page, 'u    print("next")\n', page.get_text(sort=True)) == '    print("next")\n'
    )
    doc.close()


def test_code_layout_does_not_turn_a_comment_into_an_omitted_callout_line() -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((63, 72), "u", fontname="zadb")
    page.insert_text((72, 72), 'print("ready")', fontname="cour")
    page.insert_text((72, 112), '#print("ready")', fontname="cour")
    only_comment_survived = '#print("ready")\n'

    assert (
        _restore_code_layout(page, only_comment_survived, page.get_text(sort=True)) == only_comment_survived
    )
    doc.close()


def test_code_layout_keeps_clear_fixed_pitch_lines_separate_from_prose() -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 72), "Preface", fontname="helv")
    page.insert_text((120, 112), "import os", fontname="cour")
    flattened = "Preface\nimport os\n"

    assert _restore_code_layout(page, flattened, page.get_text(sort=True)) == "Preface\n  import os\n"
    doc.close()


def test_folios_recorded_before_repeated_footer_stripped() -> None:
    pages = [f"Running title\nUseful body {n}\n{n}" for n in (1, 2, 3, 4)]
    assert capture_printed_number(pages[0]) == "1"
    cleaned = strip_running_matter(pages)
    assert all("Running title" not in page for page in cleaned)
    assert all(page.splitlines()[-1] != str(i) for i, page in enumerate(cleaned, 1))


def test_running_matter_cleanup_keeps_first_code_line_indentation() -> None:
    pages = ["\n  import os\nBody one\n", "\n  print('x')\nBody two\n", "\n  return value\nBody three\n"]
    cleaned = strip_running_matter(pages)
    assert [page.splitlines()[0] for page in cleaned] == ["  import os", "  print('x')", "  return value"]


def test_toc_and_index_detection_parsing() -> None:
    toc = "First chapter ........ 12\nSecond chapter ........ 24\nThird chapter ........ 31"
    index = "systems, 12, 24–26\nqueues, 41, 43\nmodels, 7, 8"
    assert detect_toc_page(toc)
    assert [entry.printed_label for entry in parse_toc_page(toc)] == ["12", "24", "31"]
    assert detect_index_page(index)
    assert parse_index_page(index)[0] == ("systems", ("12", "24", "25", "26"))


def test_range_override_and_no_signal_fallback() -> None:
    pages = tuple(ParsedPage(i, str(i), "Useful body " * 10, "Useful body " * 10) for i in range(1, 9))
    book = ParsedBook(pages)
    suggestion = suggest_page_range(book)
    assert suggestion.included_pages == frozenset({4, 5, 6})
    chosen = select_pages(book, 2, 7, include_overrides={1}, exclude_overrides={5: "User choice"})
    assert chosen.included_pages == frozenset({1, 2, 3, 4, 6, 7})
    assert chosen.pages[4].exclusion_reason == "User choice"

    preselected = select_pages(book, 1, 8, exclude_overrides={3: "Contents"})
    changed_range = select_pages(preselected, 1, 8)
    assert not changed_range.pages[2].included
    assert changed_range.pages[2].exclusion_reason == "Contents"


def test_chapter_fallback_order_and_chunk_spans() -> None:
    pages = tuple(
        ParsedPage(
            i,
            str(i),
            f"# Heading {i}\n" + "Long content. " * 100,
            f"# Heading {i}\n" + "Long content. " * 100,
        )
        for i in range(1, 34)
    )
    outline = (OutlineEntry(1, "Outline A", 1), OutlineEntry(1, "Outline B", 17))
    toc = (TocEntry("TOC A", "1", 1), TocEntry("TOC B", "17", 17))
    assert detect_chapters(ParsedBook(pages, outline, toc))[0].method == "outline"
    assert detect_chapters(ParsedBook(pages, (), toc))[0].method == "toc"
    assert detect_chapters(ParsedBook(pages))[0].method == "headings"
    title_only = list(pages)
    title_only[0] = ParsedPage(
        1, "1", "# Chapter title", "# Chapter title", included=False, exclusion_reason="Blank or near-empty"
    )
    advanced = detect_chapters(ParsedBook(tuple(title_only), (OutlineEntry(1, "Chapter title", 1),)))
    assert advanced[0].page_start == 2 and advanced[0].method == "outline"
    plain = tuple(ParsedPage(p.page, p.label, p.markdown.replace("# ", ""), p.raw_markdown) for p in pages)
    windows = detect_chapters(ParsedBook(plain))
    assert [c.page_start for c in windows] == [1, 16, 31]

    book = ParsedBook(
        tuple(
            ParsedPage(
                i,
                str(i),
                "A useful explanation. " * 1000,
                "A useful explanation. " * 1000,
                included=i != 2,
                exclusion_reason="excluded" if i == 2 else None,
            )
            for i in range(1, 5)
        ),
        (OutlineEntry(1, "Long chapter", 1),),
    )
    chapters = detect_chapters(book, max_tokens=6_000)
    assert len(chapters) > 1 and all(c.parts > 1 for c in chapters)
    chunks = make_chunks(book, chapters)
    assert chunks
    assert all(chunk.page_start != 2 and chunk.page_end != 2 for chunk in chunks)
    assert all(chunk.chapter_idx in {chapter.idx for chapter in chapters} for chunk in chunks)
    assert all(len(chunk.text) < 4_000 for chunk in chunks)

    huge_page = ParsedPage(
        1, "1", "# First\n" + "First sentence. " * 2000 + "\n# Second\n" + "Second sentence. " * 2000, ""
    )
    one_page_book = ParsedBook((huge_page,), (OutlineEntry(1, "One", 1),))
    split = detect_chapters(one_page_book, max_tokens=3_000)
    assert len(split) >= 2
    assert all(part.page_start == part.page_end == 1 for part in split)
    assert sum(end - start for part in split for _, start, end in part.slices) == len(huge_page.markdown)


def test_scanned_pdf_warns_without_crashing(tmp_path: Path) -> None:
    path = tmp_path / "scan.pdf"
    doc = pymupdf.open()
    for _ in range(4):
        doc.new_page()
    doc.save(path)
    doc.close()
    parsed = parse_pdf(path)
    assert any("scanned PDF" in warning for warning in parsed.warnings)
    assert parsed.included_pages == frozenset()
    assert detect_chapters(parsed) == []


def test_front_matter_title_variants() -> None:
    for title in (
        "Brief Contents",
        "Contents in Detail",
        "Table of Contents",
        "Contents at a Glance",
        "Praise for Automate the Boring Stuff",
        "Also by Al Sweigart",
        "About the Authors",
        "Acknowledgments",
        "Index",
    ):
        assert is_excluded_title(title), title
    for title in (
        "Introduction",
        "Folder Contents and Paths",
        "Chapter 9: Organizing Files",
        "Part I: Python Programming Basics",
        "Appendix C: Practice Question Answers",
    ):
        assert not is_excluded_title(title), title


def test_toc_lines_with_spaced_leaders_and_bold_markers() -> None:
    toc = (
        "**Part I: Basics . . . . . . . . . . . . . . . .** **11**\n"
        "Chapter 1: Python Basics . . . . . . . . . . . . . . . . . . . . . . 13\n"
        "Acknowledgments . . . . . . . . . . . . . . . . . . . . . . . . . . xxiii"
    )
    assert detect_toc_page(toc)
    assert [(entry.title, entry.printed_label) for entry in parse_toc_page(toc)] == [
        ("Part I: Basics", "11"),
        ("Chapter 1: Python Basics", "13"),
        ("Acknowledgments", "xxiii"),
    ]


def _plain_pages(count: int) -> tuple[ParsedPage, ...]:
    return tuple(ParsedPage(i, str(i), "Body text. " * 50, "Body text. " * 50) for i in range(1, count + 1))


def test_part_containers_open_into_their_chapters() -> None:
    outline = (
        OutlineEntry(1, "Introduction", 1),
        OutlineEntry(2, "Who this is for", 2),
        OutlineEntry(1, "Part I: Basics", 5),
        OutlineEntry(2, "Chapter 1: Values", 7),
        OutlineEntry(3, "References", 9),
        OutlineEntry(2, "Chapter 2: Flow", 15),
        OutlineEntry(1, "Part II: Tasks", 22),
        OutlineEntry(2, "Chapter 3: Files", 23),
        OutlineEntry(1, "Appendix A: Setup", 35),
        OutlineEntry(2, "Installing", 36),
    )
    book = ParsedBook(_plain_pages(40), outline)
    chapters = detect_chapters(book)
    # Part title pages open the part's first chapter; non-part entries keep
    # their own sections inside them.
    assert [(c.title, c.page_start, c.page_end) for c in chapters] == [
        ("Introduction", 1, 4),
        ("Chapter 1: Values", 5, 14),
        ("Chapter 2: Flow", 15, 21),
        ("Chapter 3: Files", 22, 34),
        ("Appendix A: Setup", 35, 40),
    ]
    # A nested "References" section is chapter content, not back matter.
    assert 9 not in suggest_page_range(book).excluded_reasons


def test_unbookmarked_pages_before_front_matter_are_cover_pages() -> None:
    pages = _plain_pages(20)
    outline = (OutlineEntry(1, "About the Author", 4), OutlineEntry(1, "Chapter 1", 6))
    reasons = suggest_page_range(ParsedBook(pages, outline)).excluded_reasons
    assert [reasons.get(p) for p in range(1, 7)] == (
        ["Cover and title pages"] * 3 + ["About the Author"] * 2 + [None]
    )
    preface_first = (OutlineEntry(1, "Preface", 4), OutlineEntry(1, "Chapter 1", 6))
    assert (
        suggest_page_range(ParsedBook(pages, preface_first)).excluded_reasons.get(1)
        != "Cover and title pages"
    )


def test_nested_index_bookmarks_do_not_stop_index_exclusion() -> None:
    outline = (
        OutlineEntry(1, "Chapter 1", 1),
        OutlineEntry(1, "Index", 5),
        OutlineEntry(2, "A", 5),
        OutlineEntry(2, "B", 7),
    )
    reasons = suggest_page_range(ParsedBook(_plain_pages(10), outline)).excluded_reasons
    assert all(reasons.get(page) == "Index" for page in range(5, 11))
