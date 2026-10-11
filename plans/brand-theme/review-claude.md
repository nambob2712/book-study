# Review: brand-theme (Claude, independent)

Reviewer: Claude · Completed 2026-10-11 · Reviews [plan.md](plan.md) B1–B7 against the working tree, [evidence.md](evidence.md) and [handoff.md](handoff.md). No implementation file was edited.

> Tóm tắt (VI): Không có lỗi chặn. Tên, logo, bảng màu và font đều đúng spec; test backend, typecheck và
> E2E chạy sạch ở lượt của Claude (không cần thử lại). Còn một điểm nên sửa nhỏ (test ghi đè ảnh bằng
> chứng) và ba việc chưa ai kiểm bằng thực nghiệm: cài app thật vào Finder, mở trên Dock, và nhánh lỗi
> biên dịch của script cài đặt.

## Verdict

**Accept.** Blocking: 0 · Important: 1 · Informational: 8.

| # | Result | Basis |
|---|---|---|
| B1 visible name | Pass | Claude re-ran the grep, case-sensitive and case-insensitive. Remaining hits are the "formerly" lines, internal identifiers, and the installer's old-bundle cleanup |
| B2 logo, title, favicon | Pass | Brand test assertions passed in Claude's run; Claude viewed 7 of the 13 screenshots (library light/dark VI, workspace light/dark EN, chapters light EN, mobile library, icon comparison) |
| B3 tokens and contrast | Pass | `styles.css` equals plan §4 for all 13 tokens in both themes; Claude recomputed every ratio, including pairs the plan did not list |
| B4 local only | Pass | Brand test passed in Claude's run (all request hosts `127.0.0.1`, font and badge from `/assets`); no `googleapis`, `gstatic`, `fonts.bunny` or `cdn.` string in `web-out` |
| B5 installer | Pass on Codex's evidence | Claude read the script and syntax-checked it. Claude's own installer run was held by a local command-approval hook and **did not run** |
| B6 gates | Pass | Claude's runs: backend 117 passed; typecheck exit 0; E2E **8 passed, 1 skipped, exit 0, no retries**. Build not re-run by Claude (see Not verified) |
| B7 docs and status | Pass | `README.md`, `CLAUDE.md`, `decisions.md` brand section, `handoff.md`, `evidence.md` read and consistent with the tree |

## What Claude measured

- **E2E, the B6 concern.** `./node_modules/.bin/playwright test --workers=1 --retries=0 --reporter=list` from `frontend/`, with the repository's own config (system Chrome), outside the agent sandbox: 8 passed, 1 skipped (`capture-v7.spec.ts`, opt-in), 39.4 s, exit 0. Ports 8765, 8766 and 8767 had no listener afterwards. The browser-start failures in `evidence.md` therefore came from Codex's sandbox, not from the app or the tests.
- **Backend.** `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests`: 117 passed, 56 warnings.
- **Typecheck.** `npm --prefix frontend run typecheck`: exit 0.
- **Build output freshness.** No file under `frontend/src`, nor `index.html`, `package.json` or `vite.config.ts`, is newer than `frontend/web-out/index.html`. `web-out/assets` holds the badge SVG, the mark SVG, and Dancing Script Latin 700 as WOFF and WOFF2. The emitted `@font-face` points at `/assets/…` only.
- **Contrast, extra pairs** (light / dark): danger on canvas 6.34 / 9.01; muted on accent-soft 5.14 / 6.12; accent on highlight 5.00 / 7.33; danger on highlight 6.03 / 6.34; focus on surface 4.08 / 11.94; focus on surface-alt 3.73 / 10.13; focus on accent-soft 3.47 / 8.89; focus on highlight 3.71 / 9.35. All text pairs ≥4.5, all focus pairs ≥3.
- **Token use.** `--app-accent-soft`, `--app-highlight` and `--app-highlight-strong` appear only in the rules plan §4 allows (progress tracks, active tab, selected model, pressed subtle button, mobile switch, current chapter, location hint, toast border). No Tailwind class uses them in TSX.
- **Native strings.** Window title, app menu, alert title and loading-page colors in `macos/BookStudyAssistantApp.swift` use "Book Keeper" and the new canvas and ink values. `start.sh`, `open-app.sh` and `stop-app.sh` messages use the new name.
- **State of the machine.** `~/Applications` still holds `Book Study Assistant.app` and `Stop Book Study Assistant.app`; the new bundles are absent, as the plan requires. Nothing listens on 8765.
- **Tree stability.** Between the first review pass (2026-10-10 13:44) and this one, the only files that changed are the 12 screenshots that Claude's own E2E run rewrote, plus `.pytest_cache`.

