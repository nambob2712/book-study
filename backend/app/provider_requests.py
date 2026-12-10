"""Provider requests, accounting, retry, and stream dispatch."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Mapping, Sequence
from decimal import Decimal
import json
import re
import time
from typing import Any

from .config import ModelConfig
from .db import cache_key as make_cache_key
from .provider_anthropic import ProviderAnthropicMixin
from .provider_core import (
    FakeReply,
    InvalidJSON,
    LLMResult,
    MissingProviderKey,
    OutputTruncated,
    ProviderError,
    Usage,
    _JSON_SCHEMAS,
    _response_format,
    calculate_cost,
)


class ProviderRequestsMixin(ProviderAnthropicMixin):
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
            output_config: dict[str, Any] = {
                "effort": reasoning_effort or self._reasoning_effort(model, task)
            }
            if json_task:
                schema = _JSON_SCHEMAS.get(task.split(":", 1)[0])
                if schema is None:
                    raise ProviderError("No Anthropic JSON schema for this task")
                output_config["format"] = {"type": "json_schema", "schema": schema}
            response = await self._client(model).messages.create(
                model=model.id,
                max_tokens=max_output_tokens,
                system=system,
                messages=turns,
                output_config=output_config,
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
                    Decimal(0)
                    if model.provider == "fake"
                    else self._max_cost(model, messages, output_limit, service_tier=service_tier)
                )
                if model.provider != "fake":
                    await self._reserve(reservation)
                started = time.monotonic()
                try:
                    request = self._request_once(
                        model,
                        task,
                        messages,
                        book_id=book_id,
                        json_task=json_task,
                        max_output_tokens=output_limit,
                    )
                    reply = (
                        await asyncio.wait_for(
                            request,
                            timeout=self.settings.router_timeout_seconds if self.settings else 30.0,
                        )
                        if task.startswith("chat_router")
                        else await request
                    )
                    latency_ms = round((time.monotonic() - started) * 1000)
                    if reply.stop_reason in {"refusal", "max_tokens"}:
                        refusal_cost = (
                            calculate_cost(model, reply.usage, service_tier=service_tier)
                            if reply.usage != Usage()
                            else reservation
                        )
                        stopped = reply.stop_reason
                        self.db.record_llm_call(
                            provider=model.provider,
                            model=model.id,
                            task=task,
                            tokens_in=reply.usage.tokens_in,
                            tokens_cached=reply.usage.tokens_cached,
                            tokens_cache_write=reply.usage.tokens_cache_write,
                            tokens_out=reply.usage.tokens_out,
                            tokens_reasoning=reply.usage.tokens_reasoning,
                            cost_usd=refusal_cost,
                            latency_ms=latency_ms,
                            book_id=book_id,
                            status=stopped if reply.usage != Usage() else f"{stopped}_estimated",
                            reasoning_effort=reasoning_effort,
                            service_tier=service_tier,
                            branch=branch,
                            stop_reason=stopped,
                        )
                        if stopped == "max_tokens":
                            raise OutputTruncated("Claude reached its output limit. Retry this request.")
                        raise ProviderError("Claude refused this request.")
                    if model.provider != "fake" and reply.usage == Usage():
                        # A provider result without usage cannot be accounted for safely.
                        self.db.record_llm_call(
                            provider=model.provider,
                            model=model.id,
                            task=task,
                            cost_usd=reservation,
                            latency_ms=latency_ms,
                            book_id=book_id,
                            status="usage_missing_estimated",
                            reasoning_effort=reasoning_effort,
                            service_tier=service_tier,
                            branch=branch,
                            stop_reason=reply.stop_reason,
                        )
                        raise ProviderError("Provider did not report token usage")
                    cost = calculate_cost(model, reply.usage, service_tier=service_tier)
                    self.db.record_llm_call(
                        provider=model.provider,
                        model=model.id,
                        task=task,
                        tokens_in=reply.usage.tokens_in,
                        tokens_cached=reply.usage.tokens_cached,
                        tokens_cache_write=reply.usage.tokens_cache_write,
                        tokens_out=reply.usage.tokens_out,
                        tokens_reasoning=reply.usage.tokens_reasoning,
                        cost_usd=cost,
                        latency_ms=latency_ms,
                        book_id=book_id,
                        reasoning_effort=reasoning_effort,
                        service_tier=service_tier,
                        branch=branch,
                        stop_reason=reply.stop_reason,
                    )
                    return LLMResult(
                        text=reply.text,
                        usage=reply.usage,
                        cost_usd=cost,
                        model_id=model.id,
                        provider=model.provider,
                    )
                except Exception as exc:
                    if not isinstance(exc, ProviderError):
                        status = getattr(exc, "status_code", None)
                        unknown_charge = model.provider != "fake" and status != 429
                        self.db.record_llm_call(
                            provider=model.provider,
                            model=model.id,
                            task=task,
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
                prompt_version=prompt_version,
                model_id=cache_identity,
            )
        if cache_key:
            cached = self.db.get_cache(cache_key)
            if cached is not None:
                parsed = self._parse_json(cached, response_model) if response_model else None
                return LLMResult(
                    text=cached,
                    parsed=parsed,
                    cached=True,
                    model_id=model.id,
                    provider=model.provider,
                )
        request_messages = list(messages)
        if response_model and not model.json_mode:
            request_messages.append(
                {"role": "system", "content": "Return exactly one valid JSON object and no other text."}
            )
        result = await self._call(
            model,
            task,
            request_messages,
            book_id=book_id,
            json_task=bool(response_model),
            max_output_tokens=max_output_tokens,
        )
        if response_model:
            try:
                parsed = self._parse_json(result.text, response_model)
            except InvalidJSON:
                first_result = result
                repair_messages = [
                    *request_messages,
                    {"role": "assistant", "content": result.text},
                    {
                        "role": "user",
                        "content": "Repair the previous response into one valid JSON object that satisfies the requested schema. Return JSON only.",
                    },
                ]
                result = await self._call(
                    model,
                    f"{task}:json_repair",
                    repair_messages,
                    book_id=book_id,
                    json_task=True,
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
                text=result.text,
                parsed=parsed,
                usage=result.usage,
                cost_usd=result.cost_usd,
                model_id=model.id,
                provider=model.provider,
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
        include_text_blocks: bool = False,
    ) -> AsyncIterator[str | dict[str, Any]]:
        """Yield chat deltas. The caller persists partial text and marks interruptions."""
        model = self._model(model_id)
        if model.provider == "fake":
            result = await self._call(
                model,
                task,
                messages,
                book_id=book_id,
                json_task=False,
                max_output_tokens=max_output_tokens,
            )
            if document and include_text_blocks:
                yield {"type": "text_block_start", "index": 0}
            for word in re.findall(r"\S+\s*", result.text):
                yield word
            if document:
                source = document["source"]
                if source["type"] == "content":
                    quote = source["content"][0]["text"][:160]
                    citation = {
                        "type": "content_block_location",
                        "document_index": 0,
                        "start_block_index": 0,
                        "end_block_index": 1,
                        "cited_text": quote,
                    }
                else:
                    quote = source["data"][:160]
                    citation = {
                        "type": "char_location",
                        "document_index": 0,
                        "start_char_index": 0,
                        "end_char_index": len(quote),
                        "cited_text": quote,
                    }
                item: dict[str, Any] = {"type": "citation", "citation": citation}
                if include_text_blocks:
                    item["index"] = 0
                yield item
                if include_text_blocks:
                    yield {"type": "text_block_stop", "index": 0}
            return
        if model.provider == "anthropic":
            async for delta in self._stream_anthropic(
                model,
                task,
                messages,
                book_id=book_id,
                max_output_tokens=max_output_tokens,
                document=document,
                branch=branch,
                prompt_tokens_estimate=prompt_tokens_estimate,
                include_text_blocks=include_text_blocks,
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
                            piece = getattr(choice.delta, "content", None)
                            if piece:
                                yielded = True
                                if ttft_ms is None:
                                    ttft_ms = round((time.monotonic() - started) * 1000)
                                yield piece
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
                        provider=model.provider,
                        model=model.id,
                        task=task,
                        tokens_in=usage.tokens_in,
                        tokens_cached=usage.tokens_cached,
                        tokens_cache_write=usage.tokens_cache_write,
                        tokens_out=usage.tokens_out,
                        tokens_reasoning=usage.tokens_reasoning,
                        cost_usd=cost,
                        latency_ms=round((time.monotonic() - started) * 1000),
                        ttft_ms=ttft_ms,
                        reasoning_effort=reasoning_effort,
                        service_tier=service_tier,
                        book_id=book_id,
                        status=status,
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
