"""Report possible passage overlap and shared pages in a quiz question export.

Exports lack citation offsets, so passage overlap is a same-page text proxy.
"""

from __future__ import annotations

import argparse
from difflib import SequenceMatcher
from itertools import combinations
import json
from pathlib import Path
import unicodedata


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "eval" / "quiz-grading-questions.jsonl"


def _normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def report(rows: list[dict], *, min_overlap_chars: int = 40) -> dict:
    chapters: dict[tuple[int, str], list[dict]] = {}
    for row in rows:
        chapters.setdefault((row["chapter_idx"], row["language"]), []).append(row)
    pairs = []
    for (chapter_idx, language), questions in sorted(chapters.items()):
        for first, second in combinations(questions, 2):
            a, b = _normalized(first["cited_passage"]), _normalized(second["cited_passage"])
            match = SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b))
            shared_pages = sorted(set(first["pages"]) & set(second["pages"]))
            pairs.append(
                {
                    "chapter_idx": chapter_idx,
                    "language": language,
                    "first_id": first["id"],
                    "second_id": second["id"],
                    "levels": [first["level"], second["level"]],
                    "overlap_chars": match.size,
                    "passages_overlap": bool(shared_pages) and match.size >= min_overlap_chars,
                    "shared_pages": shared_pages,
                }
            )
    return {
        "question_count": len(rows),
        "chapter_count": len(chapters),
        "pair_count": len(pairs),
        "min_overlap_chars": min_overlap_chars,
        "passage_overlap_pairs": sum(item["passages_overlap"] for item in pairs),
        "same_page_pairs": sum(bool(item["shared_pages"]) for item in pairs),
        "pairs": [item for item in pairs if item["passages_overlap"] or item["shared_pages"]],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="?", default=DEFAULT_INPUT)
    parser.add_argument("--min-overlap-chars", type=int, default=40)
    args = parser.parse_args()
    if args.min_overlap_chars < 1:
        parser.error("--min-overlap-chars must be positive")
    rows = [json.loads(line) for line in args.input.read_text(encoding="utf-8").splitlines() if line.strip()]
    print(json.dumps(report(rows, min_overlap_chars=args.min_overlap_chars), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
