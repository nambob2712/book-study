# Handoff: parser-compare

Status: COMPLETE · From: Claude · To: Codex · 2026-10-11

Objective: answer the question in [plan.md](plan.md) and prove P1–P4.

## Working conditions

- This directory is a git worktree on its own branch, created from commit `eb68674`. Other Codex sessions
  are working at the same time in the main checkout and in sibling worktrees. Stay inside this worktree.
  Read the main checkout only at the read-only paths named in this file. Never write there.
- There is no `backend/.env` here, so no real model call is possible. Do not create one.
- Ports 8766 and 8767 (browser tests) are shared by every session on this machine. Before a browser run,
  check that both are free; if not, wait and retry for up to ten minutes. Never stop a process you did
  not start.
- Do not commit or push. Claude reviews, commits on this branch and merges.
- Do not put plan labels in code, comments, test names or file names. Follow `CLAUDE.md`.
- Final status in `handoff.md`: `COMPLETE`, `COMPLETE_WITH_CONCERNS` or `BLOCKED`, with a "Result" section
  (files changed, commands and measured results, open risks). Evidence goes in `evidence.md` next to it.

## Environment in this worktree

- The private `.venv` uses Python 3.12 and the pinned experiment requirements in [`scripts/experiments/README.md`](../../scripts/experiments/README.md). The main checkout's `.venv` was not used or modified.
- Ignored `data/parser-compare/` contains parser output, metric JSON, local model artifacts, and page previews. Ignored `data/models/` is a copy of the existing local BGE cache.
- Docling layout/table models were prefetched to `data/parser-compare/docling-models/` (684,940 KiB measured). Conversion uses those local artifacts.

## Result

The experiment is complete against P1–P4 in [evidence.md](evidence.md). The scripts and pinned setup are in [`scripts/experiments/`](../../scripts/experiments/). No app parser, default, `pyproject.toml`, schema, golden set, or private PDF was changed. Nothing was committed or pushed.

### Files changed

- `plans/parser-compare/plan.md`: completion status and evidence link.
- `plans/parser-compare/evidence.md`: methods, all six metrics for four book/parser pairs, twenty inspected pages, recommendation, size, validation, and unmeasured items.
- `plans/parser-compare/handoff.md`: this final result.
- `scripts/experiments/parser_compare.py`: offline extraction, measurements, and first-100-page benchmark.
- `scripts/experiments/requirements.txt`: pinned experiment environment.
- `scripts/experiments/README.md`: clean setup and one command per measure.
- `scripts/experiments/test_parser_compare.py`: focused page, code, quote, sample, and offline-guard checks.

### Commands and measured result

Run the exact setup, four extraction commands, six `measure` commands, and four `benchmark-100` commands in [`scripts/experiments/README.md`](../../scripts/experiments/README.md). A fresh Python 3.12 environment installed all 125 packages, passed `uv pip check`, and reproduced the four `measure structure` rows. The working environment passed 5/5 focused tests and 117/117 backend tests. All 32 expected ignored extraction/metric artifacts load as valid JSON or gzip JSON, with the correct 244/505 physical page counts.

Docling versus App: Think coverage 95.79% versus 94.87%, code standalone 10/380 versus 373/380, retrieval 17/19 versus 18/19, quote proxy 121/200 versus 137/200, full-book time 193.461 versus 15.382 seconds. ATBS coverage 95.01% versus 96.49%, code standalone 17/341 versus 117/341, retrieval 13/15 for both, quote proxy 119/200 versus 139/200, full-book time 378.991 versus 35.297 seconds. Docling added about 1.76 GiB of installed packages and local layout/table models on this Mac. The evidence recommends **rejecting Docling as an optional parser for this app now**; its occasional table gains do not offset code-line and physical-page fidelity losses or the measured resource cost.

### Open risks and limits

- Quote matching is a text-layer proxy; browser highlight rectangles were not tested.
- Code and page-assignment counters are heuristic. One ATBS page-40/41 assignment error was confirmed by inspecting source and parser output, and ten pages per book were reviewed by eye.
- No answer model, API cost, OCR/scanned PDF, other books, languages, or parser configurations were measured.
- Extraction and retrieval used local assets, Hugging Face offline flags, and a Python socket/DNS guard. The guard is not an OS-level proof against native network use.
- Think retrieval intentionally uses fixed physical pages 23–232 for both parsers; its scores are not directly comparable to the app's earlier auto-selected-page evaluation.
