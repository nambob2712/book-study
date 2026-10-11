# Review: book-study-mvp (Claude, 2026-10-08 18:50)

Status: COMPLETE_WITH_CONCERNS · Reviewer: Claude · Implementer: Codex

> Tóm tắt (VI): Không có lỗi chặn. Năm điểm quan trọng: (1) server không kiểm tra `Host`, nên trang web lạ có thể đọc dữ liệu và tiêu tiền API qua DNS rebinding; (2) giới hạn chi phí tính trọn đời và giao diện không hiện mức còn lại; (3) dữ liệu học nằm trong thư mục repo, dễ mất khi xoá hoặc dọn repo; (4) độ chính xác trích dẫn còn thấp; (5) câu hỏi mơ hồ chậm (~8,6 s tới chữ đầu) vì router `high`. Phần còn lại là cải thiện nhỏ.

Scope: working tree snapshot at 18:50 while Codex was still editing `api.py`, `config.py`, `App.tsx`, `StudyPanel.tsx`, `MarkdownAnswer.tsx` and tests. Read: `plan.md`, `handoff.md`, `evidence.md`, `decisions.md`, `api.py` (app setup, jobs, settings), `providers.py` (spend cap), `db.py` (spend, backups), `chat.py` (history window), Settings UI. Not reviewed line by line: `pdf_ingest.py`, `study_map.py`, `retrieval.py`, `PdfReader.tsx`, `AddBookDialog.tsx`.

Commands: `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` → **73 passed**, 44 warnings. A temporary probe (outside the repo, temporary SQLite, FakeProvider) built the app as `test_api.py` does. Frontend build and E2E were not run in this review.

## Blocking

None.

## Important

1. **No Host header validation (DNS rebinding).** `create_app` adds CORS only; no `TrustedHostMiddleware`. Probe: `GET /api/books` with `Host: attacker.example` returned **200**. While the app runs, a web page the user visits can rebind its own domain to 127.0.0.1. Its requests are then same-origin, so CORS does not apply. It could read books, notes and chat, and start chat or analysis that spends up to `MAX_SPEND_USD` (10.00 in the private `.env`). A JSON body sent as `text/plain` returned **422**, so simple-form CSRF is already blocked on JSON endpoints. Fix: `TrustedHostMiddleware(allowed_hosts=["127.0.0.1", "localhost"])` plus a test that a foreign `Host` gets 400.

2. **Spend cap is lifetime, and its remaining amount is invisible.** `Database.spent_usd()` sums every `llm_calls` row ever recorded, and `LLMProvider` refuses new calls once that sum plus the reservation exceeds the cap. After the cumulative total reaches the cap, analysis pauses and chat fails until `.env` is edited and the server restarted. Settings shows total spend but neither the cap nor the remaining amount. Suggest: show "used X of Y" in Settings and near chat errors, and give a plain message when the cap is the cause. Whether the cap should reset monthly is a product decision for the user.

3. **User data lives inside the repo.** `DATA_DIR=./data` holds the library DB, PDFs, notes, chat and migration backups (backups sit in the same folder). It also holds test and evaluation data (`fake-study/`, `real-verification/`, models; 186 MB total). `git clean -fdx`, deleting the repo, or replacing the checkout removes all study data. The backups do not survive because they are in the same folder. Suggest: point the user's private `DATA_DIR` to `~/Library/Application Support/BookStudyAssistant` (config already supports it; the launcher does not care). Keep test data separate. Confirm Time Machine covers that folder.

4. **Citation precision is still the main quality limit, though it is improving.** Codex's latest whole-book prompt change (handoff, 18:47) moved strict precision from **0.528** (fresh baseline) to **0.633 / 0.677** over two runs. Book-scope precision moved **0.350 → 0.467 → 0.533**, with question hit 17–18/19. It is still around one wrong citation page in three, on a narrow Codex-authored golden set, and Codex labels the gain provisional. Keep the one-change-at-a-time protocol.

5. **Ambiguous questions are slow with the private `high` router.** One real sample: routing 2,584 ms and end-to-end first token **8,620 ms**, versus ~1–2 s for direct chapter questions (`evidence.md`). For daily use this is the most visible delay. Option: router `low` or `none` with the existing heuristic precedence, then re-measure router accuracy on the frozen set. The user chose `high`, so this needs their decision.

## Informational

