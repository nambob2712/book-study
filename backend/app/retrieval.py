"""SQLite FTS5 + local fastembed search with reciprocal-rank fusion."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import re
import sqlite3
from typing import Any, Callable, Iterable, Sequence

import numpy as np

from .pdf_ingest import Chunk


Embedder = Callable[[Sequence[str]], Iterable[Sequence[float]]] | Any


@dataclass(frozen=True)
class SearchHit:
    chunk_id: int
    chapter_idx: int
    page_start: int
    page_end: int
    text: str
    score: float
    fts_rank: int | None = None
    vector_rank: int | None = None


@lru_cache(maxsize=1)
def default_embedder() -> Any:
    """Download the configured local model once on first use, never at import."""
    from fastembed import TextEmbedding

    return TextEmbedding(model_name="BAAI/bge-small-en-v1.5")


def _embed(texts: Sequence[str], embedder: Embedder | None = None) -> np.ndarray:
    model = default_embedder() if embedder is None else embedder
    vectors = model.embed(texts) if hasattr(model, "embed") else model(texts)
    matrix = np.asarray(list(vectors), dtype=np.float32)
    if matrix.ndim != 2 or matrix.shape[0] != len(texts):
        raise ValueError("Embedder returned the wrong vector shape")
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.maximum(norms, 1e-12)


def ensure_fts(conn: sqlite3.Connection) -> None:
    """Create the FTS companion for the root-owned `chunks` table."""
    conn.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5("
        "book_id UNINDEXED, text, tokenize='porter unicode61')"
    )


def index_chunks(
    conn: sqlite3.Connection,
    book_id: str,
    chunks: Sequence[Chunk],
    *,
    embedder: Embedder | None = None,
    replace_existing: bool = True,
) -> list[int]:
    """Insert chunks and normalized float32 vectors in the caller's transaction.

    The caller owns the transaction and can roll it back if ingest is interrupted.
    `chunks` must have the columns in plan §6. No database commit happens here.
    """
    ensure_fts(conn)
    vectors = _embed([chunk.text for chunk in chunks], embedder) if chunks else np.empty((0, 0))
    if replace_existing:
        conn.execute("DELETE FROM chunks WHERE book_id = ?", (book_id,))
    rowids: list[int] = []
    for chunk, vector in zip(chunks, vectors, strict=True):
        cursor = conn.execute(
            "INSERT INTO chunks(book_id, chapter_idx, page_start, page_end, text, embedding) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                book_id,
                chunk.chapter_idx,
                chunk.page_start,
                chunk.page_end,
                chunk.text,
                vector.astype(np.float32, copy=False).tobytes(),
            ),
        )
        assert cursor.lastrowid is not None
        rowid = int(cursor.lastrowid)
        rowids.append(rowid)
    return rowids


def rrf_merge(
    rankings: Sequence[Sequence[int]],
    *,
    weights: Sequence[float] | None = None,
    rank_constant: int = 60,
) -> dict[int, float]:
    """Fuse ordered id lists. Larger score is better; duplicate ids count once/list."""
    if weights is None:
        weights = [1.0] * len(rankings)
    if len(weights) != len(rankings) or rank_constant < 1:
        raise ValueError("Invalid RRF weights or rank_constant")
    scores: dict[int, float] = {}
    for ranking, weight in zip(rankings, weights, strict=True):
        for rank, chunk_id in enumerate(dict.fromkeys(ranking), 1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + weight / (rank_constant + rank)
    return scores


def _fts_query(text: str) -> str:
    # FTS syntax is never taken from the question. Quoting also handles reserved words.
    words = re.findall(r"[\w]+", text.casefold(), re.UNICODE)
    return " OR ".join('"' + word.replace('"', '""') + '"' for word in words[:24])


def hybrid_search(
    conn: sqlite3.Connection,
    book_id: str,
    query: str,
    *,
    current_chapter_idx: int | None = None,
    k: int = 5,
    embedder: Embedder | None = None,
    candidate_limit: int = 80,
) -> list[SearchHit]:
    """Search one book. A current-chapter hit receives a small, explicit bias."""
    if k < 1 or not query.strip():
        return []
    ensure_fts(conn)
    fts_ids: list[int] = []
    match = _fts_query(query)
    if match:
        fts_ids = [
            int(row[0])
            for row in conn.execute(
                "SELECT rowid FROM chunks_fts WHERE book_id = ? AND chunks_fts MATCH ? "
                "ORDER BY bm25(chunks_fts) LIMIT ?",
                (book_id, match, candidate_limit),
            )
        ]

    rows = conn.execute(
        "SELECT rowid, chapter_idx, page_start, page_end, text, embedding FROM chunks WHERE book_id = ?",
        (book_id,),
    ).fetchall()
    by_id = {int(row[0]): row for row in rows}
    vector_ids: list[int] = []
    if rows:
        query_vector = _embed([query], embedder)[0]
        scored: list[tuple[float, int]] = []
        for row in rows:
            if row[5] is None:
                continue
            vector = np.frombuffer(row[5], dtype=np.float32)
            if vector.shape == query_vector.shape:
                scored.append((float(np.dot(vector, query_vector)), int(row[0])))
        vector_ids = [chunk_id for _, chunk_id in sorted(scored, reverse=True)[:candidate_limit]]

    scores = rrf_merge([fts_ids, vector_ids])
    fts_rank = {chunk_id: i for i, chunk_id in enumerate(fts_ids, 1)}
    vector_rank = {chunk_id: i for i, chunk_id in enumerate(vector_ids, 1)}
    hits: list[SearchHit] = []
    for chunk_id, score in scores.items():
        row = by_id.get(chunk_id)
        if row is None:
            continue
        if current_chapter_idx is not None and int(row[1]) == current_chapter_idx:
            score *= 1.15
        hits.append(
            SearchHit(
                chunk_id,
                int(row[1]),
                int(row[2]),
                int(row[3]),
                str(row[4]),
                score,
                fts_rank.get(chunk_id),
                vector_rank.get(chunk_id),
            )
        )
    return sorted(hits, key=lambda hit: (-hit.score, hit.chunk_id))[:k]
