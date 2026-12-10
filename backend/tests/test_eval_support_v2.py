"""Offline checks for sentence-level citation support judging."""

from __future__ import annotations

import asyncio
from decimal import Decimal
import json

import pytest

from app.config import ModelConfig, Settings
from app.db import Database
from app.providers import FakeProvider, LLMProvider
from app.provider_core import _JSON_SCHEMAS
from scripts import eval_support_v2


def _result():
    return {
        "mode": "fake",
        "golden_set": "en",
        "book_id": "book",
        "support_all": {"pairs_judged": 3},
        "judge_cost_usd": "0.17",
        "details": [
            {
                "case": 1,
                "question": "What is used?",
                "expected_scope": "book",
                "answer_text": "Use math.sqrt(x) rather than x ** 0.5. It is simpler.",
                "evaluation_error": None,
                "citation_details": [
                    {
                        "statement": "math.sqrt(x)",
                        "passage": "Use the square root function.",
                        "pages": [3],
                        "verified": True,
                        "support_verdict": "supported",
                    },
                    {
                        "statement": "rather than x ** 0.5",
                        "passage": "Avoid the power expression.",
                        "pages": [4],
                        "verified": True,
                        "support_verdict": "partly",
                    },
                    {
                        "statement": "It is simpler",
                        "passage": "The function is shorter.",
                        "pages": [5],
                        "verified": True,
                        "support_verdict": "supported",
                    },
                ],
            },
            {
                "case": 2,
                "question": "What changes?",
                "expected_scope": "chapter",
                "answer_text": "`list.append()` changes the list. In Python 3.8 and later, that still holds.",
                "evaluation_error": None,
                "citation_details": [
                    {
                        "statement": "changes the list",
                        "passage": "The method modifies the list.",
                        "pages": [8],
                        "verified": True,
                        "support_verdict": "supported",
                    },
                ],
            },
        ],
    }


def _provider(db, response):
    fake = FakeProvider({"eval_citation_support_v2": response})
    provider = LLMProvider(
        db,
        {eval_support_v2.JUDGE_MODEL: ModelConfig(eval_support_v2.JUDGE_MODEL, "fake", json_mode=True)},
        Decimal("17.60"),
        fake=fake,
    )
    return provider, fake


def test_anthropic_schema_accepts_run_specific_v2_task():
    assert _JSON_SCHEMAS["eval_citation_support_v2"] == _JSON_SCHEMAS["eval_citation_support"]
    assert _JSON_SCHEMAS["eval_citation_support_v2"]["properties"]["verdict"]["enum"] == [
        "supported",
        "partly",
        "unsupported",
    ]


def test_sentence_units_group_citations_and_keep_complete_sentence():
    first, second = _result()["details"]
    units = eval_support_v2.sentence_units(first)
    assert len(units) == 2
    assert units[0]["sentence"] == "Use math.sqrt(x) rather than x ** 0.5."
    assert units[0]["citation_indices"] == [1, 2]
    assert units[0]["passages"] == ["Use the square root function.", "Avoid the power expression."]
    assert units[0]["pages"] == [3, 4]
    assert units[1]["sentence"] == "It is simpler."
    assert eval_support_v2.sentence_units(second)[0]["sentence"] == ("`list.append()` changes the list.")
    assert eval_support_v2.sentence_spans("In Python 3.8 and later, ...") == [
        (0, len("In Python 3.8 and later, ..."))
    ]
    answer = "The suits are the same... check ranks. The order is clear."
    assert [answer[left:right] for left, right in eval_support_v2.sentence_spans(answer)] == [
        "The suits are the same... check ranks.",
        "The order is clear.",
    ]
    shebang = "On Windows, the shebang line is #! python3."
    assert eval_support_v2.sentence_spans(shebang) == [(0, len(shebang))]
    quoted = 'It prints "Blastoff!" and then returns. Next sentence.'
    assert [quoted[left:right] for left, right in eval_support_v2.sentence_spans(quoted)] == [
        'It prints "Blastoff!" and then returns.',
        "Next sentence.",
    ]


