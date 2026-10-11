# Plan: frontend-split

Status: COMPLETE_WITH_CONCERNS · 2026-10-11 · Author: Claude · Implementer: Codex · [evidence](evidence.md)

> Tóm tắt (VI): Tách `App.tsx` thành các phần nhỏ và chia gói JS để trang thư viện không phải tải mã
> của trình đọc PDF. Giao diện và hành vi không đổi.

## Outcome

- `frontend/src/App.tsx` (673 lines) is split along seams that already exist: the library page, the
  workspace shell, and the hooks that hold routing and per-book saved state. Pure move.
- The app ships one 1.24 MB JavaScript chunk today. Load the heavy parts on demand (the PDF reader and
  `react-pdf`, the Markdown renderer, dialogs) so the library page loads without them.

## Constraints

- No visible change: same text, class names, test selectors, focus order, saved-state keys
  (`book-study:*`), routes and API calls. No new dependency.
- The backend serves static files only from `/assets`, `/`, `/books/{id}` and `/pdf.worker.min.mjs`.
  Every emitted chunk must live under `/assets`. Do not change the backend.
- Do not edit `frontend/src/styles.css`, `frontend/tests/brand-theme.spec.ts`, `frontend/src/locale.ts`
  or anything outside `frontend/` except this task's records. Another session is editing those.
- Existing browser tests are the safety net: they must pass without edits.
- A lazy boundary must show the existing loading text, not a blank area, and must not break opening a
  book directly at `/#/book/<id>`.

## Acceptance

| # | Evidence |
|---|---|
| F1 | Line counts before and after; no source file above about 300 lines unless you explain why |
| F2 | `npm --prefix frontend run typecheck` and `npm --prefix frontend run build` exit 0 |
| F3 | Chunk table before and after: file, bytes, gzip bytes; bytes of JavaScript needed to render the library page before and after |
| F4 | Browser suite passes with `git diff eb68674 -- frontend/tests` empty. If the browser cannot start in your sandbox, say so; Claude runs it |
| F5 | No request leaves `127.0.0.1` and every chunk URL starts with `/assets/` (state how you checked) |
