# Integration evidence

Round 1 status: **BLOCKED** · 2026-10-11 · Branch `integration` · No push. This is the historical worktree attempt; the separate-clone result is recorded in Round 2 below.

The integration could not begin because this session cannot write the existing Git worktree metadata directory. The first merge stopped before changing the index or worktree. No lane merge or integration commit is claimed.

## Starting state and blocker

- `integration` started clean at `42fbd36` (the plan commit), based on `main` at `2e72f6e` as the plan specifies. At the start of this run, the separately owned `main` ref was already `aab51c9`, two commits ahead of the plan's base. This run did not move `main` or any `lane/*` ref.
- `git merge --no-ff lane/f-parser-compare -m "merge: integrate PDF parser comparison"` exited 128 before a merge: `cannot lock ref 'ORIG_HEAD'` because creating `.git/worktrees/integration/ORIG_HEAD.lock` returned `Operation not permitted`.
- A direct write probe in that exact existing metadata directory also returned `Operation not permitted`; probes in the parent `.git` and `.git/worktrees` directories worked and were removed. Unix ownership, mode, ACL, flags and disk capacity did not explain the denial. Normal merge, stage and commit commands require writes in the denied directory. No alternate index, ref update or worktree rebind was used.

## Merge 1 · `lane/f-parser-compare` (`3065c8b`)

Attempted twice with ordinary Git, once directly and once through the Git workflow runner. Both attempts stopped at `ORIG_HEAD.lock` before conflict detection, file changes or a merge commit. Conflicts met: **none observed**. Resolution: **none possible in this session**.

## Merge 2 · `lane/e-test-hardening` (`71fab1c`)

Not attempted after the metadata denial. Conflicts met and resolved: **not observed**. The branch's migration replay test still targets schema version 10; its extension through 11 and 12 remains required.

## Merge 3 · `lane/g-frontend-split` (`b0f2cd1`)

Not attempted. Conflicts met and resolved: **not observed**. Lazy loading and library-page JavaScript size remain unmeasured on the integrated tree.

## Merge 4 · `lane/b2-active-recall` (`2782f6b`)

Not attempted. Conflicts met and resolved: **not observed**. The selected `b2` branch, rather than rejected `b1`, remains the target.

## Merge 5 · `lane/c2-deconstruct` (`34b2a05`)

Not attempted. Conflicts met and resolved: **not observed**. The selected `c2` branch, rather than rejected `c1`, remains the target.

## Independent browser-test repair

The only source edit in this worktree is one wait in `frontend/tests/book-flow.spec.ts`: after checking `html[lang]`, the legacy-language test now waits until `.book-row` or the `.library-empty h2` text is visible before counting rows. On the initial library load, the former appears when books arrive and the latter only after loading finishes with an empty list. A read-only reviewer found no blocking issue in this one-line change. It is **uncommitted** because the same metadata denial prevents staging and committing.

## Acceptance I1–I7

| Gate | Result in this run |
|---|---|
| I1 · Five merge commits and unchanged `main` | **Blocked.** `integration` remains `42fbd36`; no merge commit. `main` was already `aab51c9` at start and was not changed here. |
| I2 · Backend suite and branch-count comparison | **Not run on an integrated tree.** The plan/handoff record earlier branch counts (main 158, hardening 159, active recall 150, deconstruct 157); those are prior branch evidence, not a measurement here. |
| I3 · Typecheck, build, chunk table and library bytes | **Partial.** Typecheck and build passed on the pre-merge tree with the one-line test edit. The integrated build and chunk measurement are unavailable. |
| I4 · Populated migration replay 1 → 12 and backups | **Not run.** Migrations 011 and 012 are not present on `integration`. |
| I5 · Browser suite and spec order | **Not run on an integrated tree.** The targeted legacy-language test was attempted, but Chrome exited `SIGABRT` before any browser assertion. The merged spec order and first-test isolation still need proof. |
| I6 · Diff check and conflict markers | `git diff --check` passed for the current edits. A merged-tree marker check is unavailable. |
| I7 · Per-merge evidence | **Recorded above**, including that conflict detection was not reached. |

## Local checks and limits

