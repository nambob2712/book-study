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
from .db import Database, cache_key as make_cache_key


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
    "type": "object", "additionalProperties": False,
    "properties": {"text": {"type": "string"},
                   "citations": {"type": "array", "items": {"type": "integer"}}},
    "required": ["text", "citations"],
}
_TERM_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {"term": {"type": "string"}, "definition": {"type": "string"},
                   "page": {"type": "integer"}},
    "required": ["term", "definition", "page"],
}
_JSON_SCHEMAS = {
    "ingest_chapter": {
        "type": "object", "additionalProperties": False,
        "properties": {"summary": _CLAIM_SCHEMA,
                       "key_points": {"type": "array", "items": _CLAIM_SCHEMA},
                       "terms": {"type": "array", "items": _TERM_SCHEMA}},
        "required": ["summary", "key_points", "terms"],
    },
    "ingest_chapter_merge": {
        "type": "object", "additionalProperties": False,
        "properties": {"summary": _CLAIM_SCHEMA,
                       "key_points": {"type": "array", "items": _CLAIM_SCHEMA},
                       "terms": {"type": "array", "items": _TERM_SCHEMA}},
        "required": ["summary", "key_points", "terms"],
    },
    "ingest_book": {
        "type": "object", "additionalProperties": False,
        "properties": {"topic": _CLAIM_SCHEMA, "central_problem": _CLAIM_SCHEMA,
                       "thesis": _CLAIM_SCHEMA,
                       "key_ideas": {"type": "array", "items": _CLAIM_SCHEMA}},
        "required": ["topic", "central_problem", "thesis", "key_ideas"],
    },
    "chat_router": {
        "type": "object", "additionalProperties": False,
        "properties": {"scope": {"type": "string", "enum": ["selection", "chapter", "book"]},
                       "chapter_idx": {"type": ["integer", "null"]},
                       "search_query_en": {"type": "string"}},
        "required": ["scope", "chapter_idx", "search_query_en"],
    },
    "chat_router_v5": {
        "type": "object", "additionalProperties": False,
        "properties": {"scope": {"type": "string", "enum": ["selection", "chapter", "book"]},
                       "chapter_idx": {"type": ["integer", "null"]}},
        "required": ["scope", "chapter_idx"],
    },
    "chat_chapter_select": {
        "type": "object", "additionalProperties": False,
        "properties": {"chapter_indices": {"type": "array", "items": {"type": "integer"}}},
        "required": ["chapter_indices"],
    },
    "quiz_support": {
        "type": "object", "additionalProperties": False,
        "properties": {"supported": {"type": "boolean"}},
        "required": ["supported"],
    },
    "quiz_grade": {
        "type": "object", "additionalProperties": False,
        "properties": {"grade": {"type": "string", "enum": ["correct", "partly", "not_yet"]},
                       "feedback": {"type": "string"},
                       "follow_up_question": {"type": ["string", "null"]}},
        "required": ["grade", "feedback", "follow_up_question"],
    },
}


def _response_format(task: str) -> dict[str, Any]:
    base_task = task.split(":", 1)[0]
    schema = _JSON_SCHEMAS.get(base_task)
    if schema is None:
        return {"type": "json_object"}
    return {"type": "json_schema", "json_schema": {
        "name": base_task, "strict": True, "schema": schema,
    }}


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


def calculate_cost(model: ModelConfig, usage: Usage, *, service_tier: str | None = None,
                   cache_ttl: str | None = None) -> Decimal:
    cached = min(max(0, usage.tokens_cached), usage.tokens_in)
    written = min(max(0, usage.tokens_cache_write), usage.tokens_in - cached)
    uncached = max(0, usage.tokens_in - cached - written)
    long = model.provider == "anthropic" and usage.tokens_in > 100_000
    input_price = model.price_input_long_per_million if long else model.price_input_per_million
    cached_price = model.price_cached_input_long_per_million if long else model.price_cached_input_per_million
    output_price = model.price_output_long_per_million if long else model.price_output_per_million
    write_price = ((model.price_cache_write_1h_long_per_million if long else model.price_cache_write_1h_per_million)
                   if model.provider == "anthropic" and cache_ttl == "1h" else input_price * Decimal("1.25"))
    amount = (Decimal(uncached) * input_price + Decimal(cached) * cached_price
              + Decimal(written) * write_price + Decimal(usage.tokens_out) * output_price) / Decimal(1_000_000)
    return amount * (2 if service_tier == "fast" else 1)


