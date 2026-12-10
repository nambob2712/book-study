"""Rejudge saved cited answers at sentence level without making answer calls."""

from __future__ import annotations

import argparse
import asyncio
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import random
import sys
from typing import Any
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import Settings
from app.db import Database
from app.model_catalog import MODELS
from app.providers import FakeProvider, LLMProvider
from scripts.eval_data_guard import (
    require_explicit_real_evaluation_data_dir,
    require_real_evaluation_data_dir,
    require_real_evaluation_database,
)
from scripts.eval_support import JUDGE_MODEL, SupportVerdict, VERDICTS, _write_result


PROMPT = ROOT / "eval" / "prompts" / "citation-support-judge-v2.txt"
PROMPT_SHA256 = "8a192f0ea0a607ac1a28e86c0368321cb822c99412ea104342d0f5fd6a247868"
RUN_NAMES = ("en", "book-extra-en", "atbs-en")
RUN_DIR = ROOT / "data" / "real-verification" / "eval-runs"
AUDIT_DIR = ROOT / "data" / "real-verification" / "eval-runs" / "audit"


def load_prompt() -> str:
    data = PROMPT.read_bytes()
    if hashlib.sha256(data).hexdigest() != PROMPT_SHA256:
        raise RuntimeError("Sentence support prompt changed after freeze; evaluation refused")
    return data.decode("utf-8")


def sentence_spans(answer: str) -> list[tuple[int, int]]:
    """Return answer sentence offsets, retaining terminal punctuation and closing quotes."""
    spans: list[tuple[int, int]] = []
    start = 0
    code_ticks = 0
    index = 0

    def append(end: int) -> None:
        nonlocal start
        left = start
        while left < end and answer[left].isspace():
            left += 1
        right = end
        while right > left and answer[right - 1].isspace():
            right -= 1
        if left < right:
            spans.append((left, right))
        start = end

    while index < len(answer):
        char = answer[index]
        if char == "`":
            end = index + 1
            while end < len(answer) and answer[end] == "`":
                end += 1
            ticks = end - index
            if code_ticks == 0:
                code_ticks = ticks
            elif ticks == code_ticks:
                code_ticks = 0
            index = end
            continue
        if not code_ticks and answer.startswith("\n\n", index):
            append(index)
            index += 2
            start = index
            continue
        if not code_ticks and char in ".!?。！？":
            if char == "." and (
                (index > 0 and answer[index - 1] == ".")
                or (index + 1 < len(answer) and answer[index + 1] == ".")
            ):
                index += 1
                continue
            if char == "!" and index > 0 and answer[index - 1] == "#":
                index += 1
                continue
            end = index + 1
            while end < len(answer) and answer[end] in "\"'”’)]}":
                end += 1
            if end > index + 1:
                following = end
                while following < len(answer) and answer[following].isspace():
                    following += 1
                if following < len(answer) and answer[following].islower():
                    index = end
                    continue
            if end == len(answer) or answer[end].isspace():
                append(end)
                index = end
                continue
        index += 1
    append(len(answer))
    return spans


def sentence_units(row: dict[str, Any]) -> list[dict[str, Any]]:
    answer = row["answer_text"]
    spans = sentence_spans(answer)
    units: dict[int, dict[str, Any]] = {}
    cursor = 0
    for citation_index, citation in enumerate(row.get("citation_details", []), start=1):
        statement = citation.get("statement")
        if not isinstance(statement, str) or not statement:
            continue
        location = answer.find(statement, cursor)
        if location < 0:
            raise ValueError(
                f"Citation {citation_index} in case {row['case']} cannot be located in the saved answer"
            )
        end_char = location + len(statement)
        cursor = end_char
        if not citation.get("verified") or not citation.get("passage") or row.get("evaluation_error"):
            continue
        overlapping = [
            (i, left, right) for i, (left, right) in enumerate(spans) if left < end_char and location < right
        ]
        if not overlapping:
            raise ValueError(f"Citation {citation_index} in case {row['case']} has no answer sentence")
        for span_index, left, right in overlapping:
            unit = units.setdefault(
                span_index,
                {
                    "sentence": answer[left:right],
                    "start_char": left,
                    "end_char": right,
                    "citation_indices": [],
                    "passages": [],
                    "pages": [],
                    "support_verdict": None,
                },
            )
            unit["citation_indices"].append(citation_index)
            if citation["passage"] not in unit["passages"]:
                unit["passages"].append(citation["passage"])
            unit["pages"] = sorted(set(unit["pages"]) | set(citation.get("pages", [])))
    return [units[index] for index in sorted(units)]


