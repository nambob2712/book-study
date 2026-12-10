from __future__ import annotations

from hypothesis import given, settings, strategies as st

from app.citations import book_document, citation_to_page, retrieved_document


@settings(max_examples=30, deadline=None, derandomize=True)
@given(data=st.data(), count=st.integers(min_value=1, max_value=12))
def test_book_citations_follow_included_physical_page_boundaries(data: st.DataObject, count: int) -> None:
    included = data.draw(st.sets(st.integers(1, count), min_size=1), label="included")
    rows = [
        {
            "page": physical,
            "markdown": f"Text for physical page {physical}.",
            "included": physical in included,
        }
        for physical in range(count, 0, -1)
    ]
    source = book_document(rows, cache=False)
    assert source is not None
    assert "cache_control" not in source.document
    expected_pages = sorted(included)
    expected_texts = [f"Text for physical page {physical}." for physical in expected_pages]
    full_text = source.document["source"]["data"]
    assert full_text == "\n\n".join(expected_texts)
    expected_starts = []
    offset = 0
    for physical, body in zip(expected_pages, expected_texts, strict=True):
        expected_starts.append((offset, physical))
        raw = {
            "type": "char_location",
            "document_index": 0,
            "start_char_index": offset,
            "end_char_index": offset + len(body),
            "cited_text": body,
        }
        citation = citation_to_page(raw, source)
        assert citation is not None and citation["verified"]
        assert citation["pages"] == [physical]
        offset += len(body) + 2
    assert source.page_starts == tuple(expected_starts)

    all_pages = citation_to_page(
        {
            "type": "char_location",
            "document_index": 0,
            "start_char_index": 0,
            "end_char_index": len(full_text),
            "cited_text": full_text,
        },
        source,
    )
    assert all_pages is not None and all_pages["verified"]
    assert all_pages["pages"] == expected_pages
    assert all_pages["page_start"] == expected_pages[0]
    assert all_pages["page_end"] == expected_pages[-1]
    assert (
        citation_to_page(
            {
                "type": "char_location",
                "document_index": 0,
                "start_char_index": len(full_text),
                "end_char_index": len(full_text) + 1,
                "cited_text": "x",
            },
            source,
        )
        is None
    )


@settings(max_examples=30, deadline=None, derandomize=True)
@given(data=st.data(), pages=st.lists(st.integers(1, 30), min_size=1, max_size=8))
def test_retrieved_blocks_keep_selected_source_order_and_page_set(
    data: st.DataObject, pages: list[int]
) -> None:
    included = data.draw(st.sets(st.sampled_from(pages), min_size=1), label="included")
    chunk = " ".join(
        f"[p.{page}] Passage {index} on physical page {page}." for index, page in enumerate(pages)
    )
    source = retrieved_document([chunk], included)
    assert source is not None
    selected = [
        (page, f"Passage {index} on physical page {page}.")
        for index, page in enumerate(pages)
        if page in included
    ]
    assert source.block_pages == tuple(page for page, _ in selected)
    assert [block["text"] for block in source.document["source"]["content"]] == [body for _, body in selected]
    cited = citation_to_page(
        {
            "type": "content_block_location",
            "document_index": 0,
            "start_block_index": 0,
            "end_block_index": len(selected),
            "cited_text": " ".join(body for _, body in selected),
        },
        source,
    )
    assert cited is not None and cited["verified"]
    assert cited["pages"] == sorted(set(page for page, _ in selected))
    assert cited["page_start"] == min(included)
    assert cited["page_end"] == max(included)


def test_citation_locations_reject_wrong_document_empty_span_and_text_mismatch() -> None:
    book = book_document(
        [
            {"page": 2, "markdown": "First page.", "included": True},
            {"page": 9, "markdown": "Second page.", "included": True},
        ]
    )
    retrieved = retrieved_document(["[p.9] Second page. [p.2] First page."], {2, 9})
    assert book is not None and retrieved is not None
    for source, location_type, start_key, end_key in (
        (book, "char_location", "start_char_index", "end_char_index"),
        (retrieved, "content_block_location", "start_block_index", "end_block_index"),
    ):
        base = {
            "type": location_type,
            "document_index": 0,
            start_key: 0,
            end_key: 1,
            "cited_text": "mismatch",
        }
        assert citation_to_page({**base, "document_index": 1}, source) is None
        assert citation_to_page({**base, end_key: 0}, source) is None
        assert citation_to_page({**base, start_key: -1}, source) is None
        assert citation_to_page({**base, "cited_text": " "}, source) is None
        mismatch = citation_to_page(base, source)
        assert mismatch is not None and not mismatch["verified"]
        assert mismatch["verification_error"] == "cited_text_mismatch"


