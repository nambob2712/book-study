# Plan: eval-breadth (second book, citation support, quiz grading)

Status: COMPLETE_WITH_CONCERNS · Stages 1–2 complete, independent audit and grading cases pending · 2026-10-11 · Author: Claude (analysis, golden sets, judge prompt) · Implementer: Codex

> Tóm tắt (VI): Mở rộng phép đo, không thêm tính năng. (1) Đo trên cuốn sách thứ hai với bộ câu hỏi do
> Claude soạn. (2) Thêm phép đo "trích dẫn có thật sự chứng minh cho câu trả lời không", vì con số
> 0,6 hiện tại chỉ so với vài trang đáp án, trong khi mỗi câu trả lời trích khoảng 9 trang. (3) Tạo lại
> bài "Kiểm tra mức hiểu" trên mã hiện tại và dựng bộ đo việc chấm bài. (4) Sửa hai lỗi tìm thấy khi
> kiểm định v8.

## 1. Why

- Strict citation-page precision for book-scope answers is 0.59–0.63. Claude's reading of the result
  files: answers cite about 9 pages each while a golden question lists 1–3 expected pages, and the
  Citations API quote check reports 0 text mismatches. So the number measures overlap with a short
  answer key, not whether a citation is wrong. Whether the cited passages support the statements they
  are attached to has never been measured.
- All measurements use one book and Codex-authored questions.
- Quiz grading has two real examples, both from before two later repairs.

## 2. User decisions (do not reopen)

- The user asked for this on 2026-10-11, said not to ask again, and allowed test spend freely.
- Runaway guard chosen by Claude: at most **USD 15 of new spend** in this task. Run real commands with
  `DATA_DIR=./data/real-verification` and `MAX_SPEND_USD=17.60` (the isolated ledger stood at
  USD 2.615596 after 978 calls). Do not edit `backend/.env`. If a step cannot fit, stop and report.
- No prompt, retrieval or model change to the answering path in this task. This task measures.

## 3. Constraints

- Frozen files, never edited: every existing `eval/golden*.jsonl` and `.sha256`,
  `eval/golden-atbs.jsonl`, `eval/golden-atbs-vi.jsonl`, `eval/golden-atbs-pages.json`,
  `eval/source-atbs.md`, `eval/prompts/citation-support-judge-v1.txt`
  (SHA-256 `a99deceb070480d2709485c14ee5b6790d3c6cae60828692b08264fbc384cf51`).
- The second book's PDF is the user's private copy at
  `data/books/cca4ea15f6acc395b297fa4123396a2b1c082bddba1762aa633c839c01a5b508`. Read it in place and let
  the app's own registration copy it into `data/real-verification/`. Never copy it anywhere else and
  never commit it. Do not open or change the user's real `data/app.db`.
- Never print or copy key values. Do not touch port 8765 or `~/Applications`.
- Label every number as real-model, fake-provider, LLM-judged or manually checked.
- Do not put plan item labels in code, comments, test names or file names.
- No commit or push.

## 4. Work items

### V1. Two fixes from the v8 review (do these first)

1. **Feedback is cut at the first `.`, `!` or `?`**, including dots inside identifiers and numbers.
   With the current rule `"Use math.sqrt(x) rather than x ** 0.5."` becomes `"Use math."` and
   `"Trong Python 3.8 trở lên, …"` becomes `"Trong Python 3."`. Keep the one-sentence contract, but end
   a sentence only at a terminator followed by whitespace or the end of the text, and never inside a
   backtick span. Add tests with these two strings and with a dotted name such as `list.append()`.
2. **Follow-up filter rejects natural Vietnamese questions.** It requires the question to *start* with
   one of six phrases. Accept a follow-up when it contains a why/how marker anywhere: English `why` or
   `how` as a word; Vietnamese `vì sao`, `tại sao`, `làm thế nào`, `làm sao`, `bằng cách nào`,
   `như thế nào`, `thế nào`. Keep the single-question cut at the first `?`. Add tests.

3. **A cost estimate can claim "cached" for a document never sent.** In `book_cost_estimate` an unseen
   cache key defaults to `0` and is compared with `time.monotonic() - 3600`, which is negative during
   the first hour after boot. Treat an absent key as not cached. The existing test
   `test_book_cache_estimate_waits_for_reported_cache_tokens` must pass with the clock patched to a
   value below 3600; add that case.

