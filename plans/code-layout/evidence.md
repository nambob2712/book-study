# Code layout repair: evidence

Status: COMPLETE_WITH_CONCERNS · 2026-10-11. The frozen parser targets in [plan.md](plan.md) pass. Browser interaction could not be run in this macOS sandbox; the independent Claude Code handoff review remains separate.

## Scope and frozen inputs

This work changes page Markdown construction for confidently matched fixed-pitch code lines. It does not change `scripts/experiments/parser_compare.py` (SHA-256 `76486612b1fdbc2259f8f17bfb7d8125327f5d8b8efe470decff7c589121c525`), the sampled pages, the golden questions, or the user's PDFs. The script checks source hashes: Think Python `9d923cacf1b07e88a6314395a5afafae1aa01cd1aa0ce16b1851d38b18542487`; Automate the Boring Stuff (ATBS) `cca4ea15f6acc395b297fa4123396a2b1c082bddba1762aa633c839c01a5b508`. The ATBS golden questions and page selection retain the hashes frozen in [parser comparison evidence](../parser-compare/evidence.md).

The PDFs were read in place from the main checkout. Extracted pages, metric JSON and rendered previews are ignored local files under `data/code-layout/` (before and visual samples) and `data/parser-compare/` (after). No private PDF or extracted book text was added to Git. The runs used the script's offline socket guard and copied local embedding model; no answer or ingest model API call was made.

## H1 — Cause on named physical pages

- **ATBS 27:** `TheSansMonoCondensed-Pla` contains code with leading spaces; 8 of its 11 monospaced spans begin with a space. Sixteen `Wingdings2` spans decode as `u v w x y z { |` twice. In the rendered PDF these are numbered callouts beside code, while Markdown can treat the decoded characters as source text or join them to code. The repair excludes a callout only when the adjacent line matches exactly after that single glyph and separator.
- **ATBS 82:** The visible `while` / early-exit example has nested lines at different x coordinates in `TheSansMonoCondensed-Pla`; Markdown had flattened their leading indentation. The repair uses positioned monospaced spans and text-layer indentation to restore matched lines.
- **ATBS 457:** Plain, italic and bold `TheSansMonoCondensed` spans appear in the form-filler script. Markdown emphasis and line wrapping obscure some individual code lines. Matching removes only Markdown emphasis that is not part of the PDF source, then replaces unambiguous lines with source punctuation and spacing.

The parser leaves a repeated or otherwise ambiguous match unchanged. It does not globally strip prose formatting or every Wingdings character.

## H2 — Unchanged measurement script, before and after

The same full PDF and fixed 40 eligible code pages per book were used. Coverage and parse time are full-book measurements; quote match uses 200 sampled sentences; retrieval is offline hit@5 on answerable golden questions. The before artifacts were captured from the unchanged parser before editing; the after artifacts were generated from the new parser.

| Book and measure | Before | After | Plan floor or ceiling |
|---|---:|---:|---:|
| Think code lines standalone | 373/380 | **373/380** | ≥373/380 |
| Think indented lines kept | 124/125 | **124/125** | ≥124/125 |
| Think word coverage | 94.87% | **94.87%** | ≥94.37% |
| Think quote match | 137/200 = 68.5% | **137/200 = 68.5%** | ≥66.5% |
| Think retrieval hit@5 | 18/19 | **18/19** | ≥18/19 |
| Think full parse | 14.492 s | **10.972 s** | ≤30.8 s |
| ATBS code lines standalone | 117/341 | **307/341** | ≥290/341 |
| ATBS indented lines kept | 0/285 | **240/285** | ≥240/285 |
| ATBS word coverage | 96.49% | **96.35%** | ≥95.99% |
| ATBS quote match | 139/200 = 69.5% | **139/200 = 69.5%** | ≥67.5% |
| ATBS retrieval hit@5 | 13/15 | **13/15** | ≥13/15 |
| ATBS full parse | 24.150 s | **31.649 s** | ≤70.6 s |

The code classifier's other ATBS counts changed from 43 merged/broken and 181 missing/rewritten to **8 and 26**. Think remains 0 and 7. ATBS coverage lost 217 matched words out of 149,159 reference words (0.14 percentage points). The foreign-page proxy flagged 6 ATBS pages before and 12 after; this is a detector flag, not confirmed page misassignment. Think page Markdown is byte-identical before and after on all 244 pages. Retrieval used the same 210 selected Think pages/210 chunks and 453 selected ATBS pages/424 chunks.

