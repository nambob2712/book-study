# Book Study

Book Study is a local-first workspace for studying English text-layer PDF books alongside page-bounded AI assistance. Before any model sees a book, you choose the exact physical PDF pages to include; excluded pages never enter search indexes, prompts, or citations. Every book keeps one persistent chat history, click-to-highlight verbatim PDF citations, chapter study maps, personal notes, retrieval practice, and a hard pre-call API spend limit (`MAX_SPEND_USD`).

![Book Study walkthrough: library, PDF reader with verbatim citation highlights, notes, study map, and graded comprehension check](docs/assets/demo.gif)

*Demo shown with [Think Python, 2nd Edition](https://greenteapress.com/wp/think-python-2e/) by Allen B. Downey (Green Tea Press, [CC BY-NC 3.0](https://creativecommons.org/licenses/by-nc/3.0/)).*

## Quick Start

Requires Python (managed via [`uv`](https://docs.astral.sh/uv/)), Node.js 22+, and Git. No Docker required.

```sh
# 1. Create private backend/.env (chmod 600), Python .venv, and frontend packages
scripts/setup.sh

# 2. Add ANTHROPIC_API_KEY (recommended default) or OPENAI_API_KEY to backend/.env

# 3. Start the local server at http://127.0.0.1:8765
scripts/start.sh
```

The server binds to `127.0.0.1` only and rejects non-loopback `Host` headers.

### macOS Desktop App (Optional)

Build standalone `Book Study.app` and `Stop Book Study.app` bundles in `~/Applications` (requires Xcode Command Line Tools: `xcode-select --install`):

```sh
scripts/install-mac-apps.sh
```

The app starts the local server automatically, opens the workspace in a native `WKWebView` window with standard macOS shortcuts and zoom persistence, warns before quitting while jobs run, and stops the server on exit.

## Features

- **Page-bounded ingestion:** Review auto-detected front matter and index pages before processing, or edit included pages later. Original PDFs stay local under `data/books/<sha256>.pdf` and deduplicate automatically.
- **Split PDF reader & notes:** Read with fit-page zoom (50%–300%), trackpad pinch-to-zoom, reading mode (`⌘\`), keyboard navigation, and color highlights or notes organized by chapter. Personal notes never become citable book evidence.
- **Grounded chat with verbatim citations:** Routes questions across selection, chapter, and book scope. With Claude's Citations API, clicking a citation chip jumps to the exact 1-based physical PDF page and highlights the verbatim passage in the text layer.
- **Chapter study maps:** Generates resumable book overviews, chapter summaries, key points, and glossaries with explicit cost estimates before paid runs.
- **Retrieval practice:** Includes generated chapter comprehension checks (recall / explain / apply with passage-support filtering), closed-book chapter free recall, deterministic extraction of printed `Practice Questions` / `Review Questions` paired with book answer keys, worked-example deconstruction, and a 3-day local review queue.
- **Spend guard & backups:** Reserves a conservative cost bound against `MAX_SPEND_USD` before each API call, records actual billed usage in SQLite, and supports consistent online backups via `scripts/backup-study-data.py`.

## Architecture

```mermaid
flowchart LR
  UI["React 19 + pdf.js UI<br/>(browser or macOS WKWebView)"] --> API["FastAPI server<br/>(127.0.0.1 only)"]
  API --> DB["SQLite WAL (data/app.db)<br/>+ FTS5 + BGE-small-en vectors"]
  API --> PDF["PyMuPDF / pymupdf4llm<br/>(data/books/&lt;sha256&gt;.pdf)"]
  API --> LLM["Anthropic / OpenAI APIs<br/>(budget guard + ledger)"]
```

- **Backend (`backend/app/`):** FastAPI routes, PyMuPDF + `pymupdf4llm` ingestion with fixed-pitch code layout restoration, SQLite WAL persistence with tracked migrations, hybrid FTS5 + `fastembed` (`BAAI/bge-small-en-v1.5`) RRF retrieval, two-branch chat routing, citation repair, and unified Anthropic/OpenAI/fake adapters.
- **Frontend (`frontend/src/`):** React 19, TypeScript, Vite, `react-pdf`, Radix UI primitives, Tailwind CSS v4, and self-hosted local assets.

See [docs/architecture.md](docs/architecture.md) for module details, backup/restore steps, and invariants, and [docs/decisions.md](docs/decisions.md) for key design trade-offs.

## Measured Results

All numbers below come from real API runs on frozen, SHA-256-verified English question sets (`eval/`). Offline unit and browser tests use `FakeProvider` and are never mixed into these figures. Full tables, audit notes, and checksums are in [docs/evaluation.md](docs/evaluation.md).

| Evaluation (real API, English) | Scope | Result | Cost / Note |
|---|---|---|---|
| Chapter-selected book answering (`BOOK_BRANCH_MODE=select` vs. `whole`, Claude Haiku 5.5) | *Think Python 2e* (30 Q; 16 book-scope) | 62.7% strict / 78.2% ±1 book precision; 16/16 book hit; 30/30 router | **~85% lower** book-Q cost ($0.0441 → $0.0066/Q); 0 citation mismatches |
| Two-book sentence support (LLM-judged by Sonnet 5.5, v2 prompt) | *Think Python 2e* (30 Q) & *Automate the Boring Stuff* (16 Q) | 90.8%–98.9% `supported`, 0.0%–1.0% `unsupported` | Blind 40-sentence audit agreed on 27/40; est. ~3% minor uncited detail, <1% wrong passage |
| Sequential chapter quiz caching (Sonnet 5.5 + Haiku 5.5 support filter) | 6 chapters of *Think Python 2e* | 7/9 questions retained across 2 EN chapter runs; 44/45 exact on clear-cut grading sanity check | **47% lower** generation spend ($0.4444 → $0.2336) with 5-min chapter cache |

**Evaluation scope and limits:** Golden sets are small (10–20 questions each) and were authored during development without independent human review. Strict page precision undercounts valid citations on other relevant pages. Matching verbatim `cited_text` proves a quote comes from selected PDF pages, not that every prose inference in an answer is fully entailed.

## Privacy & Limitations

- **Local storage:** PDFs, SQLite database (`data/app.db`), embeddings, and `backend/.env` remain on your machine and are Git-ignored.
- **External API calls:** Text from selected pages (and saved user notes on pages inside active chat context) is sent to your configured provider (Anthropic or OpenAI) only when you trigger ingestion, chat, or grading. Review [Anthropic's API data retention policy](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention) and [OpenAI's API data usage policy](https://developers.openai.com/api/docs/guides/your-data) before processing private documents.
- **Known limits:** Requires PDFs with an embedded text layer (no OCR for image-only scans), supports one book per chat, focuses on English study workflows, and has not been benchmarked with real models on 1,000+ page books.

## Development & Verification

```sh
# Backend lint, format, typecheck, and tests
.venv/bin/ruff check backend/app backend/tests scripts
.venv/bin/ruff format --check backend/app backend/tests scripts
.venv/bin/mypy backend/app
PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests

# Frontend lint, typecheck, build, and Playwright E2E (uses local FakeProvider)
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend run test:e2e

# macOS WKWebView smoke check (macOS only)
python3 scripts/webkit-smoke.py
```

## License & Attributions

- **Code:** Released under the [MIT License](LICENSE).
- **Bundled font:** Dancing Script (SIL Open Font License 1.1), see [frontend/third-party-licenses/dancing-script-OFL.txt](frontend/third-party-licenses/dancing-script-OFL.txt).
- **Evaluation books (not included in this repository):**
  - Allen B. Downey, *Think Python: How to Think Like a Computer Scientist*, 2nd Edition (Green Tea Press) — [CC BY-NC 3.0](https://creativecommons.org/licenses/by-nc/3.0/). Referenced in `eval/golden.jsonl`, `eval/golden-book-extra.jsonl`, `eval/quiz-grading-cases.jsonl`, and the demo GIF above.
  - Al Sweigart, *Automate the Boring Stuff with Python*, 1st Edition (No Starch Press, 2015) — text published under [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/). Referenced in `eval/golden-atbs.jsonl`.
