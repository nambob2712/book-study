"""Local settings and model metadata; model IDs are supplied by the catalog."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import os
from pathlib import Path
from typing import Mapping


PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = Path(__file__).resolve().parents[1]
OPENAI_MODEL_IDS = frozenset({"gpt-6-luna", "gpt-6-sol"})
MODEL_IDS = OPENAI_MODEL_IDS | {"claude-haiku-5-5", "claude-sonnet-5-5"}


def _read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key.isidentifier():
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        values[key] = value
    return values


@dataclass(frozen=True)
class ModelConfig:
    id: str
    provider: str
    base_url: str | None = None
    api_key_env: str | None = None
    context_window: int = 0
    price_input_per_million: Decimal = Decimal("0")
    price_cached_input_per_million: Decimal = Decimal("0")
    price_output_per_million: Decimal = Decimal("0")
    price_cache_write_1h_per_million: Decimal = Decimal("0")
    price_input_long_per_million: Decimal = Decimal("0")
    price_cached_input_long_per_million: Decimal = Decimal("0")
    price_cache_write_1h_long_per_million: Decimal = Decimal("0")
    price_output_long_per_million: Decimal = Decimal("0")
    json_mode: bool = False
    thinking_param: Mapping[str, object] = field(default_factory=dict)
    allow_ingest: bool = True
    max_tokens_param: str = "max_completion_tokens"
    reasoning_effort: bool = False

    def __post_init__(self) -> None:
        if self.max_tokens_param not in {"max_tokens", "max_completion_tokens"}:
            raise ValueError("Unsupported output-token parameter")
        for name in (
            "price_input_per_million",
            "price_cached_input_per_million",
            "price_output_per_million",
            "price_cache_write_1h_per_million",
            "price_input_long_per_million",
            "price_cached_input_long_per_million",
            "price_cache_write_1h_long_per_million",
            "price_output_long_per_million",
        ):
            value = Decimal(str(getattr(self, name)))
            if value < 0:
                raise ValueError("Prices must be non-negative")
            object.__setattr__(self, name, value)


class Settings:
    """Reads backend/.env without exposing secrets in repr or public settings."""

    def __init__(
        self,
        *,
        project_root: Path,
        data_dir: Path,
        app_port: int,
        default_ingest_model: str,
        default_chat_model: str,
        max_spend_usd: Decimal,
        env_values: Mapping[str, str],
    ) -> None:
        self.project_root = project_root
        self.data_dir = data_dir
        self.app_port = app_port
        self.default_ingest_model = default_ingest_model
        self.default_chat_model = default_chat_model
        self.max_spend_usd = max_spend_usd
        self._env_values = dict(env_values)

    @classmethod
    def from_env(cls, project_root: str | Path | None = None) -> "Settings":
        root = Path(project_root or PROJECT_ROOT).expanduser().resolve()
        file_values = _read_env_file(root / "backend" / ".env")
        values = {**file_values, **os.environ}
        data_dir = Path(values.get("DATA_DIR", "./data") or "./data").expanduser()
        if not data_dir.is_absolute():
            data_dir = root / data_dir
        # fastembed defaults to the OS temp directory, which macOS clears after
        # a reboot or a few idle days; the next start would then need a network
        # download before chat or indexing can run. Keep the model with the data.
        os.environ.setdefault(
            "FASTEMBED_CACHE_PATH", values.get("FASTEMBED_CACHE_PATH") or str(data_dir / "models")
        )
        try:
            port = int(values.get("APP_PORT", "8765") or "8765")
            cap = Decimal(values.get("MAX_SPEND_USD", "2.00") or "2.00")
            router_timeout = float(values.get("ROUTER_TIMEOUT_S", "3") or "3")
            chat_max_output = int(values.get("CHAT_MAX_OUTPUT_TOKENS", "1200") or "1200")
            book_context_max = int(values.get("BOOK_CONTEXT_MAX_TOKENS", "800000") or "800000")
            fallback_whole_max = int(values.get("BOOK_FALLBACK_WHOLE_MAX_TOKENS", "150000") or "150000")
        except (ValueError, InvalidOperation) as exc:
            raise ValueError("A numeric app setting has an invalid value") from exc
        if (
            not 1 <= port <= 65535
            or cap < 0
            or not 0 < router_timeout <= 300
            or not 1 <= chat_max_output <= 128_000
            or not 1 <= book_context_max <= 1_000_000
            or not 1 <= fallback_whole_max <= 1_000_000
        ):
            raise ValueError("A numeric app setting is outside its valid range")
        if values.get("BOOK_BRANCH_MODE", "select") not in {"whole", "select"}:
            raise ValueError("BOOK_BRANCH_MODE must be whole or select")
        effort_defaults = {"INGEST": "high", "CHAT": "low", "DEEP": "high", "ROUTER": "none"}
        for category, default in effort_defaults.items():
            name = f"OPENAI_REASONING_EFFORT_{category}"
            if values.get(name, default) not in {"none", "low", "medium", "high", "xhigh", "max"}:
                raise ValueError(f"Invalid {name}; use none, low, medium, high, xhigh or max")
        if values.get("OPENAI_SERVICE_TIER_CHAT", "default") not in {"default", "fast"}:
            raise ValueError("OPENAI_SERVICE_TIER_CHAT must be default or fast")
        for category in ("INGEST", "CHAT", "DEEP", "ROUTER"):
            name = f"ANTHROPIC_EFFORT_{category}"
            if values.get(
                name, {"INGEST": "low", "CHAT": "medium", "DEEP": "high", "ROUTER": "high"}[category]
            ) not in {"low", "medium", "high"}:
                raise ValueError(f"Invalid {name}; use low, medium or high")
        ingest_model = values.get("DEFAULT_INGEST_MODEL", "claude-haiku-5-5")
        chat_model = values.get("DEFAULT_CHAT_MODEL", "claude-haiku-5-5")
        return cls(
            project_root=root,
            data_dir=data_dir.resolve(),
            app_port=port,
            default_ingest_model=ingest_model if ingest_model in MODEL_IDS else "claude-haiku-5-5",
            default_chat_model=chat_model if chat_model in MODEL_IDS else "claude-haiku-5-5",
            max_spend_usd=cap,
            env_values=values,
        )

    def get_api_key(self, env_name: str | None) -> str | None:
        if not env_name:
            return None
        return self._env_values.get(env_name) or None

    def key_is_set(self, env_name: str | None) -> bool:
        return bool(self.get_api_key(env_name))

    def get_value(self, name: str, default: str = "") -> str:
        """For non-secret settings only."""
        if name.endswith("_API_KEY"):
            raise ValueError("Use key_is_set for API-key status")
        return self._env_values.get(name, default)

    @property
    def book_branch_mode(self) -> str:
        value = self.get_value("BOOK_BRANCH_MODE", "select")
        if value not in {"whole", "select"}:
            raise ValueError("BOOK_BRANCH_MODE must be whole or select")
        return value

    def reasoning_effort_for(self, task: str) -> str:
        category = (
            "ROUTER"
            if task.startswith("chat_router")
            else "INGEST"
            if task.startswith("ingest")
            else "DEEP"
            if task.startswith("chat_deep")
            else "CHAT"
        )
        default = {"ROUTER": "none", "INGEST": "high", "DEEP": "high", "CHAT": "low"}[category]
        value = self.get_value(f"OPENAI_REASONING_EFFORT_{category}", default)
        if value not in {"none", "low", "medium", "high", "xhigh", "max"}:
            raise ValueError(f"Invalid OpenAI reasoning effort for {category.lower()}")
        return value

    def anthropic_effort_for(self, task: str) -> str:
        category = (
            "ROUTER"
            if task.startswith("chat_router")
            else "INGEST"
            if task.startswith("ingest")
            else "DEEP"
            if task.startswith("chat_deep")
            else "CHAT"
        )
        default = {"ROUTER": "high", "INGEST": "low", "DEEP": "high", "CHAT": "medium"}[category]
        return self.get_value(f"ANTHROPIC_EFFORT_{category}", default)

    @property
    def book_context_max_tokens(self) -> int:
        return int(self.get_value("BOOK_CONTEXT_MAX_TOKENS", "800000") or "800000")

    @property
    def book_fallback_whole_max_tokens(self) -> int:
        return int(self.get_value("BOOK_FALLBACK_WHOLE_MAX_TOKENS", "150000") or "150000")

    @property
    def router_timeout_seconds(self) -> float:
        value = float(self.get_value("ROUTER_TIMEOUT_S", "3") or "3")
        if not 0 < value <= 300:
            raise ValueError("ROUTER_TIMEOUT_S must be between 0 and 300")
        return value

    @property
    def chat_max_output_tokens(self) -> int:
        value = int(self.get_value("CHAT_MAX_OUTPUT_TOKENS", "1200") or "1200")
        if not 1 <= value <= 128_000:
            raise ValueError("CHAT_MAX_OUTPUT_TOKENS is outside its valid range")
        return value

    def service_tier_for(self, task: str) -> str | None:
        if task.startswith("chat") and not task.startswith("chat_router"):
            value = self.get_value("OPENAI_SERVICE_TIER_CHAT", "default")
            if value not in {"default", "fast"}:
                raise ValueError("OPENAI_SERVICE_TIER_CHAT must be default or fast")
            return value
        return None

    def __repr__(self) -> str:
        return (
            f"Settings(data_dir={self.data_dir!r}, app_port={self.app_port!r}, "
            f"default_ingest_model={self.default_ingest_model!r}, "
            f"default_chat_model={self.default_chat_model!r}, max_spend_usd={self.max_spend_usd!r})"
        )
