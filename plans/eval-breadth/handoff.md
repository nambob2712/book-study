# Handoff: eval-breadth

Status: NOT_STARTED · From: Claude (spec, golden sets, judge prompt) · To: Codex (implementation and runs) · 2026-10-11

## Objective and non-goals

- Objective: implement [plan.md](plan.md) V1–V7 and prove Q1–Q7.
- Non-goals: changing how the app answers (prompts, retrieval, models, branch mode), OCR, multi-book
  questions, any new learner feature, running the real grading benchmark.

## What Claude prepared

- `eval/golden-atbs.jsonl`, `eval/golden-atbs-vi.jsonl` and their `.sha256` files: 16 questions on the
  second book, frozen. Page evidence and limits are in `eval/source-atbs.md`.
- `eval/golden-atbs-pages.json`: the 453 included physical pages, taken from the user's library entry.
- `eval/prompts/citation-support-judge-v1.txt`: the judge prompt, frozen.
- The v8 review findings behind V1 are in `plans/book-study-mvp/review-claude.md`.

## Facts from inspection

- `scripts/evaluate.py` hard-codes one book (`data/eval-book.pdf`) and four sets in `load_golden`.
- Result files under `data/real-verification/eval-runs/` hold page lists per answer but no answer text
  and no cited passages.
- Isolated ledger before this task: 978 calls, USD 2.615596. Saved quiz generations there: chapter 1
  (vi, 3 kept) and chapter 16 (en, 2 kept, 1 dropped), both from before the support-check and batch
  reservation repairs.
- `quiz_attempts` has `UNIQUE(question_id, stage)`, so the benchmark cannot grade several answers to one
  question through the stored-attempt path.
- *Think Python* chapter indexes in the isolated database: 1 "The way of the program", 3 "Functions",
  7 "Iteration", 11 "Dictionaries", 16 "Classes and functions", 18 "Inheritance".

## Exact next action for Codex

1. Read `CLAUDE.md`, [plan.md](plan.md), this file, `eval/source-atbs.md`, and the "Result" section of
   `plans/upkeep/handoff.md` (the backend modules were split in that task).
2. V1, then V2–V4 with fake-provider tests, then the gates.
3. V5 and V6 real runs under the spend guard in plan §2. Check the ledger before and after each step.
4. V7 records. Set this file's status and add a "Result" section: files changed, commands and results,
   spend, open risks, and what Claude must do next (write and freeze the grading cases, run the
   benchmark, audit the 40 pairs).
5. Do not commit or push. Claude reviews in `plans/eval-breadth/review-claude.md`.

Final status must be one of `COMPLETE`, `COMPLETE_WITH_CONCERNS`, `BLOCKED`.

## Stages (added 2026-10-11 13:45)

Two feature tasks branch from the tree right after stage 1, so stage 1 must be small and land first.

- **Stage 1:** V1 (all three fixes with tests), and from V6 only the shared grading call and
  `scripts/evaluate_quiz_grading.py` with its fake-provider tests. Run the backend tests. Write a
  "Stage 1 result" section here and stop.
- **Stage 2 (a separate session):** everything else: V2–V5, the real quiz regeneration and export in V6,
  and V7.
