"""Local evaluator reports truncated calls without using any provider API."""

from __future__ import annotations

import asyncio
from decimal import Decimal
import json
from types import SimpleNamespace as NS

from app.chat import ChatRoute
from app.config import Settings
from app.db import Database
from app.providers import OutputTruncated
from scripts import evaluate


def test_frozen_vietnamese_sets_keep_english_case_metadata():
    for english_name, vietnamese_name in (("en", "vi"), ("book-extra-en", "book-extra-vi")):
        english, _ = evaluate.load_golden(english_name)
        vietnamese, _ = evaluate.load_golden(vietnamese_name)
        assert len(english) == len(vietnamese)
        for source, translated in zip(english, vietnamese, strict=True):
            assert source["question"] != translated["question"]
            assert {key: value for key, value in source.items() if key != "question"} == {
                key: value for key, value in translated.items() if key != "question"
            }


def evaluator_fixture(tmp_path, monkeypatch):
    book_file = tmp_path / "synthetic-book.pdf"
    book_file.write_bytes(b"synthetic test only")
    monkeypatch.setattr(evaluate, "BOOK", book_file)
    monkeypatch.setattr(evaluate, "load_golden", lambda _language: ([{
        "question": "Explain Alpha", "expected_scope": "chapter", "expected_pages": [1],
    }], "synthetic-golden-hash"))
    settings = Settings(project_root=tmp_path, data_dir=tmp_path / "data", app_port=8766,
                        default_ingest_model="eval-fake", default_chat_model="eval-fake",
                        max_spend_usd=Decimal("2"), env_values={})
    monkeypatch.setattr(evaluate.Settings, "from_env", classmethod(lambda _cls, _root: settings))

    def ensure_book(db, _set_name, **_kwargs):
        db.upsert_book("book", "Synthetic", 1, chat_model="eval-fake")
        db.replace_pages("book", [{"page": 1, "markdown": "Alpha", "included": True}])
        return "book"

    monkeypatch.setattr(evaluate, "ensure_book", ensure_book)
    return tmp_path / "eval.json"


def test_eval_records_router_max_tokens_even_when_routing_stops(tmp_path, monkeypatch):
    output = evaluator_fixture(tmp_path, monkeypatch)
    db = Database(tmp_path / "data")
    db.initialize()
    db.put_setting("app_language", "en")

    class TruncatedRouter:
        def __init__(self, db, _provider, **_kwargs):
            self.db = db

        async def route(self, *_args, **_kwargs):
            self.db.record_llm_call(provider="anthropic", model="claude-haiku-5-5",
                                    task="chat_router", cost_usd="0.001",
                                    status="max_tokens", stop_reason="max_tokens")
            raise OutputTruncated("Claude reached its output limit. Retry this request.")

    monkeypatch.setattr(evaluate, "ChatService", TruncatedRouter)
    result = asyncio.run(evaluate.run(real_model=None, set_name="vi", output=output))
    assert db.get_setting("app_language") == "en"
    written = json.loads(output.read_text(encoding="utf-8"))
    assert written["max_tokens_stop_count"] == result["max_tokens_stop_count"] == 1
    assert result["truncated_question_count"] == 1
    assert result["branch1_hit_at_5"] == 0
    assert result["citation_question_hit_rate"] == 0
    assert result["details"][0]["evaluation_error"] == "max_tokens"


def test_eval_records_answer_max_tokens_without_scoring_partial_answer(tmp_path, monkeypatch):
    output = evaluator_fixture(tmp_path, monkeypatch)

    class TruncatedProvider:
        def __init__(self, db, *_args, **_kwargs):
            self.db = db

        async def stream(self, *_args, **_kwargs):
            yield "Partial answer"
            yield {"type": "citation", "citation": {"start_char_index": 999}}
            yield {"type": "citation", "citation": {"kind": "mismatch"}}
            self.db.record_llm_call(provider="anthropic", model="claude-haiku-5-5",
                                    task="eval_answer", cost_usd="0.002", tokens_in=20,
                                    tokens_out=10, status="interrupted", stop_reason="max_tokens")
            raise OutputTruncated("Claude reached its output limit. Retry this request.")

    class PreparedAnswer:
        def __init__(self, _db, _provider, **_kwargs):
            pass

        async def route(self, *_args, **_kwargs):
            return ChatRoute("chapter", 1, "classifier")

        async def prepare(self, *_args, **_kwargs):
            return NS(scope="chapter", branch="retrieved", retrieval_pages=(),
                      unsupported=False, messages=(), prompt_tokens=None,
                      document=NS(document={"source": {}}))

        def citation_from_delta(self, raw, _prepared):
            if raw.get("kind") == "mismatch":
                return {"page": 1, "pages": [1], "verified": False,
                        "verification_error": "cited_text_mismatch"}
            return None

        def citations_for_answer(self, *_args, **_kwargs):
            return []

    monkeypatch.setattr(evaluate, "LLMProvider", TruncatedProvider)
    monkeypatch.setattr(evaluate, "ChatService", PreparedAnswer)
    result = asyncio.run(evaluate.run(real_model=None, output=output))
    assert json.loads(output.read_text(encoding="utf-8"))["max_tokens_stop_count"] == 1
    assert result["truncated_question_count"] == 1
    assert result["citation_location_rejection_count"] == 1
    assert result["citation_text_mismatch_count"] == 1
    assert result["details"][0]["answer_citations"] == []
    assert result["details"][0]["evaluation_error"] == "max_tokens"


