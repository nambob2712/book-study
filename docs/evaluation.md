# Evaluation

This document summarizes the measured English-language evaluations run against real provider APIs, along with their exact datasets, methods, and limitations. Offline test suites use `FakeProvider` and are reported separately from paid API runs.

## Frozen English datasets

All evaluation question files are SHA-256 verified by `scripts/evaluate.py` before opening a book or calling any model:

| Dataset | Book | Questions | SHA-256 |
|---|---|---:|---|
| `eval/golden.jsonl` | *Think Python, 2nd Edition* (244 pp., physical pp. 23–232) | 20 (13 chapter/selection, 6 answerable book, 1 unsupported) | `3620b5cd75de8b9a75f471ed509d5542c5fcab132186a1cf0f201f5af4bd41d1` |
| `eval/golden-book-extra.jsonl` | *Think Python, 2nd Edition* | 10 (all answerable book-scope) | `526ab5d58a99de099543db85549115cfb00a287c502cbd8b358128ec7f79e26a` |
| `eval/golden-atbs.jsonl` | *Automate the Boring Stuff with Python, 1e* (505 pp., 453 selected pp. 25–492) | 16 (9 chapter, 5 answerable book, 1 selection, 1 unsupported) | `c02047cbf3ae11166cac4fc561a91fb605282fcb0ffa600160d498ed7f3bd09b` |

Source book metadata and per-question page anchors are documented in [eval/source.md](../eval/source.md) and [eval/source-atbs.md](../eval/source-atbs.md). The source PDFs stay in ignored local `data/` and are not committed to this repository.

## 1. Whole-book vs. chapter-selected answering (Think Python 2e)

Measured with real `claude-haiku-5-5` across the pooled 30-question English set (`golden.jsonl` + `golden-book-extra.jsonl`: 29 answerable questions, 16 answerable book-scope questions, 1 unsupported question), compared against an earlier `gpt-6-luna` baseline (2026-10-09 to 2026-10-10):

