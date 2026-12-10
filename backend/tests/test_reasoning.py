from __future__ import annotations

import asyncio
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.config import ModelConfig, Settings
from app.db import Database
from app.library import estimate_ingest
from app.model_catalog import MODELS, PROVIDERS
from app.pdf_ingest import ParsedBook, ParsedPage
from app.providers import LLMProvider, ProviderError, _response_format, calculate_cost


def _settings(tmp_path, **extra: str) -> Settings:
    return Settings(
        project_root=tmp_path,
        data_dir=tmp_path,
        app_port=8765,
        default_ingest_model="gpt-6-luna",
        default_chat_model="gpt-6-luna",
        max_spend_usd=Decimal("2"),
        env_values={"OPENAI_API_KEY": "in-memory-only-test-value", **extra},
    )


def _response(reasoning: int = 60):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="answer"))],
        usage=SimpleNamespace(
            prompt_tokens=100,
            completion_tokens=80,
            prompt_tokens_details=SimpleNamespace(cached_tokens=20),
            completion_tokens_details=SimpleNamespace(reasoning_tokens=reasoning),
        ),
    )


def test_reasoning_parameter_token_log_and_cost(tmp_path):
    db = Database(tmp_path)
    db.initialize()
    calls = []

    async def create(**kwargs):
        calls.append(kwargs)
        return _response()

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    provider = LLMProvider(db, {"gpt-6-luna": MODELS["gpt-6-luna"]}, settings=_settings(tmp_path))
    provider._client = lambda _model: client
    result = asyncio.run(
        provider.complete(
            "gpt-6-luna",
            "ingest_chapter",
            [{"role": "user", "content": "test"}],
            max_output_tokens=100,
        )
    )
    assert calls[0]["reasoning_effort"] == "high"
    assert calls[0]["max_completion_tokens"] == 400
    assert result.usage.tokens_reasoning == 60
    assert result.usage.tokens_out == 80  # completion already includes reasoning
    row = db.list_llm_calls()[0]
    assert row["tokens_reasoning"] == 60
    assert row["reasoning_effort"] == "high"
    assert Decimal(row["cost_usd"]) == calculate_cost(MODELS["gpt-6-luna"], result.usage)


def test_effort_is_per_task_and_only_for_capable_models(tmp_path):
    db = Database(tmp_path)
    db.initialize()
    settings = _settings(
        tmp_path, OPENAI_REASONING_EFFORT_CHAT="low", OPENAI_REASONING_EFFORT_ROUTER="medium"
    )
    provider = LLMProvider(
        db,
        {
            "gpt-6-luna": MODELS["gpt-6-luna"],
            "plain": ModelConfig(id="plain", provider="openai", api_key_env="OPENAI_API_KEY"),
        },
        settings=settings,
    )
    calls = []

    async def create(**kwargs):
        calls.append(kwargs)
        return _response(0)

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    provider._client = lambda _model: client

    async def run():
        await provider.complete("gpt-6-luna", "chat_router", [{"role": "user", "content": "route"}])
        await provider.complete("gpt-6-luna", "chat", [{"role": "user", "content": "question"}])
        await provider.complete("plain", "chat", [{"role": "user", "content": "question"}])

    asyncio.run(run())
    assert [call.get("reasoning_effort") for call in calls] == ["medium", "low", None]
    assert [row["reasoning_effort"] for row in db.list_llm_calls()] == ["medium", "low", None]


def test_router_timeout_stops_after_one_attempt(tmp_path):
    db = Database(tmp_path)
    db.initialize()
    settings = _settings(tmp_path, ROUTER_TIMEOUT_S="0.01")
    provider = LLMProvider(db, {"gpt-6-luna": MODELS["gpt-6-luna"]}, settings=settings, max_attempts=3)
    attempts = 0

    async def create(**_kwargs):
        nonlocal attempts
        attempts += 1
        await asyncio.sleep(0.1)
        return _response()

    provider._client = lambda _model: SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    with pytest.raises(ProviderError):
        asyncio.run(
            provider.complete(
                "gpt-6-luna",
                "chat_router",
                [{"role": "user", "content": "route"}],
                max_output_tokens=20,
            )
        )
    assert attempts == 1


def test_reasoning_estimate_uses_assumption_then_measured_task_ratio(tmp_path):
    db = Database(tmp_path)
    db.initialize()
    parsed = ParsedBook(
        pages=(
            ParsedPage(
                page=1,
                markdown="# One\nUseful text [p.1]",
                raw_markdown="# One\nUseful text [p.1]",
                label="1",
                included=True,
            ),
        )
    )
    first = estimate_ingest(parsed, MODELS["gpt-6-luna"], db=db)
    assert first["reasoning_tokens"] > 0
    assert first["reasoning_basis"] == "assumed_3x_visible_output"
    db.record_llm_call(
        provider="openai",
        model="gpt-6-luna",
        task="ingest_chapter",
        tokens_out=100,
        tokens_reasoning=50,
        reasoning_effort="high",
    )
    db.record_llm_call(
        provider="openai",
        model="gpt-6-luna",
        task="ingest_book",
        tokens_out=100,
        tokens_reasoning=50,
        reasoning_effort="high",
    )
    second = estimate_ingest(parsed, MODELS["gpt-6-luna"], db=db)
    assert second["reasoning_basis"] == "measured_task_average_with_3x_fallback"
    assert second["reasoning_tokens"] < first["reasoning_tokens"]
    assert second["cost_usd"] < first["cost_usd"]


