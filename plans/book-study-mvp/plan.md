# Plan: Book Study Assistant — v8 (comprehension check demo)

Status: M1–M4 COMPLETE_WITH_CONCERNS (Codex, see `evidence.md`) · M5–M6 COMPLETE_WITH_CONCERNS; A17 real evaluation recorded 2026-10-09, independent Claude review outstanding · **v8 §17 comprehension-check demo IMPLEMENTED_AND_MEASURED_WITH_CONCERNS (2026-10-10); independent Claude review outstanding** · Origin: `brainstorm-261008-1346-pdf-book-study-assistant.md` (portfolio-level report, outside this repo)

Execution note, 2026-10-08: M1–M4 delivered the v5 contract (see `evidence.md`, `handoff.md`). **v6 (§15) is the contract for M5–M6 and supersedes earlier sections where they conflict.** v6 is for the user's graduation-thesis presentation: two-branch chat answering with Claude Haiku 5.5 and the Citations API (structure C), and a Japanese UI with Japanese AI output.

> Tóm tắt (VI): App local để học sách PDF tiếng Anh, chủ yếu 200–500 trang (hiếm khi tới 1000).
> - Thư viện sách → thêm sách → chọn trang cho AI đọc → vừa đọc vừa chờ xử lý.
> - Màn hình chia hai: trái là PDF; phải là Chat, Tổng quan, Chương, Thuật ngữ.
> - Mỗi cuốn sách có đúng một kênh chat riêng, lưu lại sau khi tắt app hoặc tắt máy.
> - **v6:** câu hỏi về chương/đoạn chọn → gửi vài đoạn liên quan; câu hỏi về cả sách → gửi cả sách (cache 1 giờ). Trích dẫn do Citations API của Claude trả về (câu nguyên văn + vị trí), app tự đổi ra số trang và tô sáng câu trong PDF.
> - **v6:** giao diện tiếng Nhật (giữ tiếng Việt để chọn), AI trả lời và tóm tắt bằng tiếng Nhật. Model mặc định Claude Haiku 5.5; GPT-6 Luna giữ làm mốc so sánh.
> - Codex làm M5 → M6 một mạch, không hỏi lại; không commit/push (§2, §15).

## 1. Outcome

A local web app for studying English, text-based PDF books (typically 200–500 pages; must still work up to
~1000). The user adds a book, confirms which pages the AI reads, and keeps reading while the app builds a
study map: overview, chapters (summary, key points, terms), and glossary. The workspace shows the PDF on the
left and Chat / Overview / Chapters / Terms tabs on the right. Every claim cites pages; clicking a citation
moves the viewer. Each book has exactly one persistent chat; closing the app or rebooting loses nothing.

## 2. Constraints

- Machine: Apple Silicon Mac, 16GB RAM. No Docker. Bind `127.0.0.1`; CORS limited to the app origin.
- Private repo, its own git repo like `01-…` and `02-…`. Not listed in the portfolio README until the user
  decides to publish. PyMuPDF/pymupdf4llm (AGPL) is acceptable while private.
- Secrets: keys only in backend `.env`; never in the frontend, logs, fixtures, or evidence. The UI shows only
  whether a key is set (yes/no).
- Never commit PDFs or `data/`. Whole-book context only in the v6 book branch (§15.3), built from included
  pages only; never in ingest prompts.
- README states what is measured and what is not. No test-count marketing and no simulated artifacts.

**Execution mode (user decision 2026-10-08): autonomous; do not ask the user anything until the app is
complete.**
- Run M1 → M4 back to back. After each milestone, update `handoff.md` and `evidence.md` as a checkpoint and
  continue without waiting.
- When this plan does not cover a decision, choose the simplest option consistent with it. Log it in
  `plans/book-study-mvp/decisions.md` (decision, reason, how to reverse) and continue.
- When something only the user can provide is missing (API keys), do not stop. Finish everything else, use
  the fake provider, and record the blocked criterion with its exact unblock step.
- Allowed without asking:
  - `git init`;
  - installing the dependencies in §4;
  - downloading the one openly licensed test book (A8) into `data/`;
  - running local servers on the fixed port, and stopping them when done.
