"""Free recall against verified key points already saved for a chapter."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from .db import Database
from .providers import LLMProvider
from .study_map import verified_chapter_content


HAIKU = "claude-haiku-5-5"
PROMPT = Path(__file__).resolve().parents[2] / "prompts" / "chapter-free-recall-v2.txt"


class PointVerdict(BaseModel):
    index: int = Field(ge=0)
    status: Literal["recalled", "partly", "missed"]


class RecallVerdict(BaseModel):
    points: list[PointVerdict]
    contradictions: list[str] = Field(max_length=20)


@dataclass(frozen=True)
class RecallSource:
    chapter_idx: int
    page_revision: int
    language: str
    source_json: str
    fingerprint: str
    points: list[dict[str, object]]


def chapter_source(
    db: Database, book_id: str, chapter_idx: int, language: str = "en"
) -> tuple[RecallSource | None, str | None]:
    book = db.get_book(book_id)
    if book is None:
        raise KeyError(book_id)
    chapters = db.list_chapters(book_id)
    first = next((row for row in chapters if row["idx"] == chapter_idx), None)
    if first is None:
        raise KeyError(chapter_idx)
    parent = first.get("parent_idx") or first["idx"]
    group = [row for row in chapters if (row.get("parent_idx") or row["idx"]) == parent]
    if group[0]["idx"] != chapter_idx:
        raise ValueError("Use the visible chapter index")
    if any(row["status"] != "ready" for row in group) or not first.get("summary_json"):
        return None, "not_ready"
    try:
        source = json.loads(first["summary_json"])
    except (TypeError, ValueError):
        return None, "no_points"
    if not isinstance(source, dict):
        return None, "no_points"
    if source.get("_study", {}).get("language", "en") != language:
        return None, "language"
    merged = source.get("_study", {}).get("merged")
    content = merged if len(group) > 1 else source
    if not isinstance(content, dict):
        return None, "not_ready"
    included = {int(row["page"]) for row in db.list_pages(book_id, included_only=True)}
    start = min(int(row["page_start"]) for row in group)
    end = max(int(row["page_end"]) for row in group)
    points: list[dict[str, object]] = []
    for point in verified_chapter_content(content)["key_points"]:
        pages = sorted({int(citation["page"]) for citation in point["citations"]})
        if not pages or any(page not in included or not start <= page <= end for page in pages):
            return None, "pages"
        points.append({"text": point["text"], "citations": pages})
    if not points:
        return None, "no_points"
    fingerprint = hashlib.sha256(
        json.dumps(points, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return RecallSource(
        chapter_idx, int(book["page_revision"]), language, first["summary_json"], fingerprint, points
    ), None


def recall_ui(db: Database, book_id: str, chapter_idx: int, language: str = "en") -> dict[str, object]:
    source, reason = chapter_source(db, book_id, chapter_idx, language)
    attempts = [
        row
        for row in db.list_recall_attempts(book_id, chapter_idx)
        if source
        and row["page_revision"] == source.page_revision
        and row["language"] == language
        and row["source_fingerprint"] == source.fingerprint
    ]
    return {
        "chapter_idx": chapter_idx,
        "available": source is not None,
        "reason": reason,
        "suppressed": ("chapter", chapter_idx) in db.list_practice_reminders(book_id),
        "attempts": attempts,
    }


async def submit_recall(
    db: Database,
    provider: LLMProvider,
    book_id: str,
    chapter_idx: int,
    language: str = "en",
    answer: str = "",
) -> dict[str, object]:
    source, reason = chapter_source(db, book_id, chapter_idx, language)
    if source is None:
        raise ValueError(f"Free recall needs reprocessing: {reason}")
    result = await provider.complete(
        HAIKU,
        "chapter_free_recall",
        [
            {"role": "system", "content": PROMPT.read_text(encoding="utf-8")},
            {
                "role": "user",
                "content": json.dumps(
                    {"key_points": source.points, "learner_text": answer}, ensure_ascii=False
                ),
            },
        ],
        book_id=book_id,
        response_model=RecallVerdict,
        max_output_tokens=min(2000, 250 + 65 * len(source.points)),
    )
    verdict: RecallVerdict = result.parsed
    statuses = {point.index: point.status for point in verdict.points}
    if len(verdict.points) != len(source.points) or set(statuses) != set(range(len(source.points))):
        raise ValueError("Free recall result does not cover every key point")
    current, _ = chapter_source(db, book_id, chapter_idx, language)
    if (
        current is None
        or current.page_revision != source.page_revision
        or current.fingerprint != source.fingerprint
    ):
        raise ValueError("The study map changed during free recall; reprocess or try again")
    points = [{**point, "status": statuses[index]} for index, point in enumerate(source.points)]
    contradictions = [item.strip() for item in verdict.contradictions if item.strip()]
    db.add_recall_attempt(
        book_id,
        chapter_idx,
        source.page_revision,
        source.language,
        source.source_json,
        source.fingerprint,
        answer,
        points,
        contradictions,
    )
    return recall_ui(db, book_id, chapter_idx, language)