def test_one_cited_block_can_support_multiple_sentences():
    row = {
        "case": 1,
        "answer_text": "First claim. Second claim. Third claim.",
        "evaluation_error": None,
        "citation_details": [
            {
                "statement": "First claim. Second claim. Third claim.",
                "passage": "One source passage.",
                "pages": [4],
                "verified": True,
            },
        ],
    }
    units = eval_support_v2.sentence_units(row)
    assert [unit["sentence"] for unit in units] == ["First claim.", "Second claim.", "Third claim."]
    assert [unit["citation_indices"] for unit in units] == [[1], [1], [1]]
    row["citation_details"] = [
        {
            "statement": "First claim. Second",
            "passage": "One source passage.",
            "pages": [4],
            "verified": True,
        },
        {
            "statement": "claim. Third claim.",
            "passage": "Another source passage.",
            "pages": [5],
            "verified": True,
        },
    ]
    units = eval_support_v2.sentence_units(row)
    assert [unit["citation_indices"] for unit in units] == [[1], [1, 2], [2]]
    assert units[1]["passages"] == ["One source passage.", "Another source passage."]


def test_fake_judgment_sends_sentence_and_all_passages_and_preserves_v1(tmp_path):
    db = Database(tmp_path / "data")
    db.initialize()
    db.upsert_book("book", "Synthetic", 1)

    def answer(*, messages, **_kwargs):
        payload = json.loads(messages[-1]["content"])
        assert set(payload) == {"question", "sentence", "passages"}
        if payload["sentence"].startswith("Use"):
            assert len(payload["passages"]) == 2
            return '{"verdict":"partly"}'
        return '{"verdict":"supported"}'

    provider, fake = _provider(db, answer)
    before = _result()
    path = tmp_path / "run.json"
    path.write_text(json.dumps(before), encoding="utf-8")
    result = asyncio.run(eval_support_v2.judge_result_file(path, real=False, db=db, provider=provider))
    assert result["support_v2_all"] == {
        "sentences_judged": 3,
        "shares": {"supported": 2 / 3, "partly": 1 / 3, "unsupported": 0},
    }
    assert result["support_v2_book_scope"] == {
        "sentences_judged": 2,
        "shares": {"supported": 0.5, "partly": 0.5, "unsupported": 0},
    }
    assert len(fake.calls) == 3
    assert result["support_all"] == before["support_all"]
    assert result["judge_cost_usd"] == before["judge_cost_usd"]
    assert [row["citation_details"] for row in result["details"]] == [
        row["citation_details"] for row in before["details"]
    ]
    assert json.loads(path.read_text())["support_v2_all"] == result["support_v2_all"]
    repeated = asyncio.run(eval_support_v2.judge_result_file(path, real=False, db=db, provider=provider))
    assert len(fake.calls) == 3
    assert Decimal(repeated["judge_v2_cost_usd"]) == 0


def test_json_repair_call_is_in_judge_ledger_ids(tmp_path):
    db = Database(tmp_path / "data")
    db.initialize()
    db.upsert_book("book", "Synthetic", 1)
    result = _result()
    result["details"] = result["details"][:1]
    result["details"][0]["citation_details"] = result["details"][0]["citation_details"][:1]
    path = tmp_path / "run.json"
    path.write_text(json.dumps(result), encoding="utf-8")
    seen = 0

    def response(**_kwargs):
        nonlocal seen
        seen += 1
        return "invalid JSON" if seen == 1 else '{"verdict":"supported"}'

    provider, fake = _provider(db, response)
    judged = asyncio.run(eval_support_v2.judge_result_file(path, real=False, db=db, provider=provider))
    assert [call["task"].split(":")[-1] for call in fake.calls] == [judged["judge_v2_run_id"], "json_repair"]
    assert len(judged["judge_v2_call_ids"]) == 2
    assert len([call for call in db.list_llm_calls() if call["id"] in judged["judge_v2_call_ids"]]) == 2


def test_changed_prompt_refuses_before_provider_or_database(tmp_path, monkeypatch):
    path = tmp_path / "run.json"
    path.write_text(json.dumps(_result()), encoding="utf-8")
    changed = tmp_path / "prompt.txt"
    changed.write_text("changed", encoding="utf-8")
    monkeypatch.setattr(eval_support_v2, "PROMPT", changed)
    with pytest.raises(RuntimeError, match="prompt changed after freeze"):
        asyncio.run(eval_support_v2.judge_result_file(path, real=False))
    assert not (tmp_path / "data").exists()


