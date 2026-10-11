# Handoff: book-study-mvp

Status: COMPLETE_WITH_CONCERNS · From: Claude (plan v4, updated to v5) · To: Codex · 2026-10-08

Current continuation: the user entered a valid OpenAI key after the key-absent M4 checkpoint, then changed the private reasoning efforts to ingest `low`, chat `medium`, deep `high`, and router `high`. A9 and A12 real-provider checks are complete; see the final sections and `evidence.md`. The historical checkpoints below preserve their original observations.

Latest continuation (2026-10-10): Codex implemented plan v8's chapter comprehension-check demo, generated and graded two *Think Python* chapters with real Sonnet/Haiku under USD 0.50 new spend, and captured VI/EN quiz screens. Read §17 of [plan.md](plan.md), the top of [evidence.md](evidence.md), and the final v8 section below. The v7 language/default-branch result remains in the preceding section; older "next for Claude" instructions are historical.

## Objective and non-goals
- Objective: implement the full MVP in `plan.md` (§1 outcome, §11 acceptance criteria A1–A12). Run M1 → M4
  autonomously, without asking the user (`plan.md` §2 Execution mode).
- Non-goals: `plan.md` §3.

## Files changed
- M1: local Git repository, `.env.example`, `.gitignore`, `pyproject.toml`, `uv.lock`, setup/start scripts,
  backend SQLite migrations and CRUD, model adapter/fake/cap, PDF parse/chapters/chunks, retrieval and study-map
  primitives, CLI, prompts, focused tests. See `evidence.md` for measured results.
- `decisions.md` records uncovered choices. Ignored `data/` contains only local working data.
- Portfolio root README and sibling repos remain untouched. No commit or push.

## Commands run and results
- `scripts/setup.sh`: success; private `backend/.env` mode 600 and ignored by Git.
- `PYTHONPATH=backend .venv/bin/python -m app.cli ingest data/fixtures/m1-small.pdf`: success, 6/10 pages,
  2 chapters, 4 chunks. Cost is a peak-price estimate, not a charge.
- Current model IDs/prices were checked against official DeepSeek, Z.ai, and OpenAI docs; see `model_catalog.py`.

## Tests
- `.venv/bin/python -m pytest -q backend/tests`: 20 passed. PyMuPDF deprecation warnings remain.
- `start.sh` live server and `.env` non-overwrite are pending M2, once API/frontend exist.

## Open risks and blocked gates
- DeepSeek, Z.ai and OpenAI model IDs have been verified against official documentation. API compatibility
  still needs a real-key smoke test.
- A9 needs API keys in `.env`. If they are missing, continue with the fake provider and mark the affected
  providers BLOCKED with the unblock step. Never ask for keys, fill them in, or print them.
- The A8 golden set is Codex-authored. Freeze it by hash before the first measured run and disclose this.
- Real-provider spend is capped by `MAX_SPEND_USD`.

## M2 checkpoint (2026-10-08)
- Backend library/chat API and React workspace are implemented; Playwright passed with a real local server,
  SQLite and generated PDF plus fake provider. `start.sh` served `/api/health` and reported an already-running
  instance on its fixed port. See `evidence.md` for scope and limitations.
- The A8 golden set was frozen by SHA-256 before its first measured run. No commit or push.
- Next: complete M3 v4 annotations/reasoning and verify the study-map cache/resume path, then record M3;
  complete M4 evaluation, setup/visual checks and real-key block report. Continue without asking.

## Plan change request v4 (from the user via Claude, 2026-10-08 15:09). Codex: apply it.
`plan.md` is now v4. Finish the current M2 work, then include these in M3 without asking:
1. Highlights and notes: `annotations` table (new migration, back up the DB first per §6), reader overlay,
   popover Highlight/Note, Notes tab, "Save to notes" on answers, and notes in chat context as non-citable
   (§6, §7, §9 Chat, A11).
2. `reasoning_effort` capability for GPT-6 models, defaulting to `high` per task from `.env`.
   - Add the new `.env.example` variables.
   - `setup.sh` appends missing non-secret variables to an existing `.env`; it never overwrites it.
   - Log reasoning tokens and include them in the pre-ingest estimate; router timeout 30 s (§5, §8, A12).
Acceptance is now A1–A12. Execution mode is unchanged: autonomous, no commit or push.

## Plan change request v5 (from the user via Claude, 2026-10-08 15:15). Codex: apply it; it supersedes v4 where they conflict.
`plan.md` is now v5.
1. **OpenAI only.**
   - Delete the DeepSeek, Z.ai, Mistral and Ollama entries from `model_catalog.py`, `.env.example`, the
     Settings UI, and the tests.
   - Keep `LLMProvider` and the fake provider.
   - Set Luna's context window to 1.05M.
   - Default model: `gpt-6-luna`. Optional: `gpt-6-sol`.
   - Never edit or remove lines in the user's existing `.env`.
2. **Latency** (`plan.md` §8 "Latency rules", §7 Chat, A12):
   - per-task `reasoning_effort` from `.env`: ingest `high`, chat `low`, deep `high`, router `none`;
   - router timeout 3 s;
   - "Think deeper" toggle;
   - instant study-map chips;
   - stable-to-dynamic prompt order plus `prompt_cache_key`;
   - answers ≤250 words with `CHAT_MAX_OUTPUT_TOKENS`;
   - status line and Stop button;
   - optional `service_tier` Fast mode;
   - measure time to first token as A12 describes.
