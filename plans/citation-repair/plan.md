# Plan: citation-repair

Status: COMPLETE_WITH_CONCERNS · 2026-10-12 · Author: Claude · Implementer: Codex

> Tóm tắt (VI): Hai lần kiểm toán tìm ra hai dạng trích dẫn sai lặp lại: câu trả lời chép nguyên một câu
> ở trang sau nhưng trích dẫn lại trỏ vào đoạn ở trang trước, và một danh sách kéo sang trang kế nhưng
> chỉ trích trang đầu. Thêm một bước hậu kiểm bảo thủ để sửa hai dạng này, và đo trên các câu trả lời đã
> lưu.

## Facts

- `plans/eval-breadth/review-claude.md` records both audits. Real cases:
  - **Adjacent passage.** In the English main set, one answer about list comprehensions quotes three
    sentences that are printed on physical page 207, while the attached citations point at the passage
    on page 206.
  - **Page boundary.** In the Vietnamese main set, an answer lists five basic instructions; the cited
    passage ends at the bottom of page 23 after four of them, and the fifth is at the top of page 24.
- With the provider's citations feature, the cited text always exists at the cited location; these are
  cases where the model attached the wrong or a too-short span.
- Stored answers with their text blocks, cited passages and pages are in the main checkout's ignored
  `/Users/nambob/Projects/portfolio/03-book-study-assistant/data/real-verification/eval-runs/v9-*.json` (read-only for you; six files, 542 citations).

## Changes

1. **Verbatim relocation.** When an answer sentence contains a long verbatim run from the citable
   document (choose and justify a threshold, for example eight consecutive words after the app's
   normalisation) and that run is not inside any passage cited for the sentence, find where it occurs in
   the document. If it occurs exactly once, add a citation for that occurrence (page and quoted text).
   If it occurs more than once or not at all, change nothing.
2. **Boundary continuation.** When a cited span ends within a short distance of a page's end and the
   next included page continues the same sentence or list item run (define the test precisely and keep
   it conservative), extend the citation to cover the continuation, so the chip shows both pages.
3. Both steps only ever add or extend citations inside the pages already allowed for that answer. They
   never remove one, never touch the answer text, and never cite an excluded page.
4. Apply them in the Claude answering path where citations are finalised, for chat answers. Do not
   change quiz, deconstruct or book-question citations in this task.
5. A replay script applies the two steps to the six stored result files without any model call and
   reports every citation it would add or extend: set, case, sentence, old pages, new pages, the quoted
   text. Claude audits that list.

## Constraints

- No real model call. No prompt, model, retrieval or routing change. Frozen evaluation files stay
  untouched; the replay writes its report under ignored `data/` in this worktree.
- Read the stored result files in place; do not copy them into tracked files.
- Existing tests pass unmodified.

## Acceptance

| # | Evidence |
|---|---|
| R1 | Tests with synthetic documents: unique verbatim run relocated; duplicate run left alone; short run left alone; excluded page never cited; continuation across a page extended; a sentence that ends at the page end not extended |
| R2 | The replay report: number of citations added and extended per set, with the full list. It must include the two real cases above, or explain exactly why not |
| R3 | A count of how many of the 542 stored citations the steps leave unchanged |
| R4 | Backend suite passes; count stated |
