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

### Round 3 result

Commit `1f0e2f4` fixes the browser finding below. Grading itself did not change the PDF page:
the test pressed the answer's source chip after grading. That moved the reader to PDF 4, and
`StudyPanel` then auto-expanded the chapter containing PDF 4, unmounting the open question
card in Chapter One. The panel now follows the reader only until the learner chooses a chapter
or uses a chapter's study view or page chip. After that, the chosen chapter stays open while
the PDF's current-chapter hint still follows the page. A changed book, page revision or chapter
outline invalidates the choice; a changed chapter outline also closes chapter-specific views.

The book-question browser spec now asserts that grading leaves the reader on PDF 2 with the
question, feedback and Save button visible, and that the same card remains visible after its
answer chip opens PDF 4. It starts from a chapter auto-expanded by PDF 2. Free-recall and
deconstruct specs check that their views survive a reader move to Chapter Two and a source-chip
return to Chapter One; deconstruct checks both Vietnamese and English. These are assertions
prepared for the next browser run, not observed browser results.

Local checks: backend **288 passed** (70 warnings); frontend typecheck and build passed (450
modules; the existing TextLayer size warning remains); the library's index plus preloaded
locale remain **347,616 emitted JS bytes**. Playwright `--list` found **13 tests in six files**.
`git diff --check` and the conflict-marker search were clean. A malformed attempt to list
Playwright tests launched them from the clone root without the repository config; it failed
before UI assertions with invalid URLs or missing Chromium, and its generated artifacts were
removed. It is not a browser verification run.

Claude should check ports 8766 and 8767, then run the three changed specs and the full suite
with the repository Playwright config and
`FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models`.
From `repo/frontend`, the focused command is
`FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models ./node_modules/.bin/playwright test tests/book-questions.spec.ts tests/deconstruct-flow.spec.ts tests/retrieval-practice.spec.ts`.
From `repo/`, the full command is
`FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models npm --prefix frontend run test:e2e`.
Confirm the question card and Save button after PDF 4, source highlights, free-recall and
deconstruct state after cross-chapter navigation, and the existing spec order. The prior
**11 passed, 1 failed, 1 skipped** result remains the last valid browser measurement.

## Round 3: browser findings from Claude (2026-10-12)

Claude ran the full browser suite on `925286f` in this clone, outside the sandbox, with the repository's
own config: **11 passed, 1 failed, 1 skipped** (4.7 minutes). Also measured: the new migrations replayed
on a temporary copy of the user's real database (version 10 → 13) with no row count changed, backups
011–013 written, integrity and foreign keys clean.

### Failing test

`tests/book-questions.spec.ts:18` "printed questions are graded and revisited in Vietnamese and
English" times out at line 76:

```
await question.getByRole("button", { name: l.save }).click();
waiting for locator('.chapter-section').filter({ hasText: 'Chapter One' }).first()
  .locator('.book-question').getByRole('button', { name: 'Lưu bài làm vào Ghi chú' })
```

The two assertions just before it pass: one attempt exists and its grade is `partly`. The page snapshot
at the timeout shows:

- the PDF page field reads **4** (the answers page of the fixture);
- in the Chapter tab the expanded section is **"Answers to the Practice Questions · PDF 4–4"**, showing
  its own buttons (chapter start, comprehension check, free recall, deconstruct an example);
- **"Chapter One" is collapsed**, so its `.book-question` card and the save button are not in the page.

So after an answer is graded, the reader ends up on the answer's page and the Chapter tab follows the
reader to that chapter, collapsing the chapter the learner was working in. A learner would lose the
card they just answered, with its feedback and the save button.

### What to do

1. Find why the reader moves to the answer page after grading (an automatic jump on reveal, or the
   expanded section being tied to the current page) and fix the cause in the product, not the test:
   grading and revealing the book's answer must leave the learner's open chapter and question card in
   place. The reader may move only when the learner presses a page chip, and pressing one must not
   collapse the section they opened.
2. Check the same hazard in the deconstruct and free-recall views, whose page chips also move the reader.
3. Add or adjust assertions so this is covered: after grading, the question card, its feedback and the
   save button are visible; after pressing the answer's page chip, they still are.
4. You cannot run a browser here. Reason from the code, cover what you can with component-level or
   backend tests, and list exactly what Claude should re-run. Commit on `integration` in this clone.
   Update the "Result" section.