- **API key entry needs a file edit and restart.** Messages say "Add it to backend/.env and restart". A key field in Settings could write `backend/.env` (mode 600) or the Keychain and reload settings without restarting. This would remove the last file-editing step for a non-technical user.
- **Evaluation reflects Codex's questions, not the user's.** Ten questions the user actually asks about their own book (*Automate the Boring Stuff*) would measure what matters to them. Keep the frozen set unchanged and add a separate user set.
- **Deprecated FastAPI shutdown hook.** `@app.on_event("shutdown")` produces deprecation warnings; move it to `lifespan`. The 44 test warnings are otherwise mostly PyMuPDF/SWIG.
- **Repo hygiene before any commit.** `backend/book_study_assistant.egg-info/` is not ignored. A stray `:memory:.ses` (a timestamp and a UUID; no repo code writes it) sits at the root. `plan.md` links to `../../../plans/reports/…` outside this repo.
- **Frontend bundle.** The large JavaScript chunk warning remains. Lazy-loading the PDF reader would shorten first paint; this is low priority for a local app.
- **Verification limits remain as recorded.** Browser E2E uses FakeProvider only; no OCR (non-goal); no physical reboot observation.

## Strengths worth keeping

- Page-scoped evidence: only selected pages enter prompts and valid citations. Revision checks stop removed-page text from leaking back through saved notes.
- Interrupted processing is marked `paused` on the next start and can resume. Chapter results are cached, so a rerun does not pay twice.
- Spend reservation before each call, a bounded chat history (six turns, 6,000 characters each), a 150 MB upload limit, and keys reported only as booleans.

## Changes made by Claude in this session (launcher only, no app code)

- `macos/MenuBarLauncher.swift`, `scripts/open-app.sh`, `scripts/stop-app.sh`, `scripts/install-mac-apps.sh`; README "Mở bằng Finder"; one row in `decisions.md`.
- Installed `~/Applications/Book Study Assistant.app` (menu bar, ad-hoc signed) and `Stop Book Study Assistant.app`. The bundle compiles and plists lint. The binary exits with a clear message without `BSARepoDir`. **Double-click, menu actions, and quit-while-processing were not exercised.** The sandbox blocks GUI launch here, so the user must test them.

## Next for Codex

Fix Important #1 with a regression test. Bring #2 and #3 to the user as options; they change user-visible behavior and data location. #4 continues under existing handoff item 3. #5 needs the user's choice before any change.

---

# Review v6: structure C + Japanese (M5–M6) — Claude, 2026-10-08 21:05

Status: COMPLETE_WITH_CONCERNS · Reviewer: Claude · Implementer: Codex

> Tóm tắt (VI): Không có lỗi chặn; các test chạy lại đều đạt. Ba điểm quan trọng cần sửa trước khi chạy Haiku thật:
> (1) không xử lý trường hợp Haiku dừng vì hết `max_tokens`. Haiku bật suy luận mặc định, và giới hạn token đang theo OpenAI, nên câu trả lời có thể bị cắt mà vẫn lưu là "complete", và router có thể luôn rơi về nhánh cả sách (nhánh đắt nhất);
> (2) không đối chiếu `cited_text` với vị trí ký tự, nên nếu cách đếm ký tự khác nhau thì số trang sai mà vẫn ghi "verified";
> (3) màn hình Cài đặt hiện mức suy luận của OpenAI thay vì của Haiku.

**Scope.** Uncommitted M5–M6 working tree after the Codex run ended at about 20:50. Read `plan.md` §15, the handoff M5/M6 sections, `citations.py`, the Anthropic paths in `providers.py` (usage, cost, reservation, payload, streaming), router limits in `chat.py`, `prompts/chat-claude-v1.txt` and `prompts/router-v2.txt`, `SettingsDialog.tsx` and `locale.ts` usage. Inspected the Japanese workspace and Settings screenshots.

**Re-run by Claude:**
- backend pytest **87 passed**;
- `tsc --noEmit` passed;
- Playwright `book-flow.spec.ts` **4/4** on temporary port 8766 (port freed afterwards; `capture-v6.spec.ts` not re-run, so the screenshots were not overwritten);
- read-only check of the user's DB: **400/400** sampled chunks start with `[p.N]`, so no chunk text is dropped before its first page tag.

**Not checked:** fake-eval JSON contents, `golden-ja.jsonl` translation quality (the user should review it before thesis use), and any real Anthropic call (BLOCKED, no key).

## Blocking

None.

## Important

