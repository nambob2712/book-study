"""Offline evaluation checks; all model responses come from FakeProvider."""

from __future__ import annotations

import asyncio
from decimal import Decimal
import hashlib
import json

import pytest

from app.config import ModelConfig
from app.db import Database
from app.providers import FakeProvider, LLMProvider
from scripts import evaluate_quiz_grading as grading


def _write_jsonl(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
                    encoding="utf-8")


def _inputs(tmp_path):
    questions = tmp_path / "questions.jsonl"
    cases = tmp_path / "cases.jsonl"
    _write_jsonl(questions, [{
        "id": "q-a", "chapter_idx": 1, "level": "explain", "language": "vi",
        "question": "Vì sao vòng lặp chạy?", "model_answer": "Điều kiện còn đúng.",
        "rubric": "Chấp nhận ý điều kiện còn đúng.",
        "cited_passage": "Vòng lặp chạy khi điều kiện đúng.", "pages": [10],
    }])
    _write_jsonl(cases, [
        {"question_id": "q-a", "learner_answer": "Vì điều kiện đúng.",
         "expected_grade": "correct"},
        {"question_id": "q-a", "learner_answer": "Vì máy tính chạy.",
         "expected_grade": "not_yet"},
    ])
    cases.with_suffix(".sha256").write_text(
        f"{hashlib.sha256(cases.read_bytes()).hexdigest()}  {cases.name}\n", encoding="utf-8")
    return questions, cases


def _provider(tmp_path, response):
    db = Database(tmp_path / "data")
    db.initialize()
    fake = FakeProvider({"quiz_grade": response})
    model = ModelConfig(grading.HAIKU, "fake", json_mode=True)
    return db, LLMProvider(db, {grading.HAIKU: model}, fake=fake), fake


def test_grading_report_uses_app_call_and_does_not_store_attempts(tmp_path):
    questions, cases = _inputs(tmp_path)
    replies = iter([
        {"grade": "correct", "feedback": "Trong Python 3.8 trở lên, đúng ý. Thêm chi tiết.",
         "follow_up_question": "Em giải thích vì sao điều kiện còn đúng? Câu nữa?"},
        {"grade": "partly", "feedback": "Chưa nêu điều kiện.",
         "follow_up_question": None},
    ])
    db, provider, fake = _provider(tmp_path, lambda **_kwargs: json.dumps(next(replies), ensure_ascii=False))
    output = tmp_path / "results.json"
    result = asyncio.run(grading.run(provider=provider, db=db, questions_path=questions,
                                     cases_path=cases, output=output))
    assert result["mode"] == "fake-provider" and result["case_count"] == 2
    assert result["confusion_matrix"]["correct"]["correct"] == 1
    assert result["confusion_matrix"]["not_yet"]["partly"] == 1
    assert result["exact_agreement"] == 0.5
    assert result["within_one_step"] == 1
    assert result["follow_up_rate"] == 0.5
    assert Decimal(result["cost_usd"]) == 0
    assert result["details"][0]["feedback"] == "Trong Python 3.8 trở lên, đúng ý."
    assert result["details"][0]["follow_up_question"] == "Em giải thích vì sao điều kiện còn đúng?"
    assert json.loads(output.read_text(encoding="utf-8")) == result
    assert [call["task"] for call in fake.calls] == ["quiz_grade", "quiz_grade"]
    prompt = json.loads(fake.calls[0]["messages"][-1]["content"])
    assert prompt["stage"] == "initial" and prompt["prior_answer"] is None
    assert prompt["cited_passage"] == "Vòng lặp chạy khi điều kiện đúng."
    with db.connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM quiz_attempts").fetchone()[0] == 0


def test_changed_case_hash_refuses_before_provider_or_output(tmp_path):
    questions, cases = _inputs(tmp_path)
    cases.write_text(cases.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    db, provider, fake = _provider(tmp_path, None)
    output = tmp_path / "results.json"
    with pytest.raises(RuntimeError, match="changed after freeze"):
        asyncio.run(grading.run(provider=provider, db=db, questions_path=questions,
                                cases_path=cases, output=output))
    assert fake.calls == [] and db.list_llm_calls() == [] and not output.exists()


def test_bad_case_reference_refuses_before_provider(tmp_path):
    questions, cases = _inputs(tmp_path)
    _write_jsonl(cases, [{"question_id": "missing", "learner_answer": "Vì vậy.",
                          "expected_grade": "correct"}])
    cases.with_suffix(".sha256").write_text(hashlib.sha256(cases.read_bytes()).hexdigest(),
                                            encoding="utf-8")
    db, provider, fake = _provider(tmp_path, None)
    with pytest.raises(ValueError, match="unknown question ID"):
        asyncio.run(grading.run(provider=provider, db=db, questions_path=questions,
                                cases_path=cases, output=tmp_path / "results.json"))
    assert fake.calls == []
