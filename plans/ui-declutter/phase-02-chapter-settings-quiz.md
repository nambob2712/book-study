# Phase 2: Chapter card, Settings, quiz labels

Status: completed (gate passed 2026-10-21: spec 8/8, full suite 31 passed and 1 skipped, WebKit smoke passed) · Depends on: [phase 1](phase-01-quick-wins.md) gate passed · Effort: about 2 hours

> Tóm tắt (VI): Dòng "Ngôn ngữ bản đồ học" chỉ hiện khi khác ngôn ngữ ứng dụng; thẻ chương đưa tóm tắt và
> ý chính lên trước, gom các hoạt động vào một hàng, bỏ nút "Mở đầu chương", ẩn tóm tắt khi đang luyện;
> Cài đặt gom phần kỹ thuật vào mục "Nâng cao" đóng sẵn; bài kiểm tra ghi "1 · Một phần" thay cho ký
> hiệu ●◐ và chỉ báo số câu bị bỏ khi có.

## Goal

The Chapter tab shows content before controls and gets shorter while practising; Settings shows
everyday choices first; quiz labels use words.

## How to apply an edit in this plan

Same rules as phase 1: each **Find** is one line in backticks that occurs exactly once (unless the step
says "both occurrences"); code blocks start at column 0; large blocks are applied with
`plans/ui-declutter/snippets/apply-block.py`, which refuses to write anything if its markers are not
found and then exits non-zero.

## Files

| File | Action |
|---|---|
| `frontend/src/locale.ts` | modify: English strings |
| `frontend/src/components/StudyPanel.tsx` | modify: map-language bar, chapter intro, helper, chapter body |
| `frontend/src/components/SettingsDialog.tsx` | modify: description, body |
| `frontend/src/components/QuizView.tsx` | modify: provenance line, history labels, import |
| `frontend/src/components/BookQuestionsView.tsx` | modify: history labels |
| `frontend/src/styles.css` | modify: append one block |
| `frontend/tests/ui-declutter.spec.ts` | modify: append three tests |
| `frontend/tests/book-flow.spec.ts` | modify: remove one line, change one line |
| `frontend/tests/retrieval-practice.spec.ts` | modify: add one assertion |

## Failure Protocol
If any Verify step does not meet its stated pass condition, STOP this phase.
Do not improvise a fix, retry blindly, or reason around the failure.
Spawn the `kongming` subagent for next-step counsel and pass:
- the phase and task id,
- what you attempted (the steps you ran),
- the exact command and its full output,
- the pass condition it failed to meet.
Apply kongming's guidance, then re-run the Verify step.
If `kongming` cannot be spawned in this environment, STOP and report the same
failure evidence to the user. Never continue by self-reasoning.

A Find text that is not found the stated number of times, or an `apply-block.py` run that prints
`FAILED`, counts as a failed Verify step.

---

### Task 2.1 — English strings

- Target file: `frontend/src/locale.ts`.
- Step 1. Find `"Book Keeper": "Book Keeper",` and Replace with:

```ts
"Book Keeper": "Book Keeper",
  "Nâng cao": "Advanced",
  "Đã bỏ ": "Dropped ",
  " câu không đủ nguồn.": " without enough source support.",
  "Nhớ lại tự do chưa dùng được cho chương này.": "Free recall is not available for this chapter yet.",
  "Ngôn ngữ, model và chi phí.": "Language, models and cost.",
  "Chưa có key cho: ": "No key yet for: ",
  "Các tính năng dùng model đó sẽ tạm khoá.": "Features that use those models are unavailable until a key is added.",
```

- Verify: `npm --prefix frontend run typecheck` exits 0.

### Task 2.2 — Map-language bar only when it differs

- Goal: the "Ngôn ngữ bản đồ học" bar at the top of Overview and Chapter is hidden when the study map is
  in the app language (or not built yet). It still appears, with its reprocess button, when they differ.
- Target file: `frontend/src/components/StudyPanel.tsx`.
- Step 1. Find `<div className="study-language">{t("Ngôn ngữ bản đồ học: ")}{languageName(study.language)}`
  — it occurs **twice**; replace **both occurrences** with:
  `<div className="study-language" hidden={!study.language || study.language === appLanguage}>{t("Ngôn ngữ bản đồ học: ")}{languageName(study.language)}`
