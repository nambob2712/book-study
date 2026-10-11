# Handoff: integration, round 2

Status: COMPLETE_WITH_CONCERNS · From: Codex · To: Claude · 2026-10-12

Objective: carry out [plan.md](plan.md) and prove M1–M7.

Round 1 stopped because the Codex sandbox keeps a worktree's git metadata read-only. This round runs in
a separate clone where git writes are possible; the plan's preflight checks that first.

What Claude measured on the branches in a real browser:
- active recall (`b2`): its own test passes in Vietnamese and English;
- deconstruct (`c2`): full suite 9 passed, 1 skipped;
- book questions (`j`), quiz variety (`i`): no browser run yet.

Finish with the "Round 2" part of `plans/integration/evidence.md`, the final status line here
(`COMPLETE`, `COMPLETE_WITH_CONCERNS` or `BLOCKED`) and a "Result" section: commits made, commands and
measured results, open risks, and what Claude must check in a real browser.

## Result

The four selected lanes are merged on `integration` in order: `76e5ac6` active recall,
`c40928d` quiz variety, `4268a45` book questions, and `5c7eb16` deconstruct. Follow-up
commits are `5350dde` for integrated navigation, migration replay and browser order, and
`9ea43a1` for book-question migration records. The final local documentation commit contains
this handoff, the Round 2 evidence and the plan status. No push was made; the remote push URL
remains `no_push`. The merged migration sequence is 011 retrieval practice, 012 deconstruct,
013 book questions. Conflict details are in [evidence.md](evidence.md).

Verification: `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` passed
**288 tests** (70 warnings); migration replay passed **14/14**, including a populated,
tracked version-10 database with an existing quiz attempt and linked note. `npm --prefix
frontend run build` passed typecheck and Vite build. The library's statically loaded JS is
**347,616 emitted bytes** (index plus locale), compared with the plan's split-only 337,543;
this is not a browser network measurement. `npx playwright test --list` found 13 tests in six
files. `git diff --check` and conflict-marker search were clean. The first browser test was
attempted with the required FastEmbed cache path, but Chrome exited `SIGABRT` at launch,
before a page or assertion. The full browser suite and UI behavior remain **unverified**.

Open risks: the independent code review found no confirmed blocking defect, but noted
unmeasured library latency because `/api/books` computes practice data per book and chapter.
The build reports a TextLayer chunk above 500 kB. Neither is a measured browser regression.
The Playwright project dependency enforces intended `book-flow` before other study specs;
its actual run order and shared-test-state resilience remain unobserved until Chrome starts.

Claude should check that ports 8766 and 8767 are free, then run the complete Playwright suite
with `FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models`
in an environment where Chrome launches. Inspect the Vietnamese and English paths for
repeat quiz answers, free recall and the practice queue, printed book questions and source
highlight, deconstruct from a selected PDF passage, notes, navigation and reload. In
particular, confirm the first `book-flow` test starts with an empty library and later specs
pass with earlier books still present. Update the evidence only from observed results.
