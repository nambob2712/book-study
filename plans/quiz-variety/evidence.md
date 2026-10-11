# Quiz variety: implementation evidence

Status: **COMPLETE_WITH_CONCERNS** · 2026-10-11 · Local worktree, uncommitted

The generation path now gives later levels the kept questions and cited passages. A verified citation whose chapter-document character interval intersects a kept citation gets one retry with the conflict named; a repeated intersection drops that level. Separate passages on the same physical page remain valid. The estimate includes five possible Sonnet generation attempts and three logical Haiku support checks. The batch spend reservation covers those attempts, support JSON repair and provider retries before any generation call. The existing question schema, grading, model IDs and stored generation format are unchanged.

## Acceptance evidence

| Gate | Result |
|---|---|
| V1 | Fake-provider tests in `backend/tests/test_quiz.py` verify prior questions/passages in later prompts, one overlap retry with the conflicting passage named, a second overlap counted as one dropped level, and three distinct passages on the same page kept without retry. The runtime guard compares verified half-open character ranges, not page numbers. |
| V2 | Tests check five possible generation calls in the estimate, admission failure before the first paid candidate when the cap covers only three calls or an unescaped support prompt, and seven ledger rows for a mocked Anthropic run with one retry: four generation attempts plus three support checks. No real API call was made. |
| V3 | `python3 scripts/quiz_overlap_report.py eval/quiz-grading-questions.jsonl` reports **15 questions, 6 chapters, 13 within-chapter pairs, 4 potential passage-overlap pairs, 6 same-page pairs**. The three named pairs are chapter 3 recall/explain (page 44, 163 shared characters), chapter 11 explain/apply (page 130, 354), and chapter 16 recall/explain (page 178, 205). It also finds chapter 18 explain/apply (page 198, 266). The export has no raw citation offsets, so this report uses a same-page, normalized common-text run of at least 40 characters as a **proxy**; it does not prove exact source interval overlap. |
| V4 | `FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` → **166 passed, 56 deprecation warnings** (8.87 s). |
| V5 | Exact main-checkout commands and a planning cost range are below. The real after-run comparison remains for Claude, per the plan's no-real-call boundary. |

The old call-sequence test was updated as follows:

| Existing test edit | Old assertion/condition | New assertion/condition |
|---|---|---|
| Chapter-source fixture | `source.document["source"]["data"] == SOURCE`, a one-passage chapter. | `== CHAPTER_TEXT`, three separate passages on one page. The fake cited replies now use the corresponding level's verified character range. |
| Generation budget preflight | Mock `count_tokens` for the three level calls; a tiny cap must raise `SpendCapExceeded` before `complete_cited` and leave the ledger empty. | The cap must reject the bound for five possible generation attempts plus three support checks before `complete_cited`, with no ledger rows. The generation path no longer counts tokens after paid work begins. |

Other existing assertions were retained. New tests cover the overlap path, budget bounds, mocked ledger and offline export report.

## Other checks and limits

- `npm --prefix frontend run typecheck` and `npm --prefix frontend run build` passed. Vite reported its existing large-chunk warning. `git diff --check` passed.
- The frontend's cost text now describes retries and support checks. Dropped and empty states no longer claim every discarded question lacked source support; overlap can also cause a drop.
- `FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models npm --prefix frontend run test:e2e` was attempted after confirming ports 8766/8767 were free. **Eight tests failed at Playwright browser launch and one was skipped**: installed Google Chrome exited with `SIGABRT`, followed by Playwright `kill EPERM`. A separate cached Chromium headless-shell launch also crashed. Computer-use fallback reported no available browser or native app because its native pipe failed. No browser test reached the quiz flow; visual and end-to-end acceptance are unobserved on this host. Ports 8766/8767 were free afterward.
- The private model key is absent from this worktree. Real quiz output, cost, and semantic distinctness are **unmeasured** here. A distinct citation interval does not itself prove that two questions test different ideas; the prompt requests that behavior and the real export must be reviewed.
- An independent code review found and resolved budget, report and UI-label issues; no blocking code finding remained after the 166-test run.

## Claude's real comparison in the main checkout

Run from `/Users/nambob/Projects/portfolio/03-book-study-assistant`, with its existing private Anthropic configuration and isolated evaluation database. The new manifest path prevents the script from treating the previous six recorded generation IDs as already completed. If interrupted, rerun the same command to resume its recorded chapters. Keep the old export for the before comparison.

```sh
DATA_DIR=./data/real-verification MAX_SPEND_USD=17.60 PYTHONPATH=backend .venv/bin/python scripts/regenerate_eval_quiz.py --output data/real-verification/eval-runs/quiz-variety-20261011-generations.json
PYTHONPATH=backend .venv/bin/python scripts/export_quiz_questions.py --manifest data/real-verification/eval-runs/quiz-variety-20261011-generations.json --output data/real-verification/eval-runs/quiz-variety-20261011-questions.jsonl
python3 scripts/quiz_overlap_report.py eval/quiz-grading-questions.jsonl
python3 scripts/quiz_overlap_report.py data/real-verification/eval-runs/quiz-variety-20261011-questions.jsonl
```

The prior six-chapter run spent **USD 0.442528** in the isolated ledger for 18 requested levels. A practical planning range for this run is **about USD 0.45–1.20**, allowing up to 12 additional generation attempts and longer prompts; this is an estimate, not a measured or guaranteed bound. The configured cumulative `MAX_SPEND_USD=17.60` guard and the per-generation reservation control admission. Compare the reported pair counts and inspect cited passages before treating a lower overlap count as improved question variety. Do not infer grading accuracy from this run.
