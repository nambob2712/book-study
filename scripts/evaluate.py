"""Frozen-book retrieval/router/citation evaluation; defaults to a fake provider.

Run with `PYTHONPATH=backend .venv/bin/python scripts/evaluate.py`. The golden
file hash is checked before opening the book or making a model call.
"""

from __future__ import annotations

import argparse
import asyncio
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.chat import ChatService, unsupported_answer
from app.config import ModelConfig, Settings
from app.db import Database
from app.library import file_sha256, index_book, register_book
from app.model_catalog import MODELS
from app.pdf_ingest import parse_pdf
from app.providers import FakeProvider, LLMProvider, OutputTruncated
from app.retrieval import hybrid_search
from scripts.eval_data_guard import (
    require_explicit_real_evaluation_data_dir,
    require_real_evaluation_data_dir,
)
from scripts.eval_support import judge_result_file, load_prompt, support_report


GOLDEN = ROOT / "eval" / "golden.jsonl"
GOLDEN_HASH = ROOT / "eval" / "golden.sha256"
GOLDEN_BOOK_EXTRA = ROOT / "eval" / "golden-book-extra.jsonl"
GOLDEN_BOOK_EXTRA_HASH = ROOT / "eval" / "golden-book-extra.sha256"
GOLDEN_ATBS = ROOT / "eval" / "golden-atbs.jsonl"
GOLDEN_ATBS_HASH = ROOT / "eval" / "golden-atbs.sha256"
ATBS_PAGES = ROOT / "eval" / "golden-atbs-pages.json"
BOOK = ROOT / "data" / "eval-book.pdf"
ATBS_BOOK = ROOT / "data" / "books" / "cca4ea15f6acc395b297fa4123396a2b1c082bddba1762aa633c839c01a5b508.pdf"
OUTPUT = ROOT / "data" / "eval-results.json"
SET_NAMES = ("en", "book-extra-en", "atbs-en")


def load_golden(set_name: str = "en") -> tuple[list[dict], str]:
    sets = {
        "en": (GOLDEN, GOLDEN_HASH, 20),
        "book-extra-en": (GOLDEN_BOOK_EXTRA, GOLDEN_BOOK_EXTRA_HASH, 10),
        "atbs-en": (GOLDEN_ATBS, GOLDEN_ATBS_HASH, 16),
    }
    path, hash_path, expected_count = sets[set_name]
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    expected = hash_path.read_text(encoding="utf-8").split()[0].strip()
    if actual != expected:
        raise RuntimeError("Golden set changed after freeze; evaluation refused")
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(cases) != expected_count:
        raise RuntimeError(f"Expected {expected_count} frozen questions")
    for case in cases:
        if not isinstance(case.get("question"), str) or case.get("expected_scope") not in {
            "selection",
            "chapter",
            "book",
        }:
            raise RuntimeError("Invalid golden question or scope")
        if not isinstance(case.get("expected_pages"), list) or any(
            not isinstance(p, int) for p in case["expected_pages"]
        ):
            raise RuntimeError("Invalid golden page list")
    return cases, actual


def book_source(set_name: str) -> tuple[Path, list[int] | None, str]:
    if set_name == "atbs-en":
        metadata = json.loads(ATBS_PAGES.read_text(encoding="utf-8"))
        pages = metadata.get("included_pages")
        if (
            metadata.get("book_sha256") != ATBS_BOOK.stem
            or not isinstance(pages, list)
            or len(pages) != 453
            or any(type(page) is not int or page < 1 or page > 505 for page in pages)
            or len(set(pages)) != len(pages)
        ):
            raise RuntimeError("Second-book page selection is invalid")
        return ATBS_BOOK, pages, "Automate the Boring Stuff (evaluation)"
    return BOOK, None, "Think Python, 2nd Edition (evaluation)"


def ensure_book(db: Database, set_name: str = "en", *, default_ingest_model: str = "claude-haiku-5-5") -> str:
    book_path, selected_pages, title = book_source(set_name)
    book_id = file_sha256(book_path)
    if selected_pages is not None and book_id != ATBS_BOOK.stem:
        raise RuntimeError("Second-book PDF content differs from the frozen hash")
    existing = db.get_book(book_id)
    if existing is not None:
        if (
            selected_pages is not None
            and [row["page"] for row in db.list_pages(book_id, included_only=True)] != selected_pages
        ):
            raise RuntimeError("Second-book selected pages differ from the frozen page list")
        if not db.list_chunks(book_id):
            index_book(db, book_id)
        return book_id
    parsed = parse_pdf(book_path)
    included = selected_pages if selected_pages is not None else sorted(parsed.included_pages)
    if not included:
        raise RuntimeError("Evaluation book has no readable selected pages")
    book, _ = register_book(
        db,
        book_path,
        parsed,
        included_pages=included,
        ingest_model=default_ingest_model if selected_pages is not None else "gpt-6-luna",
        chat_model="gpt-6-luna",
        title=title,
    )
    book_id = str(book["id"])
    if not db.list_chunks(book_id):
        index_book(db, book_id)
    return book_id


