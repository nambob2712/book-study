"""Replay local chat citation repairs against six saved answer runs, without model calls.

Without --database, the replay uses saved cited passages as a limited source.
With --database, it reads complete included pages from the isolated SQLite database.
"""

from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.citation_repair import repair_chat_citations
from app.citations import book_document, retrieved_document


RUN_NAMES = ("en", "book-extra-en", "atbs-en")
INPUT_DIR = ROOT / "data" / "real-verification" / "eval-runs"
OUTPUT = ROOT / "data" / "citation-repair" / "replay.json"
FULL_OUTPUT = ROOT / "data" / "citation-repair" / "full-source-replay.json"


def _observed_source(row: dict):
    passages: dict[int, list[str]] = {}
    for detail in row.get("citation_details", []):
        cited_pages = detail.get("pages")
        passage = detail.get("passage")
        if (
            isinstance(cited_pages, list)
            and len(cited_pages) == 1
            and isinstance(cited_pages[0], int)
            and isinstance(passage, str)
            and passage.strip()
        ):
            page_passages = passages.setdefault(cited_pages[0], [])
            if not any(passage in existing for existing in page_passages):
                page_passages[:] = [existing for existing in page_passages if existing not in passage]
                page_passages.append(passage)
    if not passages:
        return None, {}
    # The marker prevents a verbatim run spanning unrelated saved excerpts.
    pages = {page: "\n\x00\n".join(parts) for page, parts in passages.items()}
    if row.get("branch") == "book":
        source = book_document(
            [
                {"page": page, "markdown": text, "included": True}
                for page, parts in passages.items()
                for text in parts
            ],
            cache=False,
        )
    else:
        source = retrieved_document(
            [f"[p.{page}] {text}" for page, parts in passages.items() for text in parts], set(pages)
        )
    return source, pages


def _attachments(answer: str, details: list[dict]) -> list[tuple[int, int, int]]:
    positions: list[tuple[int, int, int]] = []
    cursor = 0
    for index, detail in enumerate(details):
        statement = detail.get("statement")
        if not isinstance(statement, str) or not statement:
            continue
        start = answer.find(statement, cursor)
        if start < 0:
            raise ValueError(f"Saved citation statement {index + 1} is absent from its answer")
        end = start + len(statement)
        positions.append((index, start, end))
        cursor = end
    return positions


def _complete_pages(database: Path) -> dict[str, dict[int, str]]:
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        connection.execute("PRAGMA query_only=ON")
        books: dict[str, str] = {}
        for book_id, title in connection.execute("SELECT id, title FROM books"):
            lower_title = str(title).casefold()
            kind = "atbs" if "automate" in lower_title else "tp" if "think python" in lower_title else None
            if kind is not None:
                if kind in books:
                    raise ValueError(f"Evaluation database has multiple {kind} books")
                books[kind] = book_id
        if set(books) != {"tp", "atbs"}:
            raise ValueError("Evaluation database must contain one Think Python and one Automate book")
        return {
            kind: {
                int(page): str(markdown or "")
                for page, markdown in connection.execute(
                    "SELECT page, markdown FROM pages WHERE book_id=? AND included=1 ORDER BY page",
                    (book_id,),
                )
            }
            for kind, book_id in books.items()
        }


def _full_source(row: dict, name: str, pages_by_book: dict[str, dict[int, str]]):
    full = pages_by_book["atbs" if name.startswith("atbs") else "tp"]
    cited = {
        page
        for detail in row.get("citation_details", [])
        for page in (detail.get("pages") or [])
        if isinstance(page, int)
    }
    allowed = (
        frozenset(full)
        if row.get("branch") == "book"
        else frozenset(page for page in cited | {page + 1 for page in cited} if page in full)
    )
    pages = {page: full[page] for page in sorted(allowed)}
    source = book_document(
        [{"page": page, "markdown": text, "included": True} for page, text in pages.items()], cache=False
    )
    return source, pages, allowed


def replay(input_dir: Path, output: Path, database: Path | None = None) -> dict:
    data_root = (ROOT / "data").resolve()
    if not output.resolve().is_relative_to(data_root):
        raise ValueError("Replay output must remain under this worktree's ignored data/ directory")
    pages_by_book = _complete_pages(database) if database is not None else None
    source_limit = (
        "Complete Markdown of included pages read in place from SQLite with mode=ro and query_only. "
        "Book answers use all included pages; other answers use cited pages and their next page. "
        "This replay source may be broader than the retrieved blocks supplied to the original answer."
        if pages_by_book is not None
        else "Saved results contain cited passages only. Each distinct passage is retained, "
        "but their order and page-boundary positions are unknown and multi-page passages cannot "
        "be assigned to a single page. A unique match here is provisional; "
        "the live repair checks the complete allowed page text and citable document. "
        "Missing next-page text cannot be inferred from an answer."
    )
    report = {
        "source_mode": "complete_pages" if pages_by_book is not None else "cited_passages",
        "source_limit": source_limit,
        "sets": {},
        "changes": [],
        "totals": {"original_citations": 0, "added": 0, "extended": 0, "unchanged_original": 0},
    }
    for name in RUN_NAMES:
        path = input_dir / f"v9-{name}.json"
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        saved = json.loads(path.read_text(encoding="utf-8"))
        counts = {
            "cases": len(saved["details"]),
            "original_citations": 0,
            "added": 0,
            "extended": 0,
            "unchanged_original": 0,
            "input_sha256": before,
        }
        for row in saved["details"]:
            details = row.get("citation_details", [])
            counts["original_citations"] += len(details)
            if not details:
                continue
            if pages_by_book is None:
                source, pages = _observed_source(row)
                allowed = frozenset(pages)
            else:
                source, pages, allowed = _full_source(row, name, pages_by_book)
            if source is None:
                if pages_by_book is not None:
                    raise ValueError(f"Complete source is empty for {name} case {row['case']}")
                counts["unchanged_original"] += len(details)
                continue
            citations = [
                {
                    "page": cited["pages"][0] if cited.get("pages") else None,
                    "page_start": cited["pages"][0] if cited.get("pages") else None,
                    "page_end": cited["pages"][-1] if cited.get("pages") else None,
                    "pages": cited.get("pages", []),
                    "cited_text": cited.get("passage"),
                    "verified": cited.get("verified") is True,
                }
                for cited in details
            ]
            _, changes = repair_chat_citations(
                row["answer_text"],
                citations,
                _attachments(row["answer_text"], details),
                source,
                pages,
                allowed,
            )
            extended_indices = {
                change["citation_index"] for change in changes if change["action"] == "extended"
            }
            counts["unchanged_original"] += len(details) - len(extended_indices)
            for change in changes:
                counts[change["action"]] += 1
                report["changes"].append({"set": name, "case": row["case"], **change})
        if hashlib.sha256(path.read_bytes()).hexdigest() != before:
            raise RuntimeError(f"Input changed during replay: {path.name}")
        report["sets"][name] = counts
        for key in report["totals"]:
            report["totals"][key] += counts[key]
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=INPUT_DIR)
    parser.add_argument("--database", type=Path, help="SQLite app.db to read in place with mode=ro")
    parser.add_argument("--output", type=Path)
    arguments = parser.parse_args()
    output = arguments.output or (FULL_OUTPUT if arguments.database else OUTPUT)
    result = replay(arguments.input_dir, output, arguments.database)
    print(
        json.dumps(
            {"sets": result["sets"], "totals": result["totals"], "report": str(output)}, ensure_ascii=False
        )
    )
