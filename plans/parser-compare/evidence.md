# Parser comparison evidence

Status: COMPLETE · 2026-10-11. All six requested measures were run on both books and both parsers.

## Scope and sources

This is a local, offline comparison of the app's existing `parse_pdf` output with Docling 2.137.0 Markdown export. It does not change the app parser or make a model API call. The entire 244-page *Think Python 2e* PDF and 505-page *Automate the Boring Stuff* (ATBS) PDF were parsed. The private PDFs and all extracted text remain outside Git: source PDFs in the main checkout, outputs under ignored `data/parser-compare/` in this worktree. ATBS source text is not reproduced here. The ATBS path in [plan.md](plan.md) was corrected to include the `.pdf` suffix present on disk; the script uses that verified file.

Frozen inputs checked by the script:

| Input | SHA-256 |
|---|---|
| Think PDF | `9d923cacf1b07e88a6314395a5afafae1aa01cd1aa0ce16b1851d38b18542487` |
| ATBS PDF | `cca4ea15f6acc395b297fa4123396a2b1c082bddba1762aa633c839c01a5b508` |
| Think golden questions | `3620b5cd75de8b9a75f471ed509d5542c5fcab132186a1cf0f201f5af4bd41d1` |
| ATBS golden questions | `c02047cbf3ae11166cac4fc561a91fb605282fcb0ffa600160d498ed7f3bd09b` |
| ATBS included pages | `1e3b721146cb8dfa42f782aac4a68bf959c80044742028211578415099d0eb87` |

Docling ran with OCR disabled, table structure enabled, local layout and TableFormer models, 25-page batches, and physical-page Markdown export. The app row calls the current `parse_pdf` without modifications. The script sets Hugging Face offline flags and blocks Python IP sockets and DNS during extraction and retrieval. Its local FastEmbed call requires cached files. This guard does not prove that native libraries or subprocesses are unable to use the network. No external model endpoint was configured or called.

## Results

Each coverage and structure value below is **measured on the full PDF output**. Code is **sampled on the same 40 physical pages per book**. Quotes are **sampled at 200 sentences per parser and book**. Wall time and RSS are **measured in a fresh extraction process per row**. The foreign-page count is a detector flag, not a confirmed count of page assignment errors.

| Book | Parser | Coverage; pages below 90%; foreign-page flags | Code: standalone / merged or broken / missing or rewritten; indent kept | Structure: heading / table / list lines | Retrieval hit@5 | Quote match | Full-book seconds; sec/100 pages; peak RSS |
|---|---|---|---|---|---|---|---|
| Think | App | 94.87%; 36; 1 | 373 / 0 / 7 of 380; 124/125 | 292 / 10 / 258 | 18/19 (94.74%) | 137/200 (68.5%) | 15.382 s; 6.304 s; 185.5 MB |
| Think | Docling | 95.79%; 21; 6 | 10 / 283 / 87 of 380; 0/125 | 297 / 21 / 430 | 17/19 (89.47%) | 121/200 (60.5%) | 193.461 s; 79.287 s; 2472.8 MB |
| ATBS | App | 96.49%; 39; 6 | 117 / 43 / 181 of 341; 0/285 | 265 / 2 / 631 | 13/15 (86.67%) | 139/200 (69.5%) | 35.297 s; 6.989 s; 108.7 MB |
| ATBS | Docling | 95.01%; 73; 51 | 17 / 313 / 11 of 341; 0/285 | 686 / 64 / 897 | 13/15 (86.67%) | 119/200 (59.5%) | 378.991 s; 75.048 s; 3356.2 MB |

The full-book cost is normalized to 100 pages by dividing wall time by PDF page count; the peak RSS is for the whole process and is **not** divided by page count. The 16 GB Apple Silicon Mac held the runs without a recorded out-of-memory failure. Extraction timings do not include installation or model prefetch.

The following is a second **measured**, literal 100-page benchmark in fresh processes, using original PDF physical pages 1–100. It calls the same parser cores, including 25-page Docling batches, but omits the app's full-book outline and page-selection work. The different document portions and process allocations explain why these times and peak RSS need not match the full-book normalization.

| Book | App: seconds / peak RSS | Docling: seconds / peak RSS | Docling time multiple |
|---|---:|---:|---:|
| Think | 5.381 s / 77.3 MB | 47.989 s / 3069.4 MB | 8.92× |
| ATBS | 8.023 s / 132.0 MB | 53.258 s / 3146.2 MB | 6.64× |

### What each metric means