async def run(
    *,
    real_model: str | None,
    language: str = "en",
    set_name: str | None = None,
    fake_structure_c: bool = False,
    output: Path = OUTPUT,
) -> dict:
    set_name = set_name or language
    cases, golden_sha = load_golden(set_name)
    load_prompt()
    language = "vi" if set_name.endswith("vi") else "en"
    if real_model:
        require_explicit_real_evaluation_data_dir("Real evaluation")
    settings = Settings.from_env(ROOT)
    if real_model:
        require_real_evaluation_data_dir(settings, "Real evaluation")
    db = Database(settings.data_dir)
    db.initialize()
    book_id = ensure_book(db, set_name, default_ingest_model=settings.default_ingest_model)
    if real_model:
        if real_model not in MODELS:
            raise RuntimeError(f"Unknown model: {real_model}")
        models = MODELS
        model_id = real_model
        provider = LLMProvider(db, models, settings.max_spend_usd, settings=settings)
        if not provider.model_available(model_id):
            raise RuntimeError(f"No key for {model_id}; add it to backend/.env and restart")
        mode = "real"
    else:
        model_id = "claude-haiku-5-5" if fake_structure_c else "eval-fake"
        models = {model_id: ModelConfig(id=model_id, provider="fake", json_mode=True)}
        provider = LLMProvider(db, models, settings.max_spend_usd, settings=settings, fake=FakeProvider())
        mode = "fake"
    service = ChatService(db, provider)
    included_pages = {int(row["page"]) for row in db.list_pages(book_id, included_only=True)}
    details = []
    retrieval_hits = 0
    router_hits = 0
    citation_correct = 0
    citation_total = 0
    citation_question_hits = 0
    citation_text_mismatches = 0
    citation_location_rejections = 0
    max_tokens_stops = 0
    truncated_questions = 0
    answer_questions = 0
    branch1_hits = branch1_count = 0
    unsupported_ok = None
    ttft_by_branch: dict[str, list[int]] = {}
    question_costs: list[float] = []
    for number, case in enumerate(cases, 1):
        before_call_id = max((row["id"] for row in db.list_llm_calls()), default=0)
        question = case["question"]
        expected = set(case["expected_pages"])
        answer_questions += int(bool(expected))
        current_page = int(
            case.get("current_page")
            or case.get("selection_page")
            or (min(expected) if expected else min(included_pages))
        )
        selection = case.get("selection_text")
        selection_page = case.get("selection_page")
        try:
            route = await service.route(
                book_id, question, model_id, current_page, selection=selection, selection_page=selection_page
            )
        except OutputTruncated:
            recent_calls = [row for row in db.list_llm_calls() if row["id"] > before_call_id]
            question_max_tokens = sum(row["stop_reason"] == "max_tokens" for row in recent_calls)
            max_tokens_stops += question_max_tokens
            truncated_questions += 1
            if case["expected_scope"] != "book":
                branch1_count += 1
            question_cost = sum(Decimal(row["cost_usd"]) for row in recent_calls)
            question_costs.append(float(question_cost))
            if not expected:
                unsupported_ok = False
            details.append(
                {
                    "case": number,
                    "question": question,
                    "expected_scope": case["expected_scope"],
                    "routed_scope": None,
                    "route_source": "max_tokens",
                    "expected_pages": sorted(expected),
                    "top5_pages": [],
                    "retrieval_hit": False,
                    "router_correct": False,
                    "branch1_source_pages": [],
                    "answer_citations": [],
                    "invalid_citations": [],
                    "answer_text": "",
                    "citation_details": [],
                    "citation_text_mismatches": 0,
                    "citation_location_rejections": 0,
                    "max_tokens_stops": question_max_tokens,
                    "citation_question_hit": False if expected else None,
                    "unsupported_answer": unsupported_ok if not expected else None,
                    "branch": None,
                    "cost_usd": float(question_cost),
                    "ttft_ms": None,
                    "cache_read_tokens": 0,
                    "input_tokens": 0,
                    "evaluation_error": "max_tokens",
                    "selected_chapters": [],
                    "selection_status": None,
                    "prompt_tokens": None,
                }
            )
            continue
        search_query = question
        with db.connection() as connection:
            hits = hybrid_search(connection, book_id, search_query, k=5)
        retrieved = {p for hit in hits for p in range(hit.page_start, hit.page_end + 1)}
        hit = bool(expected & retrieved) if expected else not hits
        retrieval_hits += int(hit)
        route_ok = route.scope == case["expected_scope"]
        if route_ok and "expected_chapter_idx" in case:
            route_ok = route.chapter_idx == case["expected_chapter_idx"]
        router_hits += int(route_ok)
        prepared = await service.prepare(
            book_id,
            question,
            model_id,
            current_page,
            selection=selection,
            selection_page=selection_page,
            route=route,
        )
        if case["expected_scope"] != "book":
            branch1_count += 1
            branch1_hits += int(bool(expected & set(prepared.retrieval_pages)))
        truncated = False
        rejected_locations = 0
        citation_details: list[dict] = []
        if prepared.unsupported:
            answer = unsupported_answer(language)
            raw_citations = []
        else:
            parts = []
            segment_parts = []
            last_statement = ""
            active_block: int | None = None
            block_text: dict[int, list[str]] = {}
            block_citations: dict[int, list[dict]] = {}
            raw_citations = []
            try:
                async for delta in provider.stream(
                    model_id,
                    "eval_answer",
                    prepared.messages,
                    book_id=book_id,
                    document=prepared.document.document if prepared.document else None,
                    branch=prepared.branch,
                    prompt_tokens_estimate=prepared.prompt_tokens,
                    include_text_blocks=bool(prepared.document),
                ):
                    if isinstance(delta, str):
                        parts.append(delta)
                        segment_parts.append(delta)
                        if active_block is not None:
                            block_text.setdefault(active_block, []).append(delta)
                    elif prepared.document:
                        if delta.get("type") == "text_block_start":
                            active_block = int(delta["index"])
                            block_text.setdefault(active_block, [])
                            segment_parts = []
                            last_statement = ""
                            continue
                        if delta.get("type") == "text_block_stop":
                            index = int(delta["index"])
                            statement = "".join(block_text.get(index, [])).strip()
                            for citation in block_citations.get(index, []):
                                citation["statement"] = statement
                            if active_block == index:
                                active_block = None
                            continue
                        if delta.get("type") != "citation":
                            continue
                        raw = delta.get("citation", {})
                        statement = "".join(segment_parts).strip()
                        if statement:
                            last_statement = statement
                            segment_parts = []
                        mapped = service.citation_from_delta(raw, prepared)
                        block_index = delta.get("index", active_block)
                        detail = {
                            "pages": list(mapped["pages"]) if mapped else [],
                            "passage": raw.get("cited_text")
                            if isinstance(raw.get("cited_text"), str)
                            else None,
                            "statement": last_statement,
                            "block_index": block_index,
                            "verified": bool(mapped and mapped["verified"]),
                            "mapping_error": (mapped.get("verification_error") if mapped else "unmapped"),
                            "support_verdict": None,
                        }
                        citation_details.append(detail)
                        if isinstance(block_index, int):
                            block_citations.setdefault(block_index, []).append(detail)
                        if mapped and mapped not in raw_citations:
                            raw_citations.append(mapped)
                        elif mapped is None:
                            rejected_locations += 1
            except OutputTruncated:
                truncated = True
                truncated_questions += 1
            answer = "".join(parts)
            for index, attached in block_citations.items():
                statement = "".join(block_text.get(index, [])).strip()
                for citation in attached:
                    citation["statement"] = statement
        citations = raw_citations if prepared.document else service.citations_for_answer(answer, prepared)
        if not prepared.document:
            citation_details = [
                {
                    "pages": list(item.get("pages") or [item["page"]]),
                    "passage": item.get("cited_text"),
                    "statement": answer,
                    "verified": bool(item["verified"]),
                    "mapping_error": item.get("verification_error"),
                    "support_verdict": None,
                }
                for item in citations
            ]
        recent_calls = [row for row in db.list_llm_calls() if row["id"] > before_call_id]
        question_mismatches = sum(
            item.get("verification_error") == "cited_text_mismatch" for item in citations
        )
        question_max_tokens = sum(row["stop_reason"] == "max_tokens" for row in recent_calls)
        citation_text_mismatches += question_mismatches
        citation_location_rejections += rejected_locations
        max_tokens_stops += question_max_tokens
        question_cost = sum(Decimal(row["cost_usd"]) for row in recent_calls)
        question_costs.append(float(question_cost))
        answer_call = next((row for row in reversed(recent_calls) if row["task"] == "eval_answer"), None)
        branch = prepared.branch or ("book" if prepared.scope == "book" else "retrieved")
        if answer_call and answer_call["ttft_ms"] is not None:
            ttft_by_branch.setdefault(branch, []).append(int(answer_call["ttft_ms"]))
        valid = [
            int(page)
            for item in citations
            if not truncated and item["verified"]
            for page in (item.get("pages") or [item["page"]])
        ]
        if expected:
            citation_total += len(valid)
            citation_correct += sum(page in expected for page in valid)
            citation_question_hits += int(bool(expected & set(valid)))
        else:
            unsupported_ok = not truncated and answer == unsupported_answer(language) and not valid
        details.append(
            {
                "case": number,
                "question": question,
                "expected_scope": case["expected_scope"],
                "routed_scope": route.scope,
                "route_source": route.source,
                "expected_pages": sorted(expected),
                "top5_pages": sorted(retrieved),
                "retrieval_hit": hit,
                "router_correct": route_ok,
                "branch1_source_pages": list(prepared.retrieval_pages),
                "answer_citations": valid,
                "answer_text": answer,
                "citation_details": citation_details,
                "invalid_citations": [int(item["page"]) for item in citations if not item["verified"]],
                "citation_text_mismatches": question_mismatches,
                "citation_location_rejections": rejected_locations,
                "max_tokens_stops": question_max_tokens,
                "citation_question_hit": bool(expected & set(valid)) if expected else None,
                "unsupported_answer": unsupported_ok if not expected else None,
                "branch": branch,
                "cost_usd": float(question_cost),
                "ttft_ms": answer_call["ttft_ms"] if answer_call else None,
                "cache_read_tokens": answer_call["tokens_cached"] if answer_call else 0,
                "input_tokens": answer_call["tokens_in"] if answer_call else 0,
                "evaluation_error": "max_tokens" if truncated else None,
                "selected_chapters": list(getattr(prepared, "selected_chapters", ())),
                "selection_status": getattr(prepared, "selection_status", None),
                "prompt_tokens": getattr(prepared, "prompt_tokens", None),
            }
        )
    answered = [d for d in details if d["expected_pages"]]
    book_rows = [d for d in details if d["expected_scope"] == "book"]
    answered_book = [d for d in book_rows if d["expected_pages"]]
    book_followups = [d for d in details if d["branch"] == "book"][1:]
    followup_input = sum(d["input_tokens"] for d in book_followups)
    followup_cached = sum(d["cache_read_tokens"] for d in book_followups)

    def precision(rows: list[dict], *, slack: int = 0) -> float | None:
        cited = [(page, row["expected_pages"]) for row in rows for page in row["answer_citations"]]
        if not cited:
            return None
        return sum(any(abs(page - e) <= slack for e in exp) for page, exp in cited) / len(cited)

    results = {
        "mode": mode,
        "model_id": model_id,
        "book_branch_mode": settings.book_branch_mode,
        "language": language,
        "golden_set": set_name,
        "pipeline": "structure_c" if model_id == "claude-haiku-5-5" else "v5",
        "golden_sha256": golden_sha,
        "book_sha256": file_sha256(book_source(set_name)[0]),
        "book_id": book_id,
        "question_count": len(cases),
        "retrieval_hit_at_5": retrieval_hits / len(cases),
        "branch1_hit_at_5": branch1_hits / branch1_count if branch1_count else None,
        "router_accuracy": router_hits / len(cases),
        "citation_page_accuracy": (citation_correct / citation_total if citation_total else None),
        "citation_question_hit_rate": (
            citation_question_hits / answer_questions if answer_questions else None
        ),
        "book_citation_question_hit_rate": (
            sum(bool(d["citation_question_hit"]) for d in answered_book) / len(answered_book)
            if answered_book
            else None
        ),
        "answerable_question_count": len(answered),
        "answerable_book_question_count": len(answered_book),
        "citation_text_mismatch_count": citation_text_mismatches,
        "citation_location_rejection_count": citation_location_rejections,
        "max_tokens_stop_count": max_tokens_stops,
        "truncated_question_count": truncated_questions,
        "unsupported_handling": unsupported_ok,
        "ttft_p50_ms_by_branch": {branch: median(times) for branch, times in ttft_by_branch.items()},
        "cost_per_question_usd": sum(question_costs) / len(question_costs),
        "cost_per_book_question_usd": (
            sum(d["cost_usd"] for d in book_rows) / len(book_rows) if book_rows else None
        ),
        "book_followup_cache_read_share": followup_cached / followup_input if followup_input else None,
        "judge_model_id": None,
        "judge_prompt_sha256": None,
        "judge_cost_usd": "0",
        **support_report(details),
        "citations_per_answer": (citation_total / answer_questions if answer_questions else None),
        "citation_page_accuracy_within_1": precision(answered, slack=1),
        "book_citation_page_accuracy_within_1": precision(answered_book, slack=1),
        "citation_page_accuracy_by_scope": {
            scope: precision([d for d in answered if d["expected_scope"] == scope])
            for scope in ("selection", "chapter", "book")
        },
        "definitions": {
            "retrieval_hit_at_5": "Fraction of questions with an expected physical page in any of the top five retrieved chunk spans; an unsupported question counts as a hit only when retrieval is empty.",
            "branch1_hit_at_5": "Fraction of selection and chapter questions whose expected page is among the first five page segments actually supplied as branch-1 excerpts. Selection anchors count because they are supplied to the answer model.",
            "router_accuracy": "Fraction whose scope matches the frozen expectation (and chapter index when specified).",
            "citation_page_accuracy": "Fraction of valid answer citations whose physical page is among expected pages; null if no valid citation was emitted.",
            "citation_question_hit_rate": "Fraction of answerable questions with at least one expected page cited.",
            "citation_text_mismatch_count": "Citations whose quoted text disagreed with the mapped source range or content blocks; these remain unverified.",
            "citation_location_rejection_count": "Citation events rejected because their location could not map to allowed source pages; no page is guessed.",
            "max_tokens_stop_count": "Provider calls in this run that ended at the configured output limit, including router and answer calls.",
            "truncated_question_count": "Questions whose router or answer stopped at max_tokens; they count as unanswered in quality metrics.",
            "citations_per_answer": "Valid citations emitted per answerable question.",
            "citation_page_accuracy_within_1": "Secondary lens: like citation_page_accuracy, but a page adjacent to an expected page also counts. The strict metric remains the headline.",
            "book_citation_page_accuracy_within_1": "The same +/-1 citation-page precision restricted to answerable book-scope questions.",
            "cost_per_book_question_usd": "Mean ledger cost of all expected book-scope questions, including the unsupported book question when present.",
            "citation_page_accuracy_by_scope": "The strict metric computed separately for each expected scope.",
            "ttft_p50_ms_by_branch": "Median time in milliseconds from answer request to first text delta, per actual branch; null when the provider did not measure it.",
            "cost_per_question_usd": "Mean ledger cost including router and answer calls for each question in this run.",
            "book_followup_cache_read_share": "Cache-read input tokens divided by all input tokens in book-branch questions after the first.",
        },
        "details": details,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--real-model", help="Use this configured provider model instead of the local fake")
    parser.add_argument("--set", choices=SET_NAMES, default="en", dest="set_name")
    parser.add_argument(
        "--fake-structure-c",
        action="store_true",
        help="Exercise the Claude document and citation path with FakeProvider",
    )
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--judge", action="store_true", help="Judge cited statements after the answer run")
    parser.add_argument(
        "--judge-existing", type=Path, help="Resume judging a saved answer run without repeating answer calls"
    )
    args = parser.parse_args()
    if args.judge_existing:
        existing = json.loads(args.judge_existing.read_text(encoding="utf-8"))
        result = asyncio.run(judge_result_file(args.judge_existing, real=existing.get("mode") == "real"))
        print(
            json.dumps(
                {key: value for key, value in result.items() if key != "details"},
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    if args.real_model and args.fake_structure_c:
        parser.error("--real-model and --fake-structure-c cannot be combined")
    result = asyncio.run(
        run(
            real_model=args.real_model,
            set_name=args.set_name,
            fake_structure_c=args.fake_structure_c,
            output=args.output,
        )
    )
    if args.judge:
        result = asyncio.run(judge_result_file(args.output, real=bool(args.real_model)))
    print(
        json.dumps(
            {key: value for key, value in result.items() if key != "details"}, ensure_ascii=False, indent=2
        )
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Evaluation stopped: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
