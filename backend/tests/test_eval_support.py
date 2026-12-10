"""Offline checks for citation support judging and blind sampling."""

from __future__ import annotations

import asyncio
from decimal import Decimal
import json

import pytest

from app.config import ModelConfig, Settings
from app.db import Database
from app.providers import FakeProvider, LLMProvider
from scripts import eval_support


def _result():
    return {
        "mode": "fake",
        "golden_set": "en",
        "book_id": "book",
        "details": [
            {
                "case": 1,
                "question": "What happens?",
                "expected_scope": "chapter",
                "evaluation_error": None,
                "citation_details": [
                    {
                        "pages": [3],
                        "statement": "The loop repeats.",
                        "passage": "The loop repeats.",
                        "verified": True,
                        "support_verdict": None,
                    },
                    {
                        "pages": [],
                        "statement": "Unmapped claim.",
                        "passage": "Another passage.",
                        "verified": False,
                        "support_verdict": None,
                    },
                ],
            },
            {
                "case": 2,
                "question": "What does the book say?",
                "expected_scope": "book",
                "evaluation_error": None,
                "citation_details": [
                    {
                        "pages": [7],
                        "statement": "A broader claim.",
                        "passage": "A narrower passage.",
                        "verified": True,
                        "support_verdict": None,
                    },
                ],
            },
        ],
    }


def test_fake_judging_parses_verdicts_aggregates_and_skips_unmapped(tmp_path):
    db = Database(tmp_path / "data")
    db.initialize()
    db.upsert_book("book", "Synthetic", 1)

    def answer(*, messages, **_kwargs):
        payload = json.loads(messages[-1]["content"])
        return json.dumps({"verdict": "partly" if "broader" in payload["statement"] else "supported"})

    fake = FakeProvider({"eval_citation_support": answer})
    provider = LLMProvider(
        db,
        {eval_support.JUDGE_MODEL: ModelConfig(eval_support.JUDGE_MODEL, "fake", json_mode=True)},
        Decimal("2"),
        fake=fake,
    )
    path = tmp_path / "run.json"
    path.write_text(json.dumps(_result()), encoding="utf-8")
    result = asyncio.run(eval_support.judge_result_file(path, real=False, db=db, provider=provider))
    assert result["support_all"] == {
        "pairs_judged": 2,
        "shares": {"supported": 0.5, "partly": 0.5, "unsupported": 0},
    }
    assert result["support_book_scope"] == {
        "pairs_judged": 1,
        "shares": {"supported": 0, "partly": 1, "unsupported": 0},
    }
    assert Decimal(result["judge_cost_usd"]) == 0
    assert result["details"][0]["citation_details"][1]["support_verdict"] is None
    assert len(fake.calls) == 2
    assert json.loads(path.read_text(encoding="utf-8"))["support_all"] == result["support_all"]
    db.record_llm_call(
        provider="anthropic",
        model=eval_support.JUDGE_MODEL,
        task="eval_citation_support",
        book_id="book",
        cost_usd="0.25",
        status="ok",
    )
    repeated = asyncio.run(eval_support.judge_result_file(path, real=False, db=db, provider=provider))
    assert Decimal(repeated["judge_cost_usd"]) == 0
    assert len(fake.calls) == 2


def test_judge_refuses_changed_prompt_before_provider_or_database(tmp_path, monkeypatch):
    path = tmp_path / "run.json"
    path.write_text(json.dumps(_result()), encoding="utf-8")
    changed = tmp_path / "prompt.txt"
    changed.write_text("changed", encoding="utf-8")
    monkeypatch.setattr(eval_support, "PROMPT", changed)
    with pytest.raises(RuntimeError, match="prompt changed after freeze"):
        asyncio.run(eval_support.judge_result_file(path, real=False))


