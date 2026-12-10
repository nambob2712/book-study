from __future__ import annotations

import asyncio
from decimal import Decimal
import json

import pytest

from app.config import ModelConfig, Settings
from app.db import Database
from app.providers import (
    FakeProvider,
    FakeReply,
    LLMProvider,
    SpendCapExceeded,
    Usage,
    calculate_cost,
)


class Answer:
    @classmethod
    def model_validate_json(cls, text: str):
        value = json.loads(text)
        if not isinstance(value.get("answer"), str):
            raise ValueError("answer must be a string")
        return value


def fake_model() -> ModelConfig:
    return ModelConfig(id="fake", provider="fake", json_mode=True)


def paid_model() -> ModelConfig:
    return ModelConfig(
        id="paid-test",
        provider="openai",
        api_key_env="OPENAI_API_KEY",
        price_input_per_million=Decimal("1"),
        price_cached_input_per_million=Decimal("0.5"),
        price_output_per_million=Decimal("2"),
    )


def settings(tmp_path) -> Settings:
    return Settings(
        project_root=tmp_path,
        data_dir=tmp_path,
        app_port=8765,
        default_ingest_model="fake",
        default_chat_model="fake",
        max_spend_usd=Decimal("1"),
        env_values={"OPENAI_API_KEY": "in-memory-test-key"},
    )


def test_calculate_cost_uses_cached_rate():
    assert calculate_cost(paid_model(), Usage(1000, 400, 200)) == Decimal("0.0012")


def test_json_repair_once_and_cache_reuse(tmp_path):
    database = Database(tmp_path)
    database.initialize()
    seen = 0

    def response(**_kwargs):
        nonlocal seen
        seen += 1
        return "not JSON" if seen == 1 else '{"answer":"fixed"}'

    fake = FakeProvider({"chapter": response, "chapter:json_repair": response})
    provider = LLMProvider(database, {"fake": fake_model()}, fake=fake)

    async def run():
        first = await provider.complete(
            "fake",
            "chapter",
            [{"role": "user", "content": "Summarize"}],
            response_model=Answer,
            prompt_version="v1",
        )
        second = await provider.complete(
            "fake",
            "chapter",
            [{"role": "user", "content": "Summarize"}],
            response_model=Answer,
            prompt_version="v1",
        )
        return first, second

    first, second = asyncio.run(run())
    assert first.parsed == {"answer": "fixed"}
    assert second.cached is True
    assert seen == 2
    assert len(database.list_llm_calls()) == 2


def test_fake_stream_exposes_text_blocks_only_when_requested(tmp_path):
    database = Database(tmp_path)
    database.initialize()
    provider = LLMProvider(
        database, {"fake": fake_model()}, fake=FakeProvider({"eval_answer": "A cited sentence."})
    )
    document = {"source": {"type": "text", "data": "A source passage."}}
    messages = [{"role": "user", "content": "Question"}]

    async def collect(include: bool):
        return [
            item
            async for item in provider.stream(
                "fake", "eval_answer", messages, document=document, include_text_blocks=include
            )
        ]

    default = asyncio.run(collect(False))
    detailed = asyncio.run(collect(True))
    assert not any(
        isinstance(item, dict) and item.get("type", "").startswith("text_block") for item in default
    )
    assert [item["type"] for item in detailed if isinstance(item, dict)] == [
        "text_block_start",
        "citation",
        "text_block_stop",
    ]
    assert (
        next(item for item in detailed if isinstance(item, dict) and item["type"] == "citation")["index"] == 0
    )


def test_spend_cap_rejects_concurrent_reservations(tmp_path):
    database = Database(tmp_path)
    database.initialize()
    started = asyncio.Event()
    release = asyncio.Event()
    model = paid_model()
    messages = [{"role": "user", "content": "brief question"}]
    reserve = LLMProvider._max_cost(model, messages, 10)
    provider = LLMProvider(
        database,
        {model.id: model},
        max_spend_usd=reserve * Decimal("1.5"),
        settings=settings(tmp_path),
    )

    async def request(*_args, **_kwargs):
        started.set()
        await release.wait()
        return FakeReply("answer", Usage(10, 0, 2))

    provider._request_once = request

    async def run():
        first = asyncio.create_task(provider.complete(model.id, "chat", messages, max_output_tokens=10))
        await started.wait()
        with pytest.raises(SpendCapExceeded):
            await provider.complete(model.id, "chat", messages, max_output_tokens=10)
        release.set()
        await first

    asyncio.run(run())
    assert len(database.list_llm_calls()) == 1
    assert database.spent_usd() == Decimal("0.000014")