- `npm ci --cache /private/tmp/bsa-integration-npm-cache`: passed; local `frontend/node_modules` created.
- `uv sync --extra test --frozen --cache-dir /private/tmp/bsa-integration-uv-cache`: passed; private `.venv` created. The editable install regenerated `backend/book_study_assistant.egg-info/SOURCES.txt`; it was restored from `HEAD` without changing project source.
- `npm --prefix frontend run typecheck`: exit 0.
- `npm --prefix frontend run build`: exit 0 on the pre-merge tree (`tsc --noEmit && vite build`). This does not supply integrated chunk sizes.
- Playwright `--list book-flow.spec.ts --project=study-flows`: 7 tests discovered; the changed test parsed.
- Targeted Playwright run with `FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models`, `--project=study-flows -g 'legacy stored language is shown as Vietnamese'`: exit 1 at `browserType.launch`. Chrome exited `SIGABRT` before page load or any UI assertion. Ports 8766 and 8767 were free immediately before and after that run; the fake-provider test server left no listener. A later check found port 8766 held by a separate `j-book-questions` worktree process, which this run did not stop. Recheck both ports before future tests. This does not verify the new wait dynamically.
- `git diff --check`: exit 0 before the final report check.

No `backend/.env` exists in this worktree. No real provider call, commit or push was made. The new spec files on the selected feature branches create books in a shared test server, while the first `book-flow.spec.ts` test expects an empty library; ordering or isolation must be settled and then demonstrated in the full suite after merge.

## Safe continuation (Round 1 only)

Provide write access to the **existing** `.git/worktrees/integration` metadata directory. Then inspect `git status`, confirm no lock file, and merge the five selected lanes in the plan's order with normal Git commands. Preserve the one-line test repair and these records for a focused follow-up commit. Resolve both feature sets into the split frontend, extend replay through migrations 011 and 012, prove browser spec order/isolation, run I1–I6, and update this report with the actual conflict resolutions and measurements. Reconcile the already advanced `main` before anyone attempts its future fast-forward; do not reset it.

## Round 2 · separate clone · 2026-10-12

Status: **COMPLETE_WITH_CONCERNS**. This round used the separate full clone at `repo/`, starting from clean `integration` at `6927cba` (the Round 2 plan commit; `edd0ee1` is its parent). A scratch branch accepted an empty commit and was deleted before merging. Four selected branches were merged in the required order with ordinary `--no-ff` merge commits. Neither `main` nor any lane ref was moved; `origin` still has push URL `no_push`. No push or real model call was made, and there is no `backend/.env` in the clone.

Focused follow-up commits: `5350dde` reconciles study-mode navigation, populated replay coverage and Playwright ordering; `9ea43a1` updates the book-question lane records for migration 013. The final documentation commit records this result and the handoff.

### Merge 1 · active recall · `76e5ac6` from `origin/lane/b2-active-recall` (`2782f6b`)

Conflicts: `backend/app/provider_core.py`, `frontend/src/App.tsx`, `frontend/src/components/StudyPanel.tsx`, and `plans/book-study-mvp/decisions.md`. The provider retains both JSON response schemas. The old monolithic App additions were moved into the split Library/Workspace and `useWorkspaceState`: library practice count, saved practice tab, and lazy Quiz/Recall/Practice views. StudyPanel keeps the existing chapter/quiz behavior and adds repeat answers, free recall, and the practice queue. Both decision rows were retained. Migration `011_retrieval_practice.sql` remained 011.

### Merge 2 · quiz variety · `c40928d` from `origin/lane/i-quiz-variety` (`2632cbb`)

Conflict: `plans/book-study-mvp/decisions.md`; both decision rows were retained. The quiz overlap avoidance changes in the shared backend generation path were preserved without a new migration. No frontend behavior was added in conflict resolution.

### Merge 3 · book questions · `4268a45` from `origin/lane/j-book-questions` (`8951d33`)

Conflicts: `backend/app/api_books.py`, `frontend/src/App.tsx`, `frontend/src/components/StudyPanel.tsx`, and `plans/book-study-mvp/decisions.md`. The existing page mutation lock remains; the question scan uses the same book-level lock and refreshes after chapter replacement so page changes and question scans serialize. Notes from graded book answers were connected to the split Workspace/annotation hook. StudyPanel gained the lazy BookQuestionsView while retaining the other study modes. Both decision rows were retained. This lane's `012_book_questions.sql` was renamed to `013_book_questions.sql`, and its migration test and lane records were updated for the integrated order.

### Merge 4 · deconstruct · `5c7eb16` from `origin/lane/c2-deconstruct` (`34b2a05`)