- Still not allowed (the user's standing rules):
  - git commit, push, publish, or deploy (the user approves these after completion);
  - filling or printing API keys;
  - deleting anything outside this repo;
  - real-provider spend above `MAX_SPEND_USD`. The adapter enforces this cap from `llm_calls` and refuses
    further real calls once it is reached.

## 3. Non-goals (MVP)

Translation of the book itself (v6 answers *about* the book in Japanese; it does not translate the book),
OCR (detect scanned PDFs and warn only), auth/multi-user, cloud deploy, TTS/podcast, cross-book chat,
multiple chat threads per book, flashcards, export, growing review intervals, review algorithms and
notifications (the [active-recall plan](../active-recall/plan.md) adds only repeat practice and a fixed
3-day review rule), UI languages beyond Vietnamese and English (v7), themes beyond following system light/dark, providers other than OpenAI and Anthropic
(DeepSeek, Z.ai, Mistral) and local LLMs (Ollama), vector DB.

## 4. Stack (chosen for build speed)

- Backend: Python ≥3.11, FastAPI, uv, stdlib `sqlite3` (no ORM), `pymupdf4llm` + PyMuPDF, `fastembed`
  (`BAAI/bge-small-en-v1.5`, downloaded once on first run), numpy, `openai` SDK, pydantic, pytest.
- Frontend: React + Vite + TypeScript, `react-pdf` (wraps pdf.js, with a text layer for selection), Tailwind
  CSS, Radix primitives (Dialog, Tabs, DropdownMenu, Toast). No other UI kit. Vite `build.outDir: "web-out"`
  (a local hook blocks Bash commands that mention `dist`/`build`).
- One Playwright test.

## 5. Setup and `.env` (user request)

- Commit `.env.example` with every variable, empty values, and a one-line comment each:
  `OPENAI_API_KEY` (the only provider key, v5), `DATA_DIR=./data`, `APP_PORT`,
  `DEFAULT_INGEST_MODEL=gpt-6-luna`, `DEFAULT_CHAT_MODEL=gpt-6-luna`,
  `MAX_SPEND_USD=2.00` (hard cap on real-provider spend, enforced from `llm_calls`),
  `OPENAI_REASONING_EFFORT_INGEST=high`, `OPENAI_REASONING_EFFORT_CHAT=low`,
  `OPENAI_REASONING_EFFORT_DEEP=high`, `OPENAI_REASONING_EFFORT_ROUTER=none`,
  `OPENAI_SERVICE_TIER_CHAT=default` (set `fast` for Fast mode at 2× price), `ROUTER_TIMEOUT_S=3`,
  `CHAT_MAX_OUTPUT_TOKENS=1200`.
  - `setup.sh` never overwrites an existing `.env`. For an existing `.env`, it appends only the missing
    non-secret variables with their defaults and reports which ones it added. It leaves unused old lines
    (e.g. other providers' keys) untouched; the app ignores them.
- `scripts/setup.sh`:
  - Add `.env` and `data/` to `.gitignore` and verify with `git check-ignore`.
  - Copy `.env.example` to `.env` with mode 600, only if `.env` is missing; never overwrite it.
  - Install dependencies.
- The user then pastes keys after `=`. Codex never asks for keys in chat and never fills or prints them.
- `scripts/start.sh`: one command that builds the frontend if it is stale, runs the server on the fixed
  port, and prints the URL. If the port is busy and the owner is this app, report that it is already
  running. If the owner is another process, show its PID and stop; never pick a new port.

## 6. Data and persistence (user request: one chat per book, survives restart)

- One SQLite DB `DATA_DIR/app.db`, WAL mode, with versioned SQL migrations. Before each migration, copy the
  DB to `app.db.bak-<version>`.
- Books are copied to `DATA_DIR/books/<sha256>.pdf`. Adding a PDF whose hash already exists opens the
  existing book and its chat instead of creating a duplicate.
- Tables:
  - `books`: id = sha256, title, page_count, page_range, status, last_page, chat_model, created/opened_at.
  - `pages`: book_id, page, label, markdown, included.
  - `chapters`: book_id, idx, title, page_start, page_end, summary_json, status.
  - `chunks`: book_id, chapter_idx, page_start, page_end, text, embedding BLOB; plus an FTS5 table.
  - `glossary`: book_id, term, definition, page, also_pages.
  - `messages`: book_id, role, content, citations_json, model_id, status, created_at.
  - `llm_calls`: provider, model, task, tokens_in/cached/out, cost_usd, latency_ms, book_id, created_at.
  - `llm_cache`: key = hash(input + prompt version + model id), output.
  - `annotations` (v4, user request): id, book_id, page, kind (`highlight` or `note`), color (one of 3),
    quote, rects_json, note_body, source (`reader` or `chat_answer`), message_id (nullable),
    created/updated_at.
    - rects_json holds rectangles normalized to page size (0–1), so highlights stay aligned at any zoom.
    - Kept in the DB like `messages`, so annotations survive a restart.
    - Each book has its own annotations, scoped by `book_id`.
- **One chat per book is enforced by the schema.** `messages` is keyed by `book_id`; there is no thread
  table.
- Write the user message before calling the LLM. Write the assistant message when the stream ends. If the
  app stops mid-stream, the partial answer is kept with status `interrupted` and a "Retry" action.
- Reopening a book restores the last page, chat history and scroll position, the selected chat model, the
  active tab, and the pane split. Pane split and tab live in `localStorage`; everything else in the DB.
- Ingest jobs keep per-chapter status. After a restart, an unfinished book shows "Paused · Resume". Resume
  uses `llm_cache`, so finished work is never paid for twice.
- Chat context sent to the LLM = the context the question router builds for the detected scope (§9 Chat)
  plus the last 6 turns. The full history stays visible in the UI.

## 7. UI design (user request: easier to use)

Principles: one obvious next action per screen; reading is never blocked by processing; every AI claim is
one click from its page; restrained neutral palette with one accent; 15–16px reading text; follows system
light/dark; keyboard-friendly.

```text
Library                                        Workspace (one book)
┌──────────────────────────────────────┐       ┌──────────────────────────────────────────────────────┐
│ Book Study            [+ Add book]   │       │ ← Library  Clean Code      Model: [GPT-6 Luna ▾]     ⚙ │
│ ┌────────┐ ┌────────┐ ┌────────┐     │       ├───────────────────────────┬──────────────────────────┤
│ │ cover  │ │ cover  │ │ cover  │     │       │ ☰ Ch.4 Comments   p.61/431│ Chat│Overview│Chapters│Terms│
│ │Title   │ │Title   │ │Title   │     │       │                           │ You're in Ch.4 · summary ▸│
│ │312 pp  │ │Ready   │ │ 62% ⏳ │     │       │      PDF page             │ ┌───────────────────────┐ │
│ │Continue│ │Continue│ │Read now│     │       │  (select text →           │ │ answer … [p.63] [p.70]│ │
│ └────────┘ └────────┘ └────────┘     │       │   [Explain] [Ask])        │ │ — GPT-6 Luna          │ │
│ Drop a PDF anywhere to add           │       │                           │ └───────────────────────┘ │
└──────────────────────────────────────┘       │  ◀ ▶  − 100% +            │ [Explain this page]       │
                                               │                           │ [Summarize this chapter]  │
                                               │                           │ [Ask…              ] Send │
                                               └───────────────────────────┴──────────────────────────┘
```

**Library (home)**
- Book cards show title, page count, and status (Needs page check / Processing x% / Paused · Resume /
  Ready / Error · Retry).
- Primary button: "Continue" (opens at the last page). While processing: "Read now".
- Drag-and-drop anywhere, or "+ Add book". Empty state: one sentence and the drop zone.

**Add book: one dialog, one decision**
- A thumbnail strip with excluded pages greyed out and each one carrying a reason tag (Cover, Copyright,
  Contents, Index, Bibliography, Blank…). Click a thumbnail to toggle it.
- A two-handle range slider and from/to inputs.
- Summary line: "AI will read 287 of 296 pages · ~150k tokens · ≈ $0.03 with GPT-6 Luna". The
  estimate is labelled as such.
- One button: "Start". The dialog closes and the workspace opens immediately.

**Workspace**
- Left pane:
  - PDF with page input, ◀ ▶, and zoom.
  - ☰ opens an outline drawer.
  - Only visible pages ±2 are rendered (500-page books stay smooth).
  - Selecting text shows a small popover with four actions:
    - "Explain" sends immediately;
    - "Ask" puts the quote into the chat box;
    - "Highlight" uses one of 3 colors;
    - "Note" opens a small editor anchored to the selection.
  - Saved highlights and notes are drawn as an overlay on their page, and notes show a small marker. Click
    one to edit the note, change the color, or delete it.
- Right pane tabs:
  - **Chat**:
    - One persistent conversation per book.
    - Empty-state chips: "Explain this page", "Summarize this chapter", "What problem does this book
      address?".
    - Enter sends, Shift+Enter adds a new line.
    - A "Think deeper" toggle next to Send (v5): off uses chat effort `low`, on uses `high` for that
      message.
    - While waiting, a status line shows Finding pages… / Thinking… / Answering… with elapsed seconds,
      plus a Stop button.
    - The "Summarize this chapter" and "What problem does this book address?" chips answer instantly from
      the study map, labelled "From study map".
    - Answers stream; citation chips `[p.63]` jump the viewer; each answer shows the model used and the
      scope the router chose (Selection / Chapter 4 / Whole book).
    - Each answer has "Save to notes". It stores the answer with its citations as a note on the first
      cited page.
  - **Overview**: topic, central problem, thesis, key ideas with citation chips.
  - **Chapters**: list with status. The chapter matching the viewer page is highlighted and auto-expanded
    ("You're in Ch.4").
  - **Terms**: searchable glossary; click a term to see its definition, then the page.
  - **Notes** (v4): all highlights and notes of this book.
    - Grouped by chapter, newest first inside each chapter, with a filter (highlights / notes / saved
      answers) and a search box.
    - Clicking an item jumps the viewer and flashes the highlight.
- While processing:
  - Tabs fill in progressively: each chapter appears when done.
  - Chat is enabled as soon as indexing finishes (before summaries).
  - A slim progress bar sits under the header.
- Header: ← Library, book title, the **model dropdown** (§8), ⚙ Settings.
- Keyboard: ←/→ page, `/` focuses chat, Esc closes the popover or drawer.

**Settings (⚙)**
- One OpenAI row with "Key set: yes/no" and the hint "Add it to `.env`, then restart". It shows the
  per-task reasoning effort and the service tier read from `.env` (read-only).
- Default ingest model and default chat model.
- Read-only price table and per-book cost totals from `llm_calls`.

**Errors**
- Models without a key are disabled in dropdowns, with the reason.
- A failed chapter shows "Retry" on that chapter only.
- Provider errors appear as a toast with plain text; no stack traces in the UI.

## 8. LLM providers and model choice

> **v6 supersedes the provider rule below:** Anthropic (Claude Haiku 5.5) is added and becomes the default for chat, router and ingest; OpenAI Luna stays as baseline and fallback. See §15.2.

**OpenAI only (user decision, v5).** Remove the DeepSeek, Z.ai, Mistral and Ollama entries from the model
catalog, `.env.example`, the Settings UI and the tests. Keep the `LLMProvider` interface and the fake
provider; the real implementation is the `openai` SDK only.

Models, from the official model page and pricing, fetched 2026-10-08; verify IDs in config:

| Model | Use | In / cached-in / out per 1M | Notes |
|---|---|---|---|
| `gpt-6-luna` | Default for ingest, chat, router | 0.10 / 0.01 / 0.50 | 1.05M context, 128k output; reasoning effort `none` / `low` / `medium` (default) / `high` / `xhigh` / `max`; Structured Outputs; Fast mode = 2× price |
| `gpt-6-sol` | Optional "stronger model" in the dropdown | 2.00 / 0.20 / 10.00 | Verify whether `gpt-6.1-sol` (2.00 / 0.10 / 10.00) should replace it |

Fix the catalog: Luna's context window is 1.05M, not 272k.

Unmeasured estimate for ingesting a 500-page book on Luna (`high`, reasoning ≈ output ×3): about 0.28M in
plus 0.2M out ≈ $0.13. Real numbers come from `llm_calls`.

**Model dropdown:** OpenAI models only (Luna, Sol), remembered per book. The ingest model is set in
Settings. A re-ingest confirmation with an estimate still applies.

**Latency rules (user request v5: reduce waiting time).** The wait before the first words appear has four
parts: router call, input processing, reasoning, and generation.
1. **Reasoning effort per task, from `.env`:**
   - Ingest `high`. This keeps the user's v4 quality choice; ingest runs in the background while the
     user reads, so nobody waits on it.
   - Chat `low`.
   - Router `none`.
   - "Think deeper" `high`, for the chat toggle in §7.
   - Artificial Analysis measured Luna at `high` at ~11.7 s time to first token. Times for `none` and
     `low` are unmeasured; measure them (A12).
2. **Router:** rules first (instant). The LLM classifier runs only when no rule matches, with effort
   `none`, `max_output_tokens` 64, and timeout `ROUTER_TIMEOUT_S=3`. On timeout, use the fallback scope.
3. **Instant answers from the study map, with no LLM call:**
   - The "Summarize this chapter" chip shows the stored chapter summary.
   - The "What problem does this book address?" chip shows the stored overview.
   - Both are saved as chat messages labelled "From study map". Follow-up questions go through the
     normal path.
4. **Prompt caching:**
   - Order every chat prompt from stable to dynamic: system prompt → book overview → chapter summary (if
     any) → retrieved chunks or pages → user notes → recent turns → question. Book-level and chapter-level
     prefixes then repeat across questions. Caching needs ≥1,024 tokens, and cached input costs 0.1×.
   - Set `prompt_cache_key` = book id.
   - Record `tokens_cached` in `llm_calls`.
5. **Shorter output:**
   - The chat prompt asks for answers of ≤250 words unless the user asks for detail.
   - Cap output at `CHAT_MAX_OUTPUT_TOKENS`.
   - Streaming stays on.
6. **Fast mode:** `OPENAI_SERVICE_TIER_CHAT=fast` sends `service_tier: "fast"` for chat only. It costs 2×,
   and OpenAI publishes no speed figure for Luna. It is off by default and measured once in M4.
7. **Perceived wait:** show a status line ("Finding pages… / Thinking… / Answering…") with elapsed seconds,
   and a Stop button that cancels the stream. A stopped answer is saved as `interrupted`.

**Adapter rules**
- JSON tasks use Structured Outputs. Validate with pydantic, allow one repair retry, then fail only that
  chapter.
- Timeouts, backoff on 429/5xx, and max concurrency 4.
- Send `reasoning_effort` and `service_tier` from config. Verify parameter names for the chosen endpoint:
  Chat Completions or Responses.
- Record reasoning tokens in `llm_calls` (`tokens_reasoning`). The pre-ingest estimate uses the measured
  average when available, otherwise output ×3, labelled as an estimate.
- Every call is logged to `llm_calls`. The README notes the OpenAI API data policy: no training by default,
  abuse-monitoring logs up to 30 days.

## 9. Pipeline (fewer LLM calls: one per chapter)

1. **Parse.** `pymupdf4llm` with `page_chunks=True` gives per-page Markdown; also read page labels and the
   outline. Before stripping repeated running headers/footers, record the printed page number found in
   each header/footer, because the label map needs it. Then strip them. Warn if most pages lack a text
   layer (scanned PDF).
   - **Label ↔ physical map:** use PDF page labels when present. Otherwise infer the offset between
     printed and physical page numbers from the captured printed numbers and from TOC entries that match
     outline entries. Flag pages where the mapping is uncertain. TOC parsing and index parsing always go
     through this map.
2. **Page-range suggestion.**
   - Exclude pages whose outline titles are Cover, Title, Copyright, Contents, Dedication, Praise,
     Acknowledgments, About the Author, Also by, Index, Bibliography, References, Notes.
   - Exclude near-empty pages, TOC pages (dot leaders, lines ending in page numbers), and back-of-book
     index pages (lines shaped like "term, 12, 45–47").
   - With no signal, exclude the first 3 and last 2 pages.
   - Preface, Introduction and Conclusion stay included.
   - Excluded pages never enter chunks, summaries, chat context or citations. Two uses remain: TOC pages
     feed step 3, and index pages feed the glossary (steps 5 and 7).
3. **Chapters.** Fallback order:
   1. top-level outline entries;
   2. TOC-page parsing (printed numbers → physical via the label map);
   3. Markdown `#`/`##` headings from step 1 (font-size heuristic);
   4. ~15-page windows.

   Record which method was used and show it in the Chapters tab. Split any chapter over ~30k tokens into
   parts at heading boundaries.
4. **Chunks and index.** ~500–800-token chunks inside chapters, each storing its page span. Index with FTS5
   (porter) plus fastembed vectors (numpy cosine). Hybrid retrieval with Reciprocal Rank Fusion, biased
   toward the current chapter. **Chat becomes available here.**
5. **Chapter call** (one LLM call per chapter, in parallel up to the concurrency limit).
   - Input: the chapter's included pages, tagged `[p.N]`.
   - Also input: back-of-book index terms whose mapped pages fall inside this chapter. They are candidate
     terms to define from the chapter text, at no extra call.
   - Output (JSON): summary, key points, terms (term, definition, page). Each item cites `[p.N]`.
   - Parts of a split chapter are merged by one extra call.
6. **Book call.** One call over the chapter summaries returns topic, central problem, thesis, and 5–10 key
   ideas. It may only reuse citations from the chapter results.
7. **Glossary merge (no LLM).**
   - Combine chapter-call terms with index-seeded terms.
   - Normalize (case, plural) and merge near-duplicates by embedding similarity.
   - Keep the earliest-page grounded definition. List the other pages, including the index's page numbers
     mapped to physical, as "also on".
   - Index terms that no chapter call could define stay in the list with their pages and the note
     "no definition found".

**Citations**
- `[p.N]` is the physical 1-based page. The UI shows the printed page from the label map when known, e.g.
  "p. 45 (PDF 61)".
- A citation is valid only if N is an included page of the text actually given to that call.
- Book-level claims may only reuse already validated chapter citations.
- Invalid citations render as "unverified"; they are never shown as valid and never silently dropped.

**Chat: question router (restored by user decision)**
1. Classify the scope, in this order:
   - A text selection is attached → `selection`.
   - Rules:
     - "this chapter", "chapter N", or the "Summarize this chapter" chip → `chapter` (N, or the chapter
       of the current page);
     - "the book", "the author's main argument", "overall" → `book`.
   - Otherwise, one short JSON classification call (`{scope, chapter_idx}`) on `gpt-6-luna` with
     effort `none` and timeout `ROUTER_TIMEOUT_S` (§8 latency rules), logged in `llm_calls`. If it fails
     or times out, default to `book`.
2. Build the context for that scope:
   - `selection` → the selection, its page, and the neighbouring pages;
   - `chapter` → that chapter's summary plus its top-k chunks;
   - `book` → the overview, all chapter summaries, and top-k hybrid chunks across the book.
   - All scopes (v4): append the user's notes for the pages already in context, labelled "User note
     (not book text)" and carrying no `[p.N]` tag. A note page never becomes a valid citation by itself;
     only book text in context can be cited.
3. Answer with validated citations and show the scope label on the answer. If nothing relevant is found,
   say the book does not appear to cover it.

Prompts are versioned files under `prompts/`.

## 10. Deferred (post-MVP)

- ~~Whole-book-in-context chat~~ — adopted in v6 for book-scope questions only (§15.3 branch 2).
- docling as an opt-in "complex layout" parser, only if the eval shows a measured gain.
- Quizzes/flashcards and Anki export.

## 11. Acceptance criteria

Prove each in `evidence.md` with a command, output, or screenshot.

| # | Evidence |
|---|---|
| A1 | Setup: `.env.example` is committed; `setup.sh` creates `.env` (600, empty values) without overwriting; `git check-ignore .env data/` passes; `start.sh` runs the app with one command and handles a busy port as in §5 |
| A2 | Add book: drop a ~300-page PDF → range dialog with reasons and estimate → Start → workspace opens immediately and the PDF is readable; re-adding the same file opens the existing book |
| A3 | Study map: chapters match the book's table of contents (the method used is shown); printed page numbers display correctly via the label map; overview, chapters and glossary are complete with validated citations; index terms seed the glossary when the book has an index; tabs fill in progressively; reopening makes zero LLM calls (`llm_calls`) |
| A4 | Reader + chat: citation click moves the viewer; selection → Explain/Ask works; chips work; the router picks selection/chapter/book scope and the answer shows it; an unsupported question gets "not found in this book" |
| A5 | Persistence: restart the server (and the machine once): library, the per-book chat, last page, chat model, and tab are restored; book A's chat never shows book B's messages; an interrupted stream is saved as `interrupted` |
| A6 | Excluded pages never appear in context or citations; changing the range reuses the cache for unchanged chapters |
| A7 | Model dropdown: remembered per book; the answer shows the model; models without keys are disabled with the hint; ingest-model change asks for confirmation with an estimate; no key values appear anywhere in the UI, API responses, or logs |
| A8 | Eval: Codex writes a golden set of ~20 questions (question, expected pages, expected scope) on one openly licensed book. Before the first measured run it freezes the set and records its file hash in `evidence.md`; it never edits the set afterwards and labels it "Codex-authored, not user-reviewed". Report retrieval hit@5, citation-page accuracy and router accuracy as measured. The user may review the set after completion |
| A9 | OpenAI end-to-end (v5): the test book runs ingest and chat on `gpt-6-luna` with a real key; measured ingest cost from `llm_calls`, within `MAX_SPEND_USD`; `gpt-6-sol` is selectable in the dropdown; no other provider appears in the catalog, the UI or `.env.example`; if the key is missing, mark A9 BLOCKED with its unblock step and finish everything else |
| A10 | A scanned PDF gives a clear warning, no crash, no empty study map |
| A11 | Highlights and notes (v4): highlight in 3 colors, add/edit/delete a note, and "Save to notes" from a chat answer. All of them survive a server restart and stay aligned after zooming. The Notes tab lists, filters, searches, and jumps to them. Book A's annotations never appear in book B. Notes reach chat context but are never accepted as `[p.N]` citations |
| A12 | Latency (v5): requests carry per-task `reasoning_effort` and `service_tier` from `.env` (shown by logged request parameters, never the key). `llm_calls` records reasoning and cached tokens. The study-map chips answer with zero LLM calls. `evidence.md` reports measured time to first token on the test book for chat at `none`, `low` and `high`, for a router-classified question, for a follow-up question (with its share of cached input tokens), and once with `fast` versus `default` |
| A13 | Anthropic provider (v6): `ANTHROPIC_API_KEY` is in `.env.example` and appended empty by `setup.sh`; Settings shows key status per provider as yes/no only; `claude-haiku-5-5` is in the catalog with both price tiers and cache write/read prices; costs and the shared `MAX_SPEND_USD` cap cover Anthropic calls; a model without a key is disabled with the hint and the default falls back to an enabled model |
| A14 | Two-branch chat (v6): selection/chapter questions send retrieved text as one custom-content document (one block per page segment); book questions send one plain-text document of all included pages with a 1-hour cache; `llm_calls` records the branch and cache write/read tokens; a second book question within the hour shows cache-read tokens > 0; the large-book guard falls back to branch 1 and says so |
| A15 | Citations (v6): every new citation comes from the API's citation locations (block → page, character offset → page), never from parsed `[p.N]`; each stores `cited_text`; clicking a chip jumps to the page and highlights the cited sentence, with a counted page-only fallback; excluded pages, summaries and user notes never become citations; streaming shows chips as `citations_delta` arrives |
| A16 | Japanese (v6): with `app_language=ja`, every UI string is Japanese (an E2E check finds no leftover Vietnamese UI text outside book content and model names); new chat answers and new study maps are Japanese; Japanese router rules work; non-English questions retrieve with an English search query; switching to `vi` works without reload loss |
| A17 | Thesis evaluation (v6): the frozen English set is unchanged; a Codex-authored Japanese translation set is frozen by hash before its first run; `evidence.md` compares baseline (Luna, v5 pipeline) with structure C (Haiku, EN and JA) on hit@5, router accuracy, strict citation precision (overall and book scope), question hit rate, unsupported handling, TTFT p50 per branch, and cost per question; every run is reported; a metric where C is worse is stated at the top of `evidence.md` and in the README |

## 12. Tests

- Unit tests with no network:
  - range suggestion;
  - TOC-page and index-page detection and parsing;
  - label map and offset inference;
  - chapter fallback (all four methods) and splitting;
  - header/footer stripping;
  - chunk spans;
  - RRF;
  - router rules and classifier fallback;
  - spend-cap enforcement;
  - citation validation (out-of-span, excluded, book-level reuse);
  - cache reuse;
  - JSON repair retry;
  - glossary merge;
  - cost calculation, including reasoning tokens;
  - annotation CRUD, per-book isolation, rect normalization round-trip, and the rule that notes are not
    citable;
  - `reasoning_effort` and `service_tier` per task taken from `.env`, including the "Think deeper"
    override;
  - study-map chips make zero LLM calls;
  - stable-to-dynamic prompt ordering (the same book and chapter give an identical prefix);
  - router timeout falls back to `book`;
  - Stop cancels the stream and saves `interrupted`;
  - message persistence and isolation per book;
  - migration backup.
- Use a small generated fixture PDF and a fake provider. `evidence.md` labels fake-provider versus
  real-model results.
- One Playwright test: add the fixture book, ask a question, click a citation, assert the viewer page,
  reload the page, assert the chat history is still there.

## 13. Milestones

Four milestones, run back to back without stopping (§2 Execution mode). After each one, update
`handoff.md` and `evidence.md` as a checkpoint and continue. Build a thin end-to-end slice with the fake
provider first; make real-provider calls only for a smoke test until M4, always under `MAX_SPEND_USD`.

| Milestone | Scope | Criteria |
|---|---|---|
| M1 Core + setup | Repo, `.env.example`/`setup.sh`/`start.sh`, DB + migrations, provider adapter + fake provider + `llm_calls`/cache/spend cap, parse, label map, range suggestion (incl. TOC/index pages), chapters (4-step fallback), chunks, index. CLI `ingest <pdf> --pages a-b` prints the range, chapters, and token/cost estimate | A1, A6 (backend) |
| M2 App + chat | Library, Add-book dialog, workspace, viewer, persistent per-book chat with question router and citations, Explain/Ask, model dropdown, Settings | A2, A4, A5, A7 |
| M3 Study map + annotations | Chapter calls (with index-term candidates), book call, glossary merge (index-seeded), progressive tabs, resume/retry. Highlights, notes, Notes tab, "Save to notes". `reasoning_effort` capability and `.env` defaults | A3, A11, A12 |
| M4 Verify | OpenAI real-key run, latency measurements (A12), measured costs, eval with the frozen Codex-authored golden set, scanned-PDF warning, README | A8, A9, A10 |
| M5 Structure C + Japanese (v6) | Anthropic adapter and catalog, two-branch context builder, Citations mapping and streaming, PDF sentence highlight, Haiku ingest with structured outputs, Japanese UI and output language, Japanese router rules and English search query, cost tiers and cache accounting, tests with FakeProvider | A13, A14, A15, A16 |
| M6 Verify v6 | Japanese eval set frozen; real Haiku runs if the key is present (otherwise BLOCKED with unblock step); baseline vs C comparison; Japanese screenshots for the thesis; README and `docs/video-script-hybrid-answering.md` numbers updated | A17 (+ real-provider parts of A13–A16) |

Final status: `COMPLETE`, `COMPLETE_WITH_CONCERNS`, `BLOCKED`, or `NOT_STARTED`, with open risks.

## 14. Review log

**v1 pre-handoff review (Claude)** — fixed:
- The LLM adapter was scheduled after the features that need it.
- `[p.N]` was ambiguous between the printed label and the physical page.
- Book-level citations could cite any page and still pass.
- Codex would grade a golden set it wrote itself.
- Unused Anthropic adapter.
- DeepSeek's default thinking mode.
- Uneven JSON support across providers.
- No retry, cost log, or bind/secret rules.
- sqlite-vec and torch were heavier than needed.
- An outdated claim about the cost of whole-book context.

**v2 streamlining (2026-10-08 14:26)**, after the user said typical books are 200–500 pages and asked for an
easier UI, one persistent chat per book, and a ready-made `.env`:

| Change | Why |
|---|---|
| Section map-reduce → one LLM call per chapter (summary + points + terms) + one book call | A 200–500-page chapter fits in one call; far fewer calls; faster and cheaper |
| ~~Dropped TOC-page parsing, label-offset inference, index-page glossary seeding~~ (reverted in v3) | — |
| ~~3-way chat router → one context recipe~~ (reverted in v3) | — |
| Per-message override + presets → one per-book model dropdown | Same control, simpler UI and state |
| Per-book SQLite files → one `app.db` | One migration path; simpler persistence and backup |
| `pdfjs-dist` direct → `react-pdf`; Radix for dialogs, tabs and menus | Less custom viewer and accessibility code |
| 5 milestones / 12 criteria → 4 / 10 | Fewer stop points; criteria grouped by what the user sees |
| Added: library, add-book dialog, progressive reading, one chat per book with restart persistence, `.env` setup, a single start command | User requests |

**v3 (2026-10-08 14:34)**, user decisions:
- Restored TOC-page parsing, label↔physical offset inference, and index-page glossary seeding (§9 steps 1, 2, 3, 5, 7).
- Restored the 3-way question router, adding rule-first classification with an LLM fallback (§9 Chat).
- Execution is now autonomous with no questions to the user (§2). In exchange:
  - a `MAX_SPEND_USD` spend cap is enforced in code;
  - missing keys produce BLOCKED criteria instead of questions;
  - the golden set is Codex-authored, frozen by hash before the first measured run, and disclosed as such
    (A8);
  - commit and push stay with the user.

**v4 (2026-10-08 15:09)**, user decisions:
- Added highlights, notes, a Notes tab, and "Save to notes" (§6 `annotations`, §7, §9 Chat, A11). Notes
  are context, never book citations.
- OpenAI GPT-6 reasoning effort is `high` for ingest, chat and router, set per task in `.env` (§8, A12).
  The user accepted the trade-off: Artificial Analysis measured Luna (high) at ~11.7 s time to first token,
  versus a few seconds at low effort, and reasoning tokens raise output cost. The router timeout is 30 s to
  match.
- Not adopted: switching the default model to Luna, and automatic provider fallback (the user did not
  choose these).

**v5 (2026-10-08 15:15)**, user decisions:
- **OpenAI API only.** Removed DeepSeek, Z.ai, Mistral and Ollama from the catalog, `.env.example`, the UI,
  and the tests (§3, §5, §8, A9). The default model is `gpt-6-luna`; `gpt-6-sol` is optional.
- **Reduce waiting time.**
  - Effort per task: ingest `high` (keeps v4 quality; runs in the background), chat `low`, router
    `none` with a 3 s timeout, and a "Think deeper" toggle for `high`.
  - Study-map chips answer instantly.
  - Prompts are ordered for prompt caching with `prompt_cache_key`.
  - Answers are capped at ≤250 words.
  - A status line and a Stop button show progress.
  - Optional Fast mode (2× price).
  - All latency claims are measured in A12.
- This changes the v4 "high everywhere" setting for chat and router. Every value is in `.env`, so
  `OPENAI_REASONING_EFFORT_CHAT=high` restores the v4 behaviour.

**v6 (2026-10-08 20:10)**, user decisions (via Claude):
- Adopt **structure C**: two-branch chat answering with Claude Haiku 5.5 and the Citations API (§15.3).
  This reverses v5 "OpenAI only" and adopts the §10 whole-book idea for book-scope questions only. Reason:
  book-scope citation precision measured 0.35–0.53 (small sample), and Citations returns verbatim
  `cited_text` with locations, so page numbers are computed by the app instead of typed by the model.
- **Japanese UI and Japanese AI output** for the graduation-thesis presentation; Vietnamese stays
  selectable (§15.5).
- The user prefers Claude's writing style: Haiku 5.5 is the default for ingest too, with structured outputs
  and no citations (the two features cannot be combined in one request) (§15.4).
- Luna stays in the catalog as the measured baseline and as the fallback when the Anthropic key is missing.
- Adoption is decided; the M6 comparison is reported as thesis evidence, including any metric where C is
  worse (A17).

## 15. v6 contract — structure C and Japanese (M5–M6)

Verify every Anthropic parameter name against the official docs at implementation time
(platform.claude.com: Citations, Prompt caching, Structured outputs, Effort, Models, Pricing). Do not write
API calls from memory.

### 15.1 Execution

Same rules as §2: autonomous M5 → M6 without asking the user; checkpoint `handoff.md` and `evidence.md`
after each milestone; log uncovered choices in `decisions.md`; FakeProvider when a key is missing, with the
blocked criterion and its exact unblock step. Additionally allowed: `uv add anthropic` (and its lockfile
update). Still forbidden: commit, push, publish; filling, printing or reading out keys; deleting outside the
repo; spend above `MAX_SPEND_USD`; stopping or restarting the user's own server on port 8765 (use temporary
ports for tests; tell the user to restart from the menu bar app); editing `review-claude.md`.

### 15.2 Provider and models

- `anthropic` Python SDK. Model `claude-haiku-5-5` (label "Claude Haiku 5.5") for ingest, chat, router and
  Think deeper. Keep `gpt-6-luna` and `gpt-6-sol`.
- Prices per 1M tokens (Anthropic pricing page, fetched 2026-10-08). Prompts ≤100K tokens: input 0.10,
  5-minute cache write 0.125, 1-hour cache write 0.20, cache read 0.01, output 0.50. Prompts >100K tokens:
  0.50 / 0.625 / 1.00 / 0.05 / 2.50. The tier is chosen per request from its total prompt tokens (input +
  cache read + cache write). Spend reservation uses the >100K tier whenever the estimated prompt exceeds
  100K tokens.
- Haiku 5.5 runs adaptive thinking by default. Set depth with `output_config.effort`. Do not send sampling
  parameters or assistant prefill. Handle a `refusal` stop reason as a plain user-facing error (Haiku 5.5
  has no server-side fallback).
- New `.env` variables (`.env.example` with comments; `setup.sh` appends missing ones without touching
  existing lines): `ANTHROPIC_API_KEY=` (empty), `ANTHROPIC_EFFORT_INGEST=low`, `ANTHROPIC_EFFORT_CHAT=medium`,
  `ANTHROPIC_EFFORT_DEEP=high`, `ANTHROPIC_EFFORT_ROUTER=high` (these mirror the user's private OpenAI
  choices), `BOOK_CONTEXT_MAX_TOKENS=800000`. The router keeps `ROUTER_TIMEOUT_S`.
- Defaults: change only the non-secret `DEFAULT_INGEST_MODEL` and `DEFAULT_CHAT_MODEL` lines of the private
  `backend/.env` to `claude-haiku-5-5`. Keep mode 600, and never print or copy key lines. When the default
  model has no key, use the first enabled model and show the existing hint.
- Settings: one key-status row per provider (yes/no only). `llm_calls` records provider, effort, branch,
  cache write and cache read tokens. One `MAX_SPEND_USD` covers all providers.
- README: add a short Anthropic data-handling note next to the OpenAI one, from the official policy page.
  Selected pages are sent to Anthropic.

### 15.3 Two-branch answering (chat)

Router order is unchanged (selection → rules → LLM).
- Add Japanese rules:
  - `この章`, `第N章`, `この節` → chapter;
  - `この本`, `本全体`, `全体として`, `著者の主張`, `中心的な問題` → book.
- The LLM classifier returns `{scope, chapter_idx, search_query_en}` through structured outputs.
- For a non-English question, always make this call to get `search_query_en`. Keep the rule-decided scope
  when a rule matched.

**Branch 1: selection and chapter.** Also used as the fallback for book questions over the guard.
- Hybrid retrieval as today; non-English questions retrieve with `search_query_en`.
- Send the retrieved text as one `document` with custom content (`source.type: "content"`) and
  `citations.enabled: true`. Use one text block per (chunk, physical page) segment, so every block maps to
  exactly one page. Keep the block → page table for the request.

**Branch 2: book.**
- Build one plain-text `document` (`source.type: "text"`, `citations.enabled: true`) from the included
  pages' Markdown in page order. Join pages with a blank line, put no page markers inside the text, and
  record each page's start offset.
- Map `char_location.start_char_index` to the start page by binary search. Store the end page too.
- Put `cache_control` with a 1-hour TTL on that document. The prefix is the system prompt, then the
  document, so follow-up book questions within the hour read from cache.
- If `count_tokens` exceeds `BOOK_CONTEXT_MAX_TOKENS`, use branch 1 with book-wide retrieval and say so in
  the scope label.
- The status line shows the estimated cost before sending: the first read in the hour versus a cached
  read. The estimate is shown, not confirmed by the user.

**Both branches.**
- The book overview, chapter summaries and user notes go in ordinary text blocks. They are not documents,
  so they can never be cited. Recent turns: 6, as before.
- The prompt: answer in the app language, ≤250 words unless the user asks for detail, and rely on the
  provided documents. For unsupported questions, give one canonical sentence per language with no
  citations; `scripts/evaluate.py` recognises all of them.
- Store each citation with `page_start`, `page_end`, `cited_text`, `branch` and `document_kind`. New
  answers never parse `[p.N]`. Legacy messages still render as before.
- Streaming: assemble `citations_delta` events; chips appear as they arrive. Stop, `interrupted`, Retry and
  Save to notes keep working with the new citations.
- Chips show the printed page label. Hover shows `cited_text`. Click jumps to the page and highlights the
  cited sentence on the PDF text layer (whitespace-normalised search on the start page). If the sentence is
  not found, the click jumps to the page without error and the fallback is counted in evidence.
- Unchanged contracts: only included pages reach any document; notes are never evidence; one chat per book.

### 15.4 Ingest on Haiku

- Chapter, merge and book calls use structured outputs (`output_config.format`) with the existing pydantic
  validation and one repair retry. Citations are **not** enabled; they cannot be combined with structured
  outputs. In-JSON page citations keep the existing validation.
- Output language is the app language: summaries, key points, definitions and the overview are in
  Japanese, and terms stay as written in the book.
- Existing books are not reprocessed automatically. The Overview and Chapters tabs show the study-map
  language and offer the existing reprocess flow with an estimate.

### 15.5 Japanese UI

- Setting `app_language` (`ja` | `vi`), stored with the app settings in SQLite, default `ja`. Selector in
  Settings; it applies immediately.
- The setting decides the language of new answers and new study maps.
- All UI strings come from one dictionary module; add no new i18n library. `<html lang>` follows the
  setting. Use a Japanese system font stack (Hiragino Sans). Format numbers and dates by locale.
- An E2E check fails if Vietnamese UI text remains in `ja` mode. Book content, user content and model names
  are excluded from the check.

### 15.6 Evaluation (A17)

- Keep `eval/golden.jsonl` and its hash unchanged.
- Add `eval/golden-ja.jsonl` with Japanese translations of the same 20 questions and identical expected
  pages and scope. Label it Codex-authored and not user-reviewed. Freeze it in `eval/golden-ja.sha256` and
  `evidence.md` before its first measured run.
- On the Think Python book, use the isolated `DATA_DIR=data/real-verification`.
- Compare the baseline (Luna, v5 pipeline, English) with structure C (Haiku, English and Japanese).
- Metrics:
  - hit@5 (branch 1), router accuracy;
  - strict citation-page precision, overall and book scope;
  - question hit rate, unsupported handling;
  - TTFT p50 per branch;
  - cost per question, and the cache-read share on book follow-ups.
- Report every run. Do not tune against the test sets silently. State the small sample (6 answerable book
  questions).
- Without `ANTHROPIC_API_KEY`, finish everything with FakeProvider and mark the real-provider parts BLOCKED
  with this unblock step: add the key to `backend/.env`, restart from the menu bar app, then run
  `scripts/evaluate.py` with the Haiku model on both sets.

### 15.7 Tests and thesis assets

**Tests (no network):**
- block → page and character offset → page mapping, including page boundaries;
- price tiers and cache costs; the spend reservation tier;
- Japanese router rules and `search_query_en` use;
- `citations_delta` assembly;
- summaries and notes are never cited; excluded pages are absent from the book document;
- the large-book guard;
- the language setting and the leftover-text E2E check;
- the highlight fallback.

**Thesis assets:**
- After M6, capture Japanese-UI screenshots on the openly licensed test book (CC BY-NC; credit it in
  captions): Library, Workspace with a highlighted cited sentence, Settings. Label any FakeProvider
  screenshot as such.
- Replace the estimates in `docs/video-script-hybrid-answering.md` with measured numbers where available,
  and keep the [Đo]/[Ước tính] labels.

## 16. v7 language decision — Vietnamese + English (2026-10-10)

This section supersedes the Japanese language, UI, routing, test and screenshot requirements in §15.
Japanese is a non-goal for the app. Keep the frozen Japanese evaluation files and prior results only as
archived evidence; do not edit or rerun them for v7.

- `app_language` supports `vi` and `en` only, defaults to `vi`, and migrates a stored `ja` value to `vi`.
  The setting controls the complete UI, `<html lang>`, new chat answers and new study maps. Old study maps
  retain their recorded language until the user reprocesses them. English is for the thesis demo;
  Vietnamese is for daily use.
- Use Vietnamese and English router rules. For Vietnamese questions, retain the English search query from
  the classifier for retrieval even when a rule determines scope. Remove Japanese-specific active UI,
  font, prompt, router and test paths.
- Translate both existing English golden sets into Vietnamese with identical IDs, scopes and expected
  physical pages. Mark the translations Codex-authored and not user-reviewed; record SHA-256 hashes before
  their first real run. In `DATA_DIR=./data/real-verification`, measure real Haiku on both Vietnamese sets
  under `BOOK_BRANCH_MODE=whole` and `select`; reuse the existing English `select` runs. Cap new ledger spend
  below USD 1.00 and report the §15.6 metrics and before/after `llm_calls` totals.
- Choose each language's book-branch default by the existing gate: `select` only when pooled book-scope
  strict precision does not fall and cost per book question falls. Retain explicit whole/select overrides.
- Verify backend pytest, frontend typecheck and Playwright on a temporary port other than 8765. In the
  browser, check for leftover Vietnamese UI text in English mode and English UI text in Vietnamese mode,
  excluding book/user content, model names and technical labels. Capture English library, highlighted
  citation workspace and settings screenshots on the CC BY-NC test book with honest simulation labels.
  Update README, the video script, evidence and the Claude handoff. No commit, push, key exposure, change
  to the user's server on 8765, or edit to `review-claude.md`.

## 17. v8 comprehension-check demo (2026-10-10)

The user's decision reverses the §3 and §10 quiz non-goal **for this retrieval-practice demo only**.
The [active-recall plan](../active-recall/plan.md) adds repeated answers, free recall and a fixed 3-day
review rule. Flashcards, Anki/export, growing intervals, scheduling algorithms and notifications remain
non-goals. This is a qualitative thesis demo, not a
claim of grading accuracy or learning efficacy. Keep the existing one-chat-per-book contract: quiz
questions, learner answers and grades are separate from chat messages.

- In the Chapters tab, each chapter has **Kiểm tra mức hiểu / Check understanding**. Before first
  generation, show the estimated Sonnet cost. Generate one candidate at each level (`recall`, `explain`,
  `apply`) with `claude-sonnet-5-5`, with a model answer, short rubric and a required Citations API quote
  from that chapter's **included** physical PDF pages. Validate source location/text and check whether the
  cited passage supports the answer; drop unsupported or malformed candidates and record the count. Show
  surviving questions even if fewer than three. Store the set, questions, rubrics and citations in SQLite.
  Reopening makes no new generation call. Only an explicit Regenerate action with a fresh estimate may
  replace the active set; prior attempts remain as historical records. A page-range edit makes an old set
  stale, so no old citation is presented as current evidence. A language change preserves the old set and
  its provenance until explicit regeneration.
- The learner enters an answer. `claude-haiku-5-5` grades against the stored rubric as `correct`,
  `partly`, or `not_yet`, with one-sentence feedback in the set's language. It may ask one `why/how`
  follow-up; the learner can answer that follow-up once. Persist answers and grades separately from chat.
  Show the source passage and its click-to-jump/highlight chip. A `partly` or `not_yet` answer can be
  copied into Notes in one click as a quiz-derived note; notes never become book evidence.
- Generation and grading use the existing `MAX_SPEND_USD` reservation and ledger. Model ID and prices
  come from the official Claude Models/Pricing docs: Sonnet input $2, 5m cache write $2.50, 1h cache
  write $4, cache read $0.10, output $10 per million tokens. Show an estimate before first generation
  and before regeneration; actual ledger usage remains authoritative.
- Verify parsing, unsupported-question dropping, included-page citations, SQLite persistence, FakeProvider
  grading, and VI/EN i18n. Run backend pytest, frontend typecheck and Playwright on a temporary port other
  than 8765. Make a real, isolated `DATA_DIR=./data/real-verification` demo on two *Think Python* chapters:
  generate with Sonnet and grade two sample answers with Haiku, with **new actual spend < USD 0.50**.
  Record costs, dropped count and a qualitative note; make honestly labelled VI and EN screenshots for
  the thesis. Update README, evidence and Claude handoff. Do not commit/push, touch the user's server on
  8765, expose keys, or edit `review-claude.md`.