To reproduce the offline app rows, use `.venv/bin/python scripts/experiments/parser_compare.py extract --book think --parser app` and the same command with `--book atbs`; then run `measure coverage`, `code`, `quotes`, `retrieval` and `cost` with `--book think --parser app` and `--book atbs --parser app`. The script writes JSON under ignored `data/parser-compare/<book>/app-*.json`. The baseline copies are under ignored `data/code-layout/before/<book>/`.

## H3 — Visual check of ten physical pages per book

Each listed PDF page was rendered locally and inspected against its final page Markdown. The descriptions are page observations, not a whole-book visual score. Think's Markdown is unchanged on every listed page.

| Book, physical page | Observation after change |
|---|---|
| Think 26 | Chapter text and introductory code retain the prior line order. |
| Think 34 | String examples and surrounding bullets remain separate. |
| Think 81 | Debugging prose and indented Python remain in their prior positions. |
| Think 117 | Object/value examples retain their existing code lines. |
| Think 130 | Dictionary chapter page and its diagram-like content have no new layout change. |
| Think 172 | Class example lines remain separate; the diagram is still represented by the prior parser. |
| Think 178 | Function code next to the time-object material keeps its prior indentation. |
| Think 218 | Appendix debugging examples preserve their previous order and spacing. |
| Think 224 | The runtime table retains its existing Markdown representation. |
| Think 230 | The multi-line method examples remain separate and indented. |
| ATBS 27 | Code lines next to numbered callouts are separated more clearly; some callout punctuation still remains. |
| ATBS 51 | Text/number examples gain separately placed fixed-pitch lines. |
| ATBS 63 | The short Alice-condition example is unchanged because no safe replacement was found. |
| ATBS 82 | Nested early-exit code now follows the visible x-position hierarchy. |
| ATBS 99 | Guessing-game comments and statements are more consistently separated and indented. |
| ATBS 144 | Inventory-script lines are separated; surrounding practice-project prose stays in place. |
| ATBS 185 | The regex example is unchanged under the conservative match rule. |
| ATBS 273 | One web-search-script line is restored; the rest of the page retains its prior layout. |
| ATBS 397 | The interactive mail example has separate fixed-pitch lines. |
| ATBS 457 | The form-filler script regains several separate code lines despite mixed font emphasis. |

## H4 — Implementation and verification

`backend/app/pdf_ingest.py` matches positioned code spans to Markdown only when punctuation, case, quoted whitespace and occurrence order are defensible. Synthetic PDF tests cover nested indentation, callouts, a block across pages, Markdown emphasis, literals, duplicate lines, comments and running-matter cleanup. The parser comparison script and frozen inputs were not edited.

Existing library books keep their stored text and index until the user explicitly selects **Cài đặt → Xử lý lại sách đang mở**, reviews the estimate and confirms. Reprocess now accepts the current model, rereads the stored PDF, preserves selected pages, and swaps pages, chapters, revision and old index invalidation in one SQLite transaction. Index failure leaves no stale chunks available for chat; Resume can rebuild. A per-book lock prevents page-choice edits and reprocess from overwriting one another. `README.md` and the Settings dialog explain the model-call cost and lack of automatic migration. The acceptance path was tested with a fake provider; no existing private library book was reprocessed.

| Check | Result |
|---|---|
| `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` | **216 passed**; 64 dependency/existing API deprecation warnings |
| `.venv/bin/python -m unittest scripts.experiments.test_parser_compare -q` | **5 passed** |
| `npm run build` in `frontend/` | TypeScript and Vite build passed; existing bundle-size warning |
| `UV_CACHE_DIR=/private/tmp/uv-code-layout uv pip check --python .venv/bin/python` | 55 compatible packages |
| Reprocess API tests | Same-model refresh, parse failure without mutation, index failure with blocked chat and successful resume, SQLite write rollback, concurrent page edit |
| Independent in-session code review | Parser collision concerns repaired and covered by synthetic tests; final reprocess transaction review found no remaining concrete defect |
| Browser flow | Playwright test was added, but Chrome and Playwright Chromium both abort before test code starts with macOS `MachPortRendezvousServer` permission denial. The available computer-use inventory had no browser. No UI screenshot or interaction pass is claimed. |

## H5 — Not measured and remaining work

The numerical checks do not prove every Python block is executable, every page line is assigned correctly, or every PDF.js quote highlight works. They do not test scanned PDFs, other books/languages, generated answer accuracy, citation support, real provider cost, or a real existing-library reprocess. The browser flow and final Settings dialog still need a run in a browser-capable environment. A separate Claude Code review can inspect this diff and evidence under the shared handoff contract; no commit, push or release was performed.