def test_fast_chat_sends_tier_and_book_cache_key_and_prices_cache_write(tmp_path):
    db = Database(tmp_path)
    db.initialize()
    db.upsert_book("book-hash", "Book", 1)
    calls = []

    async def create(**kwargs):
        calls.append(kwargs)
        response = _response(reasoning=10)
        response.usage.prompt_tokens_details.cache_write_tokens = 30
        return response

    provider = LLMProvider(
        db,
        {"gpt-6-luna": MODELS["gpt-6-luna"]},
        settings=_settings(tmp_path, OPENAI_SERVICE_TIER_CHAT="fast"),
    )
    provider._client = lambda _model: SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    result = asyncio.run(
        provider.complete(
            "gpt-6-luna",
            "chat_answer",
            [{"role": "user", "content": "question"}],
            book_id="book-hash",
            max_output_tokens=1200,
        )
    )
    assert calls[0]["service_tier"] == "fast"
    assert calls[0]["prompt_cache_key"] == "book-hash"
    assert calls[0]["max_completion_tokens"] == 1200
    assert calls[0]["reasoning_effort"] == "low"
    assert calls[0]["store"] is False
    assert result.usage.tokens_cache_write == 30
    assert result.cost_usd == calculate_cost(MODELS["gpt-6-luna"], result.usage, service_tier="fast")
    row = db.list_llm_calls()[0]
    assert row["service_tier"] == "fast"
    assert row["tokens_cache_write"] == 30


def test_structured_output_schema_for_study_and_router():
    chapter = _response_format("ingest_chapter")
    assert chapter["type"] == "json_schema"
    assert chapter["json_schema"]["strict"] is True
    assert chapter["json_schema"]["schema"]["required"] == ["summary", "key_points", "terms"]
    assert _response_format("chat_router")["json_schema"]["schema"]["required"] == ["scope", "chapter_idx"]


def test_v6_catalog_and_old_private_env_compatibility(tmp_path):
    assert set(MODELS) == {"claude-haiku-5-5", "claude-sonnet-5-5", "gpt-6-luna", "gpt-6-sol"}
    assert PROVIDERS == {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}
    private_dir = tmp_path / "backend"
    private_dir.mkdir()
    path = private_dir / ".env"
    old_content = "DEFAULT_INGEST_MODEL=retired-model\nDEFAULT_CHAT_MODEL=retired-model\n"
    path.write_text(old_content, encoding="utf-8")
    settings = Settings.from_env(tmp_path)
    assert settings.default_ingest_model == "claude-haiku-5-5"
    assert settings.default_chat_model == "claude-haiku-5-5"
    assert settings.reasoning_effort_for("ingest_chapter") == "high"
    assert settings.reasoning_effort_for("chat_answer") == "low"
    assert settings.reasoning_effort_for("chat_deep") == "high"
    assert settings.reasoning_effort_for("chat_router") == "none"
    assert settings.service_tier_for("chat_answer") == "default"
    assert settings.service_tier_for("chat_router") is None
    assert settings.chat_max_output_tokens == 1200
    assert path.read_text(encoding="utf-8") == old_content


def test_stream_records_first_token_cache_and_deep_override(tmp_path):
    db = Database(tmp_path)
    db.initialize()
    db.upsert_book("book-hash", "Book", 1)
    calls = []

    async def create(**kwargs):
        calls.append(kwargs)

        async def chunks():
            await asyncio.sleep(0.002)
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="Answer"))], usage=None
            )
            usage = _response(reasoning=30).usage
            yield SimpleNamespace(choices=[], usage=usage)

        return chunks()

    provider = LLMProvider(db, {"gpt-6-luna": MODELS["gpt-6-luna"]}, settings=_settings(tmp_path))
    provider._client = lambda _model: SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )

    async def run():
        return "".join(
            [
                part
                async for part in provider.stream(
                    "gpt-6-luna",
                    "chat_deep",
                    [{"role": "user", "content": "question"}],
                    book_id="book-hash",
                    max_output_tokens=1200,
                    reasoning_effort="high",
                )
            ]
        )

    assert asyncio.run(run()) == "Answer"
    assert calls[0]["reasoning_effort"] == "high"
    assert calls[0]["service_tier"] == "default"
    assert calls[0]["prompt_cache_key"] == "book-hash"
    row = db.list_llm_calls()[0]
    assert row["tokens_cached"] == 20
    assert row["tokens_reasoning"] == 30
    assert row["ttft_ms"] is not None and row["ttft_ms"] >= 0


def test_embedding_model_cache_lives_with_the_data(tmp_path, monkeypatch) -> None:
    # The OS temp directory is cleared after a reboot; the model must survive it.
    monkeypatch.delenv("FASTEMBED_CACHE_PATH", raising=False)
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "library"))
    Settings.from_env(tmp_path)
    import os

    assert os.environ["FASTEMBED_CACHE_PATH"] == str(tmp_path / "library" / "models")

    monkeypatch.setenv("FASTEMBED_CACHE_PATH", str(tmp_path / "chosen"))
    Settings.from_env(tmp_path)
    assert os.environ["FASTEMBED_CACHE_PATH"] == str(tmp_path / "chosen")

    monkeypatch.delenv("FASTEMBED_CACHE_PATH")
    (tmp_path / "backend").mkdir()
    (tmp_path / "backend" / ".env").write_text(f"FASTEMBED_CACHE_PATH={tmp_path / 'from-env-file'}\n")
    Settings.from_env(tmp_path)
    assert os.environ["FASTEMBED_CACHE_PATH"] == str(tmp_path / "from-env-file")
