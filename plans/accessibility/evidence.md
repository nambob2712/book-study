# Accessibility implementation evidence

Status: **COMPLETE_WITH_CONCERNS — third browser run pending** · 2026-10-13 · branch `lane/m-accessibility`

The source changes and automated specs in [plan.md](plan.md) are implemented. Claude's second Chrome run closed the contrast, Settings focus, and scan-progression findings. It found a toast-list violation and a keyboard tab-navigation failure, both addressed in this lane pending a third Chrome run. The browser is prohibited in this Codex sandbox, so this record does **not** claim a passing axe rerun, visual pass, screen-reader pass, or WCAG conformance. No real provider was called.

## A1. Findings from source review

| Criterion | Where | Source-visible problem | Change |
|---|---|---|---|
| 1.3.1, 4.1.2 Name, role, value | `App.tsx`, `Library.tsx`, `Workspace.tsx`, `AddBookDialog.tsx`, `EditPagesDialog.tsx`, `SettingsDialog.tsx` | The file input, progress, mobile pane choice, page inclusion, split value, and price column relationships were incomplete or not announced as state. | Added an accessible name to the file input, progressbar values, pressed state, splitter range values, page inclusion names/pressed state, and column scopes. Pages outside the selected range are disabled. |
| 1.3.1 Structure | `StudyPanel.tsx`, `ChatView.tsx`, `QuizView.tsx`, `RecallView.tsx`, `DeconstructView.tsx` | Chapter buttons and nested study sections did not form a clear heading sequence. | Exposed chapter titles as headings and placed child sections underneath them. Kept the existing quiz question `h4` required by an unmodified test, with accessible level 5 under its section. |
| 4.1.3 Status messages | `App.tsx`, `Library.tsx`, `StudyPanel.tsx`, `PdfReader.tsx`, `DeconstructView.tsx` | Library/overview errors, PDF page changes, and repeated deconstruct grades could be silent. | Added status or alert semantics and a page announcement; reset the grade announcement before a new grade. Toasts use Radix's built-in hidden live announcer, and existing quiz, recall, practice, and book-question live messages remain. |
| 2.4.3 Focus order | `DialogShell.tsx`, `App.tsx`, `Library.tsx`, `SettingsDialog.tsx`, `EditPagesDialog.tsx` | State-opened Radix dialogs have no `Dialog.Trigger`, so Radix had no trigger to return focus to. | Captured the opener before dialog autofocus, restored it on close, and used the visible main heading when the opener disappeared. Add-book and nested confirmations pass explicit opener refs. Radix continues to provide modal focus trapping. |
| 2.4.3 Focus order | `Library.tsx`, `Workspace.tsx`, `QuizView.tsx`, `BookQuestionsView.tsx`, `RecallView.tsx`, `PracticeView.tsx`, `NotesView.tsx`, `DeconstructView.tsx` | Navigation, confirmation dismissal, grading, retry cancellation, and rows removed after actions could leave focus in removed content. | Focus the new view heading, surviving question/result heading, initiating control, or search field as appropriate. Deconstruct step changes and grading focus the step heading. |
| 2.1.1 Keyboard, 2.4.3 Focus order | `PdfReader.tsx`, `ChatView.tsx`, `useWorkspaceState.ts` | The PDF had no keyboard page target; selection actions and editor/outline dismissal could lose focus. Global Escape could affect the PDF from an open dialog. | Made the PDF stage focusable with arrow-key paging, restored outline/annotation focus, scoped Escape to the reader, and routed selected-text Explain/Ask focus to visible chat history, input, or selected quote, including mobile and lazy loading. |
| 2.1.1 Keyboard, 4.1.2 Name, role, value | `Workspace.tsx` | The split separator was focusable but did not expose its value or support range endpoints. | Added range values, prevented arrow-key page scrolling, and supported Home/End. |
| 2.4.7 Focus visible | `styles.css` | `.tab-content { outline: none }` suppressed visible focus on a keyboard-focusable Radix tab panel. | Removed that rule so the existing global focus indicator applies. |
| Plan target size: 24 × 24 CSS px | `styles.css`, `PdfReader.tsx` | Splitter, PDF annotations, page-range thumbs, selected quote dismissal, Think deeper checkbox, and annotation delete could have smaller interactive targets. | Set 24 px hit areas. The annotation keeps its original visible mark and has a transparent hit button of at least 24 px. |
| Plan narrow widths | `styles.css` | Six fixed grid tabs could clip names in a narrow study pane. | Used native horizontal scrolling and nonwrapping tab labels at all widths, preserving the current layout. |
| A2 automated coverage | `frontend/tests/zz-accessibility.spec.ts`, `frontend/tests/zz-keyboard.spec.ts` | No automated accessibility scan or keyboard study walk-through existed. | Added 4 language/scheme axe cases with 20 scan points each and one keyboard study flow. Each case uploads its own unique PDF; its deconstruct title starts with `deconstruct-flow` as the fake provider requires, so no earlier test data is needed. The tests create no screenshots. |

