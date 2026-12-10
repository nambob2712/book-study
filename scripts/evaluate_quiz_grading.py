"""Evaluate frozen learner answers with the app's quiz grader, without storing attempts.

Questions use id, chapter_idx, level, language, question, model_answer,
rubric, cited_passage and pages. Cases use question_id, learner_answer and
expected_grade. A sibling .sha256 file freezes the cases before any model call.
The default provider is local and fake; --real-model opts into the live Haiku.
"""

from __future__ import annotations

import argparse
import asyncio
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory, gettempdir
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import ModelConfig, Settings
from app.db import Database
from app.model_catalog import MODELS
from app.providers import FakeProvider, LLMProvider
from app.quiz import HAIKU, LEVELS, grade_quiz_response
from scripts.eval_data_guard import (
    require_explicit_real_evaluation_data_dir,
    require_real_evaluation_data_dir,
    require_real_evaluation_database,
)


QUESTIONS = ROOT / "eval" / "quiz-grading-questions.jsonl"
CASES = ROOT / "eval" / "quiz-grading-cases.jsonl"
OUTPUT = ROOT / "data" / "real-verification" / "eval-runs" / "quiz-grading.json"
DATA_DIR = ROOT / "data" / "real-verification"
GRADES = ("correct", "partly", "not_yet")
GRADE_ORDER = {"not_yet": 0, "partly": 1, "correct": 2}


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows or any(not isinstance(row, dict) for row in rows):
        raise ValueError(f"Expected nonempty JSON objects in {path}")
    return rows


def load_inputs(questions_path: Path, cases_path: Path) -> tuple[dict[str, dict], list[dict], str, str]:
    case_bytes = cases_path.read_bytes()
    case_sha = hashlib.sha256(case_bytes).hexdigest()
    frozen_sha = cases_path.with_suffix(".sha256").read_text(encoding="utf-8").split()[0]
    if case_sha != frozen_sha:
        raise RuntimeError("Quiz grading cases changed after freeze; evaluation refused")

    questions_sha = hashlib.sha256(questions_path.read_bytes()).hexdigest()
    questions = _read_jsonl(questions_path)
    by_id: dict[str, dict] = {}
    for row in questions:
        question_id = row.get("id")
        if (
            not isinstance(question_id, str)
            or not question_id.strip()
            or question_id in by_id
            or row.get("language") != "en"
            or row.get("level") not in LEVELS
            or type(row.get("chapter_idx")) is not int
            or row["chapter_idx"] < 1
            or any(
                not isinstance(row.get(key), str) or not row[key].strip()
                for key in ("question", "model_answer", "rubric", "cited_passage")
            )
            or not isinstance(row.get("pages"), list)
            or not row["pages"]
            or any(type(page) is not int or page < 1 for page in row["pages"])
        ):
            raise ValueError("Invalid or duplicate quiz grading question")
        by_id[question_id] = row

    cases = _read_jsonl(cases_path)
    for case in cases:
        if (
            not isinstance(case.get("question_id"), str)
            or case["question_id"] not in by_id
            or not isinstance(case.get("learner_answer"), str)
            or not case["learner_answer"].strip()
            or case.get("expected_grade") not in GRADES
        ):
            raise ValueError("Invalid quiz grading case or unknown question ID")
    return by_id, cases, questions_sha, case_sha


async def run(
    *,
    provider: LLMProvider,
    db: Database,
    questions_path: Path = QUESTIONS,
    cases_path: Path = CASES,
    output: Path = OUTPUT,
) -> dict[str, Any]:
    if provider._model(HAIKU).provider != "fake":
        require_real_evaluation_database(db, "Real grading")
    questions, cases, questions_sha, cases_sha = load_inputs(questions_path, cases_path)
    matrix = {expected: {given: 0 for given in GRADES} for expected in GRADES}
    details = []
    total_cost = Decimal(0)
    for index, case in enumerate(cases, start=1):
        question = questions[case["question_id"]]
        before_id = max((row["id"] for row in db.list_llm_calls()), default=0)
        grade = await grade_quiz_response(
            provider,
            question=question["question"],
            model_answer=question["model_answer"],
            rubric=question["rubric"],
            cited_passage=question["cited_passage"],
            learner_answer=case["learner_answer"],
            stage="initial",
            language=question["language"],
        )
        calls = [row for row in db.list_llm_calls() if row["id"] > before_id and row["task"] == "quiz_grade"]
        case_cost = sum((Decimal(row["cost_usd"]) for row in calls), Decimal(0))
        total_cost += case_cost
        expected = case["expected_grade"]
        matrix[expected][grade.grade] += 1
        details.append(
            {
                "case_index": index,
                "question_id": case["question_id"],
                "learner_answer": case["learner_answer"],
                "expected_grade": expected,
                "given_grade": grade.grade,
                "feedback": grade.feedback,
                "follow_up_question": grade.follow_up_question,
                "cost_usd": str(case_cost),
            }
        )
    count = len(cases)
    results = {
        "mode": "real-model" if provider._model(HAIKU).provider != "fake" else "fake-provider",
        "model_id": HAIKU,
        "question_sha256": questions_sha,
        "cases_sha256": cases_sha,
        "case_count": count,
        "confusion_matrix": matrix,
        "exact_agreement": sum(row["expected_grade"] == row["given_grade"] for row in details) / count,
        "within_one_step": sum(
            abs(GRADE_ORDER[row["expected_grade"]] - GRADE_ORDER[row["given_grade"]]) <= 1 for row in details
        )
        / count,
        "follow_up_rate": sum(row["follow_up_question"] is not None for row in details) / count,
        "cost_usd": str(total_cost),
        "details": details,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", type=Path, default=QUESTIONS)
    parser.add_argument("--cases", type=Path, default=CASES)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--real-model",
        action="store_true",
        help="Call the configured Claude Haiku model; omitted means FakeProvider",
    )
    args = parser.parse_args()
    load_inputs(args.questions, args.cases)
    if args.real_model:
        require_explicit_real_evaluation_data_dir("Real grading")
        settings = Settings.from_env(ROOT)
        require_real_evaluation_data_dir(settings, "Real grading")
        db = Database(DATA_DIR)
        db.initialize()
        provider = LLMProvider(db, MODELS, settings.max_spend_usd, settings=settings)
        if not provider.model_available(HAIKU):
            raise RuntimeError(f"No key configured for {HAIKU}")
        results = asyncio.run(
            run(
                provider=provider,
                db=db,
                questions_path=args.questions,
                cases_path=args.cases,
                output=args.output or OUTPUT,
            )
        )
    else:
        with TemporaryDirectory(prefix="book-keeper-fake-grading-") as temporary:
            data_dir = Path(temporary)
            settings = Settings(
                project_root=ROOT,
                data_dir=data_dir,
                app_port=8765,
                default_ingest_model=HAIKU,
                default_chat_model=HAIKU,
                max_spend_usd=Decimal("2.00"),
                env_values={},
            )
            db = Database(data_dir)
            db.initialize()
            provider = LLMProvider(
                db,
                {HAIKU: ModelConfig(HAIKU, "fake", json_mode=True)},
                settings.max_spend_usd,
                settings=settings,
                fake=FakeProvider(),
            )
            output = args.output or Path(gettempdir()) / "book-keeper-fake-quiz-grading.json"
            results = asyncio.run(
                run(
                    provider=provider,
                    db=db,
                    questions_path=args.questions,
                    cases_path=args.cases,
                    output=output,
                )
            )
    print(
        json.dumps(
            {key: value for key, value in results.items() if key != "details"}, ensure_ascii=False, indent=2
        )
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Quiz grading evaluation stopped: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