def test_existing_verdict_cannot_be_relabelled_with_current_prompt(tmp_path):
    result = _result()
    for row in result["details"]:
        row["support_sentences_v2"] = eval_support_v2.sentence_units(row)
    result["details"][0]["support_sentences_v2"][0]["support_verdict"] = "partly"
    result["judge_v2_prompt_sha256"] = "old-prompt"
    result["judge_v2_model_id"] = eval_support_v2.JUDGE_MODEL
    path = tmp_path / "run.json"
    path.write_text(json.dumps(result), encoding="utf-8")
    db = Database(tmp_path / "data")
    db.initialize()
    provider, fake = _provider(db, '{"verdict":"supported"}')
    with pytest.raises(ValueError, match="different prompt or model provenance"):
        asyncio.run(eval_support_v2.judge_result_file(path, real=False, db=db, provider=provider))
    assert fake.calls == []
    assert json.loads(path.read_text())["judge_v2_prompt_sha256"] == "old-prompt"


def test_unmatched_saved_citation_refuses_before_call(tmp_path):
    result = _result()
    result["details"][0]["citation_details"][1]["statement"] = "missing fragment"
    path = tmp_path / "run.json"
    path.write_text(json.dumps(result), encoding="utf-8")
    db = Database(tmp_path / "data")
    db.initialize()
    provider, fake = _provider(db, '{"verdict":"supported"}')
    with pytest.raises(ValueError, match="cannot be located"):
        asyncio.run(eval_support_v2.judge_result_file(path, real=False, db=db, provider=provider))
    assert fake.calls == []


def test_real_judge_requires_isolated_guard(tmp_path):
    result = _result()
    result["mode"] = "real"
    path = tmp_path / "run.json"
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
        asyncio.run(eval_support_v2.judge_result_file(path, real=True, settings=settings))


def test_failed_call_is_charged_and_resume_keeps_v1(tmp_path):
    db = Database(tmp_path / "data")
    db.initialize()
    db.upsert_book("book", "Synthetic", 1)
    before = _result()
    path = tmp_path / "run.json"
    path.write_text(json.dumps(before), encoding="utf-8")

    class FailingProvider:
        async def complete(self, *_args, **_kwargs):
            db.record_llm_call(
                provider="anthropic",
                model=eval_support_v2.JUDGE_MODEL,
                task=_args[1],
                book_id="book",
                cost_usd="0.25",
                status="error",
            )
            raise RuntimeError("simulated failure")

    with pytest.raises(RuntimeError, match="simulated failure"):
        asyncio.run(eval_support_v2.judge_result_file(path, real=False, db=db, provider=FailingProvider()))
    checkpoint = json.loads(path.read_text())
    assert checkpoint["judge_v2_cost_usd"] == "0.25"
    assert checkpoint["support_v2_all"]["sentences_judged"] == 0
    assert checkpoint["support_all"] == before["support_all"]
    provider, fake = _provider(db, '{"verdict":"supported"}')
    resumed = asyncio.run(eval_support_v2.judge_result_file(path, real=False, db=db, provider=provider))
    assert len(fake.calls) == 3
    assert resumed["judge_v2_cost_usd"] == "0.25"
    assert resumed["support_v2_all"]["sentences_judged"] == 3


def test_blind_audit_hides_verdict_and_uses_fixed_seed(tmp_path):
    result = _result()
    for row in result["details"]:
        row["support_sentences_v2"] = eval_support_v2.sentence_units(row)
    units = [unit for row in result["details"] for unit in row["support_sentences_v2"]]
    for unit, verdict in zip(units, ("supported", "partly", "unsupported"), strict=False):
        unit["support_verdict"] = verdict
    result["judge_v2_prompt_sha256"] = eval_support_v2.PROMPT_SHA256
    path = tmp_path / "v9-en.json"
    path.write_text(json.dumps(result), encoding="utf-8")
    pairs = tmp_path / "pairs-v2.jsonl"
    key = tmp_path / "key-v2.jsonl"
    assert eval_support_v2.write_blind_audit([path], pairs, key, seed=12, count=40) == 3
    original = pairs.read_bytes(), key.read_bytes()
    assert all("verdict" not in json.loads(line) for line in pairs.read_text().splitlines())
    assert {json.loads(line)["verdict"] for line in key.read_text().splitlines()} == {
        "supported",
        "partly",
        "unsupported",
    }
    eval_support_v2.write_blind_audit([path], pairs, key, seed=12, count=40)
    assert original == (pairs.read_bytes(), key.read_bytes())