## A2–A3. Verification performed

| Command (from repository root unless noted) | Result |
|---|---|
| `UV_CACHE_DIR=/private/tmp/book-keeper-uv-cache /Users/nambob/.local/bin/uv venv .venv` and `UV_CACHE_DIR=/private/tmp/book-keeper-uv-cache /Users/nambob/.local/bin/uv pip install --python .venv/bin/python -e '.[test]'` | Passed; isolated Python environment. |
| `npm_config_cache=/private/tmp/book-keeper-npm-cache npm ci` in `frontend/` | Passed. `@axe-core/playwright` and `@types/node` are development dependencies only. |
| `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` | **292 passed**, 68 warnings, no failures (27.82 s). No backend source or existing test was edited. |
| `npm run typecheck` in `frontend/` | Passed initially and after each repair round, including 2026-10-13. |
| `npm run build` in `frontend/` | Passed initially and after each repair round, including 2026-10-13; 450 modules transformed. Vite reported the existing large-chunk advisory. |
| `./node_modules/.bin/tsc --ignoreConfig --noEmit --target ES2022 --module ESNext --moduleResolution Bundler --skipLibCheck --types node --strict --allowSyntheticDefaultImports tests/zz-accessibility.spec.ts tests/zz-keyboard.spec.ts` in `frontend/` | Passed initially and after each repair round, including 2026-10-13. The app `tsconfig.json` excludes `tests`, so this separate command is necessary. |
| `./node_modules/.bin/playwright test --list` in `frontend/` | Passed: 18 tests in 8 files. The 4 axe cases and 1 keyboard case appear in `study-flows` after `book-flow.spec.ts`. This discovers tests; it does not run a browser. |
| `git diff --check` | Passed. |

## A4. Chrome round one and repairs

Claude ran the five new cases in Chrome on 2026-10-12: **5 failed, 8 existing dependency tests passed**. The exact failures are in [browser-run-1.txt](browser-run-1.txt), with the review in [review-claude.md](review-claude.md). All four axe scenarios reached the add-book scan and found serious `color-contrast` violations on excluded-page text, then stopped at a hard Settings focus-return failure. The keyboard scenario stopped before the keyboard walkthrough because it could not find “Nhớ lại tự do” during setup. Later axe scan points, including edit-pages, were therefore not observed.

| Finding | Repair | Confidence before Chrome rerun |
|---|---|---|
| 1. Excluded thumbnail text contrast | Removed `.thumbnail-excluded { opacity: .6 }`, retained a distinct alternate surface and added a dashed border. Overrode generic disabled-button opacity for thumbnails, including edit-pages items outside the selected range. The three text classes are shared by add-book and edit-pages. | **Chrome round 2 closed:** no `color-contrast` violation at any scan point in either language or scheme. The original CSS opacity attenuated all child text. Static contrast against the excluded background is **12.56/6.06/5.51:1** in light and **12.18/6.87/6.97:1** in dark for caption/uncertain/reason. |
| 2. Settings opener focus | Capture each opener in `App.tsx` at the click that requests Settings or edit-pages. Pass that captured element to their Suspense shell, real dialog, and lazy-load error shell. Add-book already captured its opener; its error shell now receives it too. Settings entry points in the header, overview, chapters, and chat pass their actual button. Nested confirmations keep their estimate-button refs. | **Chrome round 2 closed:** no focus assertion failed. The original fallback/remount mechanism remains an inference from the source rather than a captured focus trace. |
| 3. Keyboard setup | Wait for “Chapter One” and its ready status, expand the chapter with the existing keyboard `activate` helper, then wait for the recall button before navigating back to the library. The keyboard walkthrough after that navigation still uses keyboard activation. | **Chrome round 2 reached line 57:** the revised setup found free recall and the test advanced into keyboard navigation. Which missing precondition caused the first timeout remains an inference. |
| 4. Stopped axe scans | Made the four per-step focus-return checks `expect.soft` with distinct labels. Kept visibility and progression checks hard. | **Chrome round 2 closed:** all four axe scenarios ran through their later scan points. |

