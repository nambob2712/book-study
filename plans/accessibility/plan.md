# Plan: accessibility

Status: COMPLETE_WITH_CONCERNS · 2026-10-12 · Author: Claude · Implementer: Codex · [Evidence](evidence.md)

> Tóm tắt (VI): Rà khả năng dùng bằng bàn phím và trình đọc màn hình cho toàn bộ giao diện, nhất là các
> phần mới (sáu thẻ, cần luyện lại, nhớ lại tự do, mổ xẻ ví dụ, câu hỏi của sách, xử lý lại sách). Thêm
> kiểm tra tự động bằng axe để Claude chạy trong trình duyệt thật.

## Scope

Every view of the merged app: library, add-book and edit-pages dialogs, settings (including reprocess),
the reader, and the six study tabs with comprehension check, free recall, practise-again, deconstruct
and the book's questions. Vietnamese and English, light and dark.

## Work

1. **Read the code against WCAG 2.1 AA** and fix what can be established from source: every control has
   an accessible name; form fields have labels; state is not conveyed by color alone; results that
   appear after an action (grades, feedback, recall results, errors, toasts) are announced through a
   live region; dialogs trap focus and return it; focus is never lost when a view swaps (lazy chunks,
   step changes, "answer again"); headings form a sensible order; the PDF pane and split handle are
   reachable and operable by keyboard; touch targets are at least 24 by 24 CSS pixels.
2. **Narrow widths.** The study panel now has six tabs. Make sure the tab list stays usable at 375 px
   and at the narrowest split (no clipped labels without a way to reach them, no horizontal page scroll).
3. **Automated checks.** Add `@axe-core/playwright` as a development dependency and one spec that opens
   each view listed above with the fake provider and asserts no serious or critical violation, in both
   languages and both color schemes. Name the spec so it runs after `book-flow.spec.ts`, make it work
   whether or not earlier tests left books, and write no file under `plans/`.
4. **Keyboard walk-through spec.** One test that completes a study flow with the keyboard only: open a
   book, switch tabs with arrow keys, answer a comprehension check, open free recall, move through a
   deconstruct session.

## Constraints

- You cannot start a browser in your sandbox. Write the specs carefully from the code, run everything
  else, and list exactly what Claude should run. Claude returns the failures for a second round.
- No visual redesign: fix semantics, focus, names, announcements and overflow. Colors and layout stay
  unless a criterion fails, and then change the minimum.
- No new runtime dependency. Do not write screenshots under `plans/` (the `EVIDENCE_SCREENSHOTS` rule).
- Existing tests pass unmodified.

## Acceptance

| # | Evidence |
|---|---|
| A1 | A table of findings from the source review: criterion, where, what was wrong, the fix |
| A2 | The axe spec and the keyboard spec exist, are listed by Playwright after `book-flow.spec.ts`, and typecheck |
| A3 | Typecheck, build and backend suite pass; counts stated |
| A4 | What could not be judged without a browser or a screen reader |
