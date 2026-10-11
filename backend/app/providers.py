"""Anthropic/OpenAI adapters with bounded spend and a network-free fake."""

from __future__ import annotations

from .provider_core import *
from .provider_anthropic import ProviderAnthropicMixin
from .provider_requests import ProviderRequestsMixin


class LLMProvider(ProviderCoreMixin, ProviderAnthropicMixin, ProviderRequestsMixin):
    pass