def test_failed_judge_call_cost_is_kept_in_checkpoint(tmp_path):
    db = Database(tmp_path / "data")
    db.initialize()
    db.upsert_book("book", "Synthetic", 1)
    path = tmp_path / "run.json"
    path.write_text(json.dumps(_result()), encoding="utf-8")

    class FailingProvider:
        async def complete(self, *_args, **_kwargs):
            db.record_llm_call(
                provider="anthropic",
                model=eval_support.JUDGE_MODEL,
                task=_args[1],
                book_id="book",
                cost_usd="0.25",
                status="error",
            )
            raise RuntimeError("simulated provider failure")

    with pytest.raises(RuntimeError, match="simulated provider failure"):
        asyncio.run(eval_support.judge_result_file(path, real=False, db=db, provider=FailingProvider()))
    checkpoint = json.loads(path.read_text(encoding="utf-8"))
    assert Decimal(checkpoint["judge_cost_usd"]) == Decimal("0.25")
    assert len(checkpoint["judge_call_ids"]) == 1
    assert checkpoint["details"][0]["citation_details"][0]["support_verdict"] is None


def test_judge_recovers_cost_logged_before_checkpoint(tmp_path):
    db = Database(tmp_path / "data")
    db.initialize()
    db.upsert_book("book", "Synthetic", 1)
    result = _result()
    result.update(
        {
            "judge_call_start_id": 0,
            "judge_run_id": "interrupted",
            "judge_cost_base_usd": "0",
            "judge_cost_usd": "0",
        }
    )
    path = tmp_path / "run.json"
    path.write_text(json.dumps(result), encoding="utf-8")
    db.record_llm_call(
        provider="anthropic",
        model=eval_support.JUDGE_MODEL,
        task="eval_citation_support:interrupted",
        book_id="book",
        cost_usd="0.25",
        status="error",
    )
    db.record_llm_call(
        provider="anthropic",
        model=eval_support.JUDGE_MODEL,
        task="eval_citation_support:another-run",
        book_id="book",
        cost_usd="0.50",
        status="ok",
    )
    fake = FakeProvider({"eval_citation_support": '{"verdict":"supported"}'})
    provider = LLMProvider(
        db,
        {eval_support.JUDGE_MODEL: ModelConfig(eval_support.JUDGE_MODEL, "fake", json_mode=True)},
        Decimal("2"),
        fake=fake,
    )
    resumed = asyncio.run(eval_support.judge_result_file(path, real=False, db=db, provider=provider))
    assert Decimal(resumed["judge_cost_usd"]) == Decimal("0.25")
    assert len(resumed["judge_call_ids"]) == 3
    assert 2 not in resumed["judge_call_ids"]
    assert resumed["support_all"]["pairs_judged"] == 2


def test_real_judge_refuses_nonisolated_database(tmp_path):
    path = tmp_path / "run.json"
    result = _result()
    result["mode"] = "real"
    path.write_text(json.dumps(result), encoding="utf-8")
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        app_port=8766,
        default_ingest_model="claude-haiku-5-5",
        default_chat_model="claude-haiku-5-5",
        max_spend_usd=Decimal("17.60"),
        env_values={},
    )
    with pytest.raises(RuntimeError, match="requires DATA_DIR"):
        asyncio.run(eval_support.judge_result_file(path, real=True, settings=settings))


def test_blind_audit_hides_verdict_and_is_seeded(tmp_path):
    result = _result()
    first = result["details"][0]["citation_details"][0]
    second = result["details"][1]["citation_details"][0]
    first["support_verdict"] = "supported"
    second["support_verdict"] = "partly"
    path = tmp_path / "run.json"
    path.write_text(json.dumps(result), encoding="utf-8")
    pairs = tmp_path / "pairs.jsonl"
    key = tmp_path / "key.jsonl"
    assert eval_support.write_blind_audit([path], pairs, key, seed=12, count=40) == 2
    first_bytes = pairs.read_bytes(), key.read_bytes()
    assert all("verdict" not in json.loads(line) for line in pairs.read_text().splitlines())
    assert {json.loads(line)["verdict"] for line in key.read_text().splitlines()} == {"supported", "partly"}
    eval_support.write_blind_audit([path], pairs, key, seed=12, count=40)
    assert first_bytes == (pairs.read_bytes(), key.read_bytes())