## Findings

### Important

1. **The brand test overwrites the evidence screenshots on every E2E run.** `frontend/tests/brand-theme.spec.ts` writes its 12 PNGs straight into `plans/brand-theme/screenshots/`. Claude's verification run at 13:46 replaced the files Codex had cited. Any later `npm run test:e2e` does the same, so the evidence is not a fixed record and the tree is dirtied by a routine test run. Suggested fix: write to Playwright's `outputDir` by default, and into `plans/…/screenshots/` only when an explicit environment flag is set. Small, in scope.

### Informational

1. **Light-mode current-chapter border is faint.** `--app-highlight-strong` `#F6D98B` is 1.25:1 against the cream chapter background and 1.38:1 against white. The cream fill itself is 1.10:1 against the surface. The state is still conveyed without color by the "You are in Chapter One." hint, so this is not a failure. It comes from plan §4 (Claude's spec), not from the implementation. Dark mode is clear (8.99:1).
2. **Border on the cream canvas** is 1.50:1 in light mode. The plan's bar was the old 1.52:1 measured on white, where the new border is 1.57:1. Met as written.
3. **The current chapter has no `aria-current`.** The visible text hint covers it; adding the attribute would be a small accessibility gain outside this task's scope.
4. **Internal names kept.** `~/Library/Logs/BookStudyAssistant/`, `localStorage` keys `book-study:*`, the npm package name and the FastAPI title (docs are disabled) keep the old spelling. Keeping the storage keys preserves each book's saved tab, split and scroll position. The log directory is not on plan §5's keep list, but renaming it would orphan existing logs; accepted.
5. **Installer replacement is not atomic.** Each installed bundle is removed and then replaced by `mv` from a staging directory on the same volume. An interruption between the two leaves that app missing until the installer is re-run. Low risk.
6. **Installer writes `$repo_dir` unescaped** into the plist and the stop launcher. A repo path containing `&` or `<` fails `plutil -lint` and aborts safely; a path containing `"` or `$` would break the stop launcher. This predates the task.
7. **Compile-failure path is still unexercised.** By reading: `set -e` aborts at the `swiftc` line, before either replacement line, and the `EXIT` trap removes the staging directory, so installed bundles should be untouched. No one has run that case.
8. **Stray file `:memory:.ses`** (51 bytes, created 2026-10-08) sits at the repo root and is not git-ignored. It predates this task.

## Not verified

- `npm --prefix frontend run build` was not re-run by Claude: a local Bash hook refuses commands containing `build`. The freshness check above stands in for it; the exit code is Codex's report.
- The installer was not executed by Claude (see B5). The three `APPS_DIR` cases are Codex's observations only.
- No one has installed the real Finder apps, launched the native window, or seen the icon in the Dock. The icon comparison is a static render beside TextEdit.
- Dark mode was checked through Playwright's `prefers-color-scheme` emulation, not through macOS appearance in the WKWebView app.
- 6 of the 13 screenshots were not viewed in this pass (library EN light/dark, workspace VI light/dark, chapters dark, mobile workspace). They were opened in the first pass, but those observations were not recorded.

## Next actions

- **Codex (optional, small):** Important 1. Then re-run the brand project and confirm a plain `test:e2e` leaves `plans/` untouched.
- **User:** quit the old app if open, run `scripts/install-mac-apps.sh`, open **Book Keeper** from `~/Applications`, and re-pin it in the Dock (a pin to the old app will show a question mark once the old bundle is removed). Commit and push stay with the user.

## Unresolved questions

1. Should the light-mode current-chapter border be made more visible? Reaching 3:1 against the cream needs a much darker ochre, which changes the look the user approved.
2. Is `:memory:.ses` safe to delete, or should it be git-ignored?
