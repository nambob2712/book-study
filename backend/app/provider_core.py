"""Anthropic/OpenAI adapters with bounded spend and a network-free fake."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from contextvars import ContextVar
from hashlib import sha256
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
import inspect
import json
import re
import time
from typing import Any

from .config import ModelConfig, Settings
from .db import Database


class ProviderError(RuntimeError):
    pass


class SpendCapExceeded(ProviderError):
    pass


class MissingProviderKey(ProviderError):
    pass


class InvalidJSON(ProviderError):
    pass


class OutputTruncated(ProviderError):
    """The provider reached its output limit before completing the response."""


_CLAIM_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {"text": {"type": "string"}, "citations": {"type": "array", "items": {"type": "integer"}}},
    "required": ["text", "citations"],
}
_TERM_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {"term": {"type": "string"}, "definition": {"type": "string"}, "page": {"type": "integer"}},
    "required": ["term", "definition", "page"],
}
_SUPPORT_VERDICT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {"verdict": {"type": "string", "enum": ["supported", "partly", "unsupported"]}},
    "required": ["verdict"],
}
_JSON_SCHEMAS = {
    "ingest_chapter": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "summary": _CLAIM_SCHEMA,
            "key_points": {"type": "array", "items": _CLAIM_SCHEMA},
            "terms": {"type": "array", "items": _TERM_SCHEMA},
        },
        "required": ["summary", "key_points", "terms"],
    },
    "ingest_chapter_merge": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "summary": _CLAIM_SCHEMA,
            "key_points": {"type": "array", "items": _CLAIM_SCHEMA},
            "terms": {"type": "array", "items": _TERM_SCHEMA},
        },
        "required": ["summary", "key_points", "terms"],
    },
    "ingest_book": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "topic": _CLAIM_SCHEMA,
            "central_problem": _CLAIM_SCHEMA,
            "thesis": _CLAIM_SCHEMA,
            "key_ideas": {"type": "array", "items": _CLAIM_SCHEMA},
        },
        "required": ["topic", "central_problem", "thesis", "key_ideas"],
    },
    "chat_router": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "scope": {"type": "string", "enum": ["selection", "chapter", "book"]},
            "chapter_idx": {"type": ["integer", "null"]},
        },
        "required": ["scope", "chapter_idx"],
    },
    "chat_router_v5": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "scope": {"type": "string", "enum": ["selection", "chapter", "book"]},
            "chapter_idx": {"type": ["integer", "null"]},
        },
        "required": ["scope", "chapter_idx"],
    },
    "chat_chapter_select": {
        "type": "object",
        "additionalProperties": False,
        "properties": {"chapter_indices": {"type": "array", "items": {"type": "integer"}}},
        "required": ["chapter_indices"],
    },
    "quiz_support": {
        "type": "object",
        "additionalProperties": False,
        "properties": {"supported": {"type": "boolean"}},
        "required": ["supported"],
    },
    "quiz_grade": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "grade": {"type": "string", "enum": ["correct", "partly", "not_yet"]},
            "feedback": {"type": "string"},
            "follow_up_question": {"type": ["string", "null"]},
        },
        "required": ["grade", "feedback", "follow_up_question"],
    },
    "eval_citation_support": _SUPPORT_VERDICT_SCHEMA,
    "eval_citation_support_v2": _SUPPORT_VERDICT_SCHEMA,
    "chapter_free_recall": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "points": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "index": {"type": "integer"},
                        "status": {"type": "string", "enum": ["recalled", "partly", "missed"]},
                    },
                    "required": ["index", "status"],
                },
            },
            "contradictions": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["points", "contradictions"],
    },
}


def _response_format(task: str) -> dict[str, Any]:
    base_task = task.split(":", 1)[0]
    schema = _JSON_SCHEMAS.get(base_task)
    if schema is None:
        return {"type": "json_object"}
    return {
        "type": "json_schema",
        "json_schema": {
            "name": base_task,
            "strict": True,
            "schema": schema,
        },
    }


@dataclass(frozen=True)
class Usage:
    tokens_in: int = 0
    tokens_cached: int = 0
    tokens_out: int = 0
    tokens_reasoning: int = 0
    tokens_cache_write: int = 0


@dataclass(frozen=True)
class LLMResult:
    text: str
    parsed: Any = None
    usage: Usage = Usage()
    cost_usd: Decimal = Decimal(0)
    cached: bool = False
    model_id: str = ""
    provider: str = ""
    citations: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True)
class FakeReply:
    text: str
    usage: Usage = Usage()
    stop_reason: str | None = None
    citations: tuple[dict[str, Any], ...] | None = None


def calculate_cost(
    model: ModelConfig, usage: Usage, *, service_tier: str | None = None, cache_ttl: str | None = None
) -> Decimal:
    cached = min(max(0, usage.tokens_cached), usage.tokens_in)
    written = min(max(0, usage.tokens_cache_write), usage.tokens_in - cached)
    uncached = max(0, usage.tokens_in - cached - written)
    long = model.provider == "anthropic" and usage.tokens_in > 100_000
    input_price = model.price_input_long_per_million if long else model.price_input_per_million
    cached_price = model.price_cached_input_long_per_million if long else model.price_cached_input_per_million
    output_price = model.price_output_long_per_million if long else model.price_output_per_million
    write_price = (
        (model.price_cache_write_1h_long_per_million if long else model.price_cache_write_1h_per_million)
        if model.provider == "anthropic" and cache_ttl == "1h"
        else input_price * Decimal("1.25")
    )
    amount = (
        Decimal(uncached) * input_price
        + Decimal(cached) * cached_price
        + Decimal(written) * write_price
        + Decimal(usage.tokens_out) * output_price
    ) / Decimal(1_000_000)
    return amount * (2 if service_tier == "fast" else 1)


class FakeProvider:
    """A deterministic local provider. Override responses by task in tests or demos."""

    def __init__(
        self, responses: Mapping[str, str | FakeReply | Callable[..., str | FakeReply]] | None = None
    ):
        self.responses = dict(responses or {})
        self.calls: list[dict[str, Any]] = []

    async def generate(
        self,
        *,
        model_id: str,
        task: str,
        messages: Sequence[Mapping[str, str]],
    ) -> FakeReply:
        self.calls.append({"model_id": model_id, "task": task, "messages": list(messages)})
        responder = self.responses.get(task)
        if responder is None and ":" in task:
            responder = self.responses.get(task.split(":", 1)[0])
        if callable(responder):
            output = responder(messages=messages, model_id=model_id, task=task)
            if inspect.isawaitable(output):
                output = await output
        elif responder is not None:
            output = responder
        else:
            input_text = "\n".join(message.get("content", "") for message in messages)
            # Study prompts contain illustrative [p.N] examples. Choose a
            # physical page from the actual request payload instead.
            source_page: int | None = None
            for message in reversed(messages):
                content = message.get("content", "")
                if "INPUT JSON:\n" not in content:
                    continue
                try:
                    payload = json.loads(content.split("INPUT JSON:\n", 1)[1])
                    pages = payload.get("pages") or payload.get("allowed_citation_pages")
                    if isinstance(pages, list) and pages and isinstance(pages[0], int):
                        source_page = pages[0]
                        break
                except (json.JSONDecodeError, AttributeError):
                    pass
            if source_page is None:
                citations = re.findall(r"\[p\.(\d+)\]", input_text)
                source_page = int(citations[0]) if citations else None
            citation = f"[p.{source_page}]" if source_page is not None else ""
            if task.startswith("quiz_generate"):
                level = task.split(":", 1)[-1]
                output = json.dumps(
                    {
                        "question": f"What does the chapter show about {level}?",
                        "model_answer": "The cited chapter passage explains the idea.",
                        "rubric": "Credit an answer that explains the cited idea.",
                    }
                )
            elif task == "quiz_support":
                output = '{"supported":true}'
            elif task == "quiz_grade":
                output = '{"grade":"partly","feedback":"The answer addresses part of the idea.","follow_up_question":"Why does this happen?"}'
            elif task == "chat_chapter_select":
                try:
                    chapters = json.loads(input_text.split("INPUT JSON:\n", 1)[1])["chapters"]
                    indices = [int(row["idx"]) for row in chapters[:3]]
                except (ValueError, KeyError, IndexError):
                    indices = []
                output = json.dumps({"chapter_indices": indices})
            elif "route" in task or "classif" in task:
                output = '{"scope":"book","chapter_idx":null}'
            elif "chapter" in task and "chat" not in task:
                if model_id == "claude-haiku-5-5":
                    output = json.dumps(
                        {
                            "summary": {
                                "text": f"A chapter summary {citation}".strip(),
                                "citations": [source_page] if source_page else [],
                            },
                            "key_points": [
                                {
                                    "text": f"A key point {citation}".strip(),
                                    "citations": [source_page] if source_page else [],
                                }
                            ],
                            "terms": [],
                        }
                    )
                else:
                    output = json.dumps(
                        {
                            "summary": f"A chapter summary {citation}".strip(),
                            "key_points": [f"A key point {citation}".strip()],
                            "terms": [],
                        }
                    )
            elif "overview" in task or "book_map" in task or task in {"book", "ingest_book", "book_summary"}:
                if model_id == "claude-haiku-5-5":
                    labels = ("Book topic", "Central problem", "Book thesis", "A key idea")

                    def claim(text: str) -> dict[str, Any]:
                        return {
                            "text": f"{text} {citation}".strip(),
                            "citations": [source_page] if source_page else [],
                        }

                    output = json.dumps(
                        {
                            "topic": claim(labels[0]),
                            "central_problem": claim(labels[1]),
                            "thesis": claim(labels[2]),
                            "key_ideas": [claim(labels[3])],
                        }
                    )
                else:
                    output = json.dumps(
                        {
                            "topic": f"Book topic {citation}".strip(),
                            "central_problem": f"Central problem {citation}".strip(),
                            "thesis": f"Book thesis {citation}".strip(),
                            "key_ideas": [f"A key idea {citation}".strip()],
                        }
                    )
            else:
                output = f"The provided pages discuss this topic {citation}".strip()
        if isinstance(output, FakeReply):
            return output
        text = str(output)
        input_bytes = sum(len(message.get("content", "").encode("utf-8")) for message in messages)
        return FakeReply(text=text, usage=Usage(max(1, input_bytes // 4), 0, max(1, len(text) // 4)))


class ProviderCoreMixin:
    def __init__(
        self,
        db: Database,
        models: Mapping[str, ModelConfig],
        max_spend_usd: Decimal | str | float = Decimal("2.00"),
        *,
        settings: Settings | None = None,
        fake: FakeProvider | None = None,
        timeout_seconds: float = 60.0,
        max_attempts: int = 3,
        max_concurrency: int = 4,
    ):
        self.db = db
        self.models = dict(models)
        self.max_spend_usd = Decimal(str(max_spend_usd))
        if self.max_spend_usd < 0:
            raise ValueError("max_spend_usd must be non-negative")
        self.settings = settings
        self.fake = fake or FakeProvider()
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max(1, max_attempts)
        self._semaphores = {model.provider: asyncio.Semaphore(max_concurrency) for model in models.values()}
        self._budget_lock = asyncio.Lock()
        self._reserved_usd = Decimal(0)
        self._batch_reserved: ContextVar[bool] = ContextVar("llm_batch_reserved", default=False)
        self._clients: dict[str, Any] = {}
        self._book_cache_seen: dict[str, float] = {}

    def _model(self, model_id: str) -> ModelConfig:
        try:
            return self.models[model_id]
        except KeyError as exc:
            raise ProviderError(f"Unknown model: {model_id}") from exc

    def model_available(self, model_id: str) -> bool:
        model = self._model(model_id)
        return model.provider == "fake" or bool(self._api_key(model))

    def _api_key(self, model: ModelConfig) -> str | None:
        if model.provider == "fake":
            return None
        if self.settings:
            return self.settings.get_api_key(model.api_key_env)
        import os

        return os.getenv(model.api_key_env or "") or None

    def _client(self, model: ModelConfig) -> Any:
        if model.id in self._clients:
            return self._clients[model.id]
        api_key = self._api_key(model)
        if not api_key:
            raise MissingProviderKey(f"No key is configured for {model.provider}")
        client: Any
        if model.provider == "anthropic":
            try:
                from anthropic import AsyncAnthropic
            except ImportError as exc:
                raise ProviderError("The anthropic package is not installed") from exc
            client = AsyncAnthropic(api_key=api_key, timeout=self.timeout_seconds, max_retries=0)
        else:
            try:
                from openai import AsyncOpenAI
            except ImportError as exc:
                raise ProviderError("The openai package is not installed") from exc
            client = AsyncOpenAI(
                api_key=api_key, base_url=model.base_url, timeout=self.timeout_seconds, max_retries=0
            )
        self._clients[model.id] = client
        return client

    def _reasoning_effort(self, model: ModelConfig, task: str) -> str | None:
        if not model.reasoning_effort:
            return None
        if model.provider == "anthropic":
            if task.startswith("quiz_"):
                return "low"
            if task == "chat_chapter_select":
                return "low"
            return self.settings.anthropic_effort_for(task) if self.settings else "medium"
        return self.settings.reasoning_effort_for(task) if self.settings else "high"

    def _output_limit(self, model: ModelConfig, task: str, visible_tokens: int) -> int:
        # Both providers count reasoning within their output allowance. Haiku's
        # adaptive thinking needs room beyond the visible response budget.
        effort = self._reasoning_effort(model, task)
        if model.provider == "anthropic":
            floor = (
                2048
                if task.startswith("quiz_")
                else 1024
                if task == "chat_chapter_select"
                else 2048
                if task.startswith("chat_router")
                else 8192
                if task.startswith("ingest")
                else 4096
            )
            return max(visible_tokens, floor)
        return (
            visible_tokens * 4
            if model.provider == "openai" and task.startswith("ingest") and effort and effort != "none"
            else visible_tokens
        )

    def _service_tier(self, task: str) -> str | None:
        return self.settings.service_tier_for(task) if self.settings else None

    @staticmethod
    def _usage(response: Any) -> Usage:
        usage = getattr(response, "usage", None)
        if usage is None:
            return Usage()
        prompt = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion = int(getattr(usage, "completion_tokens", 0) or 0)
        details = getattr(usage, "prompt_tokens_details", None)
        cached = int(getattr(details, "cached_tokens", 0) or 0)
        cache_write = int(getattr(details, "cache_write_tokens", 0) or 0)
        completion_details = getattr(usage, "completion_tokens_details", None)
        reasoning = int(getattr(completion_details, "reasoning_tokens", 0) or 0)
        return Usage(
            prompt,
            min(cached, prompt),
            completion,
            min(reasoning, completion),
            min(cache_write, max(0, prompt - cached)),
        )

    @staticmethod
    def _anthropic_usage(usage: Any) -> Usage:
        if usage is None:
            return Usage()
        uncached = int(getattr(usage, "input_tokens", 0) or 0)
        cached = int(getattr(usage, "cache_read_input_tokens", 0) or 0)
        written = int(getattr(usage, "cache_creation_input_tokens", 0) or 0)
        output = int(getattr(usage, "output_tokens", 0) or 0)
        return Usage(uncached + cached + written, cached, output, 0, written)

    @staticmethod
    def _anthropic_payload(
        messages: Sequence[Mapping[str, Any]], document: Mapping[str, Any] | None = None
    ) -> tuple[str, list[dict[str, Any]]]:
        system_parts = [str(m["content"]) for m in messages if m["role"] == "system"]
        system = system_parts[0] if document else "\n\n".join(system_parts)
        turns = [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] != "system"]
        if document:
            if not turns or turns[-1]["role"] != "user":
                raise ProviderError("A citable document needs a final user question")
            turns.insert(0, {"role": "user", "content": [document]})
            if len(system_parts) > 1:
                turns.insert(1, {"role": "user", "content": "\n\n".join(system_parts[1:])})
        return system, turns

    def _book_cache_key(
        self, model_id: str, messages: Sequence[Mapping[str, Any]], document: Mapping[str, Any], task: str
    ) -> str:
        system, _ = self._anthropic_payload(messages, document)
        effort = self._reasoning_effort(self._model(model_id), task)
        encoded = json.dumps([model_id, effort, system, document], ensure_ascii=False, sort_keys=True)
        return sha256(encoded.encode("utf-8")).hexdigest()

    def book_cost_estimate(
        self,
        model_id: str,
        messages: Sequence[Mapping[str, Any]],
        document: Mapping[str, Any],
        prompt_tokens: int,
        output_tokens: int,
        task: str = "chat_answer",
    ) -> tuple[Decimal, str]:
        model = self._model(model_id)
        cache = document.get("cache_control", {}).get("ttl") == "1h"
        key = self._book_cache_key(model_id, messages, document, task) if cache else None
        seen_at = self._book_cache_seen.get(key) if key else None
        cached = seen_at is not None and seen_at > time.monotonic() - 3600
        # The cached prefix is estimated; the API usage is authoritative after the call.
        prefix = max(0, prompt_tokens - 256)
        output_limit = self._output_limit(model, task, output_tokens)
        usage = Usage(
            prompt_tokens, prefix if cached else 0, output_limit, 0, 0 if cached or not cache else prefix
        )
        return calculate_cost(model, usage, cache_ttl="1h" if cache else None), (
            "cached" if cached else "first" if cache else "uncached"
        )

    @staticmethod
    def _max_cost(
        model: ModelConfig,
        messages: Sequence[Mapping[str, Any]],
        output_tokens: int,
        *,
        service_tier: str | None = None,
        document: Mapping[str, Any] | None = None,
        cache_ttl: str | None = None,
        prompt_tokens_estimate: int | None = None,
    ) -> Decimal:
        if (
            model.provider == "anthropic"
            and document is not None
            and prompt_tokens_estimate is not None
            and prompt_tokens_estimate > 0
        ):
            # The book branch counts this exact request with the provider first.
            # Reserve 10% above that estimate and price every token as a cache write.
            input_bound = (prompt_tokens_estimate * 11 + 9) // 10 + 512
        else:
            # Without a provider count, UTF-8 bytes plus framing is conservative.
            prompt_bytes = len(json.dumps([list(messages), document], ensure_ascii=False).encode("utf-8"))
            input_bound = prompt_bytes + 512 + 64 * len(messages)
        long = model.provider == "anthropic" and input_bound > 100_000
        input_price = model.price_input_long_per_million if long else model.price_input_per_million
        output_price = model.price_output_long_per_million if long else model.price_output_per_million
        write_price = (
            (model.price_cache_write_1h_long_per_million if long else model.price_cache_write_1h_per_million)
            if model.provider == "anthropic" and cache_ttl == "1h"
            else input_price * Decimal("1.25")
        )
        amount = (
            Decimal(input_bound) * max(input_price, write_price) + Decimal(output_tokens) * output_price
        ) / Decimal(1_000_000)
        return amount * (2 if service_tier == "fast" else 1)

    def reservation_bound(
        self,
        model_id: str,
        task: str,
        messages: Sequence[Mapping[str, Any]],
        *,
        max_output_tokens: int,
        document: Mapping[str, Any] | None = None,
        prompt_tokens_estimate: int | None = None,
    ) -> Decimal:
        model = self._model(model_id)
        if model.provider == "fake":
            return Decimal(0)
        return self._max_cost(
            model,
            messages,
            self._output_limit(model, task, max_output_tokens),
            service_tier=self._service_tier(task),
            document=document,
            prompt_tokens_estimate=prompt_tokens_estimate,
        )

    async def _reserve(self, amount: Decimal) -> None:
        if self._batch_reserved.get():
            return
        async with self._budget_lock:
            if self.db.spent_usd() + self._reserved_usd + amount > self.max_spend_usd:
                raise SpendCapExceeded(
                    "This request exceeds the remaining API budget. Open Settings to review spend and limits."
                )
            self._reserved_usd += amount

    async def available_spend_usd(self) -> Decimal:
        async with self._budget_lock:
            return max(Decimal(0), self.max_spend_usd - self.db.spent_usd() - self._reserved_usd)

    async def _release(self, amount: Decimal) -> None:
        if self._batch_reserved.get():
            return
        async with self._budget_lock:
            self._reserved_usd -= amount

    @staticmethod
    def _retryable(exc: Exception) -> bool:
        status = getattr(exc, "status_code", None)
        return (
            status == 429
            or isinstance(status, int)
            and 500 <= status < 600
            or isinstance(exc, TimeoutError)
            or exc.__class__.__name__
            in {
                "APITimeoutError",
                "APIConnectionError",
            }
        )

    @asynccontextmanager
    async def reserve_batch(self, amount: Decimal) -> AsyncIterator[None]:
        """Hold one conservative bound while related calls log their actual usage."""
        if self._batch_reserved.get():
            raise ProviderError("Nested spend reservations are not supported")
        await self._reserve(amount)
        token = self._batch_reserved.set(True)
        try:
            yield
        finally:
            self._batch_reserved.reset(token)
            await self._release(amount)


__all__ = [name for name in globals() if not name.startswith("__")]
