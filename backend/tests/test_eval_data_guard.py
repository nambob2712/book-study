"""Live evaluations need an explicit isolated data-directory choice."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.config import Settings
from app.db import Database
from scripts import evaluate_quiz_grading
from scripts.eval_data_guard import (REAL_VERIFICATION_DIR, require_real_evaluation_data_dir,
                                     require_real_evaluation_database)


def _settings() -> Settings:
    return Settings(
        project_root=Path(__file__).resolve().parents[2],
        data_dir=REAL_VERIFICATION_DIR,
        app_port=8765,
        default_ingest_model="claude-haiku-5-5",
        default_chat_model="claude-haiku-5-5",
        max_spend_usd=Decimal("2.00"),
        env_values={},
    )


def test_real_evaluation_requires_explicit_data_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATA_DIR", raising=False)
    with pytest.raises(RuntimeError, match="requires DATA_DIR"):
        require_real_evaluation_data_dir(_settings(), "Real evaluation")


def test_real_evaluation_accepts_only_the_isolated_directory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_DIR", "./data/real-verification")
    require_real_evaluation_data_dir(_settings(), "Real evaluation")
    monkeypatch.setenv("DATA_DIR", "./data")
    with pytest.raises(RuntimeError, match="requires DATA_DIR"):
        require_real_evaluation_data_dir(_settings(), "Real evaluation")


def test_injected_database_cannot_redirect_a_real_evaluation(tmp_path: Path,
                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_DIR", "./data/real-verification")
    db = Database(tmp_path / "other-data")
    with pytest.raises(RuntimeError, match="requires DATA_DIR"):
        require_real_evaluation_database(db, "Real evaluation")

    class RealProvider:
        def _model(self, _model_id: str) -> SimpleNamespace:
            return SimpleNamespace(provider="anthropic")

    with pytest.raises(RuntimeError, match="requires DATA_DIR"):
        asyncio.run(evaluate_quiz_grading.run(provider=RealProvider(), db=db,
                                              questions_path=tmp_path / "unread.jsonl"))
