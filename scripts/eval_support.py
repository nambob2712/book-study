"""Frozen-prompt citation support judging and reproducible blind audit sampling."""

from __future__ import annotations

from decimal import Decimal
import hashlib
import json
from pathlib import Path
import random
import uuid
from typing import Any, Literal

from pydantic import BaseModel

from app.config import ModelConfig, Settings
from app.db import Database
from app.model_catalog import MODELS
from app.providers import FakeProvider, LLMProvider
from scripts.eval_data_guard import (
    require_explicit_real_evaluation_data_dir,
    require_real_evaluation_data_dir,
    require_real_evaluation_database,
)


ROOT = Path(__file__).resolve().parents[1]
PROMPT = ROOT / "eval" / "prompts" / "citation-support-judge-v1.txt"
PROMPT_SHA256 = "a99deceb070480d2709485c14ee5b6790d3c6cae60828692b08264fbc384cf51"
JUDGE_MODEL = "claude-sonnet-5-5"
VERDICTS = ("supported", "partly", "unsupported")


class SupportVerdict(BaseModel):
    verdict: Literal["supported", "partly", "unsupported"]


def load_prompt() -> str:
    data = PROMPT.read_bytes()
    if hashlib.sha256(data).hexdigest() != PROMPT_SHA256:
        raise RuntimeError("Citation support prompt changed after freeze; evaluation refused")
    return data.decode("utf-8")


def support_report(details: list[dict[str, Any]]) -> dict[str, Any]:
    def report(rows: list[dict[str, Any]]) -> dict[str, Any]:
        verdicts = [
            citation["support_verdict"]
            for row in rows
            for citation in row.get("citation_details", [])
            if citation.get("support_verdict") in VERDICTS
        ]
        total = len(verdicts)
        return {
            "pairs_judged": total,
            "shares": {verdict: verdicts.count(verdict) / total if total else None for verdict in VERDICTS},
        }

    return {
        "support_all": report(details),
        "support_book_scope": report([row for row in details if row["expected_scope"] == "book"]),
    }


