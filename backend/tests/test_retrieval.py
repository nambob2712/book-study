from __future__ import annotations

import sqlite3
from pathlib import Path

from app.pdf_ingest import Chunk
from app.retrieval import hybrid_search, index_chunks, rrf_merge


def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    migration = Path(__file__).parents[1] / "migrations" / "001_initial.sql"
    conn.executescript(migration.read_text(encoding="utf-8"))
    for book_id in ("one", "two"):
        conn.execute("INSERT INTO books(id,title,page_count) VALUES (?,?,?)", (book_id, book_id, 20))
        for idx in (1, 2):
            conn.execute(
                "INSERT INTO chapters(book_id,idx,title,page_start,page_end) VALUES (?,?,?,?,?)",
                (book_id, idx, f"Chapter {idx}", 1 if idx == 1 else 11, 10 if idx == 1 else 20),
            )
    return conn


def _embed(texts: list[str]) -> list[list[float]]:
    return [[1.0, 0.0] if "orchard" in text.lower() else [0.0, 1.0] for text in texts]


def test_rrf_scores_and_deduplication() -> None:
    scores = rrf_merge([[1, 2, 1], [2, 3]])
    assert scores[2] > scores[1] > scores[3]


def test_hybrid_search_is_book_scoped_and_chapter_biased() -> None:
    conn = _db()
    index_chunks(
        conn,
        "one",
        [
            Chunk(1, 2, 2, "[p.2] Orchard trees need careful pruning."),
            Chunk(2, 12, 12, "[p.12] Orchard soil needs water."),
            Chunk(2, 13, 13, "[p.13] A different subject."),
        ],
        embedder=_embed,
    )
    index_chunks(conn, "two", [Chunk(1, 2, 2, "[p.2] Orchard belongs to another book.")], embedder=_embed)
    hits = hybrid_search(conn, "one", "orchard", current_chapter_idx=2, embedder=_embed)
    assert len(hits) >= 2
    assert all("another book" not in hit.text for hit in hits)
    assert hits[0].chapter_idx == 2
    assert hits[0].fts_rank is not None and hits[0].vector_rank is not None
    assert hybrid_search(conn, "one", "", embedder=_embed) == []

    index_chunks(conn, "one", [Chunk(1, 3, 3, "[p.3] A replacement chunk.")], embedder=_embed)
    assert "pruning" not in " ".join(
        hit.text for hit in hybrid_search(conn, "one", "pruning", embedder=_embed)
    )
