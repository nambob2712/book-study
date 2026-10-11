# Integration evidence

Status: **BLOCKED** · 2026-10-11 · Branch `integration` · No push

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

## Safe continuation

Provide write access to the **existing** `.git/worktrees/integration` metadata directory. Then inspect `git status`, confirm no lock file, and merge the five selected lanes in the plan's order with normal Git commands. Preserve the one-line test repair and these records for a focused follow-up commit. Resolve both feature sets into the split frontend, extend replay through migrations 011 and 012, prove browser spec order/isolation, run I1–I6, and update this report with the actual conflict resolutions and measurements. Reconcile the already advanced `main` before anyone attempts its future fast-forward; do not reset it.