def support_report(details: list[dict[str, Any]]) -> dict[str, Any]:
    def report(rows: list[dict[str, Any]]) -> dict[str, Any]:
        verdicts = [
            unit["support_verdict"]
            for row in rows
            for unit in row.get("support_sentences_v2", [])
            if unit.get("support_verdict") in VERDICTS
        ]
        total = len(verdicts)
        return {
            "sentences_judged": total,
            "shares": {verdict: verdicts.count(verdict) / total if total else None for verdict in VERDICTS},
        }

    return {
        "support_v2_all": report(details),
        "support_v2_book_scope": report([row for row in details if row["expected_scope"] == "book"]),
    }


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
        require_explicit_real_evaluation_data_dir("Real sentence judgment")
    settings = settings or Settings.from_env(ROOT)
    if real:
        require_real_evaluation_data_dir(settings, "Real sentence judgment")
        if db is not None:
            require_real_evaluation_database(db, "Real sentence judgment")
        if settings.max_spend_usd != Decimal("17.60"):
            raise RuntimeError("Real sentence judgment requires MAX_SPEND_USD=17.60")
    result = json.loads(path.read_text(encoding="utf-8"))
    if result.get("mode") != ("real" if real else "fake"):
        raise ValueError("The judge mode does not match the answer run")
    if any("support_sentences_v2" in row for row in result["details"]):
        if (
            result.get("judge_v2_prompt_sha256") != PROMPT_SHA256
            or result.get("judge_v2_model_id") != JUDGE_MODEL
        ):
            raise ValueError("Saved sentence judgments have different prompt or model provenance")
    for row in result["details"]:
        expected = sentence_units(row)
        existing = row.get("support_sentences_v2")
        if existing is None:
            row["support_sentences_v2"] = expected
        elif [
            {
                key: unit[key]
                for key in ("sentence", "start_char", "end_char", "citation_indices", "passages", "pages")
            }
            for unit in existing
        ] != [
            {
                key: unit[key]
                for key in ("sentence", "start_char", "end_char", "citation_indices", "passages", "pages")
            }
            for unit in expected
        ]:
            raise ValueError("Saved answer or citations changed since sentence judgment began")
    db = db or Database(settings.data_dir)
    if provider is None:
        if real:
            provider = LLMProvider(db, MODELS, settings.max_spend_usd, settings=settings)
            if not provider.model_available(JUDGE_MODEL):
                raise RuntimeError(f"No key configured for {JUDGE_MODEL}")
        else:
            from app.config import ModelConfig

            model = ModelConfig(JUDGE_MODEL, "fake", json_mode=True)
            provider = LLMProvider(
                db,
                {JUDGE_MODEL: model},
                settings.max_spend_usd,
                settings=settings,
                fake=FakeProvider({"eval_citation_support_v2": '{"verdict":"supported"}'}),
            )
    result["judge_v2_model_id"] = JUDGE_MODEL
    result["judge_v2_prompt_sha256"] = PROMPT_SHA256
    if "judge_v2_call_start_id" not in result:
        result["judge_v2_call_start_id"] = max((call["id"] for call in db.list_llm_calls()), default=0)
    if "judge_v2_run_id" not in result:
        result["judge_v2_run_id"] = uuid.uuid4().hex
    judge_task = f"eval_citation_support_v2:{result['judge_v2_run_id']}"

    def record_cost() -> list[dict[str, Any]]:
        calls = [
            call
            for call in db.list_llm_calls()
            if call["id"] > result["judge_v2_call_start_id"]
            and call["task"] in {judge_task, f"{judge_task}:json_repair"}
            and call["book_id"] == result.get("book_id")
        ]
        result["judge_v2_cost_usd"] = str(sum((Decimal(call["cost_usd"]) for call in calls), Decimal(0)))
        result["judge_v2_call_ids"] = [call["id"] for call in calls]
        return calls

    record_cost()
    result.update(support_report(result["details"]))
    _write_result(path, result)
    for row in result["details"]:
        for unit in row["support_sentences_v2"]:
            if unit.get("support_verdict") in VERDICTS:
                continue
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
                                    "sentence": unit["sentence"],
                                    "passages": unit["passages"],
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
                result.update(support_report(result["details"]))
                _write_result(path, result)
                raise
            record_cost()
            unit["support_verdict"] = verdict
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
        if result.get("judge_v2_prompt_sha256") != PROMPT_SHA256:
            raise ValueError(f"Missing frozen v2 judgment in {path}")
        for row in result["details"]:
            for index, unit in enumerate(row.get("support_sentences_v2", []), start=1):
                verdict = unit.get("support_verdict")
                if verdict not in VERDICTS:
                    raise ValueError(f"Incomplete v2 judgment in {path}")
                groups[verdict].append(
                    {
                        "sentence_id": f"{path.stem}:{row['case']}:{index}",
                        "golden_set": result["golden_set"],
                        "case": row["case"],
                        "expected_scope": row["expected_scope"],
                        "question": row["question"],
                        "sentence": unit["sentence"],
                        "passages": unit["passages"],
                        "pages": unit["pages"],
                        "citation_indices": unit["citation_indices"],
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
            key.write(json.dumps({"sentence_id": row["sentence_id"], "verdict": verdict}) + "\n")
    return len(selected)


def main() -> None:
    parser = argparse.ArgumentParser()
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument(
        "--result", choices=RUN_NAMES, help="Rejudge one saved v9 result without answering again"
    )
    choice.add_argument("--audit", action="store_true", help="Draw the fixed-seed 40-sentence blind audit")
    args = parser.parse_args()
    if args.audit:
        count = write_blind_audit(
            [RUN_DIR / f"v9-{name}.json" for name in RUN_NAMES],
            AUDIT_DIR / "support-audit-pairs-v2.jsonl",
            AUDIT_DIR / "support-audit-key-v2.jsonl",
        )
        print(json.dumps({"audit_sentences": count}))
        return
    path = RUN_DIR / f"v9-{args.result}.json"
    result = asyncio.run(judge_result_file(path, real=True))
    print(
        json.dumps(
            {key: value for key, value in result.items() if key not in {"details"}},
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Sentence judgment stopped: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