def _write_result(path: Path, result: dict[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".partial")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


async def judge_result_file(
    path: Path,
    *,
    real: bool,
    settings: Settings | None = None,
    db: Database | None = None,
    provider: LLMProvider | None = None,
) -> dict[str, Any]:
    prompt = load_prompt()
    if real:
        require_explicit_real_evaluation_data_dir("Real evaluation")
    settings = settings or Settings.from_env(ROOT)
    if real:
        require_real_evaluation_data_dir(settings, "Real evaluation")
        if db is not None:
            require_real_evaluation_database(db, "Real evaluation")
    result = json.loads(path.read_text(encoding="utf-8"))
    if result.get("mode") != ("real" if real else "fake"):
        raise ValueError("The judge mode does not match the answer run")
    db = db or Database(settings.data_dir)
    if provider is None:
        if real:
            provider = LLMProvider(db, MODELS, settings.max_spend_usd, settings=settings)
            if not provider.model_available(JUDGE_MODEL):
                raise RuntimeError(f"No key configured for {JUDGE_MODEL}")
        else:
            model = ModelConfig(JUDGE_MODEL, "fake", json_mode=True)
            provider = LLMProvider(
                db,
                {JUDGE_MODEL: model},
                settings.max_spend_usd,
                settings=settings,
                fake=FakeProvider({"eval_citation_support": '{"verdict":"supported"}'}),
            )
    result["judge_model_id"] = JUDGE_MODEL
    result["judge_prompt_sha256"] = PROMPT_SHA256
    if "judge_call_start_id" not in result:
        result["judge_call_start_id"] = max((call["id"] for call in db.list_llm_calls()), default=0)
        _write_result(path, result)
    if "judge_run_id" not in result:
        result["judge_run_id"] = uuid.uuid4().hex
        result["judge_cost_base_usd"] = str(result.get("judge_cost_usd", "0"))
        _write_result(path, result)
    judge_task = f"eval_citation_support:{result['judge_run_id']}"

    def record_cost() -> list[dict[str, Any]]:
        calls = [
            call
            for call in db.list_llm_calls()
            if call["id"] > result["judge_call_start_id"]
            and call["task"] == judge_task
            and call["book_id"] == result.get("book_id")
        ]
        charged = sum((Decimal(call["cost_usd"]) for call in calls), Decimal(0))
        result["judge_cost_usd"] = str(Decimal(result["judge_cost_base_usd"]) + charged)
        result["judge_call_ids"] = [call["id"] for call in calls]
        return calls

    record_cost()
    _write_result(path, result)

    for row in result["details"]:
        for citation in row.get("citation_details", []):
            if citation.get("support_verdict") in VERDICTS:
                continue
            if (
                not citation.get("verified")
                or not citation.get("statement")
                or not citation.get("passage")
                or row.get("evaluation_error")
            ):
                continue
            before_id = max((call["id"] for call in db.list_llm_calls()), default=0)
            try:
                reply = await provider.complete(
                    JUDGE_MODEL,
                    judge_task,
                    [
                        {"role": "system", "content": prompt},
                        {
                            "role": "user",
                            "content": json.dumps(
                                {
                                    "question": row["question"],
                                    "statement": citation["statement"],
                                    "passage": citation["passage"],
                                },
                                ensure_ascii=False,
                            ),
                        },
                    ],
                    book_id=result.get("book_id"),
                    response_model=SupportVerdict,
                    max_output_tokens=256,
                )
                verdict = reply.parsed.verdict
            except Exception:
                record_cost()
                _write_result(path, result)
                raise
            calls = record_cost()
            charged = sum((Decimal(call["cost_usd"]) for call in calls if call["id"] > before_id), Decimal(0))
            citation["support_verdict"] = verdict
            citation["judge_cost_usd"] = str(Decimal(citation.get("judge_cost_usd", "0")) + charged)
            result.update(support_report(result["details"]))
            _write_result(path, result)
    result.update(support_report(result["details"]))
    _write_result(path, result)
    return result


def write_blind_audit(
    result_paths: list[Path], pairs_path: Path, key_path: Path, *, seed: int = 20261011, count: int = 40
) -> int:
    rng = random.Random(seed)
    groups: dict[str, list[dict[str, Any]]] = {verdict: [] for verdict in VERDICTS}
    for path in result_paths:
        result = json.loads(path.read_text(encoding="utf-8"))
        for row in result["details"]:
            for index, citation in enumerate(row.get("citation_details", []), start=1):
                verdict = citation.get("support_verdict")
                if verdict not in VERDICTS:
                    continue
                groups[verdict].append(
                    {
                        "pair_id": f"{path.stem}:{row['case']}:{index}",
                        "golden_set": result["golden_set"],
                        "case": row["case"],
                        "expected_scope": row["expected_scope"],
                        "question": row["question"],
                        "statement": citation["statement"],
                        "passage": citation["passage"],
                        "pages": citation["pages"],
                        "verdict": verdict,
                    }
                )
    for rows in groups.values():
        rng.shuffle(rows)
    selected: list[dict[str, Any]] = []
    while len(selected) < count and any(groups.values()):
        for verdict in VERDICTS:
            if groups[verdict] and len(selected) < count:
                selected.append(groups[verdict].pop())
    rng.shuffle(selected)
    pairs_path.parent.mkdir(parents=True, exist_ok=True)
    with pairs_path.open("w", encoding="utf-8") as pairs, key_path.open("w", encoding="utf-8") as key:
        for row in selected:
            verdict = row.pop("verdict")
            pairs.write(json.dumps(row, ensure_ascii=False) + "\n")
            key.write(json.dumps({"pair_id": row["pair_id"], "verdict": verdict}) + "\n")
    return len(selected)