| Real API run (30 EN questions) | Strict precision (all) | ±1 precision (all) | Strict precision (16 book Q) | ±1 precision (book) | Question hit (all / book) | Router accuracy | Mean cost / Q · book Q (USD) | TTFT p50 retrieved / book (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| GPT-6 Luna EN (baseline) | 42/61 (68.9%) | — | 29/45 (64.4%) | — | 28/29 · 15/16 | 29/30 | $0.001373 · — | 2,669 / 4,918 |
| Haiku 5.5 EN (`whole` + 1h cache) | 98/153 (64.1%) | 122/153 (79.7%) | 83/133 (62.4%) | 104/133 (78.2%) | 27/29 · 15/16 | 30/30 | $0.025370 · $0.044112 | 1,994 / 4,195 |
| Haiku 5.5 EN (`select`, default) | 105/164 (64.0%) | 129/164 (78.7%) | 89/142 (62.7%) | 111/142 (78.2%) | 28/29 · 16/16 | 30/30 | $0.004140 · $0.006638 | 2,409 / 4,021 |

Key observations:
- `BOOK_BRANCH_MODE=select` reduced mean ledger cost per book-scope question by **~85%** ($0.044112 to $0.006638) while keeping pooled strict book precision at **62.7%** (vs. 62.4% `whole`) and reaching **16/16** book question hit.
- Zero `cited_text` mismatches, zero rejected citation locations, and zero `max_tokens` truncations occurred across all Haiku EN runs.
- `whole` achieved ~93.5% book-follow-up cache-read share; `select` omits the 1-hour cache because selected chapter combinations rarely repeat.
- TTFT measures answer-stream startup only and excludes chapter-selection and token-counting round trips.

## 2. Two-book breadth and sentence-level citation support

Measured with real `claude-haiku-5-5` in `BOOK_BRANCH_MODE=select` across both books (2026-10-11), followed by sentence-level citation-support judging with `claude-sonnet-5-5` (`eval/prompts/citation-support-judge-v2.txt`, SHA-256 `8a192f0ea0a607ac1a28e86c0368321cb822c99412ea104342d0f5fd6a247868`):

| Book / English set | Questions | Retrieval@5 | Router | Strict all / book | ±1 all / book | Question hit (all / book) | Mean cost / Q · book Q (USD) |
|---|---:|---:|---:|---:|---:|---:|---:|
| *Think Python 2e* (`en`) | 20 | 95.0% | 100% | 47.0% / 40.0% | 66.3% / 56.7% | 100% / 100% | $0.002918 · $0.006643 |
| *Think Python 2e* (`book-extra-en`) | 10 | 100% | 100% | 74.4% / 74.4% | 86.0% / 86.0% | 100% / 100% | $0.006523 · $0.006523 |
| *Automate the Boring Stuff* (`atbs-en`) | 16 | 87.5% | 100% | 46.7% / 37.0% | 77.8% / 70.4% | 93.3% / 80.0% | $0.003313 · $0.007374 |

Sentence-level support verdicts (`supported / partly / unsupported`, **LLM-judged**, not human ground truth):

| Book / English set | Judged sentences (all) | All S / P / U | Judged sentences (book scope) | Book S / P / U |
|---|---:|---:|---:|---:|
| *Think Python 2e* (`en`) | 119 | 90.8% / 8.4% / 0.8% | 60 | 86.7% / 13.3% / 0.0% |
| *Think Python 2e* (`book-extra-en`) | 98 | 90.8% / 8.2% / 1.0% | 98 | 90.8% / 8.2% / 1.0% |
| *Automate the Boring Stuff* (`atbs-en`) | 90 | 98.9% / 1.1% / 0.0% | 35 | 100.0% / 0.0% / 0.0% |

Notes on the support judge and audit:
- On *Automate the Boring Stuff*, two questions triggered `fallback_retrieved` because the selected chapters exceeded the 98K prompt cap; none triggered `fallback_whole`.
- A blind 40-sentence single-rater audit (sampled across all six original evaluation runs) agreed with the v2 judge on **27/40** sentences: all 19 sampled `supported` and both `unsupported` labels agreed; among 19 `partly` labels, 12 were actually fully supported (penalized for framing phrases like "Chapter 19…"), 6 added a minor uncited detail, and 1 cited an adjacent passage. Rough stratified estimate: ~3% of cited sentences contain a minor unsupported detail and <1% cite the wrong passage.

## 3. Chapter comprehension checks (cost and filtering)

- **Prompt caching cost measurement (2026-10-12):** Regenerating comprehension checks across six chapters of *Think Python 2e* with real `claude-sonnet-5-5` (generation) + `claude-haiku-5-5` (passage-support filter) cost **$0.2336** with 5-minute chapter document caching vs. **$0.4444** uncached (**47% reduction**). Pre-generation typical estimates totaled $0.3184 (~1.4× actual cost).
- **Retention:** Across two English regeneration runs of three *Think Python 2e* chapters (chapters 7, 16, 18), 7/9 questions passed citation and support filtering (chapter 7 kept 1/3, chapter 16 kept 3/3, chapter 18 kept 3/3).
- **Grading sanity check:** On 45 clear-cut sample answers across 15 exported *Think Python* questions (including 21 English cases retained in `eval/quiz-grading-cases.jsonl`), `claude-haiku-5-5` matched expected labels on 44/45 exact and 45/45 within one step. Because the cases cover a single book and were written to be unambiguous, this is a sanity check rather than a general grading benchmark.

## Scope and limitations

- Golden sets are small (10–20 questions each) and were authored during development without independent human review.
- Strict page precision checks exact overlap against short golden page keys and can undercount valid citations to other relevant pages (e.g., *Think Python* extra case `B06`).
- `whole` and `select` comparisons ran sequentially on different dates rather than as a simultaneous randomized A/B test; cache warmth and run order affect observed costs.
- Matching `cited_text` and physical page coordinates proves a quote comes verbatim from selected PDF pages; it does not guarantee every prose claim in a response is fully entailed.
- No large-scale (1,000+ page) real-model latency or cost benchmark has been run.
