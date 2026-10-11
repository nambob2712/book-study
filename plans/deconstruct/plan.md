# Plan: deconstruct (reverse-engineering practice)

Status: COMPLETE_WITH_CONCERNS · 2026-10-11 · Author: Claude · Implementer: Codex (two independent attempts; Claude keeps one) · [Evidence](evidence.md)

> Tóm tắt (VI): Chế độ "Mổ xẻ ví dụ": người học lấy một ví dụ đã hoàn chỉnh trong sách (đoạn mã, lời
> giải, hay một kết luận) rồi đi ngược lại: nó tạo ra gì, từng phần đóng góp gì, dựa trên khái niệm
> nào ở trang nào, và đổi một chi tiết thì chuyện gì xảy ra. App chấm từng bước và chỉ đúng trang gốc.

## 1. Outcome

Instead of reading an explanation, the learner reconstructs how a finished example was built, and ends
with a list of the earlier concepts it depends on, each linked to its page.

## 2. Decisions and limits

- The user asked for a reverse-engineering learning feature on 2026-10-11 and asked for two attempts.
- Separate from the one chat per book and from comprehension checks. No flashcards, export or
  scheduling.
- Vietnamese is the default language; English must work too.

## 3. Scope

### D1. Choosing an example

- From a text selection in the PDF: a new action "Mổ xẻ / Deconstruct" beside the existing selection
  actions. The selection must lie on included pages.
- From the Chapter tab: "Mổ xẻ một ví dụ / Deconstruct an example" lists up to three candidates found
  in that chapter's page text without a model call (code blocks, interactive-shell lines, numbered
  worked examples). If none is found, say so and point to the selection route.

### D2. The backward steps

- One `claude-sonnet-5-5` call with citations, given the example and the chapter's included pages,
  returns three or four steps, in this order when the example allows:
  1. **Result:** what the example produces or establishes.
  2. **Parts:** what one named part contributes.
  3. **Basis:** which earlier concept or rule makes it work, cited where the book introduces it.
  4. **Change:** what happens if one stated detail is changed or removed.
- Each step has a question, a model answer and a rubric, and must carry a verified citation on included
  pages of that chapter. A step that is malformed, uncited or fails the existing support check is
  dropped and counted, as comprehension checks do. Fewer than two surviving steps: store nothing as a
  session, tell the learner, and keep the ledger rows.
- A confirmed cost estimate precedes generation, as for comprehension checks. The whole generation is
  admitted against the spend cap before the first paid call.

### D3. Working through it

- Steps are shown one at a time. The learner answers; the existing grading call returns `correct`,
  `partly` or `not_yet` with one sentence; then the cited passage is revealed with its page chip, which
  opens and highlights the passage in the PDF.
- A step can be answered again; attempts are kept.

### D4. The trail

- When the session ends, show the "Basis" concepts with their pages as a short list the learner can
  revisit, and store it with the session. Sessions are listed per chapter.

## 4. Constraints

- Reuse the citation mapping, support check, grading call, ledger, spend cap, staleness rules (page
  selection and language) and citation chips. Do not change chat, retrieval, ingest or quiz generation.
- A new migration with number `012` (number `011` is reserved for another task; if `011` is absent in
  your tree, add a one-line note in the handoff so the numbers are settled at merge). Backup first.
- New prompt text in versioned files under `prompts/`. No new runtime dependency. New files under about
  300 lines each. Keyboard and screen-reader use must work.
- All existing tests pass unmodified.

## 5. Acceptance

| # | Evidence |
|---|---|
| X1 | Candidate finder tests on synthetic pages: code block, shell lines, worked example, none |
| X2 | Backend tests with the fake provider: step parsing and order, drops and counts, fewer than two survivors, included-page enforcement, estimate and batch admission, staleness, repeated attempts, trail stored |
| X3 | Browser test in Vietnamese and English: start from a selection and from a chapter, confirm estimate, answer steps, reveal and highlight the passage, see the trail, reload without a new generation |
| X4 | Screenshots of the step view and the trail in light and dark |
| X5 | Gates: backend tests, typecheck, build, browser suite. State counts as measured |
| X6 | A short note for the user in Vietnamese: how to use it, estimated cost per session (labelled as an estimate), what was left out |
