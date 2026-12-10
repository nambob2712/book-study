"""Offline, page-aware parser comparison for the two frozen evaluation books.

Full parser output and intermediate measurements stay under ignored data/.
Run `python scripts/experiments/parser_compare.py --help` for commands.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import replace
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import resource
import socket
import sys
import tempfile
import time
import unicodedata
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parents[2]
MAIN = Path(os.environ.get("PARSER_COMPARE_MAIN", str(ROOT)))
OUTPUT = ROOT / "data" / "parser-compare"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

BOOKS = {
    "think": {
        "pdf": MAIN / "data" / "eval-book.pdf",
        "golden": ROOT / "eval" / "golden.jsonl",
        "golden_sha256": "3620b5cd75de8b9a75f471ed509d5542c5fcab132186a1cf0f201f5af4bd41d1",
        "pages": None,
        "sha256": "9d923cacf1b07e88a6314395a5afafae1aa01cd1aa0ce16b1851d38b18542487",
    },
    "atbs": {
        "pdf": MAIN
        / "data"
        / "books"
        / "cca4ea15f6acc395b297fa4123396a2b1c082bddba1762aa633c839c01a5b508.pdf",
        "golden": MAIN / "eval" / "golden-atbs.jsonl",
        "golden_sha256": "c02047cbf3ae11166cac4fc561a91fb605282fcb0ffa600160d498ed7f3bd09b",
        "pages": MAIN / "eval" / "golden-atbs-pages.json",
        "pages_sha256": "1e3b721146cb8dfa42f782aac4a68bf959c80044742028211578415099d0eb87",
        "sha256": "cca4ea15f6acc395b297fa4123396a2b1c082bddba1762aa633c839c01a5b508",
    },
}

WORD = re.compile(r"[\w]+(?:['’][\w]+)?", re.UNICODE)
SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\d\"'`*])")
CODE = re.compile(
    r"^(?:>>>|\.\.\.|def\s|class\s|for\s|if\s|elif\s|else\s*:|while\s|return\b|"
    r"print\s*\(|import\s|from\s|assert\s|with\s|try\s*:|except\b|"
    r"[A-Za-z_]\w*(?:\[.*?\])?\s*(?:=|\+=|-=)|#\s*\w)",
)


def words(text: str) -> list[str]:
    return WORD.findall(unicodedata.normalize("NFKC", text).casefold())


def compact(text: str) -> str:
    return re.sub(r"\s+", "", text.casefold())


def source(book: str) -> Path:
    path = Path(BOOKS[book]["pdf"])
    if not path.is_file():
        raise FileNotFoundError(path)
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != BOOKS[book]["sha256"]:
        raise RuntimeError(f"PDF checksum changed: {book}")
    return path


def artifact(book: str, parser: str) -> Path:
    return OUTPUT / book / f"{parser}-pages.json.gz"


def result_path(book: str, parser: str, measure: str) -> Path:
    return OUTPUT / book / f"{parser}-{measure}.json"


def save_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def save_pages(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as file:
        json.dump(value, file, ensure_ascii=False)


def load_pages(book: str, parser: str) -> dict:
    with gzip.open(artifact(book, parser), "rt", encoding="utf-8") as file:
        value = json.load(file)
    if value["book_sha256"] != BOOKS[book]["sha256"]:
        raise RuntimeError("Extraction artifact has a different source PDF")
    return value


def rss_mb() -> float:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(peak / (1024 * 1024 if sys.platform == "darwin" else 1024), 1)


@contextmanager
def offline():
    """Reject Python socket networking while handling either private PDF."""
    originals = {
        name: getattr(socket.socket, name)
        for name in ("connect", "connect_ex", "send", "sendto", "sendmsg")
        if hasattr(socket.socket, name)
    }
    original_lookup = socket.getaddrinfo
    prior_hf = os.environ.get("HF_HUB_OFFLINE")
    prior_transformers = os.environ.get("TRANSFORMERS_OFFLINE")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"

    def guard(original: object):
        def blocked(sock: socket.socket, *args: object, **kwargs: object) -> object:
            if sock.family in {socket.AF_INET, socket.AF_INET6}:
                raise RuntimeError("Network access is disabled for this experiment")
            return original(sock, *args, **kwargs)

        return blocked

    def no_dns(*args: object, **kwargs: object) -> object:
        raise RuntimeError("DNS access is disabled for this experiment")

    for name, original in originals.items():
        setattr(socket.socket, name, guard(original))
    socket.getaddrinfo = no_dns
    try:
        yield
    finally:
        for name, original in originals.items():
            setattr(socket.socket, name, original)
        socket.getaddrinfo = original_lookup
        for name, prior in (("HF_HUB_OFFLINE", prior_hf), ("TRANSFORMERS_OFFLINE", prior_transformers)):
            if prior is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = prior


def docling_converter():
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    options = PdfPipelineOptions()
    options.do_ocr = False
    options.do_table_structure = True
    options.generate_page_images = False
    options.generate_picture_images = False
    options.artifacts_path = OUTPUT / "docling-models"
    return DocumentConverter(
        allowed_formats=[InputFormat.PDF],
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)},
    )


def extract(book: str, parser: str, batch_pages: int) -> dict:
    path = source(book)
    started = time.perf_counter()
    with offline():
        if parser == "app":
            from app.pdf_ingest import parse_pdf

            parsed = parse_pdf(path)
            pages = [page.markdown for page in parsed.pages]
            warnings = list(parsed.warnings)
        else:
            from docling.document_converter import ConversionStatus
            import pymupdf

            with pymupdf.open(path) as pdf:
                count = pdf.page_count
            converter = docling_converter()
            pages = [""] * count
            warnings = []
            for first in range(1, count + 1, batch_pages):
                last = min(count, first + batch_pages - 1)
                converted = converter.convert(path, page_range=(first, last))
                if converted.status != ConversionStatus.SUCCESS:
                    raise RuntimeError(f"Docling did not complete pages {first}-{last}: {converted.status}")
                for physical in range(first, last + 1):
                    pages[physical - 1] = converted.document.export_to_markdown(page_no=physical).strip()
                print(f"{book}: Docling pages {first}-{last}/{count}", flush=True)
    elapsed = time.perf_counter() - started
    value = {
        "book": book,
        "parser": parser,
        "book_sha256": BOOKS[book]["sha256"],
        "page_count": len(pages),
        "seconds": round(elapsed, 3),
        "seconds_per_100_pages": round(elapsed * 100 / len(pages), 3),
        "peak_process_rss_mb": rss_mb(),
        "batch_pages": batch_pages if parser == "docling" else None,
        "warnings": warnings,
        "pages": pages,
    }
    save_pages(artifact(book, parser), value)
    summary = {key: item for key, item in value.items() if key != "pages"}
    save_json(result_path(book, parser, "cost"), summary)
    return summary


def benchmark_100(book: str, parser: str) -> dict:
    """Measure one cold process on physical pages 1-100 without copying a PDF."""
    import pymupdf

    path = source(book)
    with pymupdf.open(path) as pdf:
        if pdf.page_count < 100:
            raise RuntimeError("Benchmark needs at least 100 PDF pages")
    started = time.perf_counter()
    with offline():
        if parser == "app":
            import pymupdf4llm
            from app.pdf_ingest import strip_running_matter

            with pymupdf.open(path) as pdf:
                plain = [pdf[index].get_text("text", sort=True) for index in range(100)]
            blocks = pymupdf4llm.to_markdown(str(path), pages=list(range(100)), page_chunks=True)
            if not isinstance(blocks, list) or len(blocks) != 100:
                raise RuntimeError("pymupdf4llm did not return exactly 100 pages")
            strip_running_matter([str(block.get("text", "")) for block in blocks])
            del plain, blocks
        else:
            from docling.document_converter import ConversionStatus

            converter = docling_converter()
            for first in range(1, 101, 25):
                last = first + 24
                converted = converter.convert(path, page_range=(first, last))
                if converted.status != ConversionStatus.SUCCESS:
                    raise RuntimeError(f"Docling did not complete benchmark pages {first}-{last}")
                for physical in range(first, last + 1):
                    converted.document.export_to_markdown(page_no=physical)
    result = {
        "kind": "measured",
        "book": book,
        "parser": parser,
        "page_range": [1, 100],
        "seconds": round(time.perf_counter() - started, 3),
        "peak_process_rss_mb": rss_mb(),
        "method": "Parser-core extraction on the original PDF's first 100 physical pages in a fresh process; app outline and full-book page-selection work are excluded.",
    }
    save_json(result_path(book, parser, "cost-100"), result)
    return result


def text_layer(book: str) -> list[str]:
    import pymupdf

    with pymupdf.open(source(book)) as pdf:
        return [page.get_text("text", sort=True) for page in pdf]


def coverage(book: str, parser: str) -> dict:
    reference = text_layer(book)
    output = load_pages(book, parser)["pages"]
    if len(reference) != len(output):
        raise RuntimeError("Physical page count changed")
    reference_words = [words(page) for page in reference]
    output_words = [words(page) for page in output]
    source_pages: dict[tuple[str, ...], set[int]] = defaultdict(set)
    for physical, tokens in enumerate(reference_words, 1):
        for index in range(len(tokens) - 7):
            source_pages[tuple(tokens[index : index + 8])].add(physical)
    retained = total = 0
    missing_over_ten = []
    misplaced = []
    per_page = []
    for physical, (expected, actual) in enumerate(zip(reference_words, output_words, strict=True), 1):
        denominator = len(expected)
        matched = sum((Counter(expected) & Counter(actual)).values())
        retained += matched
        total += denominator
        share = matched / denominator if denominator else None
        if share is not None and share < 0.9:
            missing_over_ten.append(physical)
        foreign: Counter[int] = Counter()
        for index in range(len(actual) - 7):
            owners = source_pages.get(tuple(actual[index : index + 8]))
            if owners and len(owners) == 1:
                owner = next(iter(owners))
                if owner != physical:
                    foreign[owner] += 1
        if foreign and foreign.most_common(1)[0][1] >= 3:
            misplaced.append(
                {
                    "output_page": physical,
                    "source_page": foreign.most_common(1)[0][0],
                    "anchors": foreign.most_common(1)[0][1],
                }
            )
        per_page.append(
            {
                "page": physical,
                "reference_words": denominator,
                "matched_words": matched,
                "coverage": round(share, 4) if share is not None else None,
            }
        )
    return {
        "kind": "measured",
        "book": book,
        "parser": parser,
        "coverage": round(retained / total, 4),
        "matched_words": retained,
        "reference_words": total,
        "pages_missing_over_10_percent": len(missing_over_ten),
        "missing_pages": missing_over_ten,
        "pages_with_foreign_text": len(misplaced),
        "foreign_text_pages": misplaced,
        "foreign_page_rule": "At least three eight-word shingles unique to one other text-layer page",
        "per_page": per_page,
    }


def code_lines(text: str) -> list[tuple[str, int]]:
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if len(stripped) >= 8 and CODE.match(stripped):
            lines.append((stripped, len(line) - len(line.lstrip(" "))))
    return lines


def fixed_sample(candidates: list[int], count: int) -> list[int]:
    if len(candidates) < count:
        raise RuntimeError(f"Only {len(candidates)} eligible pages; need {count}")
    return [candidates[math.floor((index + 0.5) * len(candidates) / count)] for index in range(count)]


def code_quality(book: str, parser: str) -> dict:
    reference = text_layer(book)
    output = load_pages(book, parser)["pages"]
    eligible = [i for i, page in enumerate(reference, 1) if len(code_lines(page)) >= 3]
    sample = fixed_sample(eligible, 40)
    total = standalone = merged_or_broken = missing = 0
    indented = indentation_survived = 0
    for physical in sample:
        actual_lines = [
            (line.strip(), len(line) - len(line.lstrip(" ")))
            for line in output[physical - 1].splitlines()
            if line.strip()
        ]
        normalized_lines = defaultdict(list)
        for line, indent in actual_lines:
            normalized_lines[" ".join(line.split())].append(indent)
        all_text = " ".join(output[physical - 1].split())
        used_occurrences: Counter[str] = Counter()
        for line, indent in code_lines(reference[physical - 1]):
            total += 1
            needle = " ".join(line.split())
            occurrences = normalized_lines[needle]
            indented += int(indent >= 2)
            if occurrences:
                standalone += 1
                output_indent = occurrences.pop(0)
                used_occurrences[needle] += 1
                if indent >= 2:
                    indentation_survived += int(output_indent >= 2)
            elif all_text.count(needle) > used_occurrences[needle]:
                merged_or_broken += 1
                used_occurrences[needle] += 1
            else:
                missing += 1
    return {
        "kind": "sampled",
        "book": book,
        "parser": parser,
        "sample_rule": "40 evenly spaced physical pages among pages with >=3 regex-identified Python lines in PyMuPDF text layer",
        "eligible_pages": len(eligible),
        "sample_pages": sample,
        "reference_code_lines": total,
        "standalone_lines": standalone,
        "merged_or_broken_lines": merged_or_broken,
        "missing_or_rewritten_lines": missing,
        "reference_indented_lines": indented,
        "indentation_survived": indentation_survived,
        "indentation_survival_share": round(indentation_survived / indented, 4) if indented else None,
        "limitation": "Text-layer whitespace is the reference; code recognition and line classification are regex proxies, not a semantic code audit.",
    }


def structure(book: str, parser: str) -> dict:
    output = load_pages(book, parser)["pages"]
    headings = tables = lists = 0
    heading_pages = table_pages = list_pages = 0
    for page in output:
        lines = page.splitlines()
        h = sum(bool(re.match(r"^\s{0,3}#{1,6}\s+\S", line)) for line in lines)
        t = sum(bool(re.match(r"^\s*\|?(?:\s*:?-{3,}:?\s*\|){2,}", line)) for line in lines)
        list_items = sum(bool(re.match(r"^\s{0,3}(?:[-*+]\s+|\d+[.)]\s+)", line)) for line in lines)
        headings += h
        tables += t
        lists += list_items
        heading_pages += int(h > 0)
        table_pages += int(t > 0)
        list_pages += int(list_items > 0)
    return {
        "kind": "measured",
        "book": book,
        "parser": parser,
        "heading_lines": headings,
        "heading_pages": heading_pages,
        "markdown_tables": tables,
        "table_pages": table_pages,
        "list_item_lines": lists,
        "list_pages": list_pages,
        "rule": "Markdown heading lines, table separator rows and bullet/numbered list lines; counts do not establish semantic correctness.",
    }


def selected_pages(book: str, page_count: int) -> set[int]:
    if book == "think":
        return set(range(23, 233))
    pages_file = Path(BOOKS[book]["pages"])
    if hashlib.sha256(pages_file.read_bytes()).hexdigest() != BOOKS[book]["pages_sha256"]:
        raise RuntimeError("Frozen included pages changed")
    metadata = json.loads(pages_file.read_text(encoding="utf-8"))
    if metadata["book_sha256"] != BOOKS[book]["sha256"] or metadata["physical_page_count"] != page_count:
        raise RuntimeError("Frozen included pages do not match the book")
    return set(metadata["included_pages"])


def retrieval(book: str, parser: str) -> dict:
    from app.config import Settings
    from app.db import Database
    from app.pdf_ingest import detect_chapters, make_chunks
    from app.retrieval import hybrid_search, index_chunks
    from fastembed import TextEmbedding
    from scripts.eval_data_guard import (
        require_explicit_real_evaluation_data_dir,
        require_real_evaluation_data_dir,
    )

    require_explicit_real_evaluation_data_dir("Parser retrieval comparison")
    require_real_evaluation_data_dir(Settings.from_env(ROOT), "Parser retrieval comparison")

    output = load_pages(book, parser)
    from app.pdf_ingest import parse_pdf

    with offline():
        parsed = parse_pdf(source(book))
        selected = selected_pages(book, parsed.page_count)
        pages = tuple(
            replace(page, markdown=output["pages"][page.page - 1], included=page.page in selected)
            for page in parsed.pages
        )
        candidate = replace(parsed, pages=pages)
        chapters = detect_chapters(candidate)
        chunks = make_chunks(candidate, chapters)
        embedder = TextEmbedding(
            model_name="BAAI/bge-small-en-v1.5",
            cache_dir=str(ROOT / "data" / "models"),
            local_files_only=True,
            threads=2,
        )
        with tempfile.TemporaryDirectory(prefix="parser-retrieval-", dir=OUTPUT) as directory:
            db = Database(directory)
            db.initialize()
            book_id = f"parser-compare-{book}-{parser}"
            db.upsert_book(book_id, book, candidate.page_count)
            db.replace_chapters(
                book_id,
                [
                    {
                        "idx": chapter.idx,
                        "title": chapter.title,
                        "page_start": chapter.page_start,
                        "page_end": chapter.page_end,
                        "method": chapter.method,
                        "parent_idx": chapter.parent_idx,
                        "part": chapter.part,
                        "parts": chapter.parts,
                    }
                    for chapter in chapters
                ],
            )
            with db.connection() as connection:
                index_chunks(connection, book_id, chunks, embedder=embedder)
            golden_file = Path(BOOKS[book]["golden"])
            golden_hash = hashlib.sha256(golden_file.read_bytes()).hexdigest()
            if golden_hash != BOOKS[book]["golden_sha256"]:
                raise RuntimeError("Frozen golden questions changed")
            cases = [
                json.loads(line)
                for line in golden_file.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            details = []
            candidate_limit = min(len(chunks), max(80, 5 * 8))
            for case in cases:
                expected = set(case["expected_pages"])
                with db.connection() as connection:
                    candidates = hybrid_search(
                        connection,
                        book_id,
                        case["question"],
                        k=candidate_limit,
                        candidate_limit=candidate_limit,
                        embedder=embedder,
                    )
                hits = candidates[:5]
                eligible = []
                eligible_tags = []
                for candidate_hit in candidates:
                    span = set(range(candidate_hit.page_start, candidate_hit.page_end + 1))
                    if not span.issubset(selected):
                        continue
                    tagged = {int(page) for page in re.findall(r"\[p\.(\d+)\]", candidate_hit.text)}
                    if not tagged or not tagged.issubset(span & selected):
                        continue
                    eligible.append(candidate_hit)
                    eligible_tags.append(tagged)
                    if len(eligible) == 5:
                        break
                retrieved = {page for hit in hits for page in range(hit.page_start, hit.page_end + 1)}
                eligible_pages = set().union(*eligible_tags) if eligible_tags else set()
                matched = bool(expected & retrieved) if expected else not hits
                eligible_matched = bool(expected & eligible_pages) if expected else not eligible
                details.append(
                    {
                        "id": case["id"],
                        "expected_pages": sorted(expected),
                        "top5_page_spans": [[hit.page_start, hit.page_end] for hit in hits],
                        "chat_eligible_top5_page_spans": [[hit.page_start, hit.page_end] for hit in eligible],
                        "chat_eligible_page_tags": [sorted(tags) for tags in eligible_tags],
                        "hit": matched,
                        "chat_eligible_hit": eligible_matched,
                    }
                )
    answerable = [item for item in details if item["expected_pages"]]
    unsupported = [item for item in details if not item["expected_pages"]]
    answer_hits = sum(item["hit"] for item in answerable)
    chat_eligible_hits = sum(item["chat_eligible_hit"] for item in answerable)
    return {
        "kind": "measured",
        "book": book,
        "parser": parser,
        "golden_sha256": golden_hash,
        "golden_questions": len(cases),
        "answerable_questions": len(answerable),
        "hits": answer_hits,
        "hit_at_5": round(answer_hits / len(answerable), 4),
        "chat_eligible_hits": chat_eligible_hits,
        "chat_eligible_hit_at_5": round(chat_eligible_hits / len(answerable), 4),
        "unsupported_questions": len(unsupported),
        "unsupported_empty_search": sum(item["hit"] for item in unsupported),
        "app_case_score": round(sum(item["hit"] for item in details) / len(cases), 4),
        "included_pages": len(selected),
        "chapters": len(chapters),
        "chunks": len(chunks),
        "details": details,
        "rule": "App detect_chapters, make_chunks, index_chunks and hybrid_search; raw English question, no model router. hit@5 counts answerable cases from raw top five, as in scripts/evaluate.py. chat_eligible_hit_at_5 overfetches up to 80 then applies ChatService._chunk_snippets page and page-tag filters before taking five. app_case_score also includes unsupported cases, counted correct only when search is empty.",
    }


def citation_needles(sentence: str) -> list[str]:
    raw = " ".join(sentence.strip().split()).casefold()
    cleaned = re.sub(r"^\s*```[^\n]*$", "", sentence, flags=re.M)
    cleaned = re.sub(r"^\s{0,3}#{1,6}\s+", "", cleaned, flags=re.M)
    cleaned = re.sub(r"`([^`\n]+)`", r"\1", cleaned)
    cleaned = re.sub(r"(?<![\w])\*\*(\S(?:[^*\n]*?\S)?)\*\*(?![\w])", r"\1", cleaned)
    cleaned = re.sub(r"(?<![\w*])\*(\S(?:[^*\n]*?\S)?)\*(?![\w*])", r"\1", cleaned)
    cleaned = re.sub(r"^\s*\*\*\s+(?=[^\W\d_])", "", cleaned, flags=re.M)
    cleaned = " ".join(cleaned.strip().split()).casefold()
    return list(dict.fromkeys(value for value in [raw, cleaned] if value))


def quote_match(sentence: str, text_layer_page: str) -> bool:
    haystack = " ".join(text_layer_page.strip().split()).casefold()
    needles = citation_needles(sentence)
    return any(needle in haystack for needle in needles) or any(
        len(needle.replace(" ", "")) >= 24 and needle.replace(" ", "") in haystack.replace(" ", "")
        for needle in needles
    )


def quotes(book: str, parser: str) -> dict:
    reference = text_layer(book)
    output = load_pages(book, parser)["pages"]
    candidates = []
    for physical, page in enumerate(output, 1):
        for sentence in SENTENCE.split(page.replace("\n", " ")):
            sentence = sentence.strip()
            if 40 <= len(sentence) <= 240 and len(words(sentence)) >= 8:
                candidates.append((physical, sentence))
    if len(candidates) < 200:
        raise RuntimeError(f"Only {len(candidates)} sentence candidates")
    sample = random.Random(20261011).sample(candidates, 200)
    matches = [quote_match(sentence, reference[physical - 1]) for physical, sentence in sample]
    return {
        "kind": "sampled",
        "book": book,
        "parser": parser,
        "sample_size": len(sample),
        "candidate_sentences": len(candidates),
        "matched": sum(matches),
        "match_share": round(sum(matches) / len(matches), 4),
        "sample_page_numbers": [physical for physical, _ in sample],
        "rule": "Seeded random 200 output sentences, 40-240 characters and >=8 words; same physical PyMuPDF text layer after app citation whitespace/Markdown normalization and compact fallback.",
        "limitation": "Proxy for React-PDF highlight, not a browser rectangle check.",
    }


MEASURES = {
    "coverage": coverage,
    "code": code_quality,
    "structure": structure,
    "retrieval": retrieval,
    "quotes": quotes,
}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    extraction = commands.add_parser("extract", help="Parse complete books into ignored local artifacts")
    extraction.add_argument("--book", choices=[*BOOKS], required=True)
    extraction.add_argument("--parser", choices=["app", "docling"], required=True)
    extraction.add_argument("--batch-pages", type=int, default=25)
    benchmark = commands.add_parser(
        "benchmark-100", help="Time exactly 100 physical pages in a fresh process"
    )
    benchmark.add_argument("--book", choices=[*BOOKS], required=True)
    benchmark.add_argument("--parser", choices=["app", "docling"], required=True)
    measurement = commands.add_parser("measure", help="Run one measure on all extracted outputs")
    measurement.add_argument("measure", choices=[*MEASURES, "cost"])
    measurement.add_argument("--book", choices=[*BOOKS, "all"], default="all")
    measurement.add_argument("--parser", choices=["app", "docling", "all"], default="all")
    args = cli.parse_args()
    books = BOOKS if args.book == "all" else [args.book]
    parsers = ["app", "docling"] if args.parser == "all" else [args.parser]
    if args.command == "measure" and args.measure == "retrieval":
        from scripts.eval_data_guard import require_explicit_real_evaluation_data_dir

        require_explicit_real_evaluation_data_dir("Parser retrieval comparison")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if args.command == "extract":
        if args.batch_pages < 1:
            cli.error("--batch-pages must be positive")
        for book in books:
            for parser in parsers:
                print(json.dumps(extract(book, parser, args.batch_pages), indent=2), flush=True)
    elif args.command == "benchmark-100":
        print(json.dumps(benchmark_100(args.book, args.parser), indent=2), flush=True)
    else:
        for book in books:
            for parser in parsers:
                result = (
                    json.loads(result_path(book, parser, "cost").read_text(encoding="utf-8"))
                    if args.measure == "cost"
                    else MEASURES[args.measure](book, parser)
                )
                save_json(result_path(book, parser, args.measure), result)
                print(
                    json.dumps(
                        {
                            key: value
                            for key, value in result.items()
                            if key
                            not in {
                                "per_page",
                                "details",
                                "sample_page_numbers",
                                "missing_pages",
                                "foreign_text_pages",
                            }
                        },
                        ensure_ascii=False,
                        indent=2,
                    ),
                    flush=True,
                )


if __name__ == "__main__":
    main()
