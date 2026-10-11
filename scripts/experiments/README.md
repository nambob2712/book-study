# Parser comparison rerun

Run from the repository root on the same Mac. The two PDFs and the ATBS frozen golden files remain in the main checkout, read-only. All extracted text and results are written under ignored `data/parser-compare/`. The script checks the PDF and golden-file SHA-256 values before using them.

## Set up

```sh
mkdir -p data
UV_CACHE_DIR="$PWD/data/uv-cache" ~/.local/bin/uv venv --python 3.12 .venv
UV_CACHE_DIR="$PWD/data/uv-cache" ~/.local/bin/uv pip install --python .venv/bin/python -e '.[test]' -r scripts/experiments/requirements.txt
cp -a /Users/nambob/Projects/portfolio/03-book-study-assistant/data/models data/models
HF_HOME="$PWD/data/parser-compare/hf" .venv/bin/docling-tools models download layout tableformer -o data/parser-compare/docling-models
```

Package installation and model prefetch require internet on a clean machine. The measured extraction and search steps run offline. `layout` and `tableformer` are the Docling stages used here; OCR, code enrichment, remote services and model APIs are off. PDF conversion and retrieval run with a socket network guard and local model paths. The script uses physical, one-based page numbers. To point at another main checkout with the same frozen files, set `PARSER_COMPARE_MAIN` to its absolute path.

## Extract once, then run each measure

Run each extraction in its own process so elapsed time and peak process RSS are comparable. Docling processes 25-page batches within each book's process. These commands parse the entire PDFs, including pages later excluded from retrieval.

```sh
.venv/bin/python scripts/experiments/parser_compare.py extract --book think --parser app
.venv/bin/python scripts/experiments/parser_compare.py extract --book think --parser docling
.venv/bin/python scripts/experiments/parser_compare.py extract --book atbs --parser app
.venv/bin/python scripts/experiments/parser_compare.py extract --book atbs --parser docling
```

Each measure command runs on both books and both parsers:

```sh
.venv/bin/python scripts/experiments/parser_compare.py measure coverage
.venv/bin/python scripts/experiments/parser_compare.py measure code
.venv/bin/python scripts/experiments/parser_compare.py measure structure
.venv/bin/python scripts/experiments/parser_compare.py measure retrieval
.venv/bin/python scripts/experiments/parser_compare.py measure quotes
.venv/bin/python scripts/experiments/parser_compare.py measure cost
```

For a literal 100-page cost measurement, run each of these in a fresh process after extraction:

```sh
.venv/bin/python scripts/experiments/parser_compare.py benchmark-100 --book think --parser app
.venv/bin/python scripts/experiments/parser_compare.py benchmark-100 --book think --parser docling
.venv/bin/python scripts/experiments/parser_compare.py benchmark-100 --book atbs --parser app
.venv/bin/python scripts/experiments/parser_compare.py benchmark-100 --book atbs --parser docling
```

The `cost` command reports full-book extraction wall seconds, seconds per 100 PDF pages, and the process's peak resident memory for the whole book. The `benchmark-100` commands measure elapsed time and peak RSS on the first 100 physical pages, using the same parser cores and 25-page Docling batches. They do not include the app's full-book outline or page selection work. Memory is never divided by page count. Use `du -sh .venv data/parser-compare/docling-models` to record local installed and model sizes; a project-only environment gives the dependency-size baseline.

## Measurement rules

- **Coverage:** PyMuPDF's sorted PDF text layer is the reference. Count overlapping normalized word occurrences on the same physical page. A page is flagged when more than 10% of reference words are absent. A separate page-assignment proxy flags an output page with at least three eight-word sequences unique to another reference page. Repeated text and reworded extraction can escape the proxy.
- **Code:** Choose 40 evenly spaced physical pages from those with at least three regex-identified Python lines in the text layer. The same pages are used for both parsers. Report standalone, joined or broken, and missing or rewritten reference lines. Leading indentation is checked only for reference lines with at least two spaces. This is a formatting proxy; visually review examples before a quality decision.
- **Structure:** Count Markdown heading lines, table separator rows, and list item lines. Inspect ten physical PDF pages per book against both extracted outputs by eye; the counts alone cannot establish correct hierarchy or table cells.
- **Retrieval:** Reuse the app's `detect_chapters`, `make_chunks`, `index_chunks`, and `hybrid_search` with the copied local BGE small embedding model and two ONNX threads. The Think Python retrieval selection is physical pages 23–232; ATBS uses its frozen included-page JSON. The frozen English question text is passed directly to search; no router or answer model is called. Raw hit@5 uses answerable questions only, following the scoring convention of `scripts/evaluate.py`. A second value overfetches and filters spans and page tags as `ChatService._chunk_snippets` does before taking five. An app-compatible all-case score includes unsupported questions, counted correct only if search returns no chunks. `scripts/evaluate.py` currently uses a different auto-selected Think Python page set, so its recorded scores are not direct baselines for this experiment.
- **Quotes:** With seed `20261011`, sample 200 sentences from each parser's complete output per book (40–240 characters, at least eight words). Match against the same physical PDF text-layer page after the frontend citation normalisation's whitespace/Markdown handling and compact fallback. This is a proxy for a browser highlight, not a rectangle test.

Run the focused metric checks with:

```sh
.venv/bin/python -m unittest scripts/experiments/test_parser_compare.py -v
```