3. Acceptance A9 and A12 are rewritten. Do the v4 annotations work together with these changes in M3.
Execution mode is unchanged: autonomous, no commit or push.

## M3 checkpoint (2026-10-08)

- Implemented the study map, source-checked chapter/book aggregation, index-seeded glossary, resume/cache path, annotations and Notes UI, and the v5 OpenAI-only latency controls. The v5 request supersedes the older provider list and effort defaults above. See `evidence.md` for the 244-page fake-provider run and visual/test results.
- Final M3 gates after independent review: backend **64 passed**; frontend build/typecheck and **2 Playwright E2E passed**. The reviewer reproduced a stale saved-answer note leak after a page-range edit. Saving an answer from an old revision is now rejected; chat also checks the source message revision; the regression test passes.
- Next: complete M4 read-only robustness, frozen evaluation, setup/start and port checks, then record A9/A12 real-key blocks exactly. No commit or push.

## M4 final checkpoint (2026-10-08)

- Final status: **COMPLETE_WITH_CONCERNS**. Local app, study workflow, annotations, setup, frozen evaluation and README are delivered. Final gates: backend **64 passed**, frontend production build/typecheck and **2 Playwright tests passed**. See `evidence.md` for each A1–A12 result, synthetic/real-PDF distinctions, timing and screenshots.
- A9 and the real timing part of A12 are **BLOCKED** solely by the absent `OPENAI_API_KEY`; no real API call, cost or first-token time is claimed. Exact unblock and measurement fields are in `evidence.md`. A5 physical machine reboot was not observed. A1's commit condition remains intentionally open under the user's explicit no-commit rule.
- M4 inspection caught and fixed a tab/split-width reload race: `localStorage` is written only after the current book's saved preferences load. The new browser assertions pass. Pre-v5 per-book ingest models remain historical in SQLite, appear as unavailable in the UI, and require a new OpenAI estimate before processing.
- The independent reviewer rechecked the stale saved-answer note leak and the model-recovery path after their fixes; no concrete issue remained in that scope. The fixed-port server and browser test servers were stopped. No commit or push.

## M4 real-provider continuation (2026-10-08)

- The user entered the key and requested continuation. At this checkpoint the private `.env` had only OpenAI provider configuration, Luna defaults, `high` for all four effort settings, and `CHAT_MAX_OUTPUT_TOKENS=1500`; the observed `high` router required an effort-aware output cap and a private timeout of 10 seconds. The later effort change is recorded below. Key content was not read aloud, printed or committed.
- A9 is now verified: the real 210-selected-page evaluation book finished all 21 chapter calls plus the book overview with Luna, and a second run incurred no new study calls. A real API chat stream returned answer deltas and completion. Ingest cost was USD 0.043594475; total isolated verification spend was USD 0.090651505 under the USD 10 cap.
- A12 is now measured once per scenario for `none`, `low`, `high`, follow-up, router-classified, and requested Fast/default. See `evidence.md` and ignored `data/real-verification/latency-results.json`; the sample is too small for performance guarantees.
- The frozen 20-question real evaluation finished at retrieval hit@5 0.90, router accuracy 1.00, citation-page accuracy 0.5556 and citation question hit rate 1.00. Its unsupported question now returns the canonical sentence without citations. The golden set remains Codex-authored and unchanged.
- Final backend tests: 64 passed. Real server smoke passed and the server was stopped. Remaining concerns: no physical machine reboot, one-sample latency, and citation-page accuracy 0.5556. No commit or push.

## Configuration continuation and remaining-phase audit (2026-10-08)

- The private `.env` now selects ingest `low`, ordinary chat `medium`, Think deeper `high`, and router `high`. Both default models remain Luna, chat output cap remains 1,500, and the router timeout is 10 seconds. It is mode 600 and Git-ignored; the key was checked only by presence. `.env.example` remains the accepted v5 template.
- A live low-effort ingest JSON call and medium-effort chat call on the public evaluation book both succeeded. The latter returned a validated citation and first token in 1,194 ms. New isolated spend totaled USD 0.000779350; cumulative isolated spend is USD 0.091430855 under the USD 10 cap. These smoke calls do not replace the prior full-book high-effort evaluation or regenerate its ready study map.
- Fresh verification: backend 64 passed, frontend build/typecheck passed, Playwright 2 passed with FakeProvider. Independent read-only review found no new M1–M4 implementation gap; it confirmed 21 PDF outline entries and 21 ready chapter starts align. No live app server remains running.
- All four plan milestones have been executed. §10 is explicitly deferred. Open limits: physical machine reboot for A5, no full 1,000-page UI or real-model throughput measurement, and the A1 commit condition remains unmet under the user's no-commit instruction. No commit or push.

## Claude fixes after user testing (2026-10-08 18:20) — at the user's direct request
Applied on a real 505-page Part→Chapter book (*Automate the Boring Stuff*). Not committed.

**Changed**
- `pdf_ingest.py`:
  - Expand "Part …" outline containers into their chapters.
  - Exclude contents/front-matter title variants ("Brief Contents", "Contents in Detail", "Praise for…").
  - Detect TOC lines with spaced dot leaders or `**` bold markers.
  - Title-based page exclusion now uses level-1 outline entries only. A nested "References" section in Ch.4
    (pp.121–123) had been excluded as back matter.
  - Unbookmarked pages before a front-matter outline start count as cover and title pages.
