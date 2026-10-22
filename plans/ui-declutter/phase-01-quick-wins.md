# Phase 1: Quick wins

Status: completed (gate passed 2026-10-21: spec 5/5, practice spec 1/1, full suite 28 passed and 1 skipped, WebKit smoke passed) · Depends on: nothing · Effort: about 2 hours

> Tóm tắt (VI): Hàng sách trong thư viện cho biết đang đọc tới đâu; nút Xoá nhạt và nằm cuối; chi phí
> làm tròn 2 chữ số; bỏ chữ "Nhãn trang in chưa chắc"; bỏ số token; tắt khung viền tiêu điểm trên tiêu
> đề; danh sách ôn có chữ "Luyện ngay ›"; câu hỏi nhanh bị khoá thì nói lý do; đầu trang hiện % xử lý.

## Goal

Less technical text and a clearer first action on the library, reader, add-book dialog, practice list
and chat, with the same features.

## How to apply an edit in this plan

- Every **Find** is a single line of text given in backticks. It is copied from the file and occurs
  exactly once in the named file. Search for it without adding leading spaces.
- **Replace with** is either backtick text or a code block. Code blocks start at column 0; indentation
  inside a replacement does not change behaviour, so keep whatever indentation your editor produces.
- Larger content is in files under `plans/ui-declutter/snippets/`; copy those files, do not retype them.

## Files

| File | Action |
|---|---|
| `frontend/src/locale.ts` | modify: add `formatCost`, add English strings |
| `frontend/src/components/Library.tsx` | modify: row meta line, action order, import |
| `frontend/src/components/PdfReader.tsx` | modify: page line |
| `frontend/src/components/AddBookDialog.tsx` | modify: thumbnail caption, summary line, cost format, import |
| `frontend/src/components/PracticeView.tsx` | modify: "Luyện ngay ›" |
| `frontend/src/components/ChatView.tsx` | modify: visible reason for unavailable quick questions |
| `frontend/src/components/Workspace.tsx` | modify: processing percent |
| `frontend/src/styles.css` | modify: append one block |
| `frontend/tests/ui-declutter.spec.ts` | create from `snippets/ui-declutter.spec.phase1.ts.txt` |
| `frontend/tests/retrieval-practice.spec.ts` | modify: add one assertion, update one library assertion |
| `frontend/tests/book-flow.spec.ts` | modify: open a book by the button's name instead of its position |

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

A Find text that is not found exactly once counts as a failed Verify step.

---

### Task 1.1 — Cost formatter and English strings

- Goal: one helper formats costs for readers with two decimals; every new Vietnamese string has English.
- Target file: `frontend/src/locale.ts`.
- Step 1. Find `// Vietnamese remains the lookup key for existing UI copy.` and Replace with:

```ts
// Costs shown to readers: two decimals, and a floor label for amounts below one cent.
export function formatCost(value: number): string {
  if (value > 0 && value < 0.01) return t("dưới ") + formatMoney(0.01, 2);
  return formatMoney(value, 2);
}

// Vietnamese remains the lookup key for existing UI copy.
```

- Step 2. Find `"Book Keeper": "Book Keeper",` and Replace with:

```ts
"Book Keeper": "Book Keeper",
  "dưới ": "under ",
  " · Đang ở trang ": " · On page ",
  " mục cần ôn": " to review",
  "Ước tính chi phí: ": "Estimated cost: ",
  "Số trang in có thể chưa chính xác": "The printed page number may be inaccurate",
  "Luyện ngay ›": "Practise now ›",
  "Tóm tắt và tổng quan có sau khi phân tích xong.": "The chapter summary and book overview appear when analysis finishes.",
```

- Success criteria: `formatCost` exists and the seven strings are in the `en` object.
- Verify: `npm --prefix frontend run typecheck` exits 0.

### Task 1.2 — Library row: where you are, quiet Remove last

- Goal: the row reads "N trang · Đang ở trang X", shows the status only while the book is not ready,
  shows due items only when there are some, drops the cost, and puts "Tiếp tục" before a muted "Xoá".
- Target file: `frontend/src/components/Library.tsx`.
- Step 1. Find `{formatNumber(book.page_count)}{t(" trang · ")}{statusText(book)}` and Replace with
  `{formatNumber(book.page_count)}{t(" trang")}`.
- Step 2. Find `{typeof book.cost_usd === "number" ? t(" · Chi phí đã ghi $") + formatMoney(book.cost_usd).slice(1) : ""}`
  and Replace with:

```tsx
{book.last_page && book.last_page > 1 ? t(" · Đang ở trang ") + formatNumber(book.last_page) : ""}
                  {book.status !== "ready" && book.status !== "completed" ? " · " + statusText(book) : ""}
```

- Step 3. Find the line that starts with `{typeof book.practice_count === "number" ?` (it continues with
  `` ` · ${t("Cần luyện lại")}: ${formatNumber(book.practice_count)}` : ""} ``). Replace that whole
  expression, from `{typeof book.practice_count` to the closing `: ""}`, with:

```tsx
{book.practice_count ? <span className="book-due"> · {formatNumber(book.practice_count)}{t(" mục cần ôn")}</span> : null}
```

