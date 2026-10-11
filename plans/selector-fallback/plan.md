# Plan: selector-fallback

Status: NOT_STARTED · 2026-10-11 · Author: Claude · Implementer: Codex

> Tóm tắt (VI): Khi bước chọn chương cho câu hỏi cả sách bị trục trặc, app đang gửi cả cuốn sách cho
> model. Sửa để một câu trả lời "gần đúng" của bước chọn vẫn dùng được, và sách dài không bao giờ bị gửi
> nguyên cuốn chỉ vì bước chọn lỗi.

## Facts

- `_select_chapters` (in `backend/app/chat_claude.py` after the module split) raises unless the model
  returns three to five distinct known chapters. `_prepare_claude` turns any exception except the spend
  cap into `fallback_whole`: every included page becomes context.
- Measured on 2026-10-11 over 92 real questions on two books (`plans/eval-breadth/evidence.md`): no
  `fallback_whole`; three `fallback_retrieved` on the 453-page book, where the selected chapters exceeded
  the prompt cap. An earlier Vietnamese run recorded one `fallback_whole` in 30 questions. So the costly
  path is rare, but nothing prevents it on a long book.

## Changes

1. **Use a usable selection.** Drop unknown and duplicate chapter indexes instead of failing. Accept one
   to five remaining chapters; if more than five remain keep the first five (the prompt asks for
   relevance order). Fail only when none remains. The prompt file does not change.
2. **Bound the whole-book fallback.** After a selector failure, send the whole book only when its
   counted prompt is at or below a new limit, one named setting with default 150,000 tokens; above it,
   use the existing retrieved-pages path and record `fallback_retrieved`. A failed token count keeps
   today's behavior (retrieved pages).
3. The spend-cap exception still propagates. Labels shown to the learner for each status stay as they
   are, in both languages.

## Constraints

- No real model call (there is no `backend/.env` here). Fake-provider tests only.
- Touch only the chat selection code, its settings, tests, `.env.example` if a setting is added,
  `README.md` where the fallback is described, and `plans/book-study-mvp/decisions.md`.
- Existing tests pass. A test that asserts the old three-to-five failure may change; list each such
  edit in the evidence with the old and new assertion.
- Do not put plan labels in code, comments, test names or file names. Follow `CLAUDE.md`.
- Do not commit or push.

## Acceptance

| # | Evidence |
|---|---|
| S1 | Tests: two valid chapters are used; seven are cut to five in order; unknown and duplicate indexes are dropped; none left falls back |
| S2 | Tests: selector error on a small book gives `fallback_whole`; on a book above the limit gives `fallback_retrieved`; the limit is read from settings; spend cap propagates |
| S3 | Full backend suite passes; count stated |
| S4 | Decision recorded with the measurements above as its reason |