- `config.py`: `FASTEMBED_CACHE_PATH` defaults to `DATA_DIR/models`. The OS temp cache was wiped by reboot,
  forcing a model re-download. The model was seeded into `data/models`.
- `prompts/chat-v2.txt` plus context headings in `chat.py`:
  - Excerpts are the primary citation source.
  - Summaries are orientation notes.
  - At most 2 pages per sentence and 5 pages per answer.
  - The unsupported sentence stays exactly English.
- `scripts/evaluate.py`: adds `citations_per_answer`, per-scope precision, and ±1-page precision (secondary
  metric).
- Book removal: `DELETE /api/books/{id}`, `db.delete_book`, a Library "Xoá" button with confirmation, and
  `api.deleteBook`. The spend log and LLM cache are kept.
- Terms tab: defined terms by default, with a toggle for index-only entries; search covers all entries.
- `book-flow.spec.ts`: the toast assertion is scoped to `.toast-root`. It was flaky against Radix's aria-live
  announcer. A remove-book step was added.

**Evidence**
- Backend: 70 passed. Typecheck passed. E2E: 2 passed.
- 5 new regression tests fail on the pre-fix snapshot and pass now.
- Real eval (isolated `DATA_DIR=data/real-verification`, chat/router effort `high`, frozen golden set):

  | Prompt | Strict citation precision | Citations per answer | Book-scope precision |
  |---|---|---|---|
  | v1 | 0.50, 0.489 | 2.6 | 0.33–0.36 |
  | v2 | 0.588, 0.600 | 1.8 | 0.39–0.42 |

  - Question hit rate dropped from 1.00 to 0.95 (case 13).
  - A chapter-diversified retrieval variant measured 0.576 and 0.562, with no gain, so it was reverted.
- User book reprocessed through the app's own `PATCH /pages` code after a DB backup
  (`data/app.db.bak-before-chapter-fix-20261008`):
  - Pages 7–21 (TOC) were removed; pages 121–123 were restored.
  - The book now has 22 chapters (Introduction, Ch.1–18, Appendices A–C), with no split parts.
  - Defined glossary terms: 310 (was 187).
  - Cost USD 0.0518 (estimate 0.0514).
- The user's server (port 8765, PID 2370, started by the user) still runs the old code. It needs a restart.

## Next for Codex (autonomous; no commit or push)
1. Review the Claude fixes above against the source and rerun all gates. Record findings in `review.md` if
   any.
2. **Render chat answers as Markdown.**
   - Answers currently show raw `###` and `**` markup.
   - Use a safe renderer with raw HTML disabled.
   - Keep the clickable `[p.N]` citation chips, code blocks and lists.
   - Add an E2E assertion that no raw `**` or `###` remains in a rendered answer.
3. **Book-scope citation precision** is still the weak spot (~0.4).
   - Try one measured change at a time on the frozen set, keeping the isolated data dir and the same effort
     settings.
   - Keep a change only if strict precision rises without lowering the question hit rate.
   - Report every run, including the ones that were reverted.
4. **Evidence:** update `evidence.md` with the numbers above. State that the golden set is still
   Codex-authored and narrow (one expected page per chapter question).
5. Do not delete the user's leftover test books (m1-small, Think Python evaluation). The user can remove
   them with the new button after restarting.

## Codex continuation after Claude fixes (2026-10-08)

- The Desktop shortcut `~/Desktop/Book Study Assistant` points to `/Users/nambob/Projects/portfolio/03-book-study-assistant`. The user's server on port 8765 was left running and still needs a restart to load the new backend. No test books were deleted; no commit or push.
- Claude's fixes were reviewed. Four reproducible defects and a streaming Markdown gap were fixed; detailed findings, repairs and limitations are in [review.md](review.md). Safe Markdown now renders final and streaming chat answers, while verified `[p.N]` chips remain clickable. New desktop/mobile screenshots are linked in `evidence.md`.
- Final independent gates: frozen golden SHA OK, backend **73 passed**, frontend TypeScript/build passed and Playwright **2 passed**. Warnings were deprecations and a large frontend chunk, with no failures.
- One prompt-only whole-book citation change was measured after a fresh unchanged baseline, with the same isolated `DATA_DIR`, Luna and `high` chat/router effort. Baseline strict precision **0.528**, question hit **17/19**; candidate run 1 **0.633**, **17/19**; candidate run 2 **0.677**, **18/19**. Book-scope precision went **0.350 → 0.467 → 0.533**. The change remains because both runs raised strict precision without reducing the fresh baseline hit rate. Its first run was below Claude's historical **18/19** hit rate, so improvement is provisional. Full per-run JSON and the narrow golden-set caveat are in `evidence.md`.
- Remaining prior limits: no physical machine-reboot observation, no full 1,000-page UI/model-throughput measurement, and no commit under the user's instruction. The current local task has no further authorized implementation step; restart of the user-owned server is required before those code changes appear there.

## Local hardening and Finder launcher continuation (2026-10-08)