Conflicts: `README.md`, `backend/app/api.py`, `frontend/src/App.tsx`, `frontend/src/api.ts`, `frontend/src/components/StudyPanel.tsx`, `frontend/src/locale.ts`, `frontend/tests/test_server.py`, and `plans/book-study-mvp/decisions.md`. The backend retained the existing page and question locks plus the deconstruct route. The split Workspace/Reader now forwards a selected PDF passage to the lazy DeconstructView; API, localization and fake-provider routes from both sides were kept. StudyPanel closes the other study modes when opening deconstruct and closes deconstruct when navigating from the practice queue. README and both decision rows were reconciled. `012_deconstruct.sql` remains 012; its isolated migration test copies migrations only through 012, because 013 depends on retrieval practice from 011.

### Integrated gates

| Gate | Result |
|---|---|
| M1 · merge history | `git log --first-parent --oneline edd0ee1..integration` shows the four merge commits above, preceded by the Round 2 plan commit; focused follow-up and final evidence commits are also on `integration`. The unfiltered log includes source branch ancestry. |
| M2 · backend | `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests`: **288 passed**, 70 warnings, 9.42 s. Pre-merge integration: **237 passed**. Lane-only reported counts: active recall **150**, quiz variety **166**, book questions **166**, deconstruct **157**; these are different branch snapshots, not additive totals. |
| M3 · frontend | `npm --prefix frontend run build` (includes `tsc --noEmit`): exit 0, 450 modules. Library HTML statically loads `index` 296,129 B and preloads `locale` 51,487 B: **347,616 emitted JS bytes**, 10,073 B above the plan's split-only 337,543 B. This is artifact size, not observed network transfer. Feature/reader/chat chunks remain lazy (table below). Vite warns that TextLayer exceeds 500 kB. |
| M4 · migrations | `001`–`013` are present in order: 011 retrieval practice, 012 deconstruct, 013 book questions. `test_migration_replay.py` passes **14/14** cases: populated starts at v1–v12 without a migration-history table plus a normal tracked v10 start with an existing quiz attempt and linked note. Final row counts, content, foreign keys, migration history and every intermediate backup/version/mode are asserted; backups 011–013 have mode 0600. |
| M5 · browser | `npx playwright test --list` discovers 13 tests in six spec files, ordered below. A targeted run of the first `book-flow` test stopped at `browserType.launch`: headless Chrome exited `SIGABRT` before page load or any assertion. The full browser suite and visual states are **unverified**. Ports 8766/8767 had no listener before or after the attempt. |
| M6 · repository checks | `git diff --check` passed; `git grep -n -E '^(<<<<<<<|>>>>>>>)'` returned no marker. |
| M7 · records | Each merge's conflicts/resolution are above; this Round 2 evidence and the handoff Result are committed on `integration`. |

The first two attempts to run the complete backend suite used bare `pytest` and failed during collection because the repository's `scripts` package was absent from Python's import path. Using the documented README command with `PYTHONPATH=backend` passed all 288 tests; no tests were skipped or weakened to resolve the collection error. The isolated replay test also passed 14/14.

| Built JS chunk | Bytes |
|---|---:|
| Library entry `index` | 296,129 |
| Preloaded `locale` | 51,487 |
| Workspace | 85,879 |
| ChatView | 166,272 |
| TextLayer | 630,199 |
| QuizView | 12,657 |
| RecallView | 5,051 |
| PracticeView | 3,544 |
| BookQuestionsView | 8,899 |
| DeconstructView | 11,157 |
| AddBookDialog | 8,263 |
| EditPagesDialog | 7,015 |
| SettingsDialog | 9,789 |

Playwright discovery order from `npx playwright test --list` (discovery is not proof of runtime completion):

1. `book-flow.spec.ts` · eight tests. Its first test expects an empty library; the reprocess case was moved after it and given distinct PDF bytes.
2. `book-questions.spec.ts` · one test.
3. `capture-v7.spec.ts` · one test, skipped unless `BOOK_STUDY_CAPTURE_V7=1`.
4. `deconstruct-flow.spec.ts` · one test.
5. `retrieval-practice.spec.ts` · one test.
6. `brand-theme.spec.ts` · one test, on its own port and temporary database.

`study-flows` depends on the `book-flow` project and `workers: 1` prevents its tests from racing on the shared port 8766 database. `brand-theme` uses port 8767. This config proves intended order, not an observed browser run. The attempted command set `FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models` and selected the first `book-flow` test; Chrome failed before that test loaded the app. An independent read-only review found no confirmed blocking code issue; the reviewer identified the missing Round 2 records, which this section and the handoff address.

The same review flagged an **unmeasured** performance risk: `/api/books` computes practice state for each book, leading to queries by chapter even when no attempt exists. The integration did not benchmark library latency. No performance fix was made because it would exceed the four-lane merge scope without measured evidence.