### V2. Harness: more than one book

- `scripts/evaluate.py` gains the sets `atbs-en` and `atbs-vi`: golden files above, 16 questions each,
  book PDF path above, title "Automate the Boring Stuff (evaluation)", included pages from
  `eval/golden-atbs-pages.json`.
- The book-scope `select` branch needs the study map. Produce it with the app's normal ingest job and
  default ingest model in the isolated data directory, once. Record its cost separately.
- Existing sets keep working unchanged, including the hash check before any book or model access.

### V3. Keep what was answered

For every question, the result file also stores the answer text and, per citation, the physical
page(s), the cited passage, and the statement the provider attached it to. Extend the evaluation path;
change the app's stored message format only if it already carries this.

### V4. Citation-support metric

- Judge each (statement, cited passage) pair with `claude-sonnet-5-5` using the frozen prompt file. The
  judge model differs from the answering model on purpose. Record judge calls in the ledger under their
  own task name.
- Report per run: pairs judged, and the shares `supported`, `partly`, `unsupported`; the same shares
  for book-scope questions only; judge cost. Keep the per-pair verdicts in the result file.
- Blind audit sample for Claude: with a fixed seed, draw 40 pairs across all runs, stratified by
  verdict where possible. Write the pairs **without verdicts** to
  `plans/eval-breadth/support-audit-pairs.jsonl` and the verdict key to
  `plans/eval-breadth/support-audit-key.jsonl`.
- Fake-provider tests cover parsing, aggregation and the refusal to run when the prompt hash differs.

### V5. Real runs

Answer model `claude-haiku-5-5`, `BOOK_BRANCH_MODE=select`, one run each:
`en`, `vi`, `book-extra-en`, `book-extra-vi`, `atbs-en`, `atbs-vi` (92 questions). Save each result
under `data/real-verification/eval-runs/` with a `v9-` prefix. For each run report the existing metrics
and the new support shares, side by side for the two books.

### V6. Quiz on the current code, and a grading benchmark

- After V1, regenerate comprehension checks with the real models on *Think Python* in the isolated data
  directory: chapters 1, 3 and 11 in Vietnamese; chapters 7, 16 and 18 in English. Record kept and
  dropped counts and cost per chapter. These replace the historical 3/3 and 2/3 as the current figures.
- Export every kept question to `eval/quiz-grading-questions.jsonl`: a stable ID, chapter, level,
  language, question, model answer, rubric, cited passage and page(s).
- Add `scripts/evaluate_quiz_grading.py`. It reads `eval/quiz-grading-cases.jsonl` (question ID,
  learner answer, expected grade; Claude writes and freezes this file after the export), refuses to run
  if the cases hash file does not match, grades each case with the same prompt, model and parsing the
  app uses, and writes nothing to `quiz_attempts`. Share the grading call with the app instead of
  copying it. Output: confusion matrix of expected against given grade, exact agreement, agreement
  within one step, follow-up rate, cost.
- Do not run the real benchmark. Claude runs it after freezing the cases. Cover the script with
  fake-provider tests.

### V7. Records

`plans/eval-breadth/evidence.md` (commands, measured output, costs, ledger before and after), a short
dated `[Đo]` note in the README's measurements section with the new numbers and what each one does and
does not show, entries in `plans/book-study-mvp/decisions.md`, and the handoff's result section.

## 5. Acceptance

| # | Evidence |
|---|---|
| Q1 | V1 tests pass; the three example strings survive whole |
| Q2 | `--set atbs-en` and `--set atbs-vi` run with the fake provider; existing sets unchanged; hash refusal still works |
| Q3 | Result files contain answer text and per-citation statement and passage |
| Q4 | Support shares reported for all six real runs; audit files written; judge cost stated |
| Q5 | Six real result files; a table comparing the two books; total new spend at or below USD 15, shown from the ledger |
| Q6 | Six chapter generations with kept and dropped counts; questions exported; benchmark script tested offline |
| Q7 | Gates: backend tests, frontend typecheck and build. E2E only if frontend files changed |

## 6. Risks

- The second book's ingest is the largest single cost. Estimate it before starting and record the
  estimate next to the actual.
- A long book can push the `whole` fallback into long-context pricing. If a question falls back, record
  which one and its cost.
- An LLM judge can be wrong. That is why the blind audit sample exists; do not present judged shares as
  ground truth.