- Verify: `grep -c 'className="study-language" hidden=' frontend/src/components/StudyPanel.tsx` prints `2`.

### Task 2.3 — Shorter chapter intro

- Target file: `frontend/src/components/StudyPanel.tsx`.
- Step 1. Find ` {t("Nhấp số trang để đối chiếu.")}` (note the leading space) and Replace with nothing.
- Verify: `grep -c 'Nhấp số trang để đối chiếu' frontend/src/components/StudyPanel.tsx` prints `0`.

### Task 2.4 — Helper: is a practice activity open in this chapter?

- Target file: `frontend/src/components/StudyPanel.tsx`.
- Step 1. Find `const [recallDraftOpen, setRecallDraftOpen] = useState(false);` and Replace with:

```tsx
const [, setRecallDraftOpen] = useState(false);
  const practisingIn = (idx: number): boolean => quizChapter === idx || recallChapter === idx
    || deconstructChapter === idx || bookQuestionsChapter === idx;
```

- Success criteria: `recallDraftOpen` is no longer read anywhere (the next task removes its last uses).
- Verify: no verification needed (Task 2.5 covers it).

### Task 2.5 — Chapter card: content first, one row of activities

- Goal: inside an open chapter the order is: error notice, summary, key points, the activity row
  (Kiểm tra mức hiểu, Nhớ lại tự do, Mổ xẻ một ví dụ), the free-recall notice when recall is not
  available, the book's questions, the terms, then any open activity. The separate "Mở đầu chương"
  chip is removed (the summary's page chips and the reader's Mục lục already open the chapter).
  Summary, key points and terms are hidden while any activity of that chapter is open.
- Target file: `frontend/src/components/StudyPanel.tsx`.
- Step 1. Run:

```sh
python3 plans/ui-declutter/snippets/apply-block.py frontend/src/components/StudyPanel.tsx plans/ui-declutter/snippets/chapter-body.tsx.txt --start-contains 'openChapterPage(chapter.idx, chapter.page_start)}>' --end-contains '{quizChapter === chapter.idx ? <Suspense'
```

- Success criteria: the command prints a line starting with `OK: replaced lines`.
- Verify: `grep -c "Mở đầu chương\|recallDraftOpen)" frontend/src/components/StudyPanel.tsx` prints `0`,
  and `npm --prefix frontend run typecheck` exits 0.

### Task 2.6 — Settings: everyday first, details in "Nâng cao"

- Goal: the dialog shows language, a notice only when a key is missing, default models, reprocessing of
  the open book and the budget line. Provider status, the `.env` notes, effort levels and the price
  table move into a closed `<details className="settings-advanced">`.
- Target file: `frontend/src/components/SettingsDialog.tsx`.
- Step 1. Find `description={t("Key được lưu trong tệp .env ở backend. Giao diện chỉ hiển thị trạng thái.")}` and
  Replace with `description={t("Ngôn ngữ, model và chi phí.")}`.
- Step 2. Run:

```sh
python3 plans/ui-declutter/snippets/apply-block.py frontend/src/components/SettingsDialog.tsx plans/ui-declutter/snippets/settings-body.tsx.txt --start-contains 'Ngôn ngữ ứng dụng' --end-line '</>'
```

- Success criteria: the command prints a line starting with `OK: replaced lines`.
- Verify: `grep -c 'settings-advanced' frontend/src/components/SettingsDialog.tsx` prints `1`, and
  `npm --prefix frontend run typecheck` exits 0.

### Task 2.7 — Quiz and book-question labels in words

- Target files: `frontend/src/components/QuizView.tsx`, `frontend/src/components/BookQuestionsView.tsx`.
- Step 1 (QuizView). Find this whole line:
  `<p className="quiz-provenance">{t("Bộ câu hỏi bằng ")}{languageName(generation.language)} · {t("Đã giữ ")}{formatNumber(generation.survived_count ?? questions.length)}/3 · {t("Đã loại ")}{formatNumber(generation.dropped_count)} {t(appLanguage === "en" && generation.dropped_count === 1 ? "câu (số ít)." : "câu.")}</p>`
  and Replace with:
  `{generation.dropped_count ? <p className="quiz-provenance">{t("Đã bỏ ")}{formatNumber(generation.dropped_count)}{t(" câu không đủ nguồn.")}</p> : null}`
