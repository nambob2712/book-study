# Handoff: eval-breadth

Status: COMPLETE_WITH_CONCERNS · Stages 1–3 complete, v2 blind audit pending · From: Claude (spec, golden sets, judge prompts) · To: Codex (implementation and runs) · 2026-10-11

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

## Result (Stage 2, 2026-10-11)

- **Completed V2–V7:** `scripts/evaluate.py` accepts both 16-question ATBS sets, checks the frozen files and private PDF hash, uses the 453 selected physical pages, and keeps the original sets working. Six final real Haiku `select` runs total **92 questions**. Every final answer stores its text and provider-attached citation statement, passage, pages and mapping. Sonnet judged **542/542** captured pairs with the frozen prompt; each run reports all three support shares for all and book-scope pairs, with judge cost. The 40-pair blind sample and separate key are ready for Claude. See [evidence.md](evidence.md) for the paired book table and full gates.
- **Code and tests:** changed `scripts/evaluate.py`, `backend/app/provider_anthropic.py`, `backend/app/provider_requests.py`, `backend/app/provider_core.py`, `backend/tests/test_evaluate.py`, `backend/tests/test_providers.py`; added `scripts/eval_support.py`, `backend/tests/test_eval_support.py`, `scripts/regenerate_eval_quiz.py`, `scripts/export_quiz_questions.py`, and `backend/tests/test_export_quiz_questions.py`. New/resumed judge calls use a persisted run-specific ledger task so an interrupted run can reconcile its own charges without including later runs for the same book; the completed historical calls retain their recorded costs. App chat storage and answering behavior are unchanged.
- **Real quiz and export:** six current-code Think Python generations yielded **15 kept, 3 dropped**; their IDs, cost and counts are in the isolated ignored `data/real-verification/eval-runs/v9-quiz-generations.json`. The 15 kept questions were exported to `eval/quiz-grading-questions.jsonl` with stable IDs, source passages and pages. The grading benchmark was **not** run, as the plan reserves real cases and that run for Claude.
- **Records:** created `plans/eval-breadth/evidence.md`, `support-audit-pairs.jsonl`, `support-audit-key.jsonl`; updated the dated `[Đo]` note in `README.md`, decisions in `plans/book-study-mvp/decisions.md`, and this plan/handoff status. No frozen golden/prompt file, private PDF, live `data/app.db`, `.env`, frontend file, port 8765 or `~/Applications` was edited. No commit or push.
- **Commands and results:** fake ATBS EN/VI evaluator runs both produced 16 cases at zero spend. Six real runs used `DATA_DIR=./data/real-verification MAX_SPEND_USD=17.60 BOOK_BRANCH_MODE=select PYTHONPATH=backend .venv/bin/python scripts/evaluate.py --real-model claude-haiku-5-5 --judge --set <set> --output data/real-verification/eval-runs/v9-<set>.json`. `scripts/regenerate_eval_quiz.py` and `scripts/export_quiz_questions.py` produced six generations and 15 export rows. Final `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` → **158 passed**; frontend typecheck/build, script compilation and `git diff --check` passed. E2E was not required because frontend files did not change.
- **Spend:** isolated ledger **978 calls / USD 2.615595940 → 1,940 calls / USD 4.768061340**: **USD 2.152465400 new**, below the USD 15 task guard. This includes USD 0.071184300 ATBS ingest, USD 0.442528000 quiz regeneration, six final answer/judge runs and USD 0.247695100 for an excluded preliminary EN run whose citation-statement capture was corrected before the final EN run. The estimated ATBS ingest cost was USD 0.0876886. See the stepwise ledger in evidence.
- **Open limits:** strict page precision measures overlap with a short golden key; support shares are LLM judgments pending human audit; different books' question sets do not form a controlled causal comparison. ATBS had three `fallback_retrieved` cases and no `fallback_whole`; their case IDs and per-question costs are in evidence. Current quiz kept/dropped counts do not establish grading accuracy.
- **Claude next:** write and freeze `eval/quiz-grading-cases.jsonl` and `eval/quiz-grading-cases.sha256`; run the real grading benchmark on those cases under the same isolated spend guard; manually audit the 40 blind pairs before opening the verdict key; independently review this Stage 2 implementation in `plans/eval-breadth/review-claude.md`. This follow-up is outside the authorized Stage 2 run.

