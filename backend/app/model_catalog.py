"""Anthropic and OpenAI models available in the local book study app.

Prices are short-context USD per million tokens; Anthropic long-context
rates are stored separately for prompts over 100K tokens.
"""

from __future__ import annotations

from decimal import Decimal

from .config import ModelConfig


MODELS: dict[str, ModelConfig] = {
    "claude-sonnet-5-5": ModelConfig(
        id="claude-sonnet-5-5",
        provider="anthropic",
        api_key_env="ANTHROPIC_API_KEY",
        context_window=1_000_000,
        price_input_per_million=Decimal("2.00"),
        price_cached_input_per_million=Decimal("0.10"),
        price_output_per_million=Decimal("10.00"),
        price_cache_write_1h_per_million=Decimal("4.00"),
        price_input_long_per_million=Decimal("2.00"),
        price_cached_input_long_per_million=Decimal("0.10"),
        price_cache_write_1h_long_per_million=Decimal("4.00"),
        price_output_long_per_million=Decimal("10.00"),
        json_mode=True,
        reasoning_effort=True,
        max_tokens_param="max_tokens",
        allow_ingest=False,
    ),
    "claude-haiku-5-5": ModelConfig(
        id="claude-haiku-5-5",
        provider="anthropic",
        api_key_env="ANTHROPIC_API_KEY",
        context_window=1_000_000,
        price_input_per_million=Decimal("0.10"),
        price_cached_input_per_million=Decimal("0.01"),
        price_output_per_million=Decimal("0.50"),
        price_cache_write_1h_per_million=Decimal("0.20"),
        price_input_long_per_million=Decimal("0.50"),
        price_cached_input_long_per_million=Decimal("0.05"),
        price_cache_write_1h_long_per_million=Decimal("1.00"),
        price_output_long_per_million=Decimal("2.50"),
        json_mode=True,
        reasoning_effort=True,
        max_tokens_param="max_tokens",
    ),
    "gpt-6-luna": ModelConfig(
        id="gpt-6-luna",
        provider="openai",
        api_key_env="OPENAI_API_KEY",
        context_window=1_050_000,
        price_input_per_million=Decimal("0.10"),
        price_cached_input_per_million=Decimal("0.01"),
        price_output_per_million=Decimal("0.50"),
        json_mode=True,
        reasoning_effort=True,
    ),
    "gpt-6-sol": ModelConfig(
        id="gpt-6-sol",
        provider="openai",
        api_key_env="OPENAI_API_KEY",
        context_window=1_050_000,
        price_input_per_million=Decimal("2.00"),
        price_cached_input_per_million=Decimal("0.20"),
        price_output_per_million=Decimal("10.00"),
        json_mode=True,
        reasoning_effort=True,
    ),
}

LABELS = {
    "claude-sonnet-5-5": "Claude Sonnet 5.5",
    "claude-haiku-5-5": "Claude Haiku 5.5",
    "gpt-6-luna": "GPT-6 Luna",
    "gpt-6-sol": "GPT-6 Sol",
}
PROVIDERS = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}