## A5. Chrome round two and repairs

Claude ran the same 13-test Chrome command on 2026-10-13: **5 new cases failed, 8 existing dependency tests passed**. [browser-run-2.txt](browser-run-2.txt) records the failures; [review-claude.md](review-claude.md) has the two Required findings, and the three `browser-run-2-context-*.md` files record the failure snapshots. Each language/scheme axe case reached the end and reported a serious `list` violation at the same six scan points after a toast. The keyboard case passed chapter setup and failed at `zz-keyboard.spec.ts:57` when two consecutive ArrowRight presses did not select “Chương”.

| Finding | Repair | Confidence before Chrome round three |
|---|---|---|
| 5. Toast breaks list semantics | Removed `role="status"` from `Toast.Root` in `App.tsx`. In the installed Radix Toast 1.2.0 source, `Toast.Viewport` renders an `<ol>`, `Toast.Root` renders its child `<li>`, and a separate visually hidden `ToastAnnounce` portal emits `role="status"` with `aria-live="assertive"` for the default foreground toast. `Toast.Title` supplies its announcement text. | **Proven structural cause and announcement path from local source:** the extra role replaced the `<li>` list-item semantics, while Radix's separate announcer remains after removal. No post-repair axe or manual screen-reader result exists yet; absence of the violation and audible announcement in Chrome remain **hypotheses** until checked. |
| 6. Tab arrows in keyboard walk-through | The spec now waits for focus and selection after every arrow instead of sending two arrows before Radix's queued focus move completes. It traverses all six tabs with ArrowRight, returns with ArrowLeft, then reaches “Chương” for the study flow. After each arrow it asserts that the PDF page and splitter value stay unchanged. No mouse step was added to the keyboard portion. | **Hypothesis for the observed failure:** the installed Radix roving-focus source handles arrows with `setTimeout(() => focusFirst(...))`, so the immediate second key can act on the old focused tab. Source inspection proves the PDF's window handler exits for targets outside the reader, and the splitter handles keys only when focused; horizontal tab scrolling is CSS and does not intercept keys. Chrome must verify the revised walk-through. |

## A6. Remaining checks for Claude

The sandbox rule in [plan.md](plan.md) forbids starting a browser here. Claude needs to rerun the focused Chrome specs and inspect the `list` axe results, toast announcement, tab focus/selection, and unchanged PDF page/splitter value. The prior Chrome runs did not include a manual screen-reader pass or visual inspection at 375 px and the narrowest split. This repair round ran no browser and made no claim that the five cases pass.

Claude should run these from `frontend/` after checking that ports 8766 and 8767 are free and without setting `EVIDENCE_SCREENSHOTS` or `BRAND_SCREENSHOTS`:

```sh
lsof -nP -iTCP:8766 -sTCP:LISTEN
lsof -nP -iTCP:8767 -sTCP:LISTEN
FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models ./node_modules/.bin/playwright test --project=study-flows tests/zz-accessibility.spec.ts tests/zz-keyboard.spec.ts
FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models npm run test:e2e
```

An empty `lsof` result is expected for a free port. If either port is owned by another process, do not stop it without its owner's permission. After the focused and full browser runs, inspect the 375 px and narrowest split views, follow focus through both languages, and perform a manual screen-reader pass. Return exact failing view, language, scheme, and trace to this lane for repair. No commit or push was made.
