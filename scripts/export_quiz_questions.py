"""Export current kept chapter checks as stable offline grading questions."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import Settings
from app.db import Database
from app.quiz import LEVELS
from scripts.eval_data_guard import (
    require_explicit_real_evaluation_data_dir,
    require_real_evaluation_data_dir,
)


DATA_DIR = ROOT / "data" / "real-verification"
OUTPUT = ROOT / "eval" / "quiz-grading-questions.jsonl"
MANIFEST = DATA_DIR / "eval-runs" / "v9-quiz-generations.json"
BOOK_ID = "9d923cacf1b07e88a6314395a5afafae1aa01cd1aa0ce16b1851d38b18542487"
CHAPTERS = ((7, "en"), (16, "en"), (18, "en"))


def export_questions(
    db: Database,
    book_id: str,
    chapters: tuple[tuple[int, str], ...],
    output: Path,
    *,
    expected_generations: dict[tuple[int, str], int] | None = None,
) -> list[dict]:
    book = db.get_book(book_id)
    if book is None:
        raise ValueError("Evaluation book is not registered")
    allowed = {int(page["page"]) for page in db.list_pages(book_id, included_only=True)}
    rows = []
    seen = set()
    for chapter_idx, language in chapters:
        generation = db.latest_quiz_generation(book_id, chapter_idx)
        if generation is None or generation["language"] != language:
            raise ValueError(f"Current quiz generation is missing for chapter {chapter_idx} ({language})")
        if int(generation["page_revision"]) != int(book["page_revision"]) or (
            expected_generations is not None
            and generation["id"] != expected_generations.get((chapter_idx, language))
        ):
            raise ValueError(f"Quiz generation for chapter {chapter_idx} is not the recorded current run")
        for question in generation["questions"]:
            citation = question["citation"]
            pages = citation.get("pages")
            if (
                question["level"] not in LEVELS
                or not citation.get("verified")
                or not isinstance(citation.get("cited_text"), str)
                or not citation["cited_text"].strip()
                or not isinstance(pages, list)
                or not pages
                or any(type(page) is not int or page not in allowed for page in pages)
            ):
                raise ValueError("A kept quiz question has no valid included-page citation")
            content = {
                "chapter_idx": chapter_idx,
                "level": question["level"],
                "language": language,
                "question": question["question"],
                "model_answer": question["model_answer"],
                "rubric": question["rubric"],
                "cited_passage": citation["cited_text"],
                "pages": pages,
            }
            digest = hashlib.sha256(
                json.dumps(content, ensure_ascii=False, sort_keys=True).encode()
            ).hexdigest()[:12]
            stable_id = f"tp2-{language}-c{chapter_idx:02d}-{question['level']}-{digest}"
            if stable_id in seen:
                raise ValueError("Duplicate exported quiz question")
            seen.add(stable_id)
            rows.append({"id": stable_id, **content})
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    return rows


def load_manifest(
    path: Path, book_id: str, chapters: tuple[tuple[int, str], ...]
) -> dict[tuple[int, str], int]:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest.get("book_id") != book_id or not isinstance(manifest.get("chapters"), list):
        raise ValueError("Quiz generation manifest is invalid")
    ids = {}
    for row in manifest["chapters"]:
        key = (row.get("chapter_idx"), row.get("language"))
        if key not in chapters or key in ids or type(row.get("generation_id")) is not int:
            raise ValueError("Quiz generation manifest contains an invalid chapter")
        ids[key] = row["generation_id"]
    if set(ids) != set(chapters):
        raise ValueError("Quiz generation manifest is incomplete")
    return ids


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    args = parser.parse_args()
    require_explicit_real_evaluation_data_dir("Quiz question export")
    require_real_evaluation_data_dir(Settings.from_env(ROOT), "Quiz question export")
    db = Database(DATA_DIR)
    db.initialize()
    ids = load_manifest(args.manifest, BOOK_ID, CHAPTERS)
    rows = export_questions(db, BOOK_ID, CHAPTERS, args.output, expected_generations=ids)
    print(json.dumps({"question_count": len(rows), "output": str(args.output)}))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Quiz question export stopped: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
