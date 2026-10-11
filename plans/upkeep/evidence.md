# Upkeep implementation evidence

Status: COMPLETE_WITH_CONCERNS · 2026-10-11 · No commit or push

All database and backup exercises below used temporary directories. The real `data/`, default backup directory, private environment file, installed Mac apps, prompts and evaluation files were not changed. No paid provider call was made.

## K1 — Backup command

- Added `scripts/backup-study-data.py`. It resolves `DATA_DIR` through `Settings.from_env`, uses SQLite's online `Connection.backup`, checks `PRAGMA integrity_check` and `user_version`, publishes a verified mode-600 snapshot from a nonmatching temporary name, and prunes only exact recognized names after verification. A pre-existing destination with a mode other than 700 is rejected without changing its permissions.
- `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests/test_backup.py` → **8 passed**. Tests cover an open WAL writer, external and numbered retention, unrelated surviving files, dry-run, failed verification, interruption, a future-dated file, destination permissions, and CLI environment paths.
- CLI dry-run with temporary `DATA_DIR`, `BOOK_KEEPER_BACKUP_DIR` and `BOOK_KEEPER_BACKUP_KEEP=1` → exit 0, no files changed. Output:

```text
Would write: /private/var/folders/cw/7jk6wkd90t5gl6wm4n3qgjp00000gn/T/book-keeper-upkeep-dry-run-1ur0jple/backups/app-20261011-133028.db
Would remove: /private/var/folders/cw/7jk6wkd90t5gl6wm4n3qgjp00000gn/T/book-keeper-upkeep-dry-run-1ur0jple/backups/app-20200101-120000.db
Would remove: /private/var/folders/cw/7jk6wkd90t5gl6wm4n3qgjp00000gn/T/book-keeper-upkeep-dry-run-1ur0jple/data/app.db.bak-001
```

- The command, default folder and restore steps are in `README.md`. A real backup was intentionally not run; the handoff assigns that post-review step to Claude.

## K2 — Backend module split and compatibility

| Original module | Baseline lines | Current façade lines | New owning modules (lines) |
|---|---:|---:|---|
| `api.py` | 977 | 186 | `api_models.py` 179; `api_books.py` 310; `api_settings_quiz.py` 175; `api_chat.py` 170 |
| `providers.py` | 1062 | 11 | `provider_core.py` 496; `provider_anthropic.py` 187; `provider_requests.py` 397 |
| `chat.py` | 874 | 6 | `chat_types.py` 236; `chat_routing.py` 122; `chat_context.py` 211; `chat_claude.py` 168; `chat_service.py` 170 |

- Every new module is below 500 lines. An AST comparison with `c2a9804` found **27/27 provider methods**, **12/12 chat methods**, and **36/36 moved API route/helper functions** unchanged. A clean-interpreter import used a temporary `DATA_DIR`.
- Runtime public-name superset check against `c2a9804`: `api` 68 → 71, `providers` 31 → 34, `chat` 34 → 34; **zero missing**. `app.api:app`, `create_app`, `ChatRequest`, `_response_format` and `UNSUPPORTED_ANSWER` remain importable. The **35 API route tuples and their order** match baseline; the full OpenAPI JSON hash matches (`07738a46a9cf6ee162472a75ed0dad89a3b162155dac3ac2cd9074f028d3c153`).
- `git diff c2a9804 -- backend/tests` produced no output; `backend/tests/test_backup.py` is the only added test file.
- The full backend suite did **not** pass in this environment. Latest run: **123 passed, 2 failed**. Both failing tests were reproduced on the untouched baseline `c2a9804`: `test_book_cache_estimate_waits_for_reported_cache_tokens` treats an absent cache entry as cached while `time.monotonic() < 3600`; `test_luna_fallback_chat_uses_app_language_and_actual_branch_one_pages` cannot load `BAAI/bge-small-en-v1.5` from an empty temporary offline cache. With those two environmental/baseline failures deselected, the current tree gives **123 passed, 2 deselected**. No existing test was edited and no provider/cache logic was changed.

## K3 — README order and fidelity

- Headings now read: title/formerly → app description → Bắt đầu → Mac app → Sử dụng → Sao lưu và khôi phục → Model và giới hạn → Số đo và ước tính → Kiểm tra.
- A line-multiset comparison against `c2a9804:README.md`, excluding headings and the new backup/verification sections, found **zero missing original content lines**. The v8, v7 and branch-decision notes, measurement table, every numerical value, `[Đo]`, caveat and original link remain. The verification commands are the project's existing commands from `CLAUDE.md`; all local README links resolve.

## K4 — Brand screenshots

- `brand-theme.spec.ts` sends screenshots to `testInfo.outputPath("brand-screenshots")` by default; `BRAND_SCREENSHOTS=1` selects `plans/brand-theme/screenshots/`. Its loops still specify **12 screenshots per completed run**.
- `npm --prefix frontend run test:e2e -- --project=brand-theme` built successfully, but Chrome terminated with `SIGABRT` before the first test action (`browserType.launch: Target page, context or browser has been closed`). `git status --short -- plans/brand-theme/screenshots` remained empty. Because the browser never ran, this does **not** prove the plain-run or flagged-run screenshot acceptance. Per `plan.md` K6, E2E was stopped at the sandbox browser failure; the flagged run was not attempted.

## K5 — Current-chapter edge

- `.chapter-current` now uses `--app-accent` on the left border in both themes; the cream fill, token values and toast's `--app-highlight-strong` border are unchanged. The brand test assertion and `plans/brand-theme/plan.md` §4 were updated; the decision is recorded under `Upkeep` in `decisions.md`.
- WCAG 2 relative-luminance recomputation for accent on highlight: **5.0035:1 light** (`#2F6F93` on `#FFF4CF`) and **7.3297:1 dark** (`#8FD0EC` on `#3A3420`). The updated browser assertion remains unexecuted because Chrome could not launch.

## K6 — Gates and remaining review

- `npm --prefix frontend run typecheck` → exit 0.
- `npm --prefix frontend run build` → exit 0 (437 modules transformed; existing large-chunk warning).
- Backend full suite → 123 passed, 2 baseline/environment failures as detailed in K2; focused backup suite → 8 passed.
- Brand E2E → 1 failed at browser launch, 0 test steps run. No process remained listening on test ports 8766 or 8767 after Playwright exited. Full E2E and visual inspection remain for an environment where Chrome starts.
- `git diff --check` → clean. Independent read-only code review found and prompted repairs to three backup edge cases; its re-review found no remaining concrete blocker in those paths. No commit or push was made.
