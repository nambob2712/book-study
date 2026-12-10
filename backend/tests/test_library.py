from __future__ import annotations

from pathlib import Path

import fitz
import numpy as np

from app.db import Database
from app.library import apply_page_choices, estimate_ingest, index_book, register_book
from app.model_catalog import MODELS
from app.pdf_ingest import parse_pdf


def _fixture(path: Path) -> None:
    doc = fitz.open()
    for number in range(1, 5):
        page = doc.new_page()
        page.insert_text(
            (50, 50),
            "\n".join(f"Chapter {number}. Durable concepts on this page {line}." for line in range(1, 9)),
        )
    doc.save(path)
    doc.close()


def _embed(texts: list[str]):
    for text in texts:
        yield np.array([float(len(text) % 37 + 1), 1.0], dtype=np.float32)


def test_register_index_duplicate_and_excluded_page(tmp_path: Path) -> None:
    pdf = tmp_path / "book.pdf"
    _fixture(pdf)
    parsed = parse_pdf(pdf)
    db = Database(tmp_path / "data")
    db.initialize()
    book, duplicate = register_book(
        db,
        pdf,
        parsed,
        included_pages=[2, 3],
        ingest_model="gpt-6-luna",
        chat_model="gpt-6-luna",
    )
    assert duplicate is False
    assert db.get_book(str(book["id"])) is not None
    assert index_book(db, str(book["id"]), embedder=_embed) > 0
    assert {row["page"] for row in db.list_pages(str(book["id"]), included_only=True)} == {2, 3}
    assert [bool(row["label_uncertain"]) for row in db.list_pages(str(book["id"]))] == [
        page.label_uncertain for page in parsed.pages
    ]
    assert all(row["page_start"] >= 2 and row["page_end"] <= 3 for row in db.list_chunks(str(book["id"])))
    again, duplicate = register_book(
        db,
        pdf,
        parsed,
        included_pages=[1, 2, 3, 4],
        ingest_model="gpt-6-luna",
        chat_model="gpt-6-luna",
    )
    assert duplicate is True
    assert again["id"] == book["id"]
    assert {row["page"] for row in db.list_pages(str(book["id"]), included_only=True)} == {2, 3}
    estimate = estimate_ingest(apply_page_choices(parsed, [2, 3]), MODELS["gpt-6-luna"])
    assert estimate["cost_usd"] > 0
