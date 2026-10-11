# Plan: upkeep (backup, module split, README, two brand follow-ups)

Status: NOT_STARTED · 2026-10-11 · Author: Claude (analysis and spec) · Implementer: Codex

> Tóm tắt (VI): Năm việc bảo trì, không thêm tính năng cho người học: script sao lưu dữ liệu học ra
> ngoài repo, tách ba file backend lớn, sắp lại README, thôi để test ghi đè ảnh bằng chứng, và làm rõ
> viền chương đang đọc. Hành vi của app không đổi, trừ màu một đường viền.

## 1. Outcome

- The user's chats, notes and highlights can be copied out of the repo with one command, and old
  automatic backups stop piling up.
- `api.py`, `providers.py` and `chat.py` are split into smaller modules with no behavior change.
- `README.md` starts with what the app is and how to run it; measurements move lower.
- A plain E2E run no longer rewrites files under `plans/`.
- The current chapter's left edge is clearly visible in light mode.

## 2. User decisions (do not reopen)

- The user asked for all five items on 2026-10-11 and said not to ask again.
- OCR, 1000-page measurement and multi-book questions are out of scope.
- Baseline commit `c2a9804` exists. Codex does not commit or push; Claude commits after review.

## 3. Constraints

- No change to routes, request or response shapes, SSE event names, prompts, model IDs, pricing,
  ledger or spend-cap behavior, migrations, or the database schema.
- Do not touch `data/`, `backend/.env`, `eval/`, `prompts/`, `~/Applications`, `~/Documents`, or
  anything on port 8765. Tests use temporary directories and the existing test ports.
- No new runtime dependency. No real model calls in this task.
- Existing tests are the safety net for U2: they must pass **without edits**. If a test must change,
  stop that item and record why in the handoff instead of editing it.
- Do not put plan item labels (U1…U5) in code, comments, test names or file names.
- Follow `CLAUDE.md`. Record material choices in `plans/book-study-mvp/decisions.md` under a new
  "Upkeep" heading.

## 4. Work items

### U1. Backup command

Add one command (shell or Python, your choice; standard library only) under `scripts/`.

- Source: `DATA_DIR/app.db`, resolved the same way the app resolves it (`app.config.Settings`).
- Snapshot through SQLite's online backup API so it is consistent while the server is running. A plain
  file copy of a WAL database is not acceptable.
- Destination directory: `BOOK_KEEPER_BACKUP_DIR`, default `~/Documents/Book Keeper Backups`. Create it
  with mode 700. Snapshot name `app-YYYYMMDD-HHMMSS.db`, mode 600.
- Verify the snapshot with `PRAGMA integrity_check` and by comparing `PRAGMA user_version` with the
  source. On any failure: delete the partial snapshot, exit non-zero, and prune nothing.
- External retention: keep the newest `BOOK_KEEPER_BACKUP_KEEP` snapshots (default 5) that match the
  snapshot name pattern. Never delete a file that does not match the pattern.
- In-repo retention, only after a verified snapshot: among `DATA_DIR/app.db.bak-NNN` (exactly three
  digits), keep the three highest numbers and delete the rest. Leave every other file alone, including
  `app.db.bak-before-*` and its `-shm`/`-wal` companions.
- `--dry-run` prints what would be written and deleted and changes nothing.
- Output: the snapshot path, its size, and each file removed. Never print key values.
- `README.md` gets a short "Sao lưu và khôi phục" section: the command, the default folder, and restore
  steps (quit the app, copy a snapshot over `data/app.db`, start again).
- Tests in `backend/tests/` using temporary directories: snapshot of a WAL database with an open
  writer, retention of external snapshots, pruning rule for numbered backups, files that must survive,
  `--dry-run`, and the failure path that prunes nothing.
- **Do not run the command against the real `data/` or the real default destination.** Claude runs it
  once after review.

### U2. Split the three large backend modules

`backend/app/api.py` (977 lines), `providers.py` (1062) and `chat.py` (874).

- Split along seams that already exist in the code (for example: request models, UI serializers and
  route groups in `api.py`; errors, usage and cost, the fake provider, and per-vendor adapters in
  `providers.py`; routing, context assembly, citation validation and the service in `chat.py`). Choose
  the seams after reading the code; do not force a layout that fights it.
- Pure move: no logic change, no renamed public name, no reordered side effects at import time.
- These imports must keep working unchanged: `app.api:app` (uvicorn), `app.api.create_app`,
  `app.api.ChatRequest`, every name the tests, `scripts/evaluate.py` and `frontend/tests/test_server.py`
  import from `app.providers` and `app.chat` (including private `_response_format` and
  `UNSUPPORTED_ANSWER`). Re-export from the original module path where needed.
- Aim for no module above about 500 lines. If a class is cohesive and larger, keep it whole and say so
  in the evidence.
- Evidence: line counts before and after, and a check that the public names of the three original
  modules are a superset of what they exported at `c2a9804`.

### U3. README order

Reorder `README.md` to: title and "formerly" line → one paragraph on what the app is → Bắt đầu → Mac
app → Sử dụng → Sao lưu và khôi phục → Model và giới hạn → Số đo và ước tính (the current v8, v7 and
branch-decision notes and the table move here) → verification commands.

- Keep the prose in Vietnamese. Keep every number, label such as `[Đo]`, caveat and link. Add no new
  claim. The only new content is the backup section.

### U4. Brand test screenshots

`frontend/tests/brand-theme.spec.ts` writes 12 PNGs into `plans/brand-theme/screenshots/` on every run.

- Default: write them under Playwright's output directory.
- Only when `BRAND_SCREENSHOTS=1` is set: write them to `plans/brand-theme/screenshots/`.
- Acceptance: after a plain run of the brand project, `git status --short` shows no change under
  `plans/`.

### U5. Current-chapter edge

In light mode the left border of `.chapter-current` (`--app-highlight-strong`, `#F6D98B`) is 1.25:1
against the cream fill.

- Use `--app-accent` for that left border in both themes. Keep the cream fill and keep
  `--app-highlight-strong` on the toast border. Change no token value.
- Claude computed accent on highlight as 5.00 (light) and 7.33 (dark); recompute and record.
- Update the brand test assertion that compares the border with `--app-highlight-strong`, the token-use
  note in `plans/brand-theme/plan.md` §4, and add one line to `decisions.md`.

## 5. Acceptance

| # | Evidence |
|---|---|
| K1 | U1 tests pass; `--dry-run` output on a temporary data directory is shown; README section present |
| K2 | Backend tests: all tests that existed at `c2a9804` pass with `git diff c2a9804 -- backend/tests` showing only added files; line counts and public-name check recorded |
| K3 | `README.md` order as in U3; a diff-based note confirming no number or caveat was dropped |
| K4 | Plain brand-project run leaves `plans/` unchanged; a run with the flag writes the 12 files |
| K5 | Border token changed, contrast recomputed, brand test updated and passing |
| K6 | Gates: backend tests, frontend typecheck, frontend build, E2E. State counts as measured. If the browser cannot start in your sandbox, say so and stop there; Claude runs E2E outside the sandbox |

## 6. Risks

- Circular imports after the split. Keep import direction one-way and verify `python -c "import app.api"`
  from a clean interpreter.
- Deleting the wrong backup. The pruning rule matches exact names only and is covered by tests before
  anything real is touched.
