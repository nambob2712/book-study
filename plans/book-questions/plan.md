# Plan: book-questions

Status: IMPLEMENTED; browser acceptance blocked · 2026-10-11 · Author: Claude · Implementer: Codex

> Tóm tắt (VI): Nhiều sách có sẵn câu hỏi luyện tập cuối chương và đáp án ở phụ lục (cuốn *Automate the
> Boring Stuff* có cả hai). App nhận ra chúng khi đọc sách và dùng làm bài kiểm tra: không tốn tiền tạo
> câu hỏi, đáp án là của chính tác giả, chỉ tốn một lần chấm rẻ cho mỗi câu trả lời.

## Outcome

For a book that prints practice questions with an answer key, the Chapter tab offers "Câu hỏi của sách /
The book's questions". The learner answers; the existing grading call grades against the book's own
answer; the answer's source passage opens in the PDF. No model call creates anything.

## Base

This branch starts from `lane/b2-active-recall`: repeatable answers, the practise-again list and the
3-day rule already exist here, and book questions must take part in all three.

## Scope

### Q1. Finding questions and answers (no model call)

- From the stored page text of included pages, find an end-of-chapter question section (headings such
  as "Practice Questions" or "Review Questions", followed by numbered items) and an answer key (an
  appendix or section such as "Answers to the Practice Questions", grouped by chapter, numbered).
- Pair question N of chapter C with answer N of chapter C. Keep only pairs where both sides were found
  and both lie on included pages. A book without an answer key offers nothing.
- Record for each pair the physical pages of the question and of the answer.
- Run the finder when a book's chapters are (re)built. It must be cheap and must never fail ingest:
  on any error it stores nothing and logs once.

### Q2. Storing and showing

- Store book questions separately from generated ones but in a form the existing grading, attempts,
  notes-from-answers and practise-again code can use. A new migration, backup first. Use the next free
  number in this tree and say in the handoff which number you used: another branch already holds
  `012`; integration assigned this feature migration `013`.
- The Chapter tab lists the book's questions for that chapter with their count. Each shows the question
  and a page chip for where it is printed. After an answer is graded, the book's answer is revealed with
  its page chip, which opens and highlights the passage.
- Staleness: if the page selection changes so that a question or its answer is no longer on an included
  page, that question is not offered. No language staleness: the book's text is shown as printed,
  the interface and feedback follow the app language.

### Q3. Grading

- Use the existing grading call with the book's answer as model answer and cited passage, and a rubric
  sentence built from it. It is the only model call, it is recorded in the ledger and counts against the
  spend cap. No confirmation dialog, as for grading today.

## Validation on the real book (read-only)

Parse the user's private copy in place with the app's own parser, offline:
`/Users/nambob/Projects/portfolio/03-book-study-assistant/data/books/cca4ea15f6acc395b297fa4123396a2b1c082bddba1762aa633c839c01a5b508`, included pages from
`/Users/nambob/Projects/portfolio/03-book-study-assistant/eval/golden-atbs-pages.json`. Report per chapter: questions found, answers found, pairs kept. Never
copy the file, never commit it, and write none of its text into a tracked file beyond single-line
examples. Also run the finder on `/Users/nambob/Projects/portfolio/03-book-study-assistant/data/eval-book.pdf` (Think Python, exercises without an answer
key) and confirm it offers nothing.

## Constraints

- No model call in this worktree. Tests use synthetic pages that imitate the formats.
- Do not change question generation, the support check, chat, retrieval or the parser.
- New files under about 300 lines. Keyboard and screen-reader use must work.
- Existing tests pass unmodified.

## Acceptance

| # | Evidence |
|---|---|
| J1 | Finder tests: numbered questions and keyed answers paired; a missing answer drops the pair; an excluded page drops the pair; no answer key gives nothing; a malformed section never raises |
| J2 | Real-book report: per-chapter counts for the second book; nothing offered for the first |
| J3 | Backend tests: storage, migration replay with existing data, grading through the shared call with ledger rows, repeat attempts, practise-again and the 3-day rule include book questions |
| J4 | Browser test in Vietnamese and English with the fake provider: list, answer, reveal with page chip, answer again |
| J5 | Gates: backend tests, typecheck, build, browser suite. State counts as measured |
| J6 | A short note for the user in Vietnamese: how to use it, estimated cost per graded answer (labelled as an estimate), which book formats are recognised and which are not |