- Step 2 (QuizView). Find `const mark = result.grade === "correct" ? "●" : result.grade === "partly" ? "◐" : "○";` and Replace with
  `const mark = formatNumber(attemptIndex + 1) + " · " + t(gradeLabels[result.grade]);`
- Step 3 (QuizView). Find `import { formatDate, formatMoney, formatNumber, languageName, t } from "../locale";` and Replace with
  `import { formatDate, formatMoney, formatNumber, t } from "../locale";`
- Step 4 (BookQuestionsView). Find `{graded.grade === "correct" ? "●" : graded.grade === "partly" ? "◐" : "○"}` and Replace with
  `{formatNumber(index + 1) + " · " + t(gradeLabels[graded.grade])}`
- Verify: `grep -c '"●"' frontend/src/components/QuizView.tsx frontend/src/components/BookQuestionsView.tsx` prints
  two lines, each ending in `:0` (the order of the two lines does not matter), and
  `npm --prefix frontend run typecheck` exits 0.

### Task 2.8 — Styles for phase 2

- Target file: `frontend/src/styles.css`. Append at the very end:

```css

/* UI declutter, phase 2 */
.study-language[hidden] { display: none; }
.chapter-actions { display: flex; flex-wrap: wrap; gap: .5rem; margin-top: 1rem; }
.chapter-actions .chapter-quiz-toggle { margin-left: 0; }
.settings-advanced > summary { cursor: pointer; padding: .9rem 0; font-weight: 600; color: var(--app-ink); }
.settings-advanced[open] > summary { margin-bottom: .6rem; }
.quiz-history-dot { width: auto; height: auto; min-width: 0; padding: .15rem .55rem; border-radius: 999px; font-size: .78rem; line-height: 1.4; }
```

- Verify: `tail -1 frontend/src/styles.css` prints `.quiz-history-dot { width: auto; height: auto; min-width: 0; padding: .15rem .55rem; border-radius: 999px; font-size: .78rem; line-height: 1.4; }`.

### Task 2.9 — Tests

- Step 1. Run `cat plans/ui-declutter/snippets/ui-declutter.spec.phase2.ts.txt >> frontend/tests/ui-declutter.spec.ts`.
- Step 2 (`frontend/tests/book-flow.spec.ts`). Find `await expect(chapter.getByText("Đã giữ 3/3")).toBeVisible();` and Replace
  with nothing (delete the line). The line before it already checks that three questions are shown.
- Step 3 (`frontend/tests/retrieval-practice.spec.ts`). Find `await first.locator(".quiz-history-dot").first().click();` and Replace with:

```ts
await expect(first.locator(".quiz-history-dot").first()).toContainText("1 ·");
    await first.locator(".quiz-history-dot").first().click();
```

- Step 4 (`frontend/tests/book-flow.spec.ts`). Find `await expect(englishChapter.getByText("Question set language: English", { exact: false })).toBeVisible();`
  and Replace with `await expect(englishChapter.getByText("This set uses the previous language.", { exact: false })).toHaveCount(0);`
  (Task 2.7 removes the "Question set language" line; the test now waits for the old-language notice to go
  away, and the next line already waits for the three new answer forms).
- Verify: `grep -c '^test("' frontend/tests/ui-declutter.spec.ts` prints `8`;
  `grep -c 'Đã giữ 3/3' frontend/tests/book-flow.spec.ts` prints `0`;
  `grep -c 'toContainText("1 ·")' frontend/tests/retrieval-practice.spec.ts` prints `1`;
  `grep -c 'Question set language' frontend/tests/book-flow.spec.ts` prints `0`.

### Task 2.10 — Phase gate

Run in order, browser commands outside the sandbox (plan rule 5):

1. `npm --prefix frontend run typecheck` — exits 0.
2. `npm --prefix frontend run build` — output contains `built in`.
3. `cd frontend && node_modules/.bin/playwright test tests/ui-declutter.spec.ts --project=study-flows --no-deps` — output contains `8 passed` and does not contain `failed`.
4. `npm --prefix frontend run test:e2e` — output contains `31 passed` and `1 skipped` and does not contain `failed`.
5. `python3 scripts/webkit-smoke.py` — last line is `WebKit smoke passed`.

Report the last line of each output, then start phase 3.
