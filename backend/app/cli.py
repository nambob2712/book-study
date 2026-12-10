"""Small local CLI for inspecting and ingesting a book without the browser."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import Settings
from .db import Database
from .library import apply_page_choices, estimate_ingest, index_book, register_book
from .model_catalog import MODELS
from .pdf_ingest import parse_pdf, suggest_page_range


def main() -> None:
    parser = argparse.ArgumentParser(prog="book-study")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="Parse, select and index a text PDF")
    ingest.add_argument("pdf", type=Path)
    ingest.add_argument("--pages", metavar="START-END", help="Override the suggested physical page range")
    ingest.add_argument("--model", help="Model used later for analysis")
    args = parser.parse_args()
    settings = Settings.from_env()
    db = Database(settings.data_dir)
    db.initialize()
    if args.command == "ingest":
        parsed = parse_pdf(args.pdf)
        suggestion = suggest_page_range(parsed)
        if args.pages:
            try:
                first, last = (int(part) for part in args.pages.split("-", 1))
            except ValueError as exc:
                parser.error("--pages must be START-END with physical page numbers")
                raise AssertionError from exc
            if not 1 <= first <= last <= parsed.page_count:
                parser.error("--pages is outside the PDF")
            included = list(range(first, last + 1))
        else:
            included = sorted(suggestion.included_pages)
        model_id = args.model or settings.default_ingest_model
        if model_id not in MODELS:
            parser.error(f"Unknown model: {model_id}")
        book, duplicate = register_book(
            db,
            args.pdf,
            parsed,
            included_pages=included,
            ingest_model=model_id,
            chat_model=settings.default_chat_model,
        )
        if not duplicate:
            count = index_book(db, str(book["id"]))
        else:
            count = len(db.list_chunks(str(book["id"])))
            included = [row["page"] for row in db.list_pages(str(book["id"]), included_only=True)]
        saved_book = db.get_book(str(book["id"]))
        result = {
            "book_id": book["id"],
            "duplicate": duplicate,
            "page_count": parsed.page_count,
            "included_pages": len(included),
            "included_range": f"{min(included)}-{max(included)}",
            "included_page_numbers": included,
            "chapters": len(db.list_chapters(str(book["id"]))),
            "chunks": count,
            "chapter_method": saved_book["chapter_method"] if saved_book else None,
            "warnings": list(parsed.warnings),
            "estimate": estimate_ingest(
                apply_page_choices(parsed, included),
                MODELS[model_id],
                db=db,
                reasoning_effort=settings.reasoning_effort_for("ingest_chapter"),
            ),
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
