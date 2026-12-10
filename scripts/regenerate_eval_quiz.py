"""Regenerate six real chapter checks in the isolated evaluation database."""

from __future__ import annotations

import argparse
import asyncio
from decimal import Decimal
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import Settings
from app.db import Database
from app.model_catalog import MODELS
from app.providers import LLMProvider
from app.quiz import HAIKU, SONNET, generate_quiz, generation_estimate
from scripts.eval_data_guard import (
    require_explicit_real_evaluation_data_dir,
    require_real_evaluation_data_dir,
)
from scripts.export_quiz_questions import BOOK_ID, CHAPTERS, DATA_DIR


OUTPUT = DATA_DIR / "eval-runs" / "v9-quiz-generations.json"


def _save(path: Path, result: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".partial")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


async def run(output: Path = OUTPUT) -> dict:
    require_explicit_real_evaluation_data_dir("Real quiz generation")
    settings = Settings.from_env(ROOT)
    require_real_evaluation_data_dir(settings, "Real quiz generation")
    if settings.max_spend_usd != Decimal("17.60"):
        raise RuntimeError("Real quiz generation requires MAX_SPEND_USD=17.60")
    db = Database(settings.data_dir)
    db.initialize()
    book = db.get_book(BOOK_ID)
    if book is None or not db.list_chunks(BOOK_ID):
        raise RuntimeError("Think Python is not ready in the isolated database")
    provider = LLMProvider(db, MODELS, settings.max_spend_usd, settings=settings)
    if not provider.model_available(SONNET) or not provider.model_available(HAIKU):
        raise RuntimeError("Quiz generation models are not configured")
    result = (
        json.loads(output.read_text(encoding="utf-8"))
        if output.exists()
        else {"book_id": BOOK_ID, "chapters": []}
    )
    if result.get("book_id") != BOOK_ID or not isinstance(result.get("chapters"), list):
        raise ValueError("Quiz generation manifest is for another book")
    completed = {(item["chapter_idx"], item["language"]): item for item in result["chapters"]}
    for chapter_idx, language in CHAPTERS:
        prior = completed.get((chapter_idx, language))
        latest = db.latest_quiz_generation(BOOK_ID, chapter_idx)
        if (
            prior
            and latest
            and prior["generation_id"] == latest["id"]
            and prior["page_revision"] == book["page_revision"]
            and latest["language"] == language
        ):
            continue
        estimate = await generation_estimate(db, provider, BOOK_ID, chapter_idx, language)
        before = db.spent_usd()
        generation = await generate_quiz(db, provider, BOOK_ID, chapter_idx, language, regenerate=True)
        after = db.spent_usd()
        entry = {
            "chapter_idx": chapter_idx,
            "language": language,
            "generation_id": generation["id"],
            "page_revision": generation["page_revision"],
            "kept": len(generation["questions"]),
            "dropped": generation["dropped_count"],
            "estimated_cost_usd": estimate["estimated_cost_usd"],
            "ledger_before_usd": str(before),
            "ledger_after_usd": str(after),
            "cost_usd": str(after - before),
        }
        completed[(chapter_idx, language)] = entry
        result["chapters"] = [completed[key] for key in CHAPTERS if key in completed]
        _save(output, result)
        print(json.dumps(entry, ensure_ascii=False), flush=True)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    result = asyncio.run(run(args.output))
    print(
        json.dumps(
            {
                "completed_chapters": len(result["chapters"]),
                "kept_total": sum(row["kept"] for row in result["chapters"]),
                "dropped_total": sum(row["dropped"] for row in result["chapters"]),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Quiz generation stopped: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
