# Plan: parser-compare

Status: COMPLETE · 2026-10-11 · Author: Claude · Implementer: Codex · Results: [evidence.md](evidence.md)

> Tóm tắt (VI): Thí nghiệm đang hoãn trong kế hoạch gốc (§10): docling có đọc PDF tốt hơn bộ đọc hiện
> tại (PyMuPDF/pymupdf4llm) đủ để đáng thêm vào không? Chỉ đo, chạy offline, không đổi mặc định của app.

## Question

Does docling, as an optional parser for complex layouts, give a measured gain over the current
per-page Markdown on the two books this project measures on?

## Inputs (read-only, in the main checkout)

- *Think Python 2e*, 244 pages: `/Users/nambob/Projects/portfolio/03-book-study-assistant/data/eval-book.pdf`.
- *Automate the Boring Stuff*, 505 pages: `/Users/nambob/Projects/portfolio/03-book-study-assistant/data/books/cca4ea15f6acc395b297fa4123396a2b1c082bddba1762aa633c839c01a5b508.pdf`.
  This is the user's private copy. Read it in place. Never copy it, never commit it, and write none of
  its page text into a tracked file beyond single-line examples.
- Golden sets: `eval/golden.jsonl` here, and `/Users/nambob/Projects/portfolio/03-book-study-assistant/eval/golden-atbs.jsonl` with
  `/Users/nambob/Projects/portfolio/03-book-study-assistant/eval/golden-atbs-pages.json` (included pages). All frozen: do not edit.
- Embedding model cache: copy `/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models` into this worktree's ignored `data/models`.

## Measures, for each book and each parser

1. **Coverage:** share of the PDF text layer's words that appear in the parser's page output; pages
   with more than 10% missing; pages where the parser put text on the wrong physical page.
2. **Code blocks:** both books are about Python. Count code lines whose leading indentation survives
   and lines merged or broken, on a fixed sample of at least 40 pages with code per book (state how the
   sample was drawn).
3. **Structure:** headings, tables and lists detected, with ten manually inspected pages per book
   described in words.
4. **Retrieval:** hit@5 on the golden questions using the app's own chunking, indexing and search on
   each parser's pages. No model call is needed for this.
5. **Quote matching:** for 200 sentences sampled from each parser's output, the share that can be found
   again in the PDF text layer of the same physical page after the app's normalisation. This predicts
   whether citation highlights keep working.
6. **Cost to run:** seconds and peak memory per 100 pages on this 16 GB Mac, and installed size.

## Constraints

- Offline only. No model API call. No change to the app's parser, defaults, dependencies in
  `pyproject.toml`, or database schema. The experiment lives under `scripts/experiments/` with its own
  requirements file.
- Label every number as measured, sampled (with sample size) or inspected by eye.

## Acceptance

| # | Evidence |
|---|---|
| P1 | A results table with all six measures for both books and both parsers |
| P2 | The scripts rerun from a clean environment with one documented command per measure |
| P3 | A recommendation: adopt as default, offer as opt-in, or reject, tied to the numbers, including what it would cost the user in install size and ingest time |
| P4 | A list of what was not measured |