- The earlier “server needs a restart” note is historical. After [Claude's review](review-claude.md), the local app added a Host allowlist for `127.0.0.1` and `localhost`: the review had observed **200** for a foreign Host on `/api/books`; the updated app returned **400** for that request, while `127.0.0.1:8765/api/health` returned `{"status":"ok"}` and the home page returned **200**. The API and reader root have a regression test.
- Settings now obtains the lifetime recorded spend and `max_spend_usd` from `/api/settings`, then shows used / cap / remaining to four decimal places near the top. It explains estimated failed-call cost and in-flight reservations. The [refreshed Settings screenshot](screenshots/book-study-settings.png) uses FakeProvider fixture data; the third Playwright test checks a near-cap response. A study job paused by the cap retains the provider's exact user-facing message on its result, book and chapter.
- Final checks: backend **75 passed**, **46 deprecation warnings**; frontend TypeScript/Vite build and **3 Playwright tests passed**; the frozen golden SHA-256 check returned **OK**. No real OpenAI call was made during this continuation; earlier paid evaluations in `evidence.md` remain the latest real-provider measurements.
- Finder activation used `open -a`, not a witnessed double-click. The Stop app stopped PID **35127**; reopening the launcher started one new server, PID **45904**, on port **8765**. Observed book status counts before and after were **1 ready, 2 paused**; book contents were not printed. Menu actions and quit-while-processing remain untested. See the [latest evidence](evidence.md) for the live checks.
- No `DATA_DIR` relocation or router-effort change was made: the former would move existing user data, and the latter would reverse the user's `high` setting and 10-second timeout. Physical machine reboot remains unobserved. No commit or push.

## Plan change request v6 (from the user via Claude, 2026-10-08 20:10). Codex: apply it.

`plan.md` is now **v6**. **§15 is the contract for M5–M6** and supersedes earlier sections where they conflict. Background for the user's graduation-thesis presentation: [video script](../../docs/video-script-hybrid-answering.md), [Claude review](review-claude.md), and the v6 rows in [decisions.md](decisions.md).

**Objective:** structure C and Japanese, in one autonomous run M5 → M6.
- Two-branch chat answering: selection and chapter questions use retrieved page segments; book questions use the whole set of included pages with a 1-hour cache.
- Claude Haiku 5.5 with the Citations API: page chips come from citation locations and highlight the cited sentence in the PDF.
- Haiku ingest with structured outputs.
- A Japanese UI, with Japanese answers and study maps.
- Keep Luna as baseline and fallback.

**Non-goals:** translating the book; UI languages other than `ja` and `vi`; relocating `DATA_DIR`; changing OpenAI effort settings; reprocessing existing books automatically.

**Execution:**
- §2 and §15.1 apply. Do not ask the user anything.
- Before writing Anthropic calls, verify parameter names in the official docs.
- Without `ANTHROPIC_API_KEY`, finish with FakeProvider and mark the real-provider parts of A13–A17 BLOCKED with the §15.6 unblock step. The user adds the key; never fill it in or print it.
- Do not stop or restart the user's server on port 8765 (currently PID 45904). Use temporary ports for tests.
- Do not edit `review-claude.md`.
- No commit or push.

**Next for Codex:**
1. **M5.** Implement §15.2–§15.5 and the §15.7 tests. Gates:
   - backend pytest green;
   - frontend TypeScript/build green;
   - Playwright, including the Japanese leftover-text check and the citation highlight/fallback path.

   Checkpoint `handoff.md` and `evidence.md`.
2. **M6.**
   - Freeze `eval/golden-ja.jsonl` by hash before its first run.
   - If the key is present, run baseline vs C (EN and JA) under `MAX_SPEND_USD` in `data/real-verification`.
   - Capture Japanese screenshots.
   - Update the README (language setting, Anthropic data note, measured vs estimated) and the numbers in the video script.
   - Checkpoint with a final status: `COMPLETE`, `COMPLETE_WITH_CONCERNS` or `BLOCKED`.
3. **Finish** with the exact next action for Claude's independent review.

## M5 checkpoint — Codex (2026-10-08)

**COMPLETE_WITH_CONCERNS:** §15.2–§15.5 implementation and §15.7 local tests are in place. Final backend `uv run pytest -q` reached **87 passed**; frontend TypeScript/build passed; Playwright reached **4 passed** on port 8766, including Japanese leftover-text and citation highlight/fallback. Review-identified defects in fallback language, evaluated branch-1 context, refusal cost accounting, citation spans, and cache estimate status were fixed and the backend suite rerun. FakeProvider checks exercise the paths; Anthropic quality, cache usage, cost and timing remain unmeasured because `ANTHROPIC_API_KEY` presence is false. The user-owned server on 8765 was untouched. M6 results and screenshots are recorded below. No commit or push.

## M6 final handoff — Codex (2026-10-08)

**Final status: COMPLETE_WITH_CONCERNS.** M5 implementation and conditional M6 FakeProvider verification are finished. The English golden SHA is unchanged; the Codex-authored Japanese 20-question translation was frozen by SHA before its first run. Nine archived fake evaluations, three credited Japanese screenshots on the CC BY-NC test book, README and video-script updates, backend **87 passed**, frontend build/typecheck and Playwright **4 passed** (plus screenshot capture 1/1) are in `evidence.md`. Fake runs do not establish Claude answer quality or real cache/latency/cost. The fake English branch-1 hit@5 for C (12/13) was lower than the fake baseline (13/13); Japanese C was 4/13 because of generic fake query translation. The private Anthropic key is absent, so **real-provider parts of A13–A17 are BLOCKED**. Isolated lifetime ledger spend stayed USD 0.216035115 below `MAX_SPEND_USD=10.00`; no paid v6 call. No commit or push; no edit to `review-claude.md`; user server 8765 untouched. That running process may still serve the prior code/configuration until the user restarts it from the menu bar app.

**Exact unblock for real Haiku verification:** the user adds `ANTHROPIC_API_KEY` to private `backend/.env` and restarts from the menu bar app. Then, from the repo root, run these commands within `MAX_SPEND_USD`:

```sh
DATA_DIR=./data/real-verification PYTHONPATH=backend .venv/bin/python scripts/evaluate.py --real-model gpt-6-luna --set en --output data/real-verification/eval-runs/v6-real-luna-en.json
DATA_DIR=./data/real-verification PYTHONPATH=backend .venv/bin/python scripts/evaluate.py --real-model claude-haiku-5-5 --set en --output data/real-verification/eval-runs/v6-real-haiku-en.json
DATA_DIR=./data/real-verification PYTHONPATH=backend .venv/bin/python scripts/evaluate.py --real-model claude-haiku-5-5 --set ja --output data/real-verification/eval-runs/v6-real-haiku-ja.json
```

Check actual Anthropic cache-write/read tokens in `llm_calls` and report all A17 metrics, especially book-scope precision on only six answerable questions. The key value must remain private and must not be printed or copied.

**Exact next action for Claude's independent review:** read `CLAUDE.md`, `plan.md` §15, this handoff, the new M5/M6 sections of `evidence.md`, and the current source/tests; independently review the uncommitted M5/M6 implementation against A13–A17, run backend pytest and frontend Playwright on a temporary port, inspect the three screenshots and the archived fake-evaluation JSONs, then record findings in `plans/book-study-mvp/review-claude.md` without committing or pushing. Focus on Anthropic request shapes, spend/refusal and cache accounting, source-page mapping/exclusions, Japanese fallback and UI coverage, and measured-versus-synthetic claims. Return findings to Codex for repair if any; the user alone approves any later commit.

## v6 repair handoff to Claude (2026-10-08)

**Status: COMPLETE_WITH_CONCERNS.** Objective: repair only the three Important findings in Claude's v6 review and rerun local gates. Non-goals remained real-provider spending, server-error localization, frozen-set changes, publication, and changes to the user's server. The earlier M6 key-absent statement is historical: this turn's **boolean-only** presence check returned true, but no paid call or key validation was authorized. Real-provider parts of A13–A17 remain **BLOCKED by the no-paid-API-calls instruction**.

**Files changed:** `backend/app/providers.py`, `chat.py`, `citations.py`, `db.py`, `api.py`, new `backend/migrations/008_llm_stop_reason.sql`, `scripts/evaluate.py`, `frontend/src/components/SettingsDialog.tsx`, `frontend/src/types.ts`, backend tests `test_v6.py`, `test_db.py`, new `test_evaluate.py`, frontend tests `book-flow.spec.ts`, `capture-v6.spec.ts`, and only the [Settings image](screenshots/v6-ja-settings-fake-provider.png). This `handoff.md` and `evidence.md` were updated. **Intentionally untouched:** `review-claude.md`, both other v6 screenshots, the frozen golden sets, private `.env`, user data, and the port-8765 server by our commands. No commit or push.

**Commands/results:** `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` **93 passed**; `npm --prefix frontend run typecheck` passed; `npm --prefix frontend run test:e2e` built successfully and yielded **5 passed, 1 capture case skipped**; `BOOK_STUDY_CAPTURE_V6=1 BOOK_STUDY_CAPTURE_SETTINGS_ONLY=1 npx playwright test tests/capture-v6.spec.ts` **1 passed** on temporary port 8766, which closed afterward. Both frozen SHA checks passed. The Vite large-chunk and dependency deprecation warnings remain. No test or build gate is failing. The new screenshot is labeled FakeProvider and was visually checked; no Haiku quality, cost, cache or citation-precision result was measured. See [evidence.md](evidence.md) for behavior, counters and the observed change of listener PID on port 8765, whose cause is unknown.

**Exact next action for Claude:** independently review this repair against the three Important findings in [review-claude.md](review-claude.md), especially the `max_tokens` error/ledger/estimate paths, quote-to-location verification and eval counters, migration safety, and Settings with a book model different from the default. Run backend pytest and frontend typecheck/Playwright on a temporary port if needed, inspect the recaptured Settings image and the regression tests, then append any new findings to `review-claude.md`. Do not commit, push, print key values, call a paid provider, or touch the user's server on 8765. Only after separate authorization for real-provider calls should the A13–A17 run report `max_tokens_stop_count`, `citation_text_mismatch_count`, `citation_location_rejection_count`, and the original A17 metrics.

## Book-scope evaluation expansion — Codex (2026-10-09)

**Status: COMPLETE_WITH_CONCERNS.** Objective: enlarge the answerable book-scope sample by ten new *Think Python 2e* questions, freeze EN and Japanese translation before their first run, run three real extra-set comparisons under USD 1.50 additional spend, and record all six v6 real runs. Non-goals: tuning prompts or old frozen sets, changing the app/server on port 8765, publishing, committing, or pushing. The remaining concern is independent Claude review and user review of the Codex-authored question/translation labels; neither is represented as completed.

**Freeze and files:** New `eval/golden-book-extra.jsonl` and `eval/golden-book-extra-ja.jsonl` each contain ten answerable book questions with matching IDs and physical-page anchors checked in the actual PDF text. Both are **Codex-authored, not user-reviewed**. SHA-256 values `526ab5d58a99de099543db85549115cfb00a287c502cbd8b358128ec7f79e26a` (EN) and `f71f1e4def12573955667b983d43cf2ebb29a57cfc45d5ccea647fc809275a67` (JA) were written to their `.sha256` files and [evidence.md](evidence.md) before the first new evaluation. `scripts/evaluate.py` now accepts `--set book-extra-en` and `--set book-extra-ja` with the same pre-call hash check; original `en`/`ja` choices remain. Also changed: [README.md](../../README.md), [video script](../../docs/video-script-hybrid-answering.md), [evidence.md](evidence.md), and only the status line of [plan.md](plan.md). Intentionally untouched: `eval/golden.jsonl`, `eval/golden-ja.jsonl` and their hashes, `review-claude.md`, private `.env`, and the user's server. No commit or push.

**Real results:** the original 20-question runs remain archived as `v6-real-luna-en.json`, `v6-real-haiku-en.json`, `v6-real-haiku-ja.json`; the new 10-question runs are `v6-real-luna-book-extra-en.json`, `v6-real-haiku-book-extra-en.json`, `v6-real-haiku-book-extra-ja.json` under ignored `data/real-verification/eval-runs/`. Pooled strict book-scope precision on **16 answerable questions** is **29/45 = .644 Luna EN**, **83/133 = .624 Haiku EN**, **67/106 = .632 Haiku JA**. Overall strict precision is **42/61 = .689**, **98/153 = .641**, **84/130 = .646**, respectively. C is worse on these frozen strict precision comparisons and on mean cost per question (**USD .025370 EN / .012117 JA vs Luna .001373**); Haiku EN question hit is **27/29 vs Luna 28/29**. C's four real runs total **0 citation-text mismatches, 0 location rejections, 0 `max_tokens` stops**, router **60/60**, and roughly **93.5%** book-follow-up cache-read share. **B06 can be a false negative:** its Haiku EN citations miss the frozen expected pp142/154 but include other directly relevant passages. A post-hoc alternative-page sensitivity check can reverse the EN book-scope ranking; no frozen file or official score was altered. The complete six-run tables, TTFT, retrieval, unsupported handling and limitations are at the top of [evidence.md](evidence.md).

**Spend and verification:** `DATA_DIR=./data/real-verification`, with a temporary `MAX_SPEND_USD=2.261119315` (pre-run ledger total plus USD 1.50), was used sequentially for Luna EN, Haiku EN, Haiku JA. `llm_calls` changed from **637 rows / USD 0.761119315** to **677 rows / USD 1.390892665**; additional spend **USD 0.629773350**, below the ceiling. Individual new-run costs: **USD .019298875**, **.408103400**, **.202371075**. JA followed EN and used a warm book cache; cost differences cannot be assigned to language alone. All four frozen SHA files verify. Focused evaluator tests **2/2** and full backend tests **93/93** passed (56 dependency deprecation warnings). CLI accepts all four set names; `load_golden` reads 20/20/10/10 cases. A read-only link check found all 37 local Markdown links in README, video script and evidence. No frontend code changed, so frontend build/Playwright were not rerun. No paid rerun was used for validation.

**Exact next action for Claude:** perform an independent **read-only** A17 review. Read `CLAUDE.md`, [plan.md](plan.md) §15.6, the new top section and freeze in [evidence.md](evidence.md), the two new golden sets and hashes, `scripts/evaluate.py`, the six archived real JSON files and ledger aggregates. Check page anchors against the PDF, JA equivalence, freeze-before-run record, pooled numerator/denominator math, worse-metric disclosure, and measured-versus-estimated wording in README/video script. Return concrete findings to Codex for in-scope repair; keep `review-claude.md` untouched under this task's explicit constraint. Do not call a paid provider, print key values, alter frozen sets, touch port 8765, commit or push. A later user decision governs any commit or publication.

## Chapter-selection experiment handoff to Claude (2026-10-10)

**Status: IMPLEMENTED_AND_MEASURED_WITH_CONCERNS.** One chapter-selection experiment is complete. On Haiku book questions with `BOOK_BRANCH_MODE=select`, a short structured-output selector reads the stored chapter summaries, chooses 3–5 chapter indices, and sends only those chapters' included pages as a plain-text citable document. `count_tokens` must estimate below 98K for this path. No UI button was added; the existing scope line shows selected chapter numbers. Failure returns to the cached whole-book path, or to book-wide retrieval if the selected prompt exceeds the guard. Per-question selected indices/status/token counts are in the new evaluation JSON files; the app also logs successful selection. The selected branch does not use the 1-hour cache. The whole-book path remains the default through `BOOK_BRANCH_MODE=whole` in code and `.env.example`.

**Measured decision:** The four new real runs cover both frozen original sets (20 Q each) and both frozen book-extra sets (10 Q each). All four archived whole-book comparators have matching golden and book hashes. Selection succeeded for **34/34** book questions with **0** fallbacks and billed answer input **32,494–64,306** tokens. Pooled strict book precision on 16 answerable questions per language: EN **83/133 (.624) whole → 89/142 (.627) select**; JA **67/106 (.632) → 81/143 (.566)**. Per-book-question cost (17 book questions, including one unsupported) fell **USD .044112 → .006638 EN** and **.020404 → .006673 JA**. Because JA strict precision dropped, **keep whole as default** under the user's decision rule. Whole EN/JA cache-read share was about 93.5% on book follow-ups; select was 0% by design. The 34 selections yielded 29 distinct chapter combinations, no combination more than twice, so the 1-hour write premium would not have paid back here. All eight runs had 0 citation-text mismatches, location rejections and `max_tokens` stops. The new `llm_calls` ledger changed from **677 / USD 1.390892665** to **802 / USD 1.644686590**, a new spend of **USD .253793925**, under the USD 1.00 ceiling. Complete per-set and pooled strict/±1 precision, hit rate, router, TTFT, cost and limitations are in the top section of [evidence.md](evidence.md).

**Files and gates:** Changed `backend/app/chat.py`, `citations.py`, `config.py`, `providers.py`, `scripts/evaluate.py`, `backend/tests/test_v6.py`, `frontend/src/components/StudyPanel.tsx`, `frontend/src/locale.ts`, `prompts/chapter-select-v1.txt`, `.env.example`, `scripts/setup.sh`, [README.md](../../README.md), [video script](../../docs/video-script-hybrid-answering.md), [evidence.md](evidence.md), [decisions.md](decisions.md), and this handoff. Backend pytest **97 passed**; frontend typecheck passed; Playwright on temporary port **8766** passed **5** tests, with **1** capture-only skip; its test server exited. A code reviewer found a misleading fallback label, which was repaired and covered by a test. The user's server on 8765 was left running. No commit/push, no key value printed, and `review-claude.md` was not edited.

**Exact next action for Claude:** perform an independent **read-only** review of this measured experiment. Read `CLAUDE.md`, [plan.md](plan.md) §15, the new top section of [evidence.md](evidence.md), [decisions.md](decisions.md), the four new `chapter-select-haiku-*.json` files alongside the four archived `v6-real-haiku-*.json` files in ignored `data/real-verification/eval-runs/`, and the changed selector/evaluator code and tests. Recompute strict and ±1 numerators/denominators, question hits, costs from `llm_calls`, token maxima, hash equality, and the default-gate decision; inspect whether the fallback and no-cache behavior match the documented contract. Report concrete findings to Codex for in-scope repair. Do not call a paid provider, print key values, change frozen sets, edit `plans/book-study-mvp/review-claude.md`, touch port 8765, commit or push. A user decision is required for any publication or later change of the default.

## v7 Vietnamese and English handoff to Claude (2026-10-10)

**Status: COMPLETE_WITH_CONCERNS.** The user's new decision drops Japanese from the app and makes
Vietnamese the daily default, with English for the thesis demo. [Plan §16](plan.md) supersedes §15's
Japanese requirements. A stored `ja` app setting migrates to `vi`; active UI, router, answer prompts,
study-map prompts and browser checks now use `vi|en`. The old JA golden files and results were not
edited. Vietnamese questions, including rule-matched questions and common accent-free input, keep
the classifier's English query for the English PDF index. Old study maps retain their saved language;
a quick study-map answer now requires a matching language and directs the user to reprocess otherwise.
The evaluator no longer changes the app's persisted language setting.

**Measured default:** the two Codex-authored, unreviewed VI translations were frozen before the first
real call at SHA-256 `e63ae57c36fd5e15e02d2043733544759a14c5e31c970881c436bbb8a6f56036`
and `634d6b17db69d11d0f0ff0de7f34fd70ae94802fc218613e6308a61a6b7a6355`. Four VI real
Haiku runs in isolated `DATA_DIR=./data/real-verification` were compared with the archived EN whole
and select runs. On 16 answerable book questions/language, pooled strict precision was **EN .624
whole → .627 select** and **VI .5625 → .592**; cost per routed book question was **EN USD .044112
→ .006638** and **VI .032561 → .007771**. Both languages pass the accepted gate, so code,
`.env.example` and setup now default `BOOK_BRANCH_MODE=select`, retaining explicit `whole`. VI
select's ±1 book precision worsened **.797 → .741**, overall hit fell 29/29 → 28/29, and one case
fell back to whole. The full metrics, per-run JSONs and limitations are at the top of [evidence.md](evidence.md).
The `llm_calls` ledger moved **802 calls / USD 1.644686590 → 964 / USD 2.495740140**, **USD
.851053550** new spend including two interrupted attempts, below the USD 1.00 ceiling. The final
retry briefly used a higher technical reservation cap plus an independent actual-ledger watchdog;
see evidence for exact limits. No paid call is needed for the next review.

**Verification and deliverables:** backend pytest **101 passed**, frontend typecheck/build passed,
Playwright on temporary port **8766** **6 passed / 1 capture skip**, and a separate English capture
test **1 passed**. The three 1440×900 English screens for [library](screenshots/v7-en-library-fake-provider.png),
[highlighted-citation workspace](screenshots/v7-en-workspace-citation-fake-provider.png) and
[settings](screenshots/v7-en-settings-fake-provider.png) were visually inspected. Their visible labels
identify FakeProvider, the injected citation where applicable, the book and CC BY-NC 3.0 license.
[README](../../README.md), the [video script](../../docs/video-script-hybrid-answering.md),
[decisions](decisions.md) and [CLAUDE.md](../../CLAUDE.md) reflect v7. Independent code review
findings repaired within this scope include cross-language quick answers, unsaved default-model
changes during language selection, query translation, split logical chapter selection, evaluator
settings mutation and known error localization. The English and Vietnamese browser test checks
representative UI text and `<html lang>`; it is not a claim of exhaustive text coverage.

**Remaining limits:** the VI real runs reused an English legacy study map; the evaluator did not
record full answer text. Real VI study-map generation and every real answer's output language are
therefore unmeasured. The golden questions/pages remain Codex-authored and unreviewed; expected pages
can omit relevant alternatives. Whole/select comparisons were made at different times and cache
warmth can affect cost. Token-count reservation has a safety margin but is not an absolute guarantee
if provider billing diverges. A pre-existing split-chapter ingest edge can mark a book ready while
a chapter with only one verified part still appears processing; it needs separate treatment and did
not alter the v7 *Think Python* measurements. The user-owned server on 8765 (PID 70550 at final
check) was not stopped or restarted and may still serve previous code. No commit or push.

**Exact next action for Claude:** perform an independent **read-only** v7 review. Read `CLAUDE.md`,
§16 of [plan.md](plan.md), the top v7 result/freeze in [evidence.md](evidence.md),
[decisions.md](decisions.md), the eight active EN/VI JSON runs in ignored
`data/real-verification/eval-runs/`, frozen VI/EN SHA files, language/selector/evaluator code and
tests, and the three English screenshots. Recompute the strict and ±1 citation counts, book-question
costs, ledger before/after and fallback count; inspect UI language boundaries, old-map provenance,
split-chapter behavior, and synthetic versus measured claims. Return concrete findings to Codex for
in-scope repair. Do **not** call a paid provider, print keys, alter frozen sets, edit
`plans/book-study-mvp/review-claude.md`, touch the server on 8765, commit or push. The user's separate
restart is needed before the live app shows v7; independent review does not authorize it.

## v8 comprehension-check demo handoff to Claude (2026-10-10)

**Status: IMPLEMENTED_AND_MEASURED_WITH_CONCERNS.** [Plan §17](plan.md) reverses the MVP quiz non-goal
only for a qualitative chapter retrieval-practice demo. The Chapters tab now offers **Kiểm tra mức hiểu /
Check understanding** per chapter. A confirmed estimate precedes first generation and every explicit
regeneration. Sonnet 5.5 proposes one recall, explain and apply candidate with Citations API passages
restricted to included pages; the app drops malformed, uncited or unsupported candidates and shows the
surviving set and dropped count. SQLite migration 010 preserves earlier data with a pre-migration backup.
Haiku 5.5 grades an answer once against its stored rubric and may ask one follow-up; `partly`/`not_yet`
answers can be saved to Notes. Quiz records stay separate from the one chat per book. Flashcards, export
and spaced repetition remain out of scope. Sonnet's model ID and input/cache/output prices were checked
against official Claude Models and Pricing docs on this date.

**Real demo:** in isolated `DATA_DIR=./data/real-verification`, the existing *Think Python 2e* book has
two saved quiz generations: VI chapter 1 kept **3/3**, dropped **0**; EN chapter 16 kept **2/3**, dropped
**1**. Two sample answers were graded: VI `not_yet`, EN `correct`. These are qualitative examples, not
grading-accuracy evidence. The ledger moved from **964 calls / USD 2.495740140** to **978 / USD
2.615595940**; **USD 0.119855800** new spend is below USD 0.50. Migration 010 backed up the isolated
DB to `data/real-verification/app.db.bak-010`. The real calls preceded review repairs that added rubric
text to the support check and preflighted the whole generation reservation. Those repairs are verified
offline, but the historical 3/3 and 2/3 real retention counts have not been rerun on the final code.
No silent paid regeneration was done.

**Files and gates:** backend changes are in `backend/app/{api,config,db,model_catalog,providers,quiz}.py`
and `backend/migrations/010_comprehension_checks.sql`, with quiz tests in `backend/tests/test_quiz.py`.
Frontend changes are in `frontend/src/{App,api,types,locale,styles}` and the Chapters, Quiz, Notes and
PDF reader components, with browser coverage in `frontend/tests/book-flow.spec.ts`. README, CLAUDE.md,
plan, decisions, evidence and this handoff were updated. Backend pytest **117 passed**; frontend
typecheck and build passed; Playwright on temporary port **8766** passed **7** tests with **1 capture-only
skip**. The real quiz source chips were opened in a browser and highlighted PDF pages **23** and **178**;
the four visually inspected, honestly labelled captures are [VI overview](screenshots/v8-vi-quiz-overview-real-sonnet-haiku.png),
[VI source](screenshots/v8-vi-quiz-real-sonnet-haiku.png), [EN overview](screenshots/v8-en-quiz-overview-real-sonnet-haiku.png),
and [EN source](screenshots/v8-en-quiz-real-sonnet-haiku.png). The large frontend chunk warning remains.
The temporary screenshot server on **8767** exited; the user's server on **8765** was not restarted or
stopped and still serves its previous backend process. No key value was printed or copied; no commit or
push; `review-claude.md` was not edited.

**Exact next action for Claude:** perform an independent **read-only** v8 review. Read `CLAUDE.md`,
[plan §17](plan.md), the top v8 section of [evidence.md](evidence.md), [decisions.md](decisions.md),
the migration, quiz/provider/API/frontend code and tests, the isolated ledger and saved quiz rows,
and the four screenshots. Check the Citations API request/response mapping, included-page enforcement
and support-drop decisions, batch reservation and ledger behavior, migration/Notes provenance, stale
page/language handling, one-follow-up rule, i18n and PDF highlight. Distinguish the real historical
run from the final offline fixes and from FakeProvider browser coverage. Report concrete findings to
Codex for in-scope repair; do not trigger paid regeneration, print or copy keys, edit
`plans/book-study-mvp/review-claude.md`, touch port 8765, commit or push. The user must separately
restart the 8765 server to use these new routes there and approve any later commit or publication.