1. **Anthropic `max_tokens` stops are not handled.** `providers.py` only acts on `stop_reason == "refusal"` (around lines 508 and 839); a `max_tokens` stop is treated as a normal completion.
   - Haiku 5.5 runs adaptive thinking by default, and thinking tokens count toward `max_tokens`. The limits were tuned for OpenAI, and Japanese output uses more tokens per character:
     - router 512 at effort `high` (`chat.py:307`);
     - chat `CHAT_MAX_OUTPUT_TOKENS` (1,500 in the private `.env`);
     - chapter and book JSON 2,400 (`study_jobs.py:244, 327, 372`).
   - Failure modes:
     - a truncated chat answer is saved as `complete`;
     - truncated router JSON falls back to `book`, sending ordinary questions to the costliest branch and invalidating the A14 cost model;
     - chapter JSON fails after the repair retry.
   - Fix:
     - map `max_tokens` to `interrupted` for chat or a retryable error for JSON, with a plain message;
     - record `stop_reason` in `llm_calls`;
     - raise the Haiku-specific limits so they include thinking (at least 2,048 for the router, 4,096 for chat, 8,192 for chapter and book JSON), or use effort `low` for the router after measuring;
     - add FakeReply tests with `stop_reason="max_tokens"`.
   - The first real run must report how many calls stopped on `max_tokens`.

2. **Citation locations are trusted without checking `cited_text`.** `citation_to_page` maps `start_char_index` to a page assuming the API counts characters exactly as Python `str` indexing does, and marks the result `verified: True`.
   - If the units differ (UTF-16 code units or bytes) or the API normalizes whitespace, the page is silently wrong but still shown as verified.
   - Fix:
     - check that the normalized `data[start:end]` equals the normalized `cited_text` (for content blocks, that `cited_text` occurs in the cited blocks);
     - on a mismatch, search for `cited_text` near `start` and remap, or mark the citation unverified;
     - count mismatches in the eval output.

   This is cheap insurance for the main thesis claim that "page numbers are computed by the system."

3. **Settings shows OpenAI effort while Haiku is the default.** `SettingsDialog.tsx:148-151` renders only `reasoning_effort` (OpenAI), although `/api/settings` also returns `anthropic_effort` (`api.py:648`). The Japanese Settings screenshot therefore shows 本の分析 高 / チャット 低 / 範囲判定 なし, which are not the Haiku values (ingest low, chat medium, router high).
   - Fix: show the effort set of the provider in use (or both, labeled), and recapture the screenshot.

## Informational

- **Thesis screenshots.** The workspace screenshot shows a synthetic answer labeled `claude-haiku-5-5`. The overlay says "Injected synthetic citation", so it is disclosed; keep that caption in any slide, or retake after the real run.
- **Server error text in Japanese mode.** Backend error strings are English (for example, "Ingest model key is not set…") and reach the UI through `reason.message` without localization. Map known error codes to locale keys.
- **Verified as correct:**
  - Anthropic usage sums `input + cache_read + cache_creation` into `tokens_in`, so the >100K price tier is chosen correctly;
  - spend reservation uses the long tier for large prompts;
  - both document builders include only included pages;
  - notes and summaries go in plain user text, so they are never citable;
  - the book document has a 1-hour `cache_control` after a stable system prompt;
  - streaming `citations_delta` is assembled per message;
  - a refusal records its cost;
  - the large-book guard is test-covered.

## Next for Codex (v6 repair)

1. Fix Important 1–3 with regression tests: FakeReply `max_tokens` paths for chat, router and JSON; a citation offset mismatch with remap or unverified; Settings showing the active provider's effort.
2. Optionally map known server errors to locale keys.
3. Rerun backend pytest, typecheck and Playwright on a temporary port; recapture the Settings screenshot; update `evidence.md` and `handoff.md`.
4. Leave the real-provider items BLOCKED until the user adds `ANTHROPIC_API_KEY`. In that first real run, report `max_tokens` stops and citation mismatches.

No commit or push; do not edit this file.

# Review v6 repair to v8 (evaluation harness, chapter selection, comprehension check) — Claude, 2026-10-11

Read-only review of commit `eb68674` (the tree as Codex left it after v8, before the upkeep split).
Covers the handoffs that asked for an independent review: A17 book-scope evaluation, the
chapter-selection experiment, and the v8 comprehension-check demo. No implementation file was edited.

> Tóm tắt (VI): Không có lỗi chặn. Ba điểm nên sửa: nhận xét chấm bài bị cắt ở dấu chấm đầu tiên
> (kể cả trong `math.sqrt`), câu hỏi phụ tiếng Việt bị loại vì bộ lọc chỉ nhận vài cụm đứng đầu câu, và
> khi bước chọn chương trả sai số lượng thì app gửi cả cuốn sách (đường tốn tiền nhất). Con số trích dẫn
> 0,6 đo độ trùng với đáp án ngắn, không phải tỉ lệ trích sai.

## Scope

- Read in full: `backend/app/quiz.py`, `backend/app/citations.py`, the quiz routes in `api.py`,
  migration 010, `scripts/evaluate.py`, the chapter-selection branch of `chat.py` (`_select_chapters`,
  `_prepare_claude`), `prompts/chapter-select-v1.txt`, and the estimate, reservation and cited-call
  code in `providers.py`.
