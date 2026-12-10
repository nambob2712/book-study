"""Anthropic/OpenAI adapters with bounded spend and a network-free fake."""

from __future__ import annotations

from .provider_core import (
    FakeProvider,
    FakeReply,
    InvalidJSON,
    LLMResult,
    MissingProviderKey,
    OutputTruncated,
    ProviderCoreMixin,
    ProviderError,
    SpendCapExceeded,
    Usage,
    _response_format,
    calculate_cost,
)
from .provider_requests import ProviderRequestsMixin

__all__ = [
    "FakeProvider",
    "FakeReply",
    "InvalidJSON",
    "LLMProvider",
    "LLMResult",
    "MissingProviderKey",
    "OutputTruncated",
    "ProviderCoreMixin",
    "ProviderError",
    "SpendCapExceeded",
    "Usage",
    "_response_format",
    "calculate_cost",
]


class LLMProvider(ProviderRequestsMixin):
    pass