## Stage 3 (added 2026-10-11 19:10)

Claude's review is in [review-claude.md](review-claude.md). Its last section, "Stage 3 for Codex", is
the whole task. Write a "Stage 3 result" section here when done.

## Stage 3 result (2026-10-11)

- **Completed:** Rejudged the six saved `v9-` answer files with `claude-sonnet-5-5` and frozen v2 prompt SHA-256 `8a192f0ea0a607ac1a28e86c0368321cb822c99412ea104342d0f5fd6a247868`; **zero new answer calls**. All 542 original citations were located in saved answers. Because 96 stored citation blocks span multiple sentences, each passage was associated with every overlapping answer sentence: **624 sentence units, 650 citation–sentence associations**. Each v9 file now keeps v1 fields and adds per-sentence v2 records, all/book v2 shares, prompt/model provenance and run-specific judge cost. Pre-run digests verified v1 content unchanged.
- **LLM-judged result:** Across six runs, **574 supported / 48 partly / 2 unsupported** sentence units. The per-run v1 and v2 all/book percentages are side by side in [evidence.md](evidence.md). A new fixed-seed [40-sentence blind sample](support-audit-pairs-v2.jsonl) and separate [verdict key](support-audit-key-v2.jsonl) contain 19 supported, 19 partly and both unsupported labels. Claude's earlier v1 audit agreed with the judge on 19/40 pairs and found 4 genuine incomplete-support cases among 24 sampled negative labels; v1 shares should not be quoted as accuracy.
- **Files:** added `scripts/eval_support_v2.py`, `backend/tests/test_eval_support_v2.py`, `support-audit-pairs-v2.jsonl`, `support-audit-key-v2.jsonl`; updated `backend/app/provider_core.py` with the v2 Anthropic JSON schema, [evidence.md](evidence.md), [plan.md](plan.md), this handoff and `README.md`. The first EN invocation stopped before an API request because the new task lacked that schema; the schema was added and reviewed, then the saved EN file resumed. No frozen prompt, golden set, answer path, frontend file, private PDF, `.env`, live `data/app.db`, app launcher or port 8765 was changed.
- **Commands and checks:** Sequentially ran `DATA_DIR=./data/real-verification MAX_SPEND_USD=17.60 PYTHONPATH=backend .venv/bin/python scripts/eval_support_v2.py --result <set>` for `en`, `vi`, `book-extra-en`, `book-extra-vi`, `atbs-en`, `atbs-vi`, checking the ledger before and after each. `PYTHONPATH=backend .venv/bin/python scripts/eval_support_v2.py --audit` created the blind sample. Full backend suite → **169 passed**; frontend typecheck/build, focused provider/support tests, `py_compile`, v2 prompt hash and `git diff --check` passed. No frontend changes required an E2E rerun. Independent code review found no remaining blocker after corrections to sentence-span coverage, provenance, JSON-repair accounting and schema registration.
- **Spend:** Isolated ledger **1,985 calls / USD 4.774654340 → 2,609 calls / USD 6.075860340**: **USD 1.301206 new in Stage 3**. All 624 new calls were v2 judge tasks. From the task's original USD 2.615595940 ledger, total new spend including Stage 2 and Claude's grading check is **USD 3.460264400**, under the USD 15 guard and USD 17.60 absolute cap. Ledger checkpoints and each run's cost are in evidence. No commit or push.
- **Open limits and Claude next:** v2 labels are still LLM judgments. The saved result identifies text-block spans rather than exact citation-event positions inside a block, and three v2 units contain multiline code or a heading and bullet. Claude should label the 40 v2 sample sentences blindly before opening the key, compare labels, and decide whether the revised metric is usable. A new accuracy claim or model/answering change requires evidence beyond this Stage 3 run.