- **Coverage:** PyMuPDF sorted text layer is the reference. Case-folded, NFKC-normalized word occurrences are matched on the same physical page. A page is below 90% when more than 10% of its reference words are absent. The foreign-page proxy requires at least three eight-word sequences unique to another reference page; repeated wording and altered extraction can cause false negatives or positives.
- **Code:** Pages eligible for sampling have at least three regex-identified Python lines in the reference text layer. Forty evenly spaced eligible pages per book were chosen deterministically and applied to both parsers. The counts classify each reference line as standalone, present only in merged/broken text, or missing/rewritten; indentation is checked only for reference lines with at least two leading spaces. This checks line and indentation survival, not executable correctness. Think had 147 eligible pages and 380 reference lines on the 40 sampled pages. ATBS had 295 eligible pages and 341 reference lines.
- **Structure:** The numbers count Markdown heading lines, table separator rows, and bullet/numbered list lines, not semantic correctness. Figures converted to pseudo-tables can raise a count even when the PDF has no table.
- **Retrieval:** The script uses the app's chapter detection, chunker, SQLite/FTS/vector index and hybrid search with the copied local BGE small model (two ONNX threads); it does not call an answer model. Source page labels and outline come from the same app parse in both rows; only page Markdown is swapped, so this isolates the page-text effect rather than testing a Docling-specific chapter detector. Both parsers use the same selected physical pages for each book: Think 23–232 (210 pages), ATBS the frozen included set (453 pages). Raw hit@5 counts only questions with an expected page: 19 of 20 Think and 15 of 16 ATBS cases. A separate chat-eligible check overfetches up to 80 candidates, filters to valid selected-page spans and explicit `[p.N]` tags, then takes five; its scores equal raw hit@5 in all four rows. Both unsupported questions returned search hits, so neither passed the empty-search check. Think App missed Q19; Docling missed Q09 and Q19. Both ATBS parsers missed A10 and A11. The app's all-case convention, including the unsupported case, gives Think 18/20 versus 17/20 and ATBS 13/16 versus 13/16. `scripts/evaluate.py` uses a different auto-selected Think page set, so its previous scores are not direct baselines for this controlled pair.
- **Quotes:** Seed `20261011` selects 200 output sentences of 40–240 characters with at least eight words for each parser/book. The match searches the text layer of that same physical page after whitespace and Markdown cleanup, including the app's compact-space fallback. Candidate sentence counts were Think App 2188, Think Docling 2344, ATBS App 4176, ATBS Docling 4097. This is a proxy for PDF.js highlight rectangles, not an observed browser highlight.

The fixed Think code sample pages were 26, 34, 41, 44, 51, 57, 63, 68, 73, 76, 81, 86, 89, 95, 99, 105, 109, 114, 117, 121, 126, 130, 133, 140, 148, 151, 161, 165, 171, 175, 180, 185, 189, 197, 200, 205, 209, 212, 221, 230. The fixed ATBS pages were 41, 51, 63, 74, 82, 92, 99, 111, 118, 132, 144, 154, 164, 178, 185, 198, 207, 216, 228, 235, 248, 261, 273, 284, 298, 308, 321, 330, 347, 356, 366, 376, 386, 397, 406, 417, 428, 440, 448, 461.

### Inspection by eye against 20 rendered PDF pages

I rendered each listed physical PDF page locally and compared it with both parser outputs. These are **inspected** observations on ten pages per book, not whole-book rates. Rendered previews are ignored local artifacts at `data/parser-compare/previews/`.

| Think page | Visible PDF content and parser observation |
|---|---|
| 23 | Chapter opening and section heading: both keep the text; Docling uses the same `##` level for chapter and section, while the app has more hierarchy. |
| 34 | Bullets and REPL examples: both preserve four visible list items and identify code regions. |
| 81 | Debugging bullets and indented Python: both keep the bullets; the app retains code line breaks more faithfully. |
| 130 | State diagram: the app turns the figure into two pseudo-tables; Docling leaves an image placeholder and caption, losing diagram labels. |
| 172 | Object diagram and class definition: the app makes a pseudo-table for the diagram but keeps code line breaks; Docling omits diagram contents and joins code lines. |
| 178 | Time object diagram and function: the same figure-versus-code trade-off appears. |
| 195 | Card object diagram: the app creates two pseudo-tables; Docling gives an image placeholder, and neither reproduces the diagram for study. |
| 218 | Appendix subsections and loop code: Docling marks real headings; the app's Markdown heading counter instead sees code comments. Docling joins the Python loop into one line. |
| 224 | Real runtime table: Docling preserves four distinct rows; the app packs row values into `<br>`-separated cells. |
| 230 | Multi-line `BetterMap` methods: the app preserves line breaks and indentation; Docling compresses the code into one line inside a fence. |