- Step 4. Find `<button className="button-subtle notes-delete" onClick={() => onRemove(book)} aria-label={t("Xoá ") + book.title + t(" khỏi thư viện")}>{t('Xoá')}</button>`
  and Replace with nothing (delete it).
- Step 5. Find `{["processing", "parsing", "indexing", "summarizing"].includes(book.status) ? t("Đọc ngay") : t("Tiếp tục")}`
  and Replace with the block below. The `</button>` that already follows this line in the file will now
  close the Remove button, so do not add another one.

```tsx
{["processing", "parsing", "indexing", "summarizing"].includes(book.status) ? t("Đọc ngay") : t("Tiếp tục")}
                </button>
                <button className="button-subtle book-remove" onClick={() => onRemove(book)} aria-label={t("Xoá ") + book.title + t(" khỏi thư viện")}>
                  {t('Xoá')}
```

- Step 6. Find `import { formatMoney, formatNumber, localizeServerText, t } from "../locale";` and Replace with
  `import { formatNumber, localizeServerText, t } from "../locale";`.
- Success criteria: `formatMoney` and `notes-delete` no longer appear in `Library.tsx`.
- Verify: `grep -c "formatMoney\|notes-delete" frontend/src/components/Library.tsx` prints `0`.

### Task 1.3 — Reader page line: a question mark instead of a phrase

- Goal: an uncertain printed page label shows " ?" with a tooltip and screen-reader text instead of
  "· Nhãn trang in chưa chắc".
- Target file: `frontend/src/components/PdfReader.tsx`.
- Step 1. Find `PDF {page}{labelUncertain ? t(" · Nhãn trang in chưa chắc") : ""}</div>` and Replace with:

```tsx
PDF {page}{labelUncertain
          ? <span className="label-uncertain" title={t("Số trang in có thể chưa chính xác")}> ?<span className="sr-only">{t("Số trang in có thể chưa chính xác")}</span></span>
          : null}</div>
```

- Verify: `grep -c "Nhãn trang in chưa chắc" frontend/src/components/PdfReader.tsx` prints `0`.

### Task 1.4 — Add-book dialog: no token count, no label warnings

- Goal: thumbnails no longer show the red "Nhãn in chưa chắc"; the summary reads
  "Ước tính chi phí: $x,xx." without tokens.
- Target file: `frontend/src/components/AddBookDialog.tsx`.
- Step 1. Find `{info?.label_uncertain ? <span className="thumbnail-uncertain">{t('Nhãn in chưa chắc')}</span> : null}`
  and Replace with nothing (an empty line left behind is fine).
- Step 2. Find `t("Ước tính ") + (typeof estimate?.tokens === "number" ? formatNumber(estimate.tokens) : t("chưa có")) + " token · " + money(estimate?.cost_usd)`
  and Replace with `t("Ước tính chi phí: ") + money(estimate?.cost_usd)`.
- Step 3. Find `return typeof amount === "number" ? formatMoney(amount, amount < 0.01 ? 4 : 2) : t("chưa có");`
  and Replace with `return typeof amount === "number" ? formatCost(amount) : t("chưa có");`.
- Step 4. Find `import { formatMoney, formatNumber, localizeServerText, t } from "../locale";` and Replace with
  `import { formatCost, formatNumber, localizeServerText, t } from "../locale";`.
- Verify: `grep -c 'formatMoney\|" token · "\|Nhãn in chưa chắc' frontend/src/components/AddBookDialog.tsx` prints `0`.

### Task 1.5 — Practice rows look clickable

- Goal: each row in "Cần luyện lại" shows "Luyện ngay ›" under its title. The span is `aria-hidden`, so
  the button's accessible name does not change.
- Target file: `frontend/src/components/PracticeView.tsx`.
- Step 1. Find `<strong>{item.title}</strong>` and Replace with:

```tsx
<strong>{item.title}</strong>
            <span className="practice-go" aria-hidden="true">{t("Luyện ngay ›")}</span>
```

- Verify: `grep -c 'practice-go' frontend/src/components/PracticeView.tsx` prints `1`.

### Task 1.6 — Quick questions say why they are unavailable

- Goal: when quick questions are disabled because the study map language differs, or because the book
  is still being analysed, one muted line says why. A finished book whose open page lies outside any
  chapter (for example the cover) shows nothing extra; the existing hover titles stay.
- Target file: `frontend/src/components/ChatView.tsx`.
- Step 1. Find `{!ready ? <p className="mb-2 text-sm text-muted">{t('Chat mở sau khi sách được lập chỉ mục. Bạn vẫn có thể đọc PDF ngay.')}</p> : null}`
  and Replace with:

```tsx
{ready && ((study.language && !mapLanguageMatches) || (book.status !== "ready" && book.status !== "completed" && (!canSummarize || !canShowProblem)))
          ? <p className="chat-prompt-note">{study.language && !mapLanguageMatches
            ? t("Câu hỏi nhanh từ bản đồ học cần xử lý lại theo ngôn ngữ ứng dụng.")
            : t("Tóm tắt và tổng quan có sau khi phân tích xong.")}</p> : null}
        {!ready ? <p className="mb-2 text-sm text-muted">{t('Chat mở sau khi sách được lập chỉ mục. Bạn vẫn có thể đọc PDF ngay.')}</p> : null}
```

