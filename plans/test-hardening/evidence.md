# Evidence: test-hardening

Date: 2026-10-11. Scope: local worktree only; no real provider call, commit, or push.

## T1 — mutation testing

One-off `mutmut 3.8.0` run with Python 3.12, `mutate_only_covered_lines = true`, two workers, and selected tests for PDF ingestion, citations, and database migrations. The baseline used the 21 relevant existing tests before the new tests and fixes. The final run used the new tests and fixes. Score is **killed / all generated mutants**; survivors, timeouts, and no-test results stay in the denominator. The denominator changes when the source or covered lines change, so the percentages are scoped comparisons rather than identical-mutant comparisons. `mutmut` was installed only in the private `.venv`; its temporary config and generated mutants were removed after measurement.

| Module | Before | After | Final remainder |
|---|---:|---:|---|
| `pdf_ingest.py` | 691/960 (71.98%) | 885/990 (89.39%) | 102 survived, 3 timeout |
| `citations.py` | 238/299 (79.60%) | 287/288 (99.65%) | 1 survived |
| `db.py` | 280/430 (65.12%) | 287/430 (66.74%) | 139 survived, 4 no tests |

The selected mutation tests included `test_pdf_ingest.py`, `test_pdf_properties.py`, `test_db.py`, `test_migration_replay.py`, `test_citation_properties.py`, three relevant `test_v6.py` cases, and the quiz migration backup case. Mutation testing was run from `backend/` with `source_paths = app`, limited to the three named modules. The final run completed 1,708/1,708 mutants.

Survivor audit for the requested invariants:

- The sole citation survivor changes `start < end` to `start <= end`. An empty character interval still has no overlapping page text and returns `None`; it is observationally equivalent for documents built by `book_document`.
- The four surviving `_infer_labels` substitutions change an initial value overwritten whenever offsets exist, or change `most_common(1)[0]` to `most_common(2/None)[0]`; the selected first entry is the same. The five surviving `suggest_page_range` substitutions change bounds capped by the physical page count or a `setdefault` on pages already excluded. The four `_chapter_sources` substitutions are removed by the later per-page source deduplication or cannot cross the last physical page. These do not change selected pages or final chapter sources for valid page numbers.
- Remaining PDF mutants are concentrated in text/chunk split heuristics, optional layout output and warning wording, and index metadata. Three `_split_ranges` mutants timed out. The new tests assert full selected-text slice coverage, chapter metadata, physical chunk page bounds, and page tags; these survivors still limit what the score proves about exact split granularity and optional output. They are not claimed as complete PDF behavior coverage.
- Eight `Database.initialize` survivors change case-insensitive SQL, ASCII migration filename splitting, UTF-8 aliases/default, or `books` directory casing on this Mac filesystem. Fresh database/backup permissions, populated migration replay, and row preservation mutants were exercised. Other `db.py` survivors are mostly CRUD paths outside the migration replay acceptance criterion; four `add_annotation` mutants had no selected test. The database score is not a full CRUD audit.

## T2 — defects found and fixed

Each listed regression test failed against the preceding implementation before its production fix, then passed afterward. Production edits are confined to `pdf_ingest.py` and `citations.py`; `db.py` needed no fix.

| Input and wrong result | Fix | Failing-first test |
|---|---|---|
| Five pages with a repeated-looking one-line body, a body plus folio, or two repeated-looking body lines lost all or part of the body during running-matter removal. | If every nonempty line is marked for removal, preserve all non-folio lines; still remove printed folios. | `test_repeated_single_line_body_is_not_removed_as_running_matter`, `test_repeated_body_with_folio_keeps_body_text`, `test_repeated_two_line_body_is_not_removed_as_running_matter` |
| Duplicate certain PDF label `1` caused a contents entry to resolve arbitrarily to physical page 3 although `physical_for_label("1")` was ambiguous. | Resolve contents/index labels only when the certain label occurs on exactly one physical page. | `test_duplicate_pdf_labels_do_not_resolve_contents_to_arbitrary_page` |
| An outline with real first and last chapters still triggered the no-signal fallback, excluding pages 1–3 and 7–8. | Apply the fallback only when there are no exclusion reasons, outline, or contents entries. | `test_outlined_first_and_last_chapters_are_not_fallback_front_matter` |
| In `A\n\nB`, a citation for `[1,4)` (`\n\nB`) was verified but attributed to both physical pages 1 and 5. | Map a character span only to page-text intervals it overlaps, excluding inserted separators. | `test_character_location_over_separator_claims_only_pages_with_text` |

## T3 — populated migration replay

`test_populated_migration_replay_preserves_rows_and_backs_up_each_step` starts independently at each schema version 1–9, inserts one row into every table available at that version (including FTS, plus settings from v2 and annotations from v4), then applies the remaining migrations through v10. All nine cases passed. Each final database retained the original row counts and representative field values; `PRAGMA foreign_key_check` returned no violations. All 45 expected pre-step `app.db.bak-<version>` files existed, with mode `0600`, `user_version = target_version - 1`, and the populated row counts preserved. `test_initialize_creates_private_database_in_nested_directory` checked the fresh database mode `0600` and the `books` directory.

## T4 — backend verification

`PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` → **159 passed, 56 warnings in 7.13 seconds** on this machine, below the 60-second limit. The warnings are deprecations from existing FastAPI/Starlette/PyMuPDF paths. New Hypothesis tests use bounded examples, `derandomize=True`, and no deadline. Synthetic PDFs cover no outline, nested/Part outlines, Roman front matter, blank pages, duplicate titles/labels, one-page chapters, dotted contents, a 240-page book, layout fallback, and non-PDF rejection.

`UV_CACHE_DIR=/private/tmp/bookkeeper-test-hardening-uv uv lock --check --offline`, `py_compile` on changed Python files, and `git diff --check` passed. No `.env` was created and no real model/provider call was made. The private `.venv` and mutation cache are local, ignored worktree artifacts.

## Review boundary

An internal read-only reviewer identified the separator-overlap and two-line body-loss cases; both were reproduced as failing tests, fixed, and rechecked. The shared Codex–Claude contract still assigns the independent Claude Code review and `review.md` to the receiving agent. No review, commit, or merge by Claude is claimed here.
