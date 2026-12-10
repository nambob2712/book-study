"""Claude token counting, cited replies, and streaming."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Mapping, Sequence
from decimal import Decimal
import json
import time
from typing import Any

from .config import ModelConfig
from .provider_core import (
    LLMResult,
    MissingProviderKey,
    OutputTruncated,
    ProviderCoreMixin,
    ProviderError,
    Usage,
    calculate_cost,
)


class ProviderAnthropicMixin(ProviderCoreMixin):
    async def count_tokens(
        self, model_id: str, messages: Sequence[Mapping[str, Any]], document: Mapping[str, Any]
    ) -> int:
        model = self._model(model_id)
        if model.provider == "fake":
            return max(1, len(json.dumps([messages, document], ensure_ascii=False).encode("utf-8")) // 4)
        if model.provider != "anthropic":
            raise ProviderError("Token counting is only used for the Claude book branch")
        system, turns = self._anthropic_payload(messages, document)
        result = await self._client(model).messages.count_tokens(
            model=model.id,
            system=system,
            messages=turns,
        )
        return int(result.input_tokens)

    async def complete_cited(
        self,
        model_id: str,
        task: str,
        messages: Sequence[Mapping[str, Any]],
        document: Mapping[str, Any],
        *,
        book_id: str,
        prompt_tokens_estimate: int,
        max_output_tokens: int = 700,
        branch: str = "quiz",
    ) -> LLMResult:
        """One non-streaming cited response; citations stay separate from answer text."""
        model = self._model(model_id)
        if model.provider not in {"anthropic", "fake"}:
            raise ProviderError("Cited quiz generation requires Claude")
        if model.provider == "fake":
            reply = await self.fake.generate(model_id=model.id, task=task, messages=messages)
            raw = reply.citations
            if raw is None:
                source_text = document["source"]["data"]
                level = task.split(":", 1)[-1]
                section = {"recall": 0, "explain": 1, "apply": 2}.get(level, 0)
                start = section * (len(source_text) // 3)
                quote = source_text[start : start + min(120, max(1, len(source_text) // 3))]
                raw = (
                    {
                        "type": "char_location",
                        "document_index": 0,
                        "start_char_index": start,
                        "end_char_index": start + len(quote),
                        "cited_text": quote,
                    },
                )
            return LLMResult(
                reply.text, usage=reply.usage, model_id=model.id, provider="fake", citations=tuple(raw)
            )
        if not self._api_key(model):
            raise MissingProviderKey("No key is configured for anthropic")
        output_limit = self._output_limit(model, task, max_output_tokens)
        reservation = self._max_cost(
            model, messages, output_limit, document=document, prompt_tokens_estimate=prompt_tokens_estimate
        )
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
                    model=model.id,
                    max_tokens=output_limit,
                    system=system,
                    messages=turns,
                    output_config={"effort": self._reasoning_effort(model, task)},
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
                    raw_citations.extend(
                        c.model_dump() if hasattr(c, "model_dump") else dict(c)
                        for c in (getattr(block, "citations", None) or [])
                    )
                completed = True
                return LLMResult(
                    "".join(text_parts),
                    usage=usage,
                    cost_usd=calculate_cost(model, usage),
                    model_id=model.id,
                    provider=model.provider,
                    citations=tuple(raw_citations),
                )
            except Exception as exc:
                error = exc
                if isinstance(exc, ProviderError):
                    raise
                status = getattr(exc, "status_code", None)
                suffix = f" (HTTP {status})" if isinstance(status, int) else ""
                raise ProviderError(f"Provider request failed{suffix}") from None
            finally:
                status_code = getattr(error, "status_code", None)
                cost = (
                    calculate_cost(model, usage)
                    if usage != Usage()
                    else Decimal(0)
                    if status_code == 429
                    else reservation
                )
                status = (
                    "ok"
                    if completed
                    else "rate_limited"
                    if status_code == 429
                    else stop_reason
                    if stop_reason in {"refusal", "max_tokens"} and usage != Usage()
                    else "error"
                    if usage != Usage()
                    else "error_estimated"
                )
                self.db.record_llm_call(
                    provider=model.provider,
                    model=model.id,
                    task=task,
                    tokens_in=usage.tokens_in,
                    tokens_cached=usage.tokens_cached,
                    tokens_cache_write=usage.tokens_cache_write,
                    tokens_out=usage.tokens_out,
                    cost_usd=cost,
                    latency_ms=round((time.monotonic() - started) * 1000),
                    book_id=book_id,
                    status=status,
                    reasoning_effort=self._reasoning_effort(model, task),
                    branch=branch,
                    stop_reason=stop_reason,
                )
                await self._release(reservation)

    async def _stream_anthropic(
        self,
        model: ModelConfig,
        task: str,
        messages: Sequence[Mapping[str, Any]],
        *,
        book_id: str | None,
        max_output_tokens: int,
        document: Mapping[str, Any] | None,
        branch: str | None,
        prompt_tokens_estimate: int | None,
        include_text_blocks: bool = False,
    ) -> AsyncIterator[str | dict[str, Any]]:
        system, turns = self._anthropic_payload(messages, document)
        cache_ttl = "1h" if document and document.get("cache_control", {}).get("ttl") == "1h" else None
        effort = self._reasoning_effort(model, task)
        output_limit = self._output_limit(model, task, max_output_tokens)
        async with self._semaphores[model.provider]:
            for attempt in range(self.max_attempts):
                reservation = self._max_cost(
                    model,
                    messages,
                    output_limit,
                    document=document,
                    cache_ttl=cache_ttl,
                    prompt_tokens_estimate=prompt_tokens_estimate,
                )
                await self._reserve(reservation)
                started = time.monotonic()
                usage = Usage()
                ttft_ms: int | None = None
                yielded = False
                completed = False
                error: Exception | None = None
                stop_reason: str | None = None
                text_blocks: set[int] = set()
                try:
                    events = await self._client(model).messages.create(
                        model=model.id,
                        max_tokens=output_limit,
                        system=system,
                        messages=turns,
                        output_config={"effort": effort},
                        stream=True,
                    )
                    async for event in events:
                        if event.type == "message_start":
                            usage = self._anthropic_usage(event.message.usage)
                        elif event.type == "content_block_start" and include_text_blocks:
                            if getattr(event.content_block, "type", None) == "text":
                                text_blocks.add(event.index)
                                yield {"type": "text_block_start", "index": event.index}
                        elif event.type == "content_block_stop" and include_text_blocks:
                            if event.index in text_blocks:
                                yield {"type": "text_block_stop", "index": event.index}
                                text_blocks.remove(event.index)
                        elif event.type == "message_delta":
                            stop_reason = getattr(event.delta, "stop_reason", None) or stop_reason
                            delta_usage = self._anthropic_usage(event.usage)
                            usage = Usage(
                                usage.tokens_in,
                                usage.tokens_cached,
                                delta_usage.tokens_out,
                                0,
                                usage.tokens_cache_write,
                            )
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
                                item = {"type": "citation", "citation": citation.model_dump()}
                                if include_text_blocks:
                                    item["index"] = event.index
                                yield item
                    if stop_reason == "refusal":
                        raise ProviderError("Claude refused this request.")
                    if stop_reason == "max_tokens":
                        raise OutputTruncated("Claude reached its output limit. Retry this request.")
                    completed = True
                    if document and cache_ttl and (usage.tokens_cached or usage.tokens_cache_write):
                        self._book_cache_seen[self._book_cache_key(model.id, messages, document, task)] = (
                            time.monotonic()
                        )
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
                        provider=model.provider,
                        model=model.id,
                        task=task,
                        tokens_in=usage.tokens_in,
                        tokens_cached=usage.tokens_cached,
                        tokens_cache_write=usage.tokens_cache_write,
                        tokens_out=usage.tokens_out,
                        tokens_reasoning=usage.tokens_reasoning,
                        reasoning_effort=effort,
                        cost_usd=cost,
                        latency_ms=round((time.monotonic() - started) * 1000),
                        ttft_ms=ttft_ms,
                        book_id=book_id,
                        status=status,
                        branch=branch,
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
