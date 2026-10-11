# Plan: test-hardening

Status: COMPLETE_WITH_CONCERNS · 2026-10-11 · Author: Claude · Implementer: Codex

> Tóm tắt (VI): Tìm lỗi còn ẩn trong ba phần mà app dựa vào nhiều nhất: đọc PDF, ánh xạ trích dẫn sang
> trang, và nâng cấp cơ sở dữ liệu. Dùng test sinh dữ liệu ngẫu nhiên và mutation testing. Không thêm
> tính năng.

## Outcome

Stronger tests, and fixes for real defects they expose, in:

1. `backend/app/pdf_ingest.py`: outline and contents-page parsing, printed-label offset, page-range
   suggestion, chapter detection and its fallbacks.
2. `backend/app/citations.py`: document building and mapping of character and block locations to
   physical pages, including page boundaries and multi-page spans.
3. `backend/app/db.py` migrations: replay from every earlier schema version to the current one on
   databases that hold rows, checking that rows survive and that a backup is written first.

## Method

- Property-based tests with `hypothesis` (add it to the `test` extra in `pyproject.toml`). Build
  synthetic PDFs with PyMuPDF: no outline, nested outline, "Part" containers, roman-numeral front
  matter, blank pages, duplicate titles, one-page chapters, a contents page with dot leaders, several
  hundred pages.
- One-off mutation testing (`mutmut` or `cosmic-ray`; do not add it to the project) on the three
  modules. Record the score before your new tests and after. For each surviving mutant in logic that
  matters, add a test or explain in one line why it is equivalent or harmless.
- A defect you find: write the failing test first, then fix it, only inside these three modules. A
  defect elsewhere: report it, do not fix it.

## Constraints

- Do not edit `backend/app/api.py`, `providers.py`, `chat.py`, `quiz.py` or `scripts/`. Another session
  is restructuring them.
- No behavior change except defect fixes, each backed by a test that failed before the fix.
- The whole backend suite stays under 60 seconds on this machine. Bound `hypothesis` examples and
  deadlines accordingly, and make the tests deterministic in CI style (`derandomize` or a fixed seed).
- Never edit frozen files under `eval/`.

## Acceptance

| # | Evidence |
|---|---|
| T1 | Mutation score for each of the three modules, before and after, with the tool and version |
| T2 | List of defects found: input that triggers it, wrong result, fix, test name. "None found" is an acceptable result if the search is shown |
| T3 | Migration replay from versions 1 through 9 to 10 with populated tables; row counts preserved; backup files present |
| T4 | Full backend suite passes; runtime stated |