def test_character_location_at_page_start_does_not_claim_previous_page() -> None:
    source = book_document(
        [
            {"page": 1, "markdown": "A", "included": True},
            {"page": 5, "markdown": "B", "included": True},
        ]
    )
    assert source is not None
    second_start = source.page_starts[1][0]
    citation = citation_to_page(
        {
            "type": "char_location",
            "document_index": 0,
            "start_char_index": second_start,
            "end_char_index": second_start + 1,
            "cited_text": "B",
        },
        source,
    )
    assert citation is not None and citation["pages"] == [5]


def test_character_location_over_separator_claims_only_pages_with_text() -> None:
    source = book_document(
        [
            {"page": 1, "markdown": "A", "included": True},
            {"page": 5, "markdown": "B", "included": True},
        ]
    )
    assert source is not None
    for start, end, expected in ((0, 3, [1]), (1, 4, [5])):
        text = source.document["source"]["data"][start:end]
        citation = citation_to_page(
            {
                "type": "char_location",
                "document_index": 0,
                "start_char_index": start,
                "end_char_index": end,
                "cited_text": text,
            },
            source,
        )
        assert citation is not None and citation["verified"]
        assert citation["pages"] == expected


def test_citable_documents_keep_the_provider_payload_shape() -> None:
    book = book_document([{"page": 5, "markdown": "Book text", "included": True}])
    retrieved = retrieved_document(["[p.5] Retrieved text"], {5})
    assert book is not None and retrieved is not None
    assert book.document == {
        "type": "document",
        "source": {"type": "text", "media_type": "text/plain", "data": "Book text"},
        "citations": {"enabled": True},
        "cache_control": {"type": "ephemeral", "ttl": "1h"},
    }
    assert retrieved.document == {
        "type": "document",
        "source": {"type": "content", "content": [{"type": "text", "text": "Retrieved text"}]},
        "citations": {"enabled": True},
    }
    assert book_document([{"page": 5, "markdown": "", "included": True}]) is None
    after_blank = book_document(
        [
            {"page": 1, "markdown": "First", "included": True},
            {"page": 2, "markdown": "", "included": True},
            {"page": 3, "markdown": "Last", "included": True},
        ]
    )
    assert after_blank is not None
    assert after_blank.document["source"]["data"] == "First\n\nLast"
    assert after_blank.page_starts == ((0, 1), (7, 3))


def test_citation_location_rejects_wrong_kind_and_noninteger_indices() -> None:
    book = book_document([{"page": 5, "markdown": "Book text", "included": True}])
    retrieved = retrieved_document(["[p.5] Retrieved text"], {5})
    assert book is not None and retrieved is not None
    book_location = {
        "type": "char_location",
        "document_index": 0,
        "start_char_index": 0,
        "end_char_index": 4,
        "cited_text": "Book",
    }
    retrieved_location = {
        "type": "content_block_location",
        "document_index": 0,
        "start_block_index": 0,
        "end_block_index": 1,
        "cited_text": "Retrieved text",
    }
    assert citation_to_page({**book_location, "type": "content_block_location"}, book) is None
    assert citation_to_page({**retrieved_location, "type": "char_location"}, retrieved) is None
    for field in ("start_char_index", "end_char_index"):
        assert citation_to_page({**book_location, field: 0.5}, book) is None
    for field in ("start_block_index", "end_block_index"):
        assert citation_to_page({**retrieved_location, field: 0.5}, retrieved) is None
    assert citation_to_page(book_location, book)["branch"] == "book"
    assert citation_to_page(book_location, book)["document_kind"] == "book"
    assert citation_to_page(retrieved_location, retrieved)["branch"] == "retrieved"
    assert citation_to_page(retrieved_location, retrieved)["document_kind"] == "retrieved"


def test_retrieved_citation_rejects_text_not_present_in_the_source() -> None:
    source = retrieved_document(["[p.5] alpha beta"], {5})
    assert source is not None
    citation = citation_to_page(
        {
            "type": "content_block_location",
            "document_index": 0,
            "start_block_index": 0,
            "end_block_index": 1,
            "cited_text": "alphaXX",
        },
        source,
    )
    assert citation is not None and not citation["verified"]
    assert citation["verification_error"] == "cited_text_mismatch"