class FakeProvider:
    """A deterministic local provider. Override responses by task in tests or demos."""

    def __init__(self, responses: Mapping[str, str | FakeReply | Callable[..., str | FakeReply]] | None = None):
        self.responses = dict(responses or {})
        self.calls: list[dict[str, Any]] = []

    async def generate(
        self, *, model_id: str, task: str, messages: Sequence[Mapping[str, str]],
    ) -> FakeReply:
        self.calls.append({"model_id": model_id, "task": task, "messages": list(messages)})
        responder = self.responses.get(task)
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
            synthetic_vi = model_id in {"claude-haiku-5-5", "claude-sonnet-5-5"} and (
                "in Vietnamese" in input_text or "App language: vi" in input_text)
            if task.startswith("quiz_generate"):
                level = task.split(":", 1)[-1]
                output = json.dumps({"question": f"Chương giải thích gì ở mức {level}?" if synthetic_vi else
                                                 f"What does the chapter show about {level}?",
                                     "model_answer": "Đoạn trích trong chương giải thích ý này." if synthetic_vi else
                                                     "The cited chapter passage explains the idea.",
                                     "rubric": "Chấp nhận câu trả lời giải thích đúng ý trích dẫn." if synthetic_vi else
                                               "Credit an answer that explains the cited idea."}, ensure_ascii=False)
            elif task == "quiz_support":
                output = '{"supported":true}'
            elif task == "quiz_grade":
                output = (json.dumps({"grade": "partly", "feedback": "Câu trả lời mới nêu một phần ý chính.",
                                      "follow_up_question": "Vì sao điều đó xảy ra?"}, ensure_ascii=False)
                          if synthetic_vi else
                          '{"grade":"partly","feedback":"The answer addresses part of the idea.","follow_up_question":"Why does this happen?"}')
            elif task == "chat_chapter_select":
                try:
                    chapters = json.loads(input_text.split("INPUT JSON:\n", 1)[1])["chapters"]
                    indices = [int(row["idx"]) for row in chapters[:3]]
                except (ValueError, KeyError, IndexError):
                    indices = []
                output = json.dumps({"chapter_indices": indices})
            elif "route" in task or "classif" in task:
                output = '{"scope":"book","chapter_idx":null,"search_query_en":"book question"}'
            elif "chapter" in task and "chat" not in task:
                if model_id == "claude-haiku-5-5":
                    summary = "Ý chính của chương" if synthetic_vi else "A chapter summary"
                    point = "Điểm quan trọng" if synthetic_vi else "A key point"
                    output = json.dumps({
                        "summary": {"text": f"{summary} {citation}".strip(), "citations": [source_page] if source_page else []},
                        "key_points": [{"text": f"{point} {citation}".strip(), "citations": [source_page] if source_page else []}],
                        "terms": [],
                    }, ensure_ascii=False)
                else:
                    output = json.dumps({
                        "summary": f"A chapter summary {citation}".strip(),
                        "key_points": [f"A key point {citation}".strip()],
                        "terms": [],
                    })
            elif "overview" in task or "book_map" in task or task in {"book", "ingest_book", "book_summary"}:
                if model_id == "claude-haiku-5-5":
                    labels = (("Chủ đề sách", "Vấn đề trung tâm", "Luận điểm", "Ý chính") if synthetic_vi else
                              ("Book topic", "Central problem", "Book thesis", "A key idea"))
                    claim = lambda text: {"text": f"{text} {citation}".strip(),
                                          "citations": [source_page] if source_page else []}
                    output = json.dumps({"topic": claim(labels[0]), "central_problem": claim(labels[1]),
                                         "thesis": claim(labels[2]), "key_ideas": [claim(labels[3])]},
                                        ensure_ascii=False)
                else:
                    output = json.dumps({
                        "topic": f"Book topic {citation}".strip(),
                        "central_problem": f"Central problem {citation}".strip(),
                        "thesis": f"Book thesis {citation}".strip(),
                        "key_ideas": [f"A key idea {citation}".strip()],
                    })
            else:
                answer = ("Các trang được cung cấp có nói về chủ đề này." if synthetic_vi else
                          "The provided pages discuss this topic")
                output = f"{answer} {citation}".strip()
        if isinstance(output, FakeReply):
            return output
        text = str(output)
        input_bytes = sum(len(message.get("content", "").encode("utf-8")) for message in messages)
        return FakeReply(text=text, usage=Usage(max(1, input_bytes // 4), 0, max(1, len(text) // 4)))


class LLMProvider:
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
            client = AsyncOpenAI(api_key=api_key, base_url=model.base_url,
                                 timeout=self.timeout_seconds, max_retries=0)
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
            floor = (2048 if task.startswith("quiz_") else
                     1024 if task == "chat_chapter_select" else
                     2048 if task.startswith("chat_router") else
                     8192 if task.startswith("ingest") else 4096)
            return max(visible_tokens, floor)
        return visible_tokens * 4 if model.provider == "openai" and task.startswith("ingest") and effort and effort != "none" else visible_tokens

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
        return Usage(prompt, min(cached, prompt), completion, min(reasoning, completion),
                     min(cache_write, max(0, prompt - cached)))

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
    def _anthropic_payload(messages: Sequence[Mapping[str, Any]],
                           document: Mapping[str, Any] | None = None) -> tuple[str, list[dict[str, Any]]]:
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

    def _book_cache_key(self, model_id: str, messages: Sequence[Mapping[str, Any]],
                        document: Mapping[str, Any], task: str) -> str:
        system, _ = self._anthropic_payload(messages, document)
        effort = self._reasoning_effort(self._model(model_id), task)
        encoded = json.dumps([model_id, effort, system, document], ensure_ascii=False, sort_keys=True)
        return sha256(encoded.encode("utf-8")).hexdigest()

    async def count_tokens(self, model_id: str, messages: Sequence[Mapping[str, Any]],
                           document: Mapping[str, Any]) -> int:
        model = self._model(model_id)
        if model.provider == "fake":
            return max(1, len(json.dumps([messages, document], ensure_ascii=False).encode("utf-8")) // 4)
        if model.provider != "anthropic":
            raise ProviderError("Token counting is only used for the Claude book branch")
        system, turns = self._anthropic_payload(messages, document)
        result = await self._client(model).messages.count_tokens(
            model=model.id, system=system, messages=turns,
        )
        return int(result.input_tokens)

    async def complete_cited(self, model_id: str, task: str,
                             messages: Sequence[Mapping[str, Any]], document: Mapping[str, Any], *,
                             book_id: str, prompt_tokens_estimate: int,
                             max_output_tokens: int = 700) -> LLMResult:
        """One non-streaming cited response; citations stay separate from answer text."""
        model = self._model(model_id)
        if model.provider not in {"anthropic", "fake"}:
            raise ProviderError("Cited quiz generation requires Claude")
        if model.provider == "fake":
            reply = await self.fake.generate(model_id=model.id, task=task, messages=messages)
            raw = reply.citations
            if raw is None:
                source_text = document["source"]["data"]
                quote = source_text[:min(120, len(source_text))]
                raw = ({"type": "char_location", "document_index": 0,
                        "start_char_index": 0, "end_char_index": len(quote), "cited_text": quote},)
            return LLMResult(reply.text, usage=reply.usage, model_id=model.id,
                             provider="fake", citations=tuple(raw))
        if not self._api_key(model):
            raise MissingProviderKey("No key is configured for anthropic")
        output_limit = self._output_limit(model, task, max_output_tokens)
        reservation = self._max_cost(model, messages, output_limit, document=document,
                                     prompt_tokens_estimate=prompt_tokens_estimate)
        async with self._semaphores[model.provider]:
            await self._reserve(reservation)
            started = time.monotonic()
            usage = Usage()
            completed = False
            error: Exception | None = None
            stop_reason: str | None = None
            try:
                system, turns = self._anthropic_payload(messages, document)
                response = await self._client(model).messages.create(
                    model=model.id, max_tokens=output_limit, system=system,
                    messages=turns, output_config={"effort": self._reasoning_effort(model, task)},
                )
                usage = self._anthropic_usage(response.usage)
                stop_reason = response.stop_reason
                if stop_reason == "refusal":
                    raise ProviderError("Claude refused this request.")
                if stop_reason == "max_tokens":
                    raise OutputTruncated("Claude reached its output limit. Retry this request.")
                if usage == Usage():
                    raise ProviderError("Provider did not report token usage")
                text_parts: list[str] = []
                raw_citations: list[dict[str, Any]] = []
                for block in response.content:
                    if block.type != "text":
                        continue
                    text_parts.append(block.text)
                    raw_citations.extend(c.model_dump() if hasattr(c, "model_dump") else dict(c)
                                         for c in (getattr(block, "citations", None) or []))
                completed = True
                return LLMResult("".join(text_parts), usage=usage,
                                 cost_usd=calculate_cost(model, usage), model_id=model.id,
                                 provider=model.provider, citations=tuple(raw_citations))
            except Exception as exc:
                error = exc
                if isinstance(exc, ProviderError):
                    raise
                status = getattr(exc, "status_code", None)
                suffix = f" (HTTP {status})" if isinstance(status, int) else ""
                raise ProviderError(f"Provider request failed{suffix}") from None
            finally:
                status_code = getattr(error, "status_code", None)
                cost = (calculate_cost(model, usage) if usage != Usage() else
                        Decimal(0) if status_code == 429 else reservation)
                status = ("ok" if completed else "rate_limited" if status_code == 429 else
                          stop_reason if stop_reason in {"refusal", "max_tokens"} and usage != Usage() else
                          "error" if usage != Usage() else "error_estimated")
                self.db.record_llm_call(
                    provider=model.provider, model=model.id, task=task,
                    tokens_in=usage.tokens_in, tokens_cached=usage.tokens_cached,
                    tokens_cache_write=usage.tokens_cache_write, tokens_out=usage.tokens_out,
                    cost_usd=cost, latency_ms=round((time.monotonic() - started) * 1000),
                    book_id=book_id, status=status,
                    reasoning_effort=self._reasoning_effort(model, task), branch="quiz",
                    stop_reason=stop_reason,
                )
                await self._release(reservation)

    def book_cost_estimate(self, model_id: str, messages: Sequence[Mapping[str, Any]],
                           document: Mapping[str, Any], prompt_tokens: int,
                           output_tokens: int, task: str = "chat_answer") -> tuple[Decimal, str]:
        model = self._model(model_id)
        cache = document.get("cache_control", {}).get("ttl") == "1h"
        key = self._book_cache_key(model_id, messages, document, task) if cache else None
        cached = bool(key and self._book_cache_seen.get(key, 0) > time.monotonic() - 3600)
        # The cached prefix is estimated; the API usage is authoritative after the call.
        prefix = max(0, prompt_tokens - 256)
        output_limit = self._output_limit(model, task, output_tokens)
        usage = Usage(prompt_tokens, prefix if cached else 0, output_limit, 0,
                      0 if cached or not cache else prefix)
        return calculate_cost(model, usage, cache_ttl="1h" if cache else None), (
            "cached" if cached else "first" if cache else "uncached")

    @staticmethod
    def _max_cost(model: ModelConfig, messages: Sequence[Mapping[str, Any]], output_tokens: int,
                  *, service_tier: str | None = None, document: Mapping[str, Any] | None = None,
                  cache_ttl: str | None = None,
                  prompt_tokens_estimate: int | None = None) -> Decimal:
        if (model.provider == "anthropic" and document is not None
                and prompt_tokens_estimate is not None and prompt_tokens_estimate > 0):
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
        write_price = ((model.price_cache_write_1h_long_per_million if long else model.price_cache_write_1h_per_million)
                       if model.provider == "anthropic" and cache_ttl == "1h" else input_price * Decimal("1.25"))
        amount = (
            Decimal(input_bound) * max(input_price, write_price)
            + Decimal(output_tokens) * output_price
        ) / Decimal(1_000_000)
        return amount * (2 if service_tier == "fast" else 1)

    def reservation_bound(self, model_id: str, task: str,
                          messages: Sequence[Mapping[str, Any]], *,
                          max_output_tokens: int, document: Mapping[str, Any] | None = None,
                          prompt_tokens_estimate: int | None = None) -> Decimal:
        model = self._model(model_id)
        if model.provider == "fake":
            return Decimal(0)
        return self._max_cost(
            model, messages, self._output_limit(model, task, max_output_tokens),
            service_tier=self._service_tier(task), document=document,
            prompt_tokens_estimate=prompt_tokens_estimate,
        )

    async def _reserve(self, amount: Decimal) -> None:
        if self._batch_reserved.get():
            return
        async with self._budget_lock:
            if self.db.spent_usd() + self._reserved_usd + amount > self.max_spend_usd:
                raise SpendCapExceeded(
                    "Yêu cầu này vượt phần ngân sách API còn lại. Mở Cài đặt để xem mức đã dùng và giới hạn."
                )
            self._reserved_usd += amount

    async def _release(self, amount: Decimal) -> None:
        if self._batch_reserved.get():
            return
        async with self._budget_lock:
            self._reserved_usd -= amount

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

    async def _request_once(
        self,
        model: ModelConfig,
        task: str,
        messages: Sequence[Mapping[str, str]],
        *,
        book_id: str | None,
        json_task: bool,
        max_output_tokens: int,
        reasoning_effort: str | None = None,
    ) -> FakeReply:
        if model.provider == "fake":
            return await self.fake.generate(model_id=model.id, task=task, messages=messages)
        if model.provider == "anthropic":
            system, turns = self._anthropic_payload(messages)
            output_config: dict[str, Any] = {"effort": reasoning_effort or self._reasoning_effort(model, task)}
            if json_task:
                schema = _JSON_SCHEMAS.get(task.split(":", 1)[0])
                if schema is None:
                    raise ProviderError("No Anthropic JSON schema for this task")
                output_config["format"] = {"type": "json_schema", "schema": schema}
            response = await self._client(model).messages.create(
                model=model.id, max_tokens=max_output_tokens, system=system,
                messages=turns, output_config=output_config,
            )
            return FakeReply(
                text="".join(block.text for block in response.content if block.type == "text"),
                usage=self._anthropic_usage(response.usage),
                stop_reason=response.stop_reason,
            )
        kwargs: dict[str, Any] = {
            "model": model.id,
            "messages": list(messages),
            model.max_tokens_param: max_output_tokens,
        }
        if json_task and model.json_mode:
            kwargs["response_format"] = _response_format(task)
        if model.thinking_param:
            kwargs["extra_body"] = dict(model.thinking_param)
        effort = reasoning_effort or self._reasoning_effort(model, task)
        if effort:
            kwargs["reasoning_effort"] = effort
        service_tier = self._service_tier(task)
        if service_tier:
            kwargs["service_tier"] = service_tier
        if book_id and task.startswith("chat") and task != "chat_router":
            kwargs["prompt_cache_key"] = book_id
        kwargs["store"] = False
        response = await self._client(model).chat.completions.create(**kwargs)
        message = response.choices[0].message
        return FakeReply(text=message.content or "", usage=self._usage(response))

    @staticmethod
    def _retryable(exc: Exception) -> bool:
        status = getattr(exc, "status_code", None)
        return status == 429 or isinstance(status, int) and 500 <= status < 600 or isinstance(exc, TimeoutError) or exc.__class__.__name__ in {
            "APITimeoutError", "APIConnectionError",
        }

    async def _call(
        self,
        model: ModelConfig,
        task: str,
        messages: Sequence[Mapping[str, str]],
        *,
        book_id: str | None,
        json_task: bool,
        max_output_tokens: int,
        branch: str | None = None,
    ) -> LLMResult:
        if model.provider != "fake" and not self._api_key(model):
            raise MissingProviderKey(f"No key is configured for {model.provider}")
        semaphore = self._semaphores[model.provider]
        reasoning_effort = self._reasoning_effort(model, task)
        service_tier = self._service_tier(task)
        output_limit = self._output_limit(model, task, max_output_tokens)
        async with semaphore:
            # Router has its own short deadline and must fall back promptly.
            attempts = 1 if task.startswith("chat_router") else self.max_attempts
            for attempt in range(attempts):
                reservation = (
                    Decimal(0) if model.provider == "fake"
                    else self._max_cost(model, messages, output_limit, service_tier=service_tier)
                )
                if model.provider != "fake":
                    await self._reserve(reservation)
                started = time.monotonic()
                try:
                    request = self._request_once(
                        model, task, messages, book_id=book_id, json_task=json_task,
                        max_output_tokens=output_limit,
                    )
                    reply = (await asyncio.wait_for(
                        request, timeout=self.settings.router_timeout_seconds if self.settings else 30.0,
                    ) if task.startswith("chat_router") else await request)
                    latency_ms = round((time.monotonic() - started) * 1000)
                    if reply.stop_reason in {"refusal", "max_tokens"}:
                        refusal_cost = (calculate_cost(model, reply.usage, service_tier=service_tier)
                                        if reply.usage != Usage() else reservation)
                        stopped = reply.stop_reason
                        self.db.record_llm_call(
                            provider=model.provider, model=model.id, task=task,
                            tokens_in=reply.usage.tokens_in, tokens_cached=reply.usage.tokens_cached,
                            tokens_cache_write=reply.usage.tokens_cache_write,
                            tokens_out=reply.usage.tokens_out, tokens_reasoning=reply.usage.tokens_reasoning,
                            cost_usd=refusal_cost, latency_ms=latency_ms, book_id=book_id,
                            status=stopped if reply.usage != Usage() else f"{stopped}_estimated",
                            reasoning_effort=reasoning_effort, service_tier=service_tier, branch=branch,
                            stop_reason=stopped,
                        )
                        if stopped == "max_tokens":
                            raise OutputTruncated("Claude reached its output limit. Retry this request.")
                        raise ProviderError("Claude refused this request.")
                    if model.provider != "fake" and reply.usage == Usage():
                        # A provider result without usage cannot be accounted for safely.
                        self.db.record_llm_call(
                            provider=model.provider, model=model.id, task=task,
                            cost_usd=reservation, latency_ms=latency_ms,
                            book_id=book_id, status="usage_missing_estimated",
                            reasoning_effort=reasoning_effort,
                            service_tier=service_tier,
                            branch=branch,
                            stop_reason=reply.stop_reason,
                        )
                        raise ProviderError("Provider did not report token usage")
                    cost = calculate_cost(model, reply.usage, service_tier=service_tier)
                    self.db.record_llm_call(
                        provider=model.provider, model=model.id, task=task,
                        tokens_in=reply.usage.tokens_in,
                        tokens_cached=reply.usage.tokens_cached,
                        tokens_cache_write=reply.usage.tokens_cache_write,
                        tokens_out=reply.usage.tokens_out,
                        tokens_reasoning=reply.usage.tokens_reasoning,
                        cost_usd=cost, latency_ms=latency_ms, book_id=book_id,
                        reasoning_effort=reasoning_effort,
                        service_tier=service_tier,
                        branch=branch,
                        stop_reason=reply.stop_reason,
                    )
                    return LLMResult(
                        text=reply.text, usage=reply.usage, cost_usd=cost,
                        model_id=model.id, provider=model.provider,
                    )
                except Exception as exc:
                    if not isinstance(exc, ProviderError):
                        status = getattr(exc, "status_code", None)
                        unknown_charge = model.provider != "fake" and status != 429
                        self.db.record_llm_call(
                            provider=model.provider, model=model.id, task=task,
                            cost_usd=reservation if unknown_charge else Decimal(0),
                            latency_ms=round((time.monotonic() - started) * 1000),
                            book_id=book_id,
                            status="error_estimated" if unknown_charge else "error",
                            reasoning_effort=reasoning_effort,
                            service_tier=service_tier,
                            branch=branch,
                        )
                    if self._retryable(exc) and attempt + 1 < attempts:
                        await asyncio.sleep(min(4.0, 0.5 * 2**attempt))
                        continue
                    if isinstance(exc, ProviderError):
                        raise
                    status = getattr(exc, "status_code", None)
                    suffix = f" (HTTP {status})" if isinstance(status, int) else ""
                    raise ProviderError(f"Provider request failed{suffix}") from None
                finally:
                    if model.provider != "fake":
                        await self._release(reservation)
        raise ProviderError("Provider request failed")

    @staticmethod
    def _parse_json(text: str, response_model: Any) -> Any:
        try:
            return response_model.model_validate_json(text)
        except Exception as exc:
            raise InvalidJSON("Model returned invalid JSON for this task") from exc

    async def complete(
        self,
        model_id: str,
        task: str,
        messages: Sequence[Mapping[str, str]],
        *,
        book_id: str | None = None,
        response_model: Any = None,
        cache_key: str | None = None,
        prompt_version: str | None = None,
        max_output_tokens: int = 2048,
    ) -> LLMResult:
        model = self._model(model_id)
        if task.startswith("ingest") and not model.allow_ingest:
            raise ProviderError(f"{model_id} is not available for ingest")
        if cache_key:
            cache_identity = model_id
            effort = self._reasoning_effort(model, task)
            if effort:
                cache_identity = f"{model_id}|reasoning:{effort}"
            cache_key = make_cache_key(
                input_text=cache_key,
                prompt_version=prompt_version or "",
                model_id=cache_identity,
            )
        elif prompt_version:
            cache_identity = model_id
            effort = self._reasoning_effort(model, task)
            if effort:
                cache_identity = f"{model_id}|reasoning:{effort}"
            cache_key = make_cache_key(
                input_text=json.dumps(list(messages), ensure_ascii=False, sort_keys=True),
                prompt_version=prompt_version, model_id=cache_identity,
            )
        if cache_key:
            cached = self.db.get_cache(cache_key)
            if cached is not None:
                parsed = self._parse_json(cached, response_model) if response_model else None
                return LLMResult(
                    text=cached, parsed=parsed, cached=True,
                    model_id=model.id, provider=model.provider,
                )
        request_messages = list(messages)
        if response_model and not model.json_mode:
            request_messages.append({
                "role": "system", "content": "Return exactly one valid JSON object and no other text."
            })
        result = await self._call(
            model, task, request_messages, book_id=book_id,
            json_task=bool(response_model), max_output_tokens=max_output_tokens,
        )
        if response_model:
            try:
                parsed = self._parse_json(result.text, response_model)
            except InvalidJSON:
                first_result = result
                repair_messages = [
                    *request_messages,
                    {"role": "assistant", "content": result.text},
                    {"role": "user", "content": "Repair the previous response into one valid JSON object that satisfies the requested schema. Return JSON only."},
                ]
                result = await self._call(
                    model, f"{task}:json_repair", repair_messages,
                    book_id=book_id, json_task=True,
                    max_output_tokens=max_output_tokens,
                )
                parsed = self._parse_json(result.text, response_model)
                result = LLMResult(
                    text=result.text,
                    usage=Usage(
                        first_result.usage.tokens_in + result.usage.tokens_in,
                        first_result.usage.tokens_cached + result.usage.tokens_cached,
                        first_result.usage.tokens_out + result.usage.tokens_out,
                        first_result.usage.tokens_reasoning + result.usage.tokens_reasoning,
                        first_result.usage.tokens_cache_write + result.usage.tokens_cache_write,
                    ),
                    cost_usd=first_result.cost_usd + result.cost_usd,
                    model_id=model.id,
                    provider=model.provider,
                )
            result = LLMResult(
                text=result.text, parsed=parsed, usage=result.usage,
                cost_usd=result.cost_usd, model_id=model.id, provider=model.provider,
            )
        if cache_key:
            self.db.put_cache(cache_key, result.text, model_id)
        return result

    async def stream(
        self,
        model_id: str,
        task: str,
        messages: Sequence[Mapping[str, Any]],
        *,
        book_id: str | None = None,
        max_output_tokens: int = 2048,
        reasoning_effort: str | None = None,
        document: Mapping[str, Any] | None = None,
        branch: str | None = None,
        prompt_tokens_estimate: int | None = None,
    ) -> AsyncIterator[str | dict[str, Any]]:
        """Yield chat deltas. The caller persists partial text and marks interruptions."""
        model = self._model(model_id)
        if model.provider == "fake":
            result = await self._call(
                model, task, messages, book_id=book_id,
                json_task=False, max_output_tokens=max_output_tokens,
            )
            for word in re.findall(r"\S+\s*", result.text):
                yield word
            if document:
                source = document["source"]
                if source["type"] == "content":
                    quote = source["content"][0]["text"][:160]
                    citation = {"type": "content_block_location", "document_index": 0,
                                "start_block_index": 0, "end_block_index": 1, "cited_text": quote}
                else:
                    quote = source["data"][:160]
                    citation = {"type": "char_location", "document_index": 0,
                                "start_char_index": 0, "end_char_index": len(quote), "cited_text": quote}
                yield {"type": "citation", "citation": citation}
            return
        if model.provider == "anthropic":
            async for delta in self._stream_anthropic(
                model, task, messages, book_id=book_id, max_output_tokens=max_output_tokens,
                document=document, branch=branch, prompt_tokens_estimate=prompt_tokens_estimate,
            ):
                yield delta
            return
        if not self._api_key(model):
            raise MissingProviderKey(f"No key is configured for {model.provider}")
        semaphore = self._semaphores[model.provider]
        reasoning_effort = reasoning_effort or self._reasoning_effort(model, task)
        if reasoning_effort and not model.reasoning_effort:
            raise ProviderError("Selected model does not support reasoning effort")
        service_tier = self._service_tier(task)
        output_limit = self._output_limit(model, task, max_output_tokens)
        async with semaphore:
            for attempt in range(self.max_attempts):
                reservation = self._max_cost(model, messages, output_limit, service_tier=service_tier)
                await self._reserve(reservation)
                started = time.monotonic()
                ttft_ms: int | None = None
                usage = Usage()
                completed = False
                yielded = False
                retry = False
                error: Exception | None = None
                try:
                    kwargs: dict[str, Any] = {
                        "model": model.id,
                        "messages": list(messages),
                        model.max_tokens_param: output_limit,
                        "stream": True,
                        "stream_options": {"include_usage": True},
                    }
                    if model.thinking_param:
                        kwargs["extra_body"] = dict(model.thinking_param)
                    if reasoning_effort:
                        kwargs["reasoning_effort"] = reasoning_effort
                    if service_tier:
                        kwargs["service_tier"] = service_tier
                    if book_id and task.startswith("chat") and task != "chat_router":
                        kwargs["prompt_cache_key"] = book_id
                    kwargs["store"] = False
                    stream = await self._client(model).chat.completions.create(**kwargs)
                    async for chunk in stream:
                        if getattr(chunk, "usage", None) is not None:
                            usage = self._usage(chunk)
                        for choice in getattr(chunk, "choices", []) or []:
                            delta = getattr(choice.delta, "content", None)
                            if delta:
                                yielded = True
                                if ttft_ms is None:
                                    ttft_ms = round((time.monotonic() - started) * 1000)
                                yield delta
                    completed = True
                except Exception as exc:
                    error = exc
                    retry = not yielded and self._retryable(exc) and attempt + 1 < self.max_attempts
                finally:
                    status_code = getattr(error, "status_code", None)
                    if usage != Usage():
                        cost = calculate_cost(model, usage, service_tier=service_tier)
                        status = "ok" if completed else "interrupted"
                    elif status_code == 429:
                        cost = Decimal(0)
                        status = "rate_limited"
                    else:
                        cost = reservation
                        status = "interrupted_estimated" if yielded else "error_estimated"
                    self.db.record_llm_call(
                        provider=model.provider, model=model.id, task=task,
                        tokens_in=usage.tokens_in, tokens_cached=usage.tokens_cached,
                        tokens_cache_write=usage.tokens_cache_write,
                        tokens_out=usage.tokens_out, tokens_reasoning=usage.tokens_reasoning,
                        cost_usd=cost,
                        latency_ms=round((time.monotonic() - started) * 1000),
                        ttft_ms=ttft_ms, reasoning_effort=reasoning_effort,
                        service_tier=service_tier,
                        book_id=book_id, status=status,
                        branch=branch,
                    )
                    await self._release(reservation)
                if completed:
                    return
                if retry:
                    await asyncio.sleep(min(4.0, 0.5 * 2**attempt))
                    continue
                status_code = getattr(error, "status_code", None)
                suffix = f" (HTTP {status_code})" if isinstance(status_code, int) else ""
                raise ProviderError(f"Provider stream failed{suffix}") from None

    async def _stream_anthropic(
        self, model: ModelConfig, task: str, messages: Sequence[Mapping[str, Any]], *,
        book_id: str | None, max_output_tokens: int, document: Mapping[str, Any] | None,
        branch: str | None, prompt_tokens_estimate: int | None,
    ) -> AsyncIterator[str | dict[str, Any]]:
        system, turns = self._anthropic_payload(messages, document)
        cache_ttl = "1h" if document and document.get("cache_control", {}).get("ttl") == "1h" else None
        effort = self._reasoning_effort(model, task)
        output_limit = self._output_limit(model, task, max_output_tokens)
        async with self._semaphores[model.provider]:
            for attempt in range(self.max_attempts):
                reservation = self._max_cost(model, messages, output_limit,
                                             document=document, cache_ttl=cache_ttl,
                                             prompt_tokens_estimate=prompt_tokens_estimate)
                await self._reserve(reservation)
                started = time.monotonic()
                usage = Usage()
                ttft_ms: int | None = None
                yielded = False
                completed = False
                error: Exception | None = None
                stop_reason: str | None = None
                try:
                    events = await self._client(model).messages.create(
                        model=model.id, max_tokens=output_limit, system=system,
                        messages=turns, output_config={"effort": effort}, stream=True,
                    )
                    async for event in events:
                        if event.type == "message_start":
                            usage = self._anthropic_usage(event.message.usage)
                        elif event.type == "message_delta":
                            stop_reason = getattr(event.delta, "stop_reason", None) or stop_reason
                            delta_usage = self._anthropic_usage(event.usage)
                            usage = Usage(usage.tokens_in, usage.tokens_cached,
                                          delta_usage.tokens_out, 0, usage.tokens_cache_write)
                        elif event.type == "content_block_delta":
                            delta = event.delta
                            if delta.type == "text_delta" and delta.text:
                                yielded = True
                                if ttft_ms is None:
                                    ttft_ms = round((time.monotonic() - started) * 1000)
                                yield delta.text
                            elif delta.type == "citations_delta":
                                yielded = True
                                citation = delta.citation
                                yield {"type": "citation", "citation": citation.model_dump()}
                    if stop_reason == "refusal":
                        raise ProviderError("Claude refused this request.")
                    if stop_reason == "max_tokens":
                        raise OutputTruncated("Claude reached its output limit. Retry this request.")
                    completed = True
                    if document and cache_ttl and (usage.tokens_cached or usage.tokens_cache_write):
                        self._book_cache_seen[self._book_cache_key(model.id, messages, document, task)] = time.monotonic()
                except Exception as exc:
                    error = exc
                finally:
                    status_code = getattr(error, "status_code", None)
                    if usage != Usage():
                        cost = calculate_cost(model, usage, cache_ttl=cache_ttl)
                        status = "ok" if completed else "interrupted"
                    elif status_code == 429:
                        cost, status = Decimal(0), "rate_limited"
                    else:
                        cost = reservation
                        status = "interrupted_estimated" if yielded else "error_estimated"
                    self.db.record_llm_call(
                        provider=model.provider, model=model.id, task=task,
                        tokens_in=usage.tokens_in, tokens_cached=usage.tokens_cached,
                        tokens_cache_write=usage.tokens_cache_write, tokens_out=usage.tokens_out,
                        tokens_reasoning=usage.tokens_reasoning, reasoning_effort=effort,
                        cost_usd=cost, latency_ms=round((time.monotonic() - started) * 1000),
                        ttft_ms=ttft_ms, book_id=book_id, status=status, branch=branch,
                        stop_reason=stop_reason,
                    )
                    await self._release(reservation)
                if completed:
                    return
                if not yielded and error and self._retryable(error) and attempt + 1 < self.max_attempts:
                    await asyncio.sleep(min(4.0, 0.5 * 2**attempt))
                    continue
                if isinstance(error, ProviderError):
                    raise error
                code = getattr(error, "status_code", None)
                suffix = f" (HTTP {code})" if isinstance(code, int) else ""
                raise ProviderError(f"Provider stream failed{suffix}") from None
