"""Require an explicit isolated data directory before live evaluation calls."""

from __future__ import annotations

import os
from pathlib import Path

from app.config import Settings
from app.db import Database


ROOT = Path(__file__).resolve().parents[1]
REAL_VERIFICATION_DIR = (ROOT / "data" / "real-verification").resolve()


def require_explicit_real_evaluation_data_dir(purpose: str) -> None:
    raw = os.environ.get("DATA_DIR")
    if not raw:
        raise RuntimeError(f"{purpose} requires DATA_DIR=./data/real-verification")
    configured = Path(raw).expanduser()
    if not configured.is_absolute():
        configured = ROOT / configured
    if configured.resolve() != REAL_VERIFICATION_DIR:
        raise RuntimeError(f"{purpose} requires DATA_DIR=./data/real-verification")


def require_real_evaluation_data_dir(settings: Settings, purpose: str) -> None:
    require_explicit_real_evaluation_data_dir(purpose)
    if settings.data_dir.resolve() != REAL_VERIFICATION_DIR:
        raise RuntimeError(f"{purpose} requires DATA_DIR=./data/real-verification")


def require_real_evaluation_database(db: Database, purpose: str) -> None:
    require_explicit_real_evaluation_data_dir(purpose)
    if db.data_dir.resolve() != REAL_VERIFICATION_DIR:
        raise RuntimeError(f"{purpose} requires DATA_DIR=./data/real-verification")