- Verify: `npm --prefix frontend run typecheck` exits 0.

### Task 1.7 — Processing percent in the header

- Goal: while a book is processed the header reads, for example, "4 trang · Đang phân tích 40%".
- Target file: `frontend/src/components/Workspace.tsx`.
- Step 1. Find `{formatNumber(activeBook.page_count)}{t(" trang · ")}{statusText(activeBook)}</p> : null}` and Replace with:

```tsx
{formatNumber(activeBook.page_count)}{t(" trang · ")}{statusText(activeBook)}
              {activeBook.status !== "ready" && activeBook.status !== "completed" && typeof activeBook.progress === "number" ? " " + formatNumber(Math.round(activeBook.progress)) + "%" : ""}</p> : null}
```

- Verify: `grep -c 'Math.round(activeBook.progress)' frontend/src/components/Workspace.tsx` prints `1`.

### Task 1.8 — Styles for phase 1

- Goal: one appended block: a single divider in the library, a muted Remove, an accent due count, no
  focus ring on headings that receive focus from the app, and the small new elements.
- Target file: `frontend/src/styles.css`. Append this at the very end of the file:

```css

/* UI declutter, phase 1 */
.library-list { border-top: 0; }
.book-remove { color: var(--app-muted); }
.book-due { color: var(--app-accent); font-weight: 550; }
h1[tabindex="-1"]:focus, h2[tabindex="-1"]:focus, h3[tabindex="-1"]:focus, h4[tabindex="-1"]:focus, h5[tabindex="-1"]:focus { outline: none; }
.label-uncertain { cursor: help; font-weight: 600; }
.practice-go { color: var(--app-accent); font-size: .82rem; font-weight: 550; }
.chat-prompt-note { margin: 0 0 .5rem; color: var(--app-muted); font-size: .8rem; }
```

- Verify: `tail -1 frontend/src/styles.css` prints `.chat-prompt-note { margin: 0 0 .5rem; color: var(--app-muted); font-size: .8rem; }`.

### Task 1.9 — New browser spec

- Goal: a spec that proves Tasks 1.2, 1.3, 1.4, 1.6 and 1.8 (heading focus).
- Step 1. Run `cp plans/ui-declutter/snippets/ui-declutter.spec.phase1.ts.txt frontend/tests/ui-declutter.spec.ts`.
- Verify: `grep -c '^test("' frontend/tests/ui-declutter.spec.ts` prints `5`.

### Task 1.10 — Test lines that follow the new library row

- Goal: the existing practice flow proves Task 1.5, and its library assertion follows the new wording
  from Task 1.2 ("3 mục cần ôn" instead of "Cần luyện lại: 3").
- Target file: `frontend/tests/retrieval-practice.spec.ts`.
- Step 1. Find `await expect(due.getByRole("heading", { name: /Đến hạn ôn|Due for review/ })).toBeVisible();` and Replace with:

```ts
await expect(due.getByRole("heading", { name: /Đến hạn ôn|Due for review/ })).toBeVisible();
    await expect(weak.locator(".practice-go")).toBeVisible();
```

- Step 2. Find ``.toContainText(`${l.practice}: 3`);`` and Replace with
  `.toContainText(language === "vi" ? "3 mục cần ôn" : "3 to review");`
- Step 3. In `frontend/tests/book-flow.spec.ts`, Find `await page.locator(".book-row").first().locator("button").last().click();`
  and Replace with `await page.locator(".book-row").first().getByRole("button", { name: /Tiếp tục|Đọc ngay/ }).click();`
  (the test opened a book by clicking the row's last button; after Task 1.2 the last button is "Xoá").
- Verify: `grep -c 'practice-go' frontend/tests/retrieval-practice.spec.ts` prints `1`,
  `grep -c '3 mục cần ôn' frontend/tests/retrieval-practice.spec.ts` prints `1`, and
  `grep -c 'locator("button").last()' frontend/tests/book-flow.spec.ts` prints `0`.

### Task 1.11 — Phase gate

Run in this order; each must meet its pass condition before the next. Run the browser commands outside
the sandbox (plan rule 5).

1. `npm --prefix frontend run typecheck` — exits 0.
2. `npm --prefix frontend run build` — output contains `built in`.
3. `cd frontend && node_modules/.bin/playwright test tests/ui-declutter.spec.ts --project=study-flows --no-deps` — output contains `5 passed` and does not contain `failed`.
4. `cd frontend && node_modules/.bin/playwright test tests/retrieval-practice.spec.ts --project=study-flows --no-deps` — output contains `1 passed` and does not contain `failed`.
5. `npm --prefix frontend run test:e2e` — output contains `28 passed` and `1 skipped` and does not contain `failed`.
6. `python3 scripts/webkit-smoke.py` — last line is `WebKit smoke passed`.

Report the last line of each output, then start phase 2.
