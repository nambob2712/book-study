"""Loopback-only API and static reader for the local book study workspace."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path
import re
import time
import uuid
from typing import Any, Literal

from fastapi import FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import ModelConfig, Settings
from .db import Database
from .library import (
    apply_page_choices, estimate_ingest, file_sha256, index_book, register_book, selected_parse,
)
from .model_catalog import LABELS, MODELS, PROVIDERS
from .pdf_ingest import ParsedBook, detect_chapters, parse_pdf
from .providers import LLMProvider, MissingProviderKey, ProviderError, SpendCapExceeded
from .quiz import generation_estimate, generate_quiz, grade_answer, quiz_ui


MAX_UPLOAD_BYTES = 150 * 1024 * 1024
FRONTEND_OUT = Path(__file__).resolve().parents[2] / "frontend" / "web-out"


class CreateBook(BaseModel):
    token: str
    included_pages: list[int]
    ingest_model: str


class ReaderUpdate(BaseModel):
    last_page: int | None = None
    chat_model: str | None = None


class ChatRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)
    page: int = Field(ge=1)
    selection: str | None = Field(default=None, max_length=10_000)
    action: str | None = None
    think_deeper: bool = False


class RetryChatRequest(BaseModel):
    think_deeper: bool = False


class SettingsUpdate(BaseModel):
    default_ingest_model: str
    default_chat_model: str
    app_language: Literal["vi", "en"] | None = None


class ReprocessRequest(BaseModel):
    model: str


class PagesUpdate(BaseModel):
    included_pages: list[int]


class QuizGenerateRequest(BaseModel):
    regenerate: bool = False


class QuizGradeRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=10000)
    stage: Literal["initial", "follow_up"] = "initial"
    parent_attempt_id: int | None = Field(default=None, ge=1)


class RecallRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=10000)


class PracticeReminderRequest(BaseModel):
    kind: Literal["question", "book_question", "chapter"]
    chapter_idx: int = Field(ge=1)
    question_id: int | None = Field(default=None, ge=1)
    suppressed: bool


class NormalizedRect(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: float = Field(ge=0, le=1, allow_inf_nan=False)
    y: float = Field(ge=0, le=1, allow_inf_nan=False)
    width: float = Field(gt=0, le=1, allow_inf_nan=False)
    height: float = Field(gt=0, le=1, allow_inf_nan=False)

    @model_validator(mode="after")
    def inside_page(self) -> NormalizedRect:
        if self.x + self.width > 1 + 1e-9 or self.y + self.height > 1 + 1e-9:
            raise ValueError("Rectangle must fit within its page")
        return self


class AnnotationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int = Field(ge=1)
    kind: Literal["highlight", "note"]
    color: Literal["yellow", "green", "blue"] = "yellow"
    quote: str = Field(default="", max_length=20_000)
    rects: list[NormalizedRect] = Field(default_factory=list, max_length=500)
    note_body: str = Field(default="", max_length=40_000)
    source: Literal["reader", "chat_answer", "quiz_answer", "book_question_answer"] = "reader"
    message_id: int | None = Field(default=None, ge=1)
    quiz_attempt_id: int | None = Field(default=None, ge=1)
    book_question_attempt_id: int | None = Field(default=None, ge=1)


class AnnotationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    color: Literal["yellow", "green", "blue"] | None = None
    note_body: str | None = Field(default=None, max_length=40_000)


@dataclass
class PendingUpload:
    path: Path
    parsed: ParsedBook
    title: str
    book_id: str
    created_at: float


def _json_value(value: Any, fallback: Any) -> Any:
    if value is None:
        return fallback
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


def _citations_for_ui(value: Any) -> tuple[list[int], list[int]]:
    valid: list[int] = []
    invalid: list[int] = []
    for item in value if isinstance(value, list) else []:
        if isinstance(item, int) and not isinstance(item, bool):
            valid.append(item)
        elif isinstance(item, dict) and isinstance(item.get("page"), int):
            (valid if item.get("verified") is True else invalid).append(item["page"])
    return list(dict.fromkeys(valid)), list(dict.fromkeys(invalid))


def _claim_ui(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    valid, invalid = _citations_for_ui(value.get("citations", []))
    return {"text": value.get("text", ""), "citations": valid,
            "unverified_citations": invalid, "citation_status": value.get("citation_status")}


def _message_ui(row: dict[str, Any], included: set[int] | None = None) -> dict[str, Any]:
    raw_citations = _json_value(row.get("citations_json"), [])
    valid, invalid = _citations_for_ui(raw_citations)
    details = [item for item in raw_citations if isinstance(item, dict)
               and isinstance(item.get("cited_text"), str)]
    if included is not None:
        invalid.extend(page for page in valid if page not in included)
        valid = [page for page in valid if page in included]
        details = [item for item in details if set(item.get("pages") or [item.get("page_start"), item.get("page_end")]).issubset(included)]
    return {"id": row["id"], "role": row["role"], "content": row["content"],
            "citations": valid, "unverified_citations": list(dict.fromkeys(invalid)),
            "citation_details": details,
            "model_id": row.get("model_id"), "scope": row.get("scope"),
            "source_page": row.get("source_page"), "selection_text": row.get("selection_text"),
            "action": row.get("action"),
            "status": row["status"], "created_at": row["created_at"]}


def _event(name: str, payload: dict[str, Any]) -> str:
    return f"event: {name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"



__all__ = [name for name in globals() if not name.startswith("__")]
