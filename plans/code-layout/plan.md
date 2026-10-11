# Plan: code-layout

Status: COMPLETE_WITH_CONCERNS · 2026-10-11 · Author: Claude · Implementer: Codex · [Evidence](evidence.md)

> Tóm tắt (VI): Khi đọc cuốn *Automate the Boring Stuff*, app làm mất thụt lề và gộp, bỏ sót nhiều dòng
> mã Python, nên AI đọc mã đã bị ép phẳng. Sửa cách tạo văn bản trang để giữ dòng mã và thụt lề, đo bằng
> đúng công cụ và mẫu trang của thí nghiệm so sánh bộ đọc PDF.

## Problem, as measured

`plans/parser-compare/evidence.md` (in this branch), same 40 sampled code pages per book:

| Book | Code lines kept standalone | Merged or broken | Missing or rewritten | Indentation kept |
|---|---:|---:|---:|---:|
| Think Python | 373 / 380 | 0 | 7 | 124 / 125 |
| Automate the Boring Stuff | 117 / 341 | 43 | 181 | **0 / 285** |

Python's indentation carries meaning, and both of the user's books teach Python. The second book is the
one the user is studying.

## Outcome

The app's page Markdown keeps code lines and their indentation on the second book without losing
anything on the first.

## Targets (same script, same sampled pages, same inputs)

| Measure | Think Python | Automate the Boring Stuff |
|---|---|---|
| Code lines standalone | at least 373 / 380 | at least 290 / 341 |
| Indentation kept | at least 124 / 125 | at least 240 / 285 |
| Word coverage | not more than 0.5 points below 94.87% | not more than 0.5 points below 96.49% |
| Quote match (200 sampled sentences) | not more than 2 points below 68.5% | not more than 2 points below 69.5% |
| Retrieval hit@5 | at least 18 / 19 | at least 13 / 15 |
| Full-book parse time | at most 2× 15.4 s | at most 2× 35.3 s |

If a target cannot be met, stop at the best result you can defend and report the numbers. Do not tune
the measurement script to pass; if you find the script itself miscounts, fix it in a separate change,
show the before and after on the unchanged parser, and say so.

## Approach

Find out first why the second book fails: look at what PyMuPDF reports for those pages (fonts, spans,
x positions, the callout glyphs that appear as stray letters such as `u`, `v`, `w` beside code lines).
Then change how `backend/app/pdf_ingest.py` builds page Markdown for code, for example by rebuilding
code blocks from positioned monospaced spans. Prose handling should not change.

Callout glyphs: report what they are. Remove or mark them only if coverage and quote match stay within
the targets, because citation highlights search for quoted text in the PDF's own text layer.

## Inputs (read-only, in the main checkout)

- `/Users/nambob/Projects/portfolio/03-book-study-assistant/data/eval-book.pdf` (Think Python).
- `/Users/nambob/Projects/portfolio/03-book-study-assistant/data/books/cca4ea15f6acc395b297fa4123396a2b1c082bddba1762aa633c839c01a5b508` (the user's private
  copy of the second book). Read it in place. Never copy it, never commit it, and write none of its page
  text into a tracked file beyond single-line examples.
- `/Users/nambob/Projects/portfolio/03-book-study-assistant/eval/golden-atbs.jsonl`, `/Users/nambob/Projects/portfolio/03-book-study-assistant/eval/golden-atbs-pages.json`; `eval/golden.jsonl` here. Frozen.
- Copy `/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models` into this worktree's ignored `data/models` for the retrieval measure.

## Constraints

- Offline, no model call. No new runtime dependency.
- Books already in a library keep their stored text until the user reprocesses them. Add no migration.
  State in `README.md` that reprocessing a book is needed to get the new text and that it costs model
  calls again.
- All existing tests pass, including the property tests in this branch. Add tests with synthetic PDFs
  that reproduce the failure (monospaced indented lines, callout glyphs, a code block split across a
  page) and pass after the fix.

## Acceptance

| # | Evidence |
|---|---|
| H1 | Diagnosis: what in the PDF causes the loss, shown on two or three named pages |
| H2 | The targets table filled with measured values, before and after, from the unchanged script |
| H3 | Ten pages per book inspected by eye after the change, described in words |
| H4 | Full backend suite passes; new tests listed |
| H5 | What was not measured |