| ATBS page | Visible PDF content and parser observation |
|---|---|
| 25 | Introduction cover and opening prose: Docling retains more of the opening line, but both split the printed word “Introduction” incorrectly. |
| 41 | Data-type table and REPL examples: Docling creates a proper Markdown table and heading; the app leaves the table as plain lines. Docling also places this page's opening paragraph on output page 40, confirmed by inspecting both source pages and outputs. |
| 107 | Three list-section headings and interactive examples: Docling identifies headings, while the app leaves them bold; the app keeps REPL lines separate and Docling joins them inside fences. |
| 130 | Dictionary examples and subsection: Docling identifies the subsection, but reorders and joins lines from the interactive examples; the app keeps their sequence more legible. |
| 137 | Tic-tac-toe figure and sample code: neither parser represents the visual board; Docling uses an image placeholder and a heading. |
| 291 | Spreadsheet data table and interactive shell: the app keeps row/cell alignment; Docling shifts some dates and quantities into neighboring cells and joins shell lines. |
| 454 | Function reference list: Docling identifies the two headings but joins adjacent function entries; the app leaves entries on separate lines. |
| 457 | Form-filler script: the app keeps source lines distinct; Docling joins several statements and comments into one fenced line. |
| 489 | Two-column index: the app linearizes entries; Docling emits a wide, repeated table about 4.3 times longer than the app output. |
| 496 | Another two-column index page: Docling emits a repeated table about 10.4 times longer than the app output; both need caution for index reading order. |

## Reproduction and installation size

[`scripts/experiments/README.md`](../../scripts/experiments/README.md) gives the clean Python 3.12 setup, four independent full-book extraction commands, one command for each of the six measures, and four independent first-100-page benchmark commands. [`parser_compare.py`](../../scripts/experiments/parser_compare.py) checks frozen hashes, writes full outputs only under ignored `data/`, and runs all numeric calculations. [`requirements.txt`](../../scripts/experiments/requirements.txt) pins the experiment environment; the app's `pyproject.toml` was not changed.

Measured disk usage with `du -sk` on this Mac: project-only environment `249,548 KiB` (244 MiB), experiment environment with Docling `1,406,756 KiB` (about 1.34 GiB), extra packages `1,157,208 KiB` (about 1.10 GiB), Docling layout/table models `684,940 KiB` (about 669 MiB). The extra package-plus-model footprint is about **1.76 GiB**. The copied BGE embedding cache is `65,640 KiB` (about 64 MiB) and is common to both parsers, so it is not counted as Docling overhead. Virtual environment size is filesystem usage on this machine, not a cross-platform package-size promise.

The separate uv download cache was `1,495,180 KiB` in this run; it is a reusable setup cache, not an installed runtime requirement, and is excluded from the package-plus-model number. The 100-page processes loaded local model artifacts without a network setup step.

Verification on this worktree:

| Check | Result |
|---|---|
| Fresh Python 3.12 environment installed from the documented editable-project plus pinned-requirements command | 125 packages resolved and installed; `uv pip check` found all compatible. The `measure structure` command reproduced all four results shown above. That temporary test environment was removed afterward. |
| `python -m unittest scripts/experiments/test_parser_compare.py -v` in both the working and fresh environments | 5/5 passed in each. |
| `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` | 117 passed; only dependency and existing API deprecation warnings. |
| Python compile check for experiment and test scripts | Passed. |
| All four extraction, six measure, and four first-100-page commands | Completed; numeric JSON and complete Markdown outputs are in ignored `data/parser-compare/`. |

## Recommendation: reject Docling for this app's optional parser now

Docling gives real layout wins on some pages: it recognized the Think page 224 runtime table row by row and the ATBS page 41 data-type table that the app flattened. Its higher Markdown heading/table counts also reflect more structural marking, but the ten-page visual samples show false tables for diagrams and damaged cells in the ATBS page 291 spreadsheet table. Those counts alone do not establish a general layout gain.

The measured losses affect this app's core study behavior. On sampled code pages, Docling preserved only 10/380 Think and 17/341 ATBS reference code lines as standalone, compared with 373/380 and 117/341 for the app. Neither parser preserved sampled ATBS leading indentation, so that remains a baseline limitation too. Same-page quote matching fell by 8 and 10 percentage points. Think retrieval fell from 18/19 to 17/19; ATBS stayed 13/15. Docling also flagged more possible foreign-page text (6 versus 1 Think; 51 versus 6 ATBS), with a confirmed ATBS page-41 paragraph assigned to output page 40. These failures matter for physical-page citations and code study even if an occasional table improves.

The full-book ingestion runs were 12.58× slower for Think and 10.74× slower for ATBS (193 versus 15 seconds; 379 versus 35 seconds), with peak process RSS of about 2.5–3.4 GB versus 0.1–0.2 GB. A user would add roughly 1.76 GiB of installed packages and Docling model files to use this parser here. The present evidence does not justify offering it as an opt-in, and it clearly does not justify making it the default. Reconsider only after a bounded parser configuration or postprocessing change demonstrates page-safe code and quote fidelity on the same frozen inputs; that change was not part of this experiment.

## Not measured

- Actual PDF.js/React-PDF highlight rectangles or quote selection in a browser.
- Answer correctness, citation correctness in generated answers, model-token use, or model API cost; no model call was made.
- Scanned PDFs/OCR, other books or languages, and parser versions/configurations beyond those stated here.
- Semantic validity of every Markdown heading, table cell, list item, or executable code block across either full book; only ten pages per book were inspected by eye.
- Cold package download and installation time, battery/power use, and throughput under concurrent ingestion.
