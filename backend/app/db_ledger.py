"""SQLite queries for LLM spend ledger, response cache, and app settings."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from .db_base import _DatabaseBase


class LedgerStoreMixin(_DatabaseBase):
    def record_llm_call(
        self,
        *,
        provider: str,
        model: str,
        task: str,
        tokens_in: int = 0,
        tokens_cached: int = 0,
        tokens_cache_write: int = 0,
        tokens_out: int = 0,
        tokens_reasoning: int = 0,
        reasoning_effort: str | None = None,
        service_tier: str | None = None,
        branch: str | None = None,
        stop_reason: str | None = None,
        ttft_ms: int | None = None,
        cost_usd: Decimal | str | float = Decimal(0),
        latency_ms: int = 0,
        book_id: str | None = None,
        status: str = "ok",
    ) -> int:
        with self.connection() as connection:
            lastrowid = connection.execute(
                """INSERT INTO llm_calls(
                       provider, model, task, tokens_in, tokens_cached, tokens_cache_write,
                       tokens_out, tokens_reasoning, reasoning_effort, service_tier,
                       cost_usd, latency_ms, ttft_ms, book_id, status, branch, stop_reason
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    provider,
                    model,
                    task,
                    tokens_in,
                    tokens_cached,
                    tokens_cache_write,
                    tokens_out,
                    tokens_reasoning,
                    reasoning_effort,
                    service_tier,
                    str(cost_usd),
                    latency_ms,
                    ttft_ms,
                    book_id,
                    status,
                    branch,
                    stop_reason,
                ),
            ).lastrowid
            assert lastrowid is not None
            return int(lastrowid)

    def list_llm_calls(self, book_id: str | None = None) -> list[dict[str, Any]]:
        with self.connection() as connection:
            if book_id is None:
                rows = connection.execute("SELECT * FROM llm_calls ORDER BY id")
            else:
                rows = connection.execute("SELECT * FROM llm_calls WHERE book_id = ? ORDER BY id", (book_id,))
            return self._rows(rows)

    def spent_usd(self) -> Decimal:
        with self.connection() as connection:
            rows = connection.execute("SELECT cost_usd FROM llm_calls")
            return sum((Decimal(row[0]) for row in rows), Decimal(0))

    def get_cache(self, key: str) -> str | None:
        with self.connection() as connection:
            row = connection.execute("SELECT output FROM llm_cache WHERE key = ?", (key,)).fetchone()
        return str(row[0]) if row else None

    def put_cache(self, key: str, output: str, model_id: str) -> None:
        with self.connection() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO llm_cache(key, output, model_id) VALUES (?, ?, ?)",
                (key, output, model_id),
            )

    def get_setting(self, key: str) -> str | None:
        with self.connection() as connection:
            row = connection.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return str(row[0]) if row else None

    def put_setting(self, key: str, value: str) -> None:
        with self.connection() as connection:
            connection.execute(
                """INSERT INTO app_settings(key, value) VALUES (?, ?)
                   ON CONFLICT(key) DO UPDATE SET value = excluded.value""",
                (key, value),
            )