def test_second_book_sets_are_frozen_and_share_case_metadata():
    english, english_hash = evaluate.load_golden("atbs-en")
    vietnamese, vietnamese_hash = evaluate.load_golden("atbs-vi")
    assert len(english) == len(vietnamese) == 16
    assert english_hash != vietnamese_hash
    for source, translated in zip(english, vietnamese, strict=True):
        assert source["question"] != translated["question"]
        assert {key: value for key, value in source.items() if key != "question"} == {
            key: value for key, value in translated.items() if key != "question"
        }


def test_changed_judge_prompt_refuses_before_book_access(tmp_path, monkeypatch):
    output = evaluator_fixture(tmp_path, monkeypatch)
    from scripts import eval_support
    monkeypatch.setattr(eval_support, "PROMPT", tmp_path / "changed-prompt.txt")
    eval_support.PROMPT.write_text("changed", encoding="utf-8")

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Book accessed before prompt hash check")

    monkeypatch.setattr(evaluate, "ensure_book", forbidden)
    import pytest
    with pytest.raises(RuntimeError, match="prompt changed after freeze"):
        asyncio.run(evaluate.run(real_model=None, set_name="atbs-en", output=output))


def test_changed_second_book_questions_refuse_before_book_access(tmp_path, monkeypatch):
    output = tmp_path / "eval.json"
    changed = tmp_path / "changed.jsonl"
    changed.write_text('{"question":"changed"}\n', encoding="utf-8")
    monkeypatch.setattr(evaluate, "GOLDEN_ATBS", changed)
    monkeypatch.setattr(evaluate, "ensure_book", lambda *_args, **_kwargs: (_ for _ in ()).throw(
        AssertionError("Book accessed before golden hash check")))
    import pytest
    with pytest.raises(RuntimeError, match="Golden set changed after freeze"):
        asyncio.run(evaluate.run(real_model=None, set_name="atbs-en", output=output))


def test_answer_retains_each_cited_statement_and_passage(tmp_path, monkeypatch):
    output = evaluator_fixture(tmp_path, monkeypatch)

    class CitedProvider:
        def __init__(self, *_args, **_kwargs):
            pass

        async def stream(self, *_args, **_kwargs):
            yield {"type": "text_block_start", "index": 0}
            yield "An uncited introduction. "
            yield {"type": "text_block_stop", "index": 0}
            yield {"type": "text_block_start", "index": 1}
            yield "The loop repeats. "
            yield {"type": "citation", "index": 1,
                   "citation": {"cited_text": "The loop repeats."}}
            yield "The condition is true."
            yield {"type": "citation", "index": 1,
                   "citation": {"cited_text": "The condition is true."}}
            yield {"type": "text_block_stop", "index": 1}

    class PreparedAnswer:
        def __init__(self, *_args, **_kwargs):
            pass

        async def route(self, *_args, **_kwargs):
            return ChatRoute("chapter", 1, "classifier")

        async def prepare(self, *_args, **_kwargs):
            return NS(scope="chapter", branch="retrieved", retrieval_pages=(1,),
                      unsupported=False, messages=(), prompt_tokens=None,
                      document=NS(document={"source": {}}))

        def citation_from_delta(self, raw, _prepared):
            return {"page": 1, "pages": [1], "verified": True,
                    "cited_text": raw["cited_text"]}

    monkeypatch.setattr(evaluate, "LLMProvider", CitedProvider)
    monkeypatch.setattr(evaluate, "ChatService", PreparedAnswer)
    result = asyncio.run(evaluate.run(real_model=None, output=output))
    detail = result["details"][0]
    assert detail["answer_text"] == "An uncited introduction. The loop repeats. The condition is true."
    assert [(item["statement"], item["passage"], item["pages"])
            for item in detail["citation_details"]] == [
                ("The loop repeats. The condition is true.", "The loop repeats.", [1]),
                ("The loop repeats. The condition is true.", "The condition is true.", [1]),
            ]


def test_second_book_refuses_pdf_content_changed_under_same_path(monkeypatch):
    from pathlib import Path
    monkeypatch.setattr(evaluate, "book_source", lambda _set: (
        Path("/tmp/frozen.pdf"), [1], "Synthetic"))
    monkeypatch.setattr(evaluate, "ATBS_BOOK", Path("/tmp/frozen.pdf"))
    monkeypatch.setattr(evaluate, "file_sha256", lambda _path: "different")
    import pytest
    with pytest.raises(RuntimeError, match="PDF content differs"):
        evaluate.ensure_book(object(), "atbs-en")


def test_real_run_refuses_nonisolated_database(tmp_path, monkeypatch):
    output = evaluator_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(evaluate, "ensure_book", lambda *_args, **_kwargs: (_ for _ in ()).throw(
        AssertionError("Book accessed before isolated database check")))
    import pytest
    with pytest.raises(RuntimeError, match="requires DATA_DIR"):
        asyncio.run(evaluate.run(real_model="claude-haiku-5-5", output=output))
