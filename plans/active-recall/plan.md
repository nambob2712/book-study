# Plan: active-recall

Status: BLOCKED at browser verification · 2026-10-11 · Author: Claude · Implementer: Codex (two independent attempts; Claude keeps one) · [Evidence](evidence.md)

> Tóm tắt (VI): Biến bài "Kiểm tra mức hiểu" từ làm-một-lần thành luyện nhớ lại thật sự: trả lời lại
> được nhiều lần, thêm bài "nhớ lại tự do" theo chương (viết ra những gì còn nhớ, app đối chiếu với ý
> chính đã lưu), và một danh sách "cần luyện lại". Mục đã luyện sẽ đến hạn ôn lại sau 3 ngày (người
> dùng quyết định ngày 2026-10-11).

## 1. Outcome

A learner can practise retrieval on a chapter as often as they like without paying to regenerate
questions, can test themselves with no cues at all, and can see what still needs work.

## 2. Decisions and limits

- The user asked for an active-recall feature on 2026-10-11 and asked for two attempts to be built.
- **Review interval: 3 days, fixed.** The user decided this on 2026-10-11. It replaces the earlier
  "no spaced repetition" non-goal for this one rule only: no growing intervals, no algorithm, no
  notifications. Flashcards and export stay non-goals. Update the non-goal sentences in `CLAUDE.md`,
  `README.md` and the MVP plan (§3, §17) to say exactly this.
- Comprehension checks stay separate from the one chat per book.
- Vietnamese is the default language; English must work too.

## 3. Scope

### R1. Answer again

- A question can be answered any number of times. Each attempt is kept with its grade, feedback and
  time. The optional single follow-up belongs to its attempt.
- Remove the one-attempt rule in the database with a new migration (`011_…`) that keeps every existing
  attempt and every note linked to one. The migration writes its backup first, as migrations do today.
- The question card shows the latest result and a compact history (for example ●○● with dates on
  hover or focus), and offers "Trả lời lại / Answer again", which hides the earlier answer and feedback
  until the new answer is submitted.
- Stale rules stay: a changed page selection or language still blocks grading until regeneration.

### R2. Free recall for a chapter

- In the Chapter tab each completed chapter offers "Nhớ lại tự do / Free recall". The learner writes
  what they remember. While the box is open the chapter's summary and key points are hidden.
- On submit, one `claude-haiku-5-5` call compares the text with the chapter's stored summary and key
  points (already in the study map, each with page citations). Result per key point: `recalled`,
  `partly` or `missed`, plus any statement in the learner's text that contradicts the chapter. Every
  key point keeps its page chips so the learner can jump to the source.
- The model sees only the stored key points and the learner's text, never extra pages, so the call
  stays small. It is recorded in the ledger under its own task name and counts against the spend cap.
  No confirmation dialog, the same as for grading calls today.
- Attempts are stored per chapter with date, text and per-point results, separate from chat.
- If the chapter has no usable key points, or its study map is in another language than the app, show
  the existing "reprocess" hint and offer nothing.

### R3. Practise-again list

- The workspace gets one entry point, "Cần luyện lại / Practise again", with two groups for this book:
  - **Chưa vững / Not solid yet:** quiz questions whose latest grade is not `correct`, and chapters
    whose latest free recall missed at least one key point. Available at once.
  - **Đến hạn ôn / Due for review:** every other practised question and chapter whose latest attempt is
    at least 3 days old.
- Selecting an item opens it where it lives. The library row shows the total count.

### R4. The 3-day rule

- An item is due when the local time is at least 3 days after its latest attempt. The interval is one
  named constant. Items never attempted are not due.
- Each item has "Đã vững, thôi nhắc / Solid, stop reminding", which removes it from the due group until
  the learner turns it back on or answers it again with a grade below `correct`.
- A stale question (changed pages or language) is never listed as due.

## 4. Constraints

- Reuse the existing grading call, prompts conventions, ledger, spend cap and citation chips. Do not
  change question generation, the support check, chat, retrieval or ingest.
- New prompt text goes in versioned files under `prompts/`.
- No new runtime dependency. Keep new backend and frontend files under about 300 lines each.
- Keyboard and screen-reader use must work: labelled controls, visible focus, results announced.
- All existing tests pass unmodified, except tests that assert the one-attempt rule; list each such
  edit in the evidence with the old and new assertion.

## 5. Acceptance

| # | Evidence |
|---|---|
| A1 | Migration replay test: a version-10 database with attempts and quiz-linked notes upgrades with nothing lost; backup written |
| A2 | Backend tests: several attempts per question; follow-up tied to its attempt; stale pages and language still refuse; free recall parses, stores, refuses without key points, and records ledger rows; both practise-again groups; the 3-day boundary tested with an injected clock (just under, exactly, over); stop-reminding and its two ways back |
| A3 | Browser test with the fake provider, in Vietnamese and English: answer, answer again, see history; free recall hides the summary, shows per-point results and page chips; both practise-again groups, a due item appearing after the clock moves 3 days, stop reminding, and the library count |
| A4 | Screenshots of the three new views in light and dark |
| A5 | Gates: backend tests, typecheck, build, browser suite. State counts as measured |
| A6 | A short note for the user in Vietnamese: how to use it, what it costs per use (estimated from token counts, labelled as an estimate), and what was left out |
