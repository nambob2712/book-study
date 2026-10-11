# Handoff: eval-breadth

Status: IN_PROGRESS · Stage 1 complete, Stage 2 pending · From: Claude (spec, golden sets, judge prompt) · To: Codex (implementation and runs) · 2026-10-11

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

## Stage 1 result (2026-10-11)

- **Done:** V1's three fixes. Quiz feedback now ends only at a terminator followed by whitespace or
  end of text, outside backtick spans; why/how markers are accepted anywhere in a follow-up while only
  the first question is kept; a never-seen book cache key estimates as `first` even when uptime is under
  one hour. The app's grading prompt, Haiku model and JSON parsing now live in `grade_quiz_response`,
  which both the app and the offline benchmark call. The app's stored attempt format is unchanged.
- **Files:** changed `backend/app/quiz.py`, `backend/app/provider_core.py`,
  `backend/tests/test_quiz.py`, `backend/tests/test_v6.py`; added
  `scripts/evaluate_quiz_grading.py` and `backend/tests/test_evaluate_quiz_grading.py`;
  updated this handoff and `plan.md` status. No frozen eval file, frontend file, `.env`, private PDF,
  or real app database was changed.
- **Fake-provider verification:**
  `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests/test_quiz.py backend/tests/test_v6.py backend/tests/test_evaluate_quiz_grading.py`
  → **54 passed**. Full backend command from `CLAUDE.md` → **142 passed**, 56 dependency deprecation
  warnings. `git diff --check` passed. Tests cover dotted identifiers and numbers, a backtick span,
  each Vietnamese marker, English why/how, the clock below 3600, grading aggregation, hash refusal,
  and no insert into `quiz_attempts`.
- **Spend:** no real model call. Read-only isolated ledger after Stage 1: **978 calls,
  USD 2.615596**, equal to the starting figure above; **USD 0 new spend**. No commit or push.
- **Benchmark contract for Stage 2:** `eval/quiz-grading-questions.jsonl` rows need string `id`,
  positive integer `chapter_idx`, `level` (recall/explain/apply), `language` (en/vi), `question`,
  `model_answer`, `rubric`, `cited_passage`, and nonempty physical `pages`. Case rows need
  `question_id`, `learner_answer`, `expected_grade` (correct/partly/not_yet), with a sibling
  `eval/quiz-grading-cases.sha256`. The script checks the cases hash and validates references before
  any grading call. It reports the confusion matrix, exact and within-one-step agreement, follow-up
  rate and ledger cost; it never writes quiz attempts. The real command must use the isolated
  `DATA_DIR=./data/real-verification` and the plan's `MAX_SPEND_USD=17.60`, after Claude freezes cases.
- **Pending:** the question export and frozen grading cases do not exist yet, so the script was tested
  with synthetic files and FakeProvider only. Stage 2 owns V2–V5, real quiz regeneration and export,
  and the evidence/README/decisions records. Claude then writes and freezes the grading cases, runs
  that benchmark, audits the 40 citation pairs and reviews the implementation in
  `plans/eval-breadth/review-claude.md`.
