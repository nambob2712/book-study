---
title: "UI declutter: three groups of UI/UX fixes for Book Keeper"
description: "Make the reading and study screens quieter and clearer without new features, in three phases a smaller model can execute step by step."
status: completed
priority: P2
effort: 5h
branch: main
tags: [frontend, refactor]
blockedBy: []
blocks: []
created: 2026-10-21
---

# Plan: UI declutter

> Tóm tắt (VI): Ba nhóm cải thiện giao diện từ bản rà UI/UX ngày 2026-10-21, viết để Claude Haiku 5.5
> làm theo từng bước. Nguyên tắc chung: **bớt trước khi thêm**. Mỗi bước có tệp, đoạn mã và lệnh kiểm tra
> cụ thể; nếu một lệnh kiểm tra không đạt thì dừng lại, không tự đoán cách sửa.

## Outcome

The library, reader and study panel show less technical text, put the main action first, and stay usable
at phone width. No feature is added or removed, no data or API changes.

## Rules for the executor (read before phase 1)

1. Do the phases in order: [phase 1](phase-01-quick-wins.md), [phase 2](phase-02-chapter-settings-quiz.md),
   [phase 3](phase-03-narrow-and-reader.md). Inside a phase, do the tasks in order.
2. Change only the files a task names. Never edit `backend/`, `prompts/`, `eval/`, `data/`, `macos/`,
   `backend/.env` or any file under `plans/` other than this folder.
3. Use the exact code given. Where a task says "Find" and "Replace", the Find text is copied from the
   file; if it is not found exactly once, that is a failed check: follow the Failure Protocol.
4. Work from the repository root: `/Users/nambob/Projects/portfolio/03-book-study-assistant`.
5. Browser checks need Chrome and WebKit, which cannot start inside the Claude Code sandbox. Run every
   `playwright` and `webkit-smoke` command with the sandbox disabled. A `SIGABRT` or
   `MachPortRendezvous` error means the sandbox was on; rerun outside it. It is not a test failure.
6. The user's Book Keeper app is running and serves `frontend/web-out` from this checkout on port 8765.
   Building changes what that app shows after a reload. Do not stop it, do not use port 8765.
7. Do not commit, push, install packages, or change test files beyond the edits a task lists.
8. Every phase file contains a Failure Protocol. It applies to every Verify step.

## Design rules for this work (the user's constraint: a less cluttered interface)

- Remove before adding. A new element must replace or merge an existing one.
- No new colours, fonts, icon sets, shadows or dependencies. Use the existing CSS variables.
- One primary action per area. Destructive actions are quiet and last.
- Technical detail (tokens, effort levels, providers, label uncertainty) goes behind a disclosure or a
  tooltip, not in the main view.
- Keep: the milk-yellow current-chapter fill and "you are in" hint (an approved brand decision in
  `plans/brand-theme/plan.md`), every accessible name the tests use, `.quiz-history-dot`,
  `.settings-runtime-list`, the budget sentence format.

## Phases

| Phase | What changes | Files | Gate |
|---|---|---|---|
| [1 · Quick wins](phase-01-quick-wins.md) | Library row, cost format, reader page line, add-book summary, heading focus ring, practice affordance, quick-question reason, processing percent | `locale.ts`, `Library.tsx`, `PdfReader.tsx`, `AddBookDialog.tsx`, `PracticeView.tsx`, `ChatView.tsx`, `Workspace.tsx`, `styles.css`, new `frontend/tests/ui-declutter.spec.ts`, two lines in `retrieval-practice.spec.ts`, one line in `book-flow.spec.ts` | 5 new tests pass; full suite 28 passed, 1 skipped; WebKit smoke passes |
| [2 · Chapter, Settings, quiz](phase-02-chapter-settings-quiz.md) | Map-language bar only when it differs; chapter card shows content first and one row of activities, hides the summary while practising; Settings gets a closed "Nâng cao" section; plainer quiz labels | `StudyPanel.tsx`, `SettingsDialog.tsx`, `QuizView.tsx`, `locale.ts`, `styles.css`, the new spec, two lines in `book-flow.spec.ts`, one line added to `retrieval-practice.spec.ts` | 8 tests in the new spec; full suite 31 passed, 1 skipped; WebKit smoke |
| [3 · Narrow screens and reader toolbar](phase-03-narrow-and-reader.md) | Toolbar names the current chapter instead of "PDF gốc"; at ≤760 px the header and toolbar take less height | `PdfReader.tsx`, `styles.css`, the new spec | 10 tests in the new spec; full suite 33 passed, 1 skipped; WebKit smoke |

## Acceptance (whole plan)

- `npm --prefix frontend run typecheck` exits 0.
- `npm --prefix frontend run test:e2e` prints `33 passed` and `1 skipped` and no `failed`.
- `python3 scripts/webkit-smoke.py` prints `WebKit smoke passed`.
- `git status --short` lists only the files named in the three phases, this plan folder (plus the untracked
  `plans/japanese-video/`, `video-japanese/`, `docs/video-script-ja.md` and the modified
  `docs/video-script-hybrid-answering.md`, which belong to another task and must stay untouched).
- At 375 × 812 the first PDF page starts at y ≤ 270 px. Measured before this plan: 333 px; with the
  planned CSS injected into the current build: 252 px.

## Deliberately left out (to keep the interface lean)

- Page thumbnails or a page scrubber in the reader: they would add a new panel.
- Removing the yellow current-chapter fill: brand decision, kept.
- Collapsing the page-review grid in the add-book dialog: reviewing excluded pages is the dialog's job.
- A count badge on the "Cần luyện lại" tab: the open book's count is not refreshed after practice, so
  it would show stale numbers. The library already shows the count.
- Opening each study activity as a separate screen: larger refactor with test rewrites; hiding the
  summary while practising solves the long-scroll problem with less change.

## Handoff

This plan is written for a downstream executor (Claude Haiku 5.5). Each phase carries its own Failure
Protocol: stopping on a failed check is the intended behaviour, not a stall. When all three phases pass,
report the final command outputs and `git status --short`; Claude reviews and commits.

## Result (2026-10-21)

- All three phases applied to `main` at `aa3fef5` without committing. Changed files: the components,
  `locale.ts`, `styles.css`, the three test files, `plans/book-study-mvp/decisions.md`, and this folder.
- Gates, each run outside the sandbox: phase 1 spec 5/5 and full suite 28 passed, 1 skipped; phase 2 spec
  8/8 and full suite 31 passed, 1 skipped; phase 3 spec 10/10 and full suite 33 passed, 1 skipped. WebKit
  smoke passed after each phase. Typecheck and build passed after each phase.
- Phone width (375 × 812, the shipped build): first PDF page starts at y 252 px (was 333 px).
- Before execution, the same steps were applied to a throwaway worktree of `aa3fef5`. It exposed four
  places where the plan's own test edits were wrong. Those edits are now part of the phases. A fifth
  change came from the brand test: the logo stays visible at narrow widths.
- Not done: no commit; no screen-reader pass; no check of the user's real library.