- Run: two probes on a copy of the commit (below) and the truncation rule on sample sentences.
- **Not reviewed:** the streaming adapters in `providers.py`, the router and its prompts, v7 interface
  strings, the frontend quiz components, and a replay of migration 010 on a copy of the user's real
  database.

## Blocking

None.

## Important

1. **Grading feedback is cut at the first `.`, `!` or `?`.** `grade_answer` keeps the text up to the
   first terminator anywhere in the string. Measured with the same expression:
   `"Use math.sqrt(x) rather than x ** 0.5 for clarity."` → `"Use math."`;
   `"Trong Python 3.8 trở lên, …"` → `"Trong Python 3."`;
   `"Bạn cần nêu rằng list.append() thay đổi danh sách tại chỗ."` → `"Bạn cần nêu rằng list."`.
   The existing test only uses a sentence without inner dots. For programming books this will show
   broken feedback often. Fix specified in `plans/eval-breadth/plan.md` V1.
2. **The follow-up filter drops natural Vietnamese questions.** A follow-up survives only if it
   *starts* with `why`, `how`, `vì sao`, `tại sao`, `như thế nào` or `bằng cách nào`. Vietnamese puts
   "như thế nào" at the end of a question and commonly opens with "Làm thế nào" or with the subject.
   By reading, most Vietnamese follow-ups will be discarded, so the one-follow-up step is largely
   inactive in the default language. Frequency not measured; the two real grades asked none. Fix in V1;
   the regenerated quizzes in V6 will show the rate.
3. **A selector slip sends the whole book.** `_select_chapters` raises unless the model returns three
   to five distinct known chapters, and `_prepare_claude` turns any exception except the spend cap into
   `fallback_whole`. A question that truly concerns two chapters, or a transient selector error, is
   then answered with every included page as context: the most expensive path, taken without a new
   confirmation. The v7 Vietnamese run recorded one such fallback in 30 questions. On a 453-page book
   the difference per question is much larger than on the 244-page evaluation book. Not changed in
   this round; `plans/eval-breadth` measures fallback count and cost on the longer book first.
   Options once measured: accept one or two valid chapters, and fall back to retrieved pages instead of
   the whole book above a token threshold.

## Informational

1. **What strict citation precision measures.** Each cited passage counts once, so a page cited by
   three passages counts three times. Book-scope answers carry about 9 citations, while a golden
   question lists 1.45 expected pages on average in the main set and 2.6 in the extra set. All runs
   report 0 cited-text mismatches. The 0.59–0.63 figure is therefore overlap with a short answer key.
   It does not show that four citations in ten are wrong, and it does not show that they are right.
   `plans/eval-breadth` adds a judged support share with a blind manual audit.
2. **One attempt per question.** `quiz_attempts` is unique on (question, stage) and `grade_answer`
   refuses a second answer. A learner cannot retry a question later without regenerating the set at
   cost. Fine for the demo; it is the first thing to change for real retrieval practice.
3. **A provider error mid-generation loses the paid candidates.** `generate_quiz` saves only after all
   three levels finish. An error other than truncation or invalid JSON on the second or third level
   propagates, nothing is stored, and a retry pays again unless the response cache answers.
4. **Selection narrows what the model can see.** In `select` mode the prompt carries the overview and
   only the selected chapters' summaries. A question that needs more than five chapters loses coverage.
   No golden question tests that.
5. **OpenAI evaluation runs allow longer answers than the app.** The harness streams with the default
   2048-token cap; the app passes `CHAT_MAX_OUTPUT_TOKENS` (1200). Claude models are unaffected because
   both resolve to the 4096 floor.

## Checked and found sound

- The golden hash is verified before the book is opened or a model is called.
- `eval_answer` and `chat_answer` map to the same effort category; the harness and the app use the
  same default embedder.
- A quiz citation is kept only when the cited text matches the document span and every cited page is
  an included page of that chapter. Unsupported, uncited, malformed and truncated candidates are
  dropped and counted.
- The batch reservation admits three generations plus worst-case support checks before the first paid
  call. Failed cited calls are logged with an estimate, never as free.
- Stale pages and a changed language block grading and hide stale questions.
- Probes on a copy of the commit, using the repository's own fixtures: deleting a book that has a
  quiz-linked note succeeds and leaves the other book untouched; regenerating a quiz keeps the earlier
  quiz-linked note. Both passed.

## Next for Codex

`plans/eval-breadth/handoff.md`: V1 fixes Important 1 and 2. Important 3 waits for the measurement.
