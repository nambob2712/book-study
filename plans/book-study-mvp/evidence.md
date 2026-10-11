# Book Study MVP evidence

Date: 2026-10-10. Evidence is recorded after each milestone. Fake-provider, local fixture, and real-provider results are distinguished.

## v8 comprehension-check demo — real Sonnet/Haiku run (2026-10-10)

**Measured, qualitative only.** On the existing *Think Python, 2nd Edition* (244-page PDF; book hash
`9d923cacf1b07e88a6314395a5afafae1aa01cd1aa0ce16b1851d38b18542487`) in isolated
`DATA_DIR=./data/real-verification`, the app generated three candidates per chapter with real
`claude-sonnet-5-5`, then used real `claude-haiku-5-5` to check passage support and grade two sample
answers. Chapter 1 in Vietnamese kept **3/3** (`recall`, `explain`, `apply`), dropped **0**. Chapter 16 in
English kept **2/3** (`recall`, `explain`), dropped **1**. The question source quotes were checked against
physical PDF pages **23–25** and **178**, all within their chapter's included pages. The page/quote
match and model support check do not establish general answer or grading accuracy. On a manual reading,
the five retained questions ask about concepts on their cited pages; chapter 1's application question
uses the book's `^` versus `**` example and states `6 ^ 2` = 4 in the question. The stored citation
explains the operators but ends before the page's numeric output example, so a reader should open the
full page when judging that detail. The one dropped candidate is counted, with no accuracy label.

The VI sample answer “Đó là một phép tính.” received `not_yet` with one Vietnamese sentence explaining
the missing instruction-sequence idea. The EN sample answer about pure functions not changing arguments
or causing side effects received `correct` with one English sentence. These are **two examples**, not a
grading benchmark. No follow-up was asked in these two real grades; the one-follow-up path is covered by
FakeProvider tests. No quiz generation or grade was written to chat messages.

Before generation, the three-call estimates were **USD 0.119542** for VI chapter 1 (29,051 counted
prompt tokens) and **USD 0.106402** for EN chapter 16 (22,481 counted prompt tokens). The real ledger
went from **964 calls / USD 2.495740140** to **978 calls / USD 2.615595940**: **14 new calls / USD
0.119855800**, below the USD 0.50 ceiling. Of the new cost, six Sonnet generation calls were **USD
0.119284000**, six Haiku support checks **USD 0.000315600**, and two Haiku grade calls **USD
0.000256200**. All 14 were recorded `ok`. The run used `MAX_SPEND_USD=2.98` as an additional technical
cap and did not change the private `.env`. Migration 010 created
`data/real-verification/app.db.bak-010` before changing the DB. No key value was printed or copied.

These real calls preceded two review repairs: the support-check prompt now checks the rubric as well
as the question/model answer, and a batch reservation now preflights the entire generation. The
recorded 3/3 and 2/3 retention counts therefore describe the historical run, not a rerun of the
final code. Both repairs have FakeProvider regression coverage; no paid regeneration was triggered.

**Local verification:** backend pytest **117 passed** (56 existing dependency warnings). The new
offline tests cover parser/validation, unsupported and uncited drops, included chapter pages, persistence,
explicit regeneration, two-stage grading, quiz-linked Notes and migration backup. Frontend typecheck
and production build passed. Playwright on temporary port **8766** passed **7** tests, with **1
capture-only test skipped**; the server exited. The quiz browser flow covers estimate confirmation,
FakeProvider generation and grading, a single follow-up, Notes, reload without a new generation call,
language staleness and VI/EN labels. These browser assertions do not validate real-model grading.

The thesis screenshots below were captured at **1600×1000** from the saved, real-provider *Think Python*
quiz in the isolated verification DB, without new model calls. They show the persisted sample answer
and grade, not a fresh or user-validated learner trial. The overview images show question counts and
grading; the source images show a clicked citation and highlighted PDF passage. Browser inspection found
**8** highlight rectangles on VI PDF page 23 and **12** on EN PDF page 178, with zero citation-highlight
fallbacks in those two capture sessions. Both images were visually inspected for legible VI/EN labels,
chapter/page alignment and visible source marks. The source blocks retain the Citations API's raw
Docling-style Markdown markers (including `**` in the VI quote); the PDF highlight uses normalized
search text without changing the saved citation.

| Language and saved chapter | Overview | Source jump and PDF highlight |
|---|---|---|
| VI · chapter 1, 3 kept / 0 dropped | [Real Sonnet/Haiku quiz overview](screenshots/v8-vi-quiz-overview-real-sonnet-haiku.png) | [Real Sonnet/Haiku source view](screenshots/v8-vi-quiz-real-sonnet-haiku.png) |
| EN · chapter 16, 2 kept / 1 dropped | [Real Sonnet/Haiku quiz overview](screenshots/v8-en-quiz-overview-real-sonnet-haiku.png) | [Real Sonnet/Haiku source view](screenshots/v8-en-quiz-real-sonnet-haiku.png) |

The temporary real-data server on port **8767** was stopped after capture. The user's server on **8765**
remained running; the updated backend routes will appear there only after the user restarts it. The
existing frontend build emits a large-chunk warning. No commit or push was made, and
`review-claude.md` was not edited.

## v7 result — Vietnamese and English only (2026-10-10)

**Decision:** `BOOK_BRANCH_MODE=select` is now the default for both supported languages; an explicit
`whole` setting remains available. On the frozen original + extra sets, the user's per-language gate
passes: pooled strict book-scope citation-page precision does not fall and ledger cost per routed book
question falls in both EN and VI. The v6 decision below to keep `whole` because JA fell is historical;
Japanese is no longer a supported app language. These fractions count citations, not questions. The
16 answerable book questions per language produce different citation denominators in each mode.

| Real Haiku, pooled original + extra (30 Q/language) | Strict all | ±1 all | Strict book (16 answerable Q) | ±1 book | Question hit all · book | Router | Retrieval hit@5 | Branch-1 supplied hit@5 | Cost/Q · book Q (USD) | TTFT p50 retrieved · book (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| EN whole, archived | 98/153 (.641) | 122/153 (.797) | 83/133 (.624) | 104/133 (.782) | 27/29 · 15/16 | 30/30 | 28/30 | 13/13 | .025370 · .044112 | 1,994 · 4,195 |
| EN select, archived | 105/164 (.640) | 129/164 (.787) | 89/142 (.627) | 111/142 (.782) | 28/29 · 16/16 | 30/30 | 28/30 | 13/13 | .004140 · .006638 | 2,409 · 4,021 |
| VI whole, new | 89/152 (.586) | 124/152 (.816) | 72/128 (.5625) | 102/128 (.797) | 29/29 · 16/16 | 30/30 | 29/30 | 13/13 | .018958 · .032561 | 2,166 · 3,710 |
| VI select, new | 102/166 (.614) | 126/166 (.759) | 87/147 (.592) | 109/147 (.741) | 28/29 · 16/16 | 30/30 | 28/30 | 13/13 | .004943 · .007771 | 2,439 · 4,621 |

All four pooled series handled the one unsupported question with the canonical no-citation answer;
the other 29 questions are answerable. Book cost divides by 17 routed book questions, including that
unsupported case. EN select cost is about 85% below EN whole on this measure; VI select is about 76%
below VI whole. **Worse v7 metrics are visible:** VI select's ±1 book precision falls .797 → .741,
overall ±1 precision falls .816 → .759, overall question hit falls 29/29 → 28/29, retrieval
hit@5 falls 29/30 → 28/30, and book TTFT p50 rises 3,710 → 4,621 ms. EN select's overall strict
precision is .640 versus .641 whole; EN overall ±1 is .787 versus .797, while retrieved TTFT p50
rises 1,994 → 2,409 ms. The agreed default gate uses **strict book precision and book-question
cost**, not these secondary measures.

| New VI real run (`DATA_DIR=./data/real-verification`) | Strict all | ±1 all | Strict book | ±1 book | Question hit all · book | Cost (USD) | Book TTFT p50 (ms) | Selection |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| [VI original whole](../../data/real-verification/eval-runs/v7-real-haiku-vi-whole.json) | 34/71 | 54/71 | 17/47 | 32/47 | 19/19 · 6/6 | .357635800 | 2,666 | n/a |
| [VI extra whole](../../data/real-verification/eval-runs/v7-real-haiku-book-extra-vi-whole.json) | 55/81 | 70/81 | 55/81 | 70/81 | 10/10 · 10/10 | .211106400 | 3,751 | n/a |
| [VI original select](../../data/real-verification/eval-runs/v7-real-haiku-vi-select.json) | 38/76 | 49/76 | 23/57 | 32/57 | 18/19 · 6/6 | .062639650 | 4,521 | 7/7 selected |
| [VI extra select](../../data/real-verification/eval-runs/v7-real-haiku-book-extra-vi-select.json) | 64/90 | 77/90 | 64/90 | 77/90 | 10/10 · 10/10 | .085644400 | 4,644.5 | 9/10 selected; 1 fallback whole |

The archived EN comparators are [whole original](../../data/real-verification/eval-runs/v6-real-haiku-en.json),
[whole extra](../../data/real-verification/eval-runs/v6-real-haiku-book-extra-en.json),
[select original](../../data/real-verification/eval-runs/chapter-select-haiku-en.json) and
[select extra](../../data/real-verification/eval-runs/chapter-select-haiku-book-extra-en.json).
All eight active-language JSON files match their frozen golden SHA-256 and the same PDF SHA-256
`9d923cacf1b07e88a6314395a5afafae1aa01cd1aa0ce16b1851d38b18542487`. The VI set hashes
were recorded at the freeze checkpoint immediately below, before the first real VI run.

Selected VI prompts counted **32,503–64,353** tokens. One VI extra-set selector returned an invalid
selection; that case used the existing whole-book fallback and counted 224,017 prompt tokens. VI select
therefore has **16/17** selected book questions, not 17/17. Book-follow-up cache-read share was
**93.49% whole vs 20.88% select** for VI; the selected branch has no cache, and the select-mode cache
reads came from that whole-book fallback. EN was about **93.51% whole vs 0% select**. Across these
active-language runs there were **0 citation-text mismatches, 0 rejected citation locations, and 0
`max_tokens` stops**. A matching text/location shows that the quote came from supplied PDF context;
it does not establish that every answer claim is supported. TTFT starts at the answer stream and
excludes the selector and token-count round trips, so it understates full user-perceived latency.

**Spend accounting:** before the first VI call, `llm_calls` had **802 rows / maximum ID 802 / USD
1.644686590**. After all VI work it had **964 rows / maximum ID 964 / USD 2.495740140**: **162 new
calls / USD .851053550**, below the USD 1.00 ceiling. The four completed JSON runs account for USD
.717026250; USD .134027300 came from two interrupted attempts and is included in the total. The
first VI extra whole attempt stopped when the conservative byte-based reservation exceeded the
initial cap; a counted-token reservation with a 10% + 512-token margin was then added for Anthropic
book documents. The first VI extra select attempt stopped when its invalid selection fell back to a
large whole-book reservation. For the final retry, the technical `MAX_SPEND_USD` setting was raised
from baseline + USD .95 to baseline + USD 1.30 to admit the reservation; an independent ledger
watchdog checked actual new spend at 0.5-second intervals and would stop at USD .95. Actual new spend
finished at USD .851053550. This separates the configured reservation ceiling from the user's
**actual-spend** ceiling and discloses both stopped attempts. No further paid run was made.

The VI questions are Codex-authored translations and **not user-reviewed**; the English originals and
expected-page annotations are also Codex-authored. These small, fixed sets can omit defensible
alternative pages, notably B06 as discussed below. EN whole/select came from earlier runs rather
than a simultaneous randomized comparison; run order, cache warmth and one VI fallback affect cost.
The observed default choice is specific to this book, model, sets and frozen expected pages. The VI
runs reused an **English legacy study map** in the isolated evaluation DB: new ledger IDs 803–964
contain router, chapter-selector and answer calls, but no study-map ingest. The evaluator records
route/citations/cost, not full answer text, so these runs do not verify that every real VI answer was
in Vietnamese, nor do they measure real VI study-map generation. The code instructs the provider in
the selected language; FakeProvider tests verify that instruction path. Provider token counting is
an estimate: the 10% + 512-token reservation margin is a guard, not proof of an absolute spend bound
if billed input diverges beyond it. The actual ledger spend above is the measured ceiling check.

**Local gates and screenshots after independent code review.** Backend pytest **101 passed** (56
dependency deprecation warnings); frontend TypeScript check and production build passed (Vite
reported a large-bundle warning); Playwright on temporary port **8766** passed **6** ordinary E2E
tests with **1** capture-only skip. A separate capture run passed **1/1** and the test server exited;
port 8766 was free afterward. The browser test checks representative English and Vietnamese
interface text, attributes and `<html lang>` in both modes, including legacy `ja` normalization;
book text, model names and technical labels are excluded. The three final **English UI / FakeProvider**
screens were inspected at 1440×900: [library](screenshots/v7-en-library-fake-provider.png),
[workspace with an injected synthetic citation and PDF text highlight](screenshots/v7-en-workspace-citation-fake-provider.png),
and [settings](screenshots/v7-en-settings-fake-provider.png). Each image visibly labels its synthetic
status and credits Allen B. Downey's *Think Python, 2nd Edition* under CC BY-NC 3.0. These are UI
demonstrations, not screenshots of a real Haiku answer. Independent review findings about a
cross-language saved-map quick reply, ASCII Vietnamese search query, unsaved model changes during
language selection, split-chapter selection, evaluator mutation of the app language, and localized
error recovery were repaired and covered by focused or browser checks. One older split-chapter ingest
case remains: when only one part of a multi-part chapter has a verified claim, the book may become
ready while that chapter is still displayed as processing; this was not introduced by v7 and needs
separate source-faithful handling. The user's listener on **8765, PID 70550**, was left running;
its loaded code may still be the prior version until the user restarts it. No commit, push, key
exposure, change to `review-claude.md`, or further paid call.

## v7 Vietnamese evaluation freeze — before first VI run (2026-10-10)

The user replaced Japanese app support with Vietnamese (default) and English (thesis demo); §16 of
[plan.md](plan.md) is the active language contract. The Japanese golden files and results below are archived
historical evidence and remain unchanged. The new questions in `eval/golden-vi.jsonl` (20) and
`eval/golden-book-extra-vi.jsonl` (10) are **Codex-authored translations, not user-reviewed**. IDs, expected
physical pages, scopes, selection anchors and chapter metadata match the English source sets exactly; only
the question wording changed. Both files were frozen **before any VI real-provider run**:

| Frozen VI set | SHA-256 |
|---|---|
| `eval/golden-vi.jsonl` | `e63ae57c36fd5e15e02d2043733544759a14c5e31c970881c436bbb8a6f56036` |
| `eval/golden-book-extra-vi.jsonl` | `634d6b17db69d11d0f0ff0de7f34fd70ae94802fc218613e6308a61a6b7a6355` |

The matching `.sha256` files hold the runner's pre-call checks. Isolated
`DATA_DIR=./data/real-verification` ledger before the VI runs: **802 calls, maximum ID 802,
USD 1.644686590**. Anthropic key presence was checked as a boolean only. The planned absolute cap is
USD **2.594686590** (baseline + USD .95), below the user's USD 1.00 new-spend ceiling. The real run has
not begun at this freeze checkpoint.

## Chapter selection before citation — one measured experiment (2026-10-10)

**Decision: retain `BOOK_BRANCH_MODE=whole` as the default.** Selection reduced ledger cost per book question, but pooled Japanese strict book-scope precision fell from **67/106 (.632)** to **81/143 (.566)** on the same 16 answerable questions. On the original sets alone, EN fell from **22/44 (.500)** to **23/53 (.434)** and JA from **22/48 (.458)** to **25/61 (.410)**. EN pooled precision rose only slightly, **83/133 (.624) → 89/142 (.627)**. The required no-drop condition therefore fails. More citations were emitted in selection runs, so compare the fractions rather than just the correct-citation numerators.

**Method and provenance.** The `whole` comparator is the four archived real Haiku runs from 2026-10-09; the four new `select` runs below used the same frozen golden-set SHA-256 values and the same PDF SHA-256. They are a historical comparison, not a randomized simultaneous A/B test. The original and extra sets are Codex-authored and have not been user-reviewed. EN ran before JA in both series; cached whole-book cost depends on order and cache warmth. Strict and ±1 scores compare physical cited pages with frozen expected pages, which can omit relevant alternatives (see B06 below); neither score proves semantic support for every answer claim.

For each Haiku book-scope question, one low-effort structured-output call selected 3–5 distinct chapter indices from stored chapter summaries. Only included pages of those chapters became the plain-text citable document. The assembled answer prompt was counted before sending and required to be below **98,000 estimated tokens**, leaving margin below Haiku's 100K price boundary. All **34/34** book questions selected successfully; **0** fell back to whole-book or retrieval. The new JSON records `selected_chapters`, `selection_status`, and `prompt_tokens` per question, and the running app includes the chosen indices in its existing scope label. Counted prompts ranged **32,494–64,306** tokens; billed book-answer input ranged **32,494–64,306**, with a maximum below 100K. The selected branch omitted the 1-hour cache: its write costs 2× ordinary input and requires at least three requests with an identical prefix to save money; the 34 selections formed **29 distinct chapter combinations**, with no combination appearing more than twice. Whole-book mode still uses the 1-hour cache. This break-even reasoning follows the [Anthropic prompt-caching rules](https://platform.claude.com/docs/en/build-with-claude/prompt-caching); the [token-count endpoint is an estimate](https://platform.claude.com/docs/en/build-with-claude/token-counting).

| Pooled original + extra, 30 Q/language | Strict all | ±1 all | Strict book, 16 answerable Q | ±1 book | Question hit all / book | Router | Cost/Q / book Q (USD) | TTFT p50 retrieved / book (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Haiku EN whole | 98/153 (.641) | 122/153 (.797) | 83/133 (.624) | 104/133 (.782) | 27/29 · 15/16 | 30/30 | .025370 / .044112 | 1,994 / 4,195 |
| Haiku EN select | 105/164 (.640) | 129/164 (.787) | 89/142 (.627) | 111/142 (.782) | 28/29 · 16/16 | 30/30 | .004140 / .006638 | 2,409 / 4,021 |
| Haiku JA whole | 84/130 (.646) | 109/130 (.838) | 67/106 (.632) | 87/106 (.821) | 29/29 · 16/16 | 30/30 | .012117 / .020404 | 2,865 / 4,900 |
| Haiku JA select | 97/165 (.588) | 124/165 (.752) | 81/143 (.566) | 104/143 (.727) | 28/29 · 16/16 | 30/30 | .004319 / .006673 | 2,671 / 4,135 |

Book cost divides by **17** routed book questions per language, including the one unsupported original-set question; strict book precision and book hit divide over the **16 answerable** book questions. Overall precision uses answerable questions only (**29/language**). TTFT starts at the answer stream request and excludes selector and token-count round trips; it is not full user-perceived latency. `branch1_hit_at_5` remains defined only for selection/chapter questions and omits any book-to-retrieval fallback. Combined across EN+JA, strict all is **182/283 (.643) whole vs 202/329 (.614) select**; strict book is **150/239 (.628) vs 170/285 (.596)** on 32 answerable book questions. The combined book result also fails the no-drop gate.

| Archived whole / new select run | Strict all | ±1 all | Strict book | ±1 book | Question hit all / book | Router | Cost/Q / book Q (USD) | TTFT p50 retrieved / book (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [EN original whole](../../data/real-verification/eval-runs/v6-real-haiku-en.json) | 37/64 | 49/64 | 22/44 | 31/44 | 18/19 · 6/6 | 20/20 | .017650 / .048829 | 1,994 / 5,274 |
| [EN original select](../../data/real-verification/eval-runs/chapter-select-haiku-en.json) | 39/75 | 50/75 | 23/53 | 32/53 | 18/19 · 6/6 | 20/20 | .002879 / .006602 | 2,409 / 4,021 |
| [EN extra whole](../../data/real-verification/eval-runs/v6-real-haiku-book-extra-en.json) | 61/89 | 73/89 | 61/89 | 73/89 | 9/10 · 9/10 | 10/10 | .040810 / .040810 | n/a / 3,932 |
| [EN extra select](../../data/real-verification/eval-runs/chapter-select-haiku-book-extra-en.json) | 66/89 | 79/89 | 66/89 | 79/89 | 10/10 · 10/10 | 10/10 | .006663 / .006663 | n/a / 3,972.5 |
| [JA original whole](../../data/real-verification/eval-runs/v6-real-haiku-ja.json) | 39/72 | 54/72 | 22/48 | 32/48 | 19/19 · 6/6 | 20/20 | .008057 / .020642 | 2,865 / 7,327 |
| [JA original select](../../data/real-verification/eval-runs/chapter-select-haiku-ja.json) | 41/83 | 55/83 | 25/61 | 35/61 | 18/19 · 6/6 | 20/20 | .003097 / .006544 | 2,671 / 4,418 |
| [JA extra whole](../../data/real-verification/eval-runs/v6-real-haiku-book-extra-ja.json) | 45/58 | 55/58 | 45/58 | 55/58 | 10/10 · 10/10 | 10/10 | .020237 / .020237 | n/a / 1,591.5 |
| [JA extra select](../../data/real-verification/eval-runs/chapter-select-haiku-book-extra-ja.json) | 56/82 | 69/82 | 56/82 | 69/82 | 10/10 · 10/10 | 10/10 | .006764 / .006764 | n/a / 3,919.5 |

For the four selected runs, book-follow-up cache-read share was **0%** in every run by design, versus about **93.5%** in each archived whole run. Across both modes and all four sets: **0 citation-text mismatches, 0 rejected citation locations, 0 `max_tokens` stops**; the new runs also had **0 selector fallback**. This validates citation text/location mapping against supplied context, not the relevance of each quote to an answer. Selected EN and JA each had router **30/30**. New-set costs from `llm_calls` were **USD .057581900 EN original**, **.061947225 JA original**, **.066628600 EN extra**, and **.067636200 JA extra**. Ledger before/after: **677 calls / USD 1.390892665 → 802 calls / USD 1.644686590**, or **125 calls / USD .253793925** new spend. The run-level hard cap was the initial ledger total plus **USD .95**, safely below the user's USD 1.00 new-spend limit. Of the new calls, 34 were chapter selectors, 31 routers and 60 answers. `MAX_SPEND_USD` and the provider's reservation guard remained active. The user's server on 8765 was not stopped or restarted; no commit or push; `review-claude.md` was not edited.

**Offline gates and review.** Backend pytest **97 passed** (56 dependency deprecation warnings); frontend typecheck passed; Playwright on temporary port **8766** passed **5** tests with **1** capture-only skip, and its test server exited. An independent code reviewer and fallback audit checked the new path. A code review finding about a misleading selected-chapter label on book-wide retrieval fallback was repaired and covered by a regression assertion. Independent Claude review of the measured experiment remains the next handoff action.

## Real v6 results — Luna baseline versus structure C (2026-10-09)

**A17 regressions, stated first.** On the pooled English 30-question comparison, structure C / Haiku EN has lower strict citation precision than Luna overall (**98/153 = .641 vs 42/61 = .689**) and for the **16 answerable book questions** (**83/133 = .624 vs 29/45 = .644**). Haiku JA also trails the Luna EN baseline overall (**84/130 = .646**) and for book scope (**67/106 = .632**). Mean ledger cost per question is higher for C: **USD .025370 EN / .012117 JA vs .001373 Luna**. Haiku EN hits an expected citation page on **27/29** answerable questions versus Luna **28/29**; the extra 10-question set alone is **9/10 vs 10/10**. On the original 20-question set, Haiku JA first-token p50 is slower in both branches (**2,865 vs 2,669 ms retrieved; 7,327 vs 5,833.5 ms book**); its pooled retrieved-branch p50 remains 2,865 vs 2,669 ms. The extra-set Haiku EN strict precision is **61/89 = .685 vs Luna 20/27 = .741**. These are every worse A17 metric observed in these run comparisons; a missing branch or unsupported case is marked n/a below, not scored as a failure.

**What C measured well:** across its four real runs, **0 citation-text mismatches, 0 rejected citation locations, 0 `max_tokens` stops**, router **60/60 = 1.00**, and book-follow-up cache-read share **about 93.5%** in every run. A matching quote/location verifies that cited text is in the supplied PDF context; it does not prove that the cited text supports every answer claim. C's pooled book-question hit is **15/16 EN and 16/16 JA**, versus Luna's **15/16**. The comparison changes both model and answering structure; JA also changes question language. New EN ran before JA, so JA reused a warm book cache and its lower observed cost does not isolate a language effect.

The original sets contain 20 questions each, including **six answerable book questions**, 13 answerable chapter/selection questions and one unsupported book question. Each new set contains **ten answerable book questions**. Thus a pooled language/model column has **30 questions, 29 answerable and 16 answerable book questions**. Strict precision is the count of valid cited physical pages matching a frozen expected page divided by all valid cited physical pages; pooled fractions sum citation counts, not run percentages. The expected-page lists are Codex-authored and not user-reviewed, and can omit other relevant pages. Therefore the ordering above is an outcome of this frozen annotation, not a general ranking of semantic answer quality.

| Real archived run | Questions | Strict all | Strict book | Question hit | Router | Retrieval hit@5 | Branch-1 supplied hit@5 | Unsupported |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| [Luna EN, original](../../data/real-verification/eval-runs/v6-real-luna-en.json) | 20 | 22/34 (.647) | 9/18 (.500), 6 Q | 18/19 | 19/20 | 18/20 | 13/13 | yes |
| [Haiku EN, original](../../data/real-verification/eval-runs/v6-real-haiku-en.json) | 20 | 37/64 (.578) | 22/44 (.500), 6 Q | 18/19 | 20/20 | 18/20 | 13/13 | yes |
| [Haiku JA, original](../../data/real-verification/eval-runs/v6-real-haiku-ja.json) | 20 | 39/72 (.542) | 22/48 (.458), 6 Q | 19/19 | 20/20 | 19/20 | 13/13 | yes |
| [Luna EN, extra](../../data/real-verification/eval-runs/v6-real-luna-book-extra-en.json) | 10 | 20/27 (.741) | 20/27 (.741), 10 Q | 10/10 | 10/10 | 10/10 | n/a | n/a |
| [Haiku EN, extra](../../data/real-verification/eval-runs/v6-real-haiku-book-extra-en.json) | 10 | 61/89 (.685) | 61/89 (.685), 10 Q | 9/10 | 10/10 | 10/10 | n/a | n/a |
| [Haiku JA, extra](../../data/real-verification/eval-runs/v6-real-haiku-book-extra-ja.json) | 10 | 45/58 (.776) | 45/58 (.776), 10 Q | 10/10 | 10/10 | 10/10 | n/a | n/a |

| Same run order | TTFT p50 retrieved / book (ms) | Cost per question (USD) | Book-follow-up cache read | Text mismatch / location rejection / max-token stops |
|---|---:|---:|---:|---:|
| Luna EN, original | 2,669 / 5,833.5 | .001094 | 0% | 0 / 0 / 0 |
| Haiku EN, original | 1,994 / 5,274 | .017650 | 93.52% | 0 / 0 / 0 |
| Haiku JA, original | 2,865 / 7,327 | .008057 | 93.51% | 0 / 0 / 0 |
| Luna EN, extra | n/a / 4,016.5 | .001930 | 0% | 0 / 0 / 0 |
| Haiku EN, extra | n/a / 3,932 | .040810 | 93.51% | 0 / 0 / 0 |
| Haiku JA, extra | n/a / 1,591.5 | .020237 | 93.50% | 0 / 0 / 0 |

| Pooled original + extra | Strict all | Strict book, 16 Q | Question hit all / book | Router | Cost per question | TTFT p50 retrieved / book (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Luna EN baseline | 42/61 (.689) | 29/45 (.644) | 28/29 · 15/16 | 29/30 | USD .001373 | 2,669 / 4,917.5 |
| Haiku EN, C | 98/153 (.641) | 83/133 (.624) | 27/29 · 15/16 | 30/30 | USD .025370 | 1,994 / 4,195 |
| Haiku JA, C | 84/130 (.646) | 67/106 (.632) | 29/29 · 16/16 | 30/30 | USD .012117 | 2,865 / 4,900 |

The pooled book-follow-up cache-read shares are **93.513% EN** and **93.503% JA**; every run's individual share appears above. **Annotation sensitivity:** extra-set case B06 expects pages 142 and 154, yet Haiku EN's eight citations to pp130, 137, 201–202 include passages relevant to parts of the question (list hashability, tuple immutability and Markov prefixes). Its **0/8** strict score and **0/1** question hit are therefore plausible false negatives, not proof that those citations are unrelated. As an explanatory counterfactual only, accepting pp130, 137, 201–202 for B06 would change pooled EN book precision to **30/45 = .667 Luna** and **91/133 = .684 Haiku**, reversing that one ordering; other alternative pages may also be defensible. **The frozen score and files above remain unchanged**, and no post-run reannotation is treated as official benchmark evidence. The new runs followed the freeze below and used `DATA_DIR=./data/real-verification`; `MAX_SPEND_USD` was temporarily limited to the ledger baseline plus USD 1.50. The `llm_calls` ledger went from **637 calls / USD 0.761119315** to **677 calls / USD 1.390892665**: **40 new calls / USD 0.629773350**, below the new-spend ceiling. New-run costs were USD **0.019298875** Luna EN, **0.408103400** Haiku EN and **0.202371075** Haiku JA. The 10 Haiku EN answer calls recorded **209,442 cache-write** and **1,884,978 cache-read** input tokens; the JA continuation recorded **0 cache-write** and **2,094,420 cache-read** input tokens across its book answer calls. No new ledger row stopped at `max_tokens`. The user's server on port 8765 was not stopped or restarted; no commit or push; `review-claude.md` was not edited.

## Book-scope expansion freeze — recorded before the first extra-set run (2026-10-09)

The two new 10-question files are **Codex-authored, not user-reviewed**. `eval/golden-book-extra.jsonl` is English; `eval/golden-book-extra-ja.jsonl` is its Japanese translation, with the same IDs, book scope and physical expected pages. All ten are answerable. They add to, and do not edit, the existing frozen 20-question sets. The source is the same 244-page *Think Python, 2nd Edition* PDF (SHA-256 `9d923cacf1b07e88a6314395a5afafae1aa01cd1aa0ce16b1851d38b18542487`). I checked the actual PDF text at every page below, using one-based physical page numbers. Multiple anchors mark a question whose answer spans those passages; they are not claims that these are the only possibly relevant pages.

| New ID | Physical-page text checked before freeze |
|---|---|
| B01 | p65 recursive `countdown` reaches its base case; p87 `while` countdown decreases `n` until the condition is false. |
| B02 | p119 a mutable aliased list reflects changes through either reference; p173 a Rectangle parameter aliases its caller and introduces copying; p174 shallow versus deep copy of its embedded Point. |
| B03 | p131 a dictionary memo prevents repeated Fibonacci calls; p229 hash buckets kept bounded support fast lookup. |
| B04 | p115 map and filter loops, p116 filter definition; pp206–207 equivalent comprehensions and the debugging trade-off. |
| B05 | p149 word-frequency histogram; pp209–210 `Counter` counts, missing-key behavior, operations and `most_common`. |
| B06 | p142 immutable tuple keys for name pairs; p154 Markov prefix needs a dictionary key and uses tuple shifting. |
| B07 | p178 pure `add_time` creates a new Time; pp187–188 `__add__` makes `+` invoke a Time method. |
| B08 | p162 `try/except` around a failed file open; pp218–219 exception traceback and runtime-error diagnosis. |
| B09 | p196 Card `__lt__` defines suit/rank order; p198 Deck sort uses it and Hand inherits or overrides Deck methods. |
| B10 | p151 dictionary subtraction stores unused `None` values; p208 set difference removes that overhead. |

**Frozen before any extra-set evaluation:** English SHA-256 `526ab5d58a99de099543db85549115cfb00a287c502cbd8b358128ec7f79e26a` in `eval/golden-book-extra.sha256`; Japanese SHA-256 `f71f1e4def12573955667b983d43cf2ebb29a57cfc45d5ccea647fc809275a67` in `eval/golden-book-extra-ja.sha256`. No run on either new set had begun when these values were recorded. Isolated `data/real-verification/app.db` ledger before the new runs: **637 calls, maximum ID 637, USD 0.761119315**. The additional real-provider spend ceiling for this continuation is **USD 1.50**, checked against that baseline after each run.

**Historical M6 fake checkpoint:** on the final FakeProvider English runs, branch-1 supplied-page hit@5 was **12/13 (0.923)** for structure C versus **13/13 (1.000)** for the v5-shaped fake baseline. The Japanese structure-C fake run was **4/13 (0.308)** because its generic fake English query was a pathway limitation. The real-provider results above supersede the historical key-absent statement in M6; fake metrics remain synthetic.

The M4 and M6 key-absent checkpoints below are historical. The user's later key entry unblocked A9/A12, and the real v6 A17 runs at the top supersede M6's blocked evaluation claim. Other real-provider acceptance gates require their own evidence.

## M1 checkpoint — core and setup

Status: COMPLETE for M1 core; the `start.sh` live-server check remains scheduled for M2 when `app.api` exists.

- Repository initialized locally on `main`; `git remote -v` returned no remotes. No commit or push.
- `scripts/setup.sh` completed with `uv` Python 3.12 and npm dependencies. `stat -f '%Lp %N' backend/.env` returned `600 backend/.env`; `git check-ignore backend/.env data/` returned both paths. Provider key status booleans were all false. No key values were printed.
- `PYTHONPATH=backend .venv/bin/python -m app.cli ingest data/fixtures/m1-small.pdf` ingested a generated, ignored 10-page local PDF: 6 included pages, 2 outline chapters, 4 chunks, token estimate 10,006 and peak-price cost estimate USD 0.0073218. The fixture is local test data, not a real book or quality benchmark.
- `.venv/bin/python -m pytest -q backend/tests` returned **20 passed**. This covers migrations/backup, provider fake/cache/cap, PDF parse/range/labels/TOC/index/chapter/chunks, retrieval fusion, citation validation, glossary, and book registration/indexing. PyMuPDF emitted deprecation warnings; no test failed.
- Backend excluded-page test shows only selected physical pages 2–3 in chunks after registering a four-page fixture; duplicate PDF preserves its original inclusion choices and chat identity.

Open M1 verification: live `start.sh` and second-run `.env` non-overwrite check. Both will be recorded with M2. Real provider calls were not made.

## M2 checkpoint — app and chat

Status: IMPLEMENTED; the remaining real-provider and reboot observations are tracked under M4/final risks.

- FastAPI serves the local library, upload/range estimate, PDF, reader state, model/settings and one chat history per book. The React workspace shows a readable PDF beside Chat/Overview/Chapters/Terms. Upload opens a workspace while indexing/study work continues in the background.
- `npm --prefix frontend run test:e2e` passed the one Playwright path against a real FastAPI server, SQLite database, generated PDF and injected **fake provider**. It covered upload and estimate, chat streaming, citation jump, reload persistence, model/page choices, Retry using the original source page, and invalidating old citations after excluding a page. TypeScript and production frontend build passed. This is a local fixture, not a measured 300-page UI performance result.
- A live `scripts/start.sh` run served `GET /api/health` as `{"status":"ok"}` on `127.0.0.1:8765`; a second invocation identified the same application instead of choosing another port. Desktop library was visually inspected. Final reader and mobile visual review is scheduled after M3 changes.
- Backend tests at this checkpoint: `.venv/bin/python -m pytest -q backend/tests` → **39 passed** before the M3 cache fixes and v4 additions. Excluded-page changes now invalidate old chat as prompt context while leaving it visible; Retry preserves the originating page/selection/action; canceled uploads are removed; unchanged chapter results are retained across page edits; uncertain printed-page labels remain marked.
- Missing keys were checked by boolean status only. Real model answers and a question outside the book are not claimed as verified. Server restart is covered by the E2E reload and database reopen; a machine reboot has not been performed. The ~300-page add-book flow still needs a measured UI check; the real evaluation PDF has 244 pages.

## A8 golden freeze (recorded before first measured run)

- Source: official `Think Python, 2nd Edition` PDF by Allen B. Downey, 244 physical pages, CC BY-NC 3.0; source and page anchors in `eval/source.md`. The ignored PDF is `data/eval-book.pdf`, SHA-256 `9d923cacf1b07e88a6314395a5afafae1aa01cd1aa0ce16b1851d38b18542487`.
- `eval/golden.jsonl` has 20 **Codex-authored, not user-reviewed** questions: 11 chapter, 7 book (one unsupported), 2 selection. Every expected page was checked against the local PDF by the preparation agent.
- Frozen golden SHA-256: `3620b5cd75de8b9a75f471ed509d5542c5fcab132186a1cf0f201f5af4bd41d1`; stored in `eval/golden.sha256` and verified with `shasum -a 256 -c eval/golden.sha256` before this record. The set will not be edited after the first evaluation.

## M3 checkpoint — study map, annotations, and v5 latency controls

Status: IMPLEMENTED with fake-provider verification. Real OpenAI quality and latency remain M4 gates.

- On the ignored 244-page `Think Python 2e` PDF, physical pages 23–232 (210 selected pages) produced 21 chapters, 210 chunks, and a complete study map using **FakeProvider** with model id `gpt-6-luna`: 21 chapter calls plus one book call. A second run on a fresh process with the same cache made **zero** provider calls. Checked printed labels: PDF p23→1, p50→28, p143→121, p200→178, p232→210. Fake output yielded 42/42 chapter claims and 4/4 overview claims marked verified; these counts check citation plumbing, not real answer quality. Its index seeded 817 glossary entries; the fake model generated no defined terms.
- Invalid chapter claims and terms cannot enter a later merge or book prompt. An independent review found that saving an old chat answer after changing the included pages could leak removed-page text back through notes. The save endpoint now rejects answers from an older page revision, and chat checks the source answer revision as a second guard. The reproduced case has a regression test.
- Highlights in three colors, notes CRUD, saved answers, book isolation, normalized overlay rectangles at 100% and 110% zoom, Notes filter/search/jump/flash, and persistence after page reload are covered by the FastAPI/SQLite/Playwright path. Mobile light/dark Notes and desktop reader/tabs were inspected: [add dialog](screenshots/book-study-add.png), [reader](screenshots/book-study-desktop.png), [overview](screenshots/book-study-overview.png), [chapters](screenshots/book-study-chapters.png), [terms](screenshots/book-study-terms.png), [settings](screenshots/book-study-settings.png), [annotations at 110%](screenshots/book-study-annotations.png), [Notes at 100%](screenshots/book-study-notes-100.png), [mobile reader](screenshots/book-study-mobile-reader.png), [mobile Notes](screenshots/book-study-mobile-notes.png), [mobile dark Notes](screenshots/book-study-mobile-notes-dark.png). These screenshots use a generated four-page PDF and fake model labels.
- V5 chat path has per-task reasoning effort and optional Fast tier settings, short streamed answers, stable prompt ordering and `prompt_cache_key`, status phases, Stop→`interrupted`, Retry with the same assistant id/source page, and immediate study-map chips with zero chat LLM calls. `npm --prefix frontend run test:e2e` ran the production build/typecheck and **2 Playwright tests passed** against local FastAPI, SQLite and FakeProvider. `.venv/bin/python -m pytest -q backend/tests` returned **64 passed** after the review fix. No real-provider call was made.

Next: M4 setup/start checks, 300-page UI and 1000-page parser checks, frozen evaluation, scanned-PDF check, final review of limits. No commit or push.

## M4 checkpoint — verification and delivery

Status: **COMPLETE_WITH_CONCERNS** for the code and local workflow. A9 and real-provider A12 measurements are **BLOCKED by the absent OpenAI key**; the machine-reboot part of A5 was not observed. No commit or push, as requested.

| Criterion | Result and limit |
|---|---|
| A1 | `scripts/setup.sh` succeeded twice on the existing private `.env`: all original bytes remained, the second run was byte-identical, mode was `600`, and seven missing non-secret v5 settings were appended on the first run. `git check-ignore backend/.env data/ data/eval-book.pdf` passed. `scripts/start.sh` served `GET /api/health` as `{"status":"ok"}` and `GET /` as HTTP 200. When a separately started HTTP server occupied port 8765, it reported that process's PID and exited 1. A second invocation with this app running reported its PID and exited 0. All servers started for verification were stopped. `.env.example` is present but intentionally **uncommitted** because commit was forbidden. |
| A2 | Final Playwright path generated a **synthetic** 300-page text PDF in memory. Upload preparation took 3,434 ms; Start opened the workspace in 2,828 ms. The dialog showed suggested exclusion reasons and an estimate, and re-adding the same bytes reopened the same book id. This is one local browser run, not a real 300-page book performance benchmark. |
| A3 | The 244-page real PDF's outline, mapped printed labels, chapter study map, index-seeded glossary, validated citation path, and zero-call second run are recorded under M3. Content was generated by FakeProvider; real model quality remains unverified. |
| A4 | Playwright verified PDF citation jump, selection actions, chat chips, streamed answer, and reload history; backend tests verify router precedence/fallback and the unsupported response when context is empty. Whether Luna recognizes a semantically unrelated question with retrieved context requires A9. |
| A5 | FastAPI/SQLite tests reopened the DB and retained chat, reader page, model, and annotations; Playwright retained chat, active tab, and split width after reload. The stricter tab/split assertion initially failed: initial React state wrote defaults to `localStorage` before book preferences loaded. Persistence now waits until the book's preferences are hydrated; the rerun passed. A live `start.sh` stop/start retained both local library entries and their reader pages. A physical machine reboot was not performed. |
| A6 | Backend tests cover excluded-page context/citations, chapter cache reuse, and revision invalidation. Independent review found and reproduced a stale saved-answer note leak; the save path and chat context now both check the source message revision, and the negative test passes. |
| A7 | The catalog, UI model choices, and `.env.example` contain only OpenAI Luna/Sol. Settings exposes key **status only**; without a key, model choices are disabled. A pre-v5 per-book ingest model is shown as unavailable, and resume/retry explain how to choose OpenAI and confirm the estimate rather than silently relabeling old analysis. |
| A8 | `shasum -a 256 -c eval/golden.sha256` passed again; frozen SHA is above. `.venv/bin/python scripts/evaluate.py` on the 244-page book and the **Codex-authored, not user-reviewed** 20-question golden set reported fake-mode retrieval hit@5 **0.85**, router accuracy **0.95**, citation-page accuracy **0.6316**, and citation question hit rate **0.6316**. `data/eval-results.json` is ignored. These are pipeline/fake-answer measurements, not Luna quality scores. |
| A9 | **BLOCKED:** `Settings.from_env().key_is_set('OPENAI_API_KEY')` returned `False`. No real Luna ingest/chat was run, and real spend is unmeasured. Unblock: place a valid `OPENAI_API_KEY` in the private `backend/.env`, restart with `scripts/start.sh`, then run the test book through Luna ingest/chat under `MAX_SPEND_USD`; compare `llm_calls` measured usage/cost and rerun `scripts/evaluate.py --real-model gpt-6-luna`. Sol is offered as an optional model when a key is available. |
| A10 | A generated image-only PDF returned the scanned/text-layer warning, had no included pages, and Start rejected the empty selection with HTTP 400. No book, study map or provider call was created; there was no crash. |
| A11 | API and Playwright checks for three-color highlights, note edit/delete, saved chat answer, 100%/110% overlay alignment, Notes search/filter/jump, book isolation and DB persistence passed; see M3 screenshots. A machine reboot was not observed. |
| A12 | Mock SDK tests verify task-specific `reasoning_effort`, `service_tier`, `prompt_cache_key`, 1,200-token cap, cached/reasoning token and first-token logging, and conservative Fast/cache cost reservation. E2E confirms both study-map chips use zero chat LLM calls and Stop persists `interrupted`. **BLOCKED for real latency:** without a key, no measured Luna first-token times for `none`/`low`/`high`, router-classified or follow-up questions, cached share, or Fast versus default can be reported. After the A9 unblock, run those same prompts on the test book and record `llm_calls.ttft_ms`, `tokens_cached`, `tokens_reasoning`, `service_tier`, and cost for each. |

Additional bounded load check: an ignored, **sparse synthetic** 1,000-page text PDF parsed in 8.148 s; full parse/range/chapter/chunk/estimate pipeline took 8.172 s with peak RSS 75.6 MiB including PDF generation. It suggested 996 included pages, found 20 outline chapters and 200 chunks. This does not prove 1,000-page UI responsiveness or real model throughput.

Final local gates after the last changes: `.venv/bin/python -m pytest -q backend/tests` → **64 passed**; `npm --prefix frontend run test:e2e` → production build/typecheck and **2 passed**. Build reports a large JavaScript chunk warning; it did not fail. Independent read-only review rechecked the reproduced annotation leak and retired-model recovery and found no remaining concrete issue in that scope. `git remote -v` is empty; no commit or push occurred.

## M4 continuation — real OpenAI key entered by user

Status: A9 and A12 **VERIFIED with the limits below**. The key value was neither printed nor copied into the repository. All paid calls used the ignored `data/real-verification/` database and the configured `MAX_SPEND_USD=10.00` guard; the normal `data/app.db` was not used. This section supersedes the earlier key-absent A9/A12 rows. No commit or push.

- The same ignored 244-page *Think Python 2e* PDF was processed with 210 selected physical pages (23–232), 21 chapters and 210 chunks. Real `gpt-6-luna` study generation finished `ready`: 21 successful chapter calls and one book call, measured ingest cost **USD 0.043594475**, input **152,141** tokens, output **49,157** tokens including **19,094** reasoning tokens. A second `run_study` produced the ready map with **zero new LLM calls**. The resulting map had an overview, 790 glossary entries (324 with definitions) and 569 claims with source-page validation. A `verified` claim here means its cited page was supplied; it does not certify semantic truth.
- A real ambiguous question was classified after fixing the `high` router's output allowance (64 tokens was consumed by reasoning) and setting the user's private `ROUTER_TIMEOUT_S` to 10 seconds. The repository's example defaults remain router `none`, 3 seconds. At this checkpoint, all four private reasoning effort settings were `high`, both default models were Luna, and chat output was capped at 1,500 tokens. `backend/.env` stayed ignored with mode 600. A later user-requested effort change is recorded below.
- Real one-sample latency results are in ignored `data/real-verification/latency-results.json`. On the same chapter question, first-token times were **1,349 ms** (`none`), **925 ms** (`low`), and **2,226 ms** (`high`), all default tier. A `high` follow-up was **1,660 ms**, with **0/3,314 cached input tokens** on that run. A separately repeated identical prompt had 2,978 cached input tokens, so cache benefit varied. An ambiguous, router-classified book question took **2,584 ms** to route and **2,908 ms** to answer's first token; its end-to-end first-token time was **8,620 ms**. Requested Fast tier with `high` gave **1,365 ms** on one call versus **2,226 ms** for the default-tier `high` call, at **USD 0.000958350** versus **USD 0.000485175**. This is one sample per scenario, not a stable speedup claim; the log records the requested tier, not a separately confirmed served tier.
- The frozen 20-question golden set was not edited (SHA-256 above). After the unsupported-answer prompt correction, `scripts/evaluate.py --real-model gpt-6-luna` reported real-mode retrieval hit@5 **0.90**, router accuracy **1.00**, citation-page accuracy **0.5556**, and citation question hit rate **1.00** (19/19 answerable questions cited at least one expected page). The one unsupported question returned the canonical book-does-not-cover sentence with **no citation**. The earlier real run before that correction had citation-page accuracy **0.4667** and question hit rate **0.8947**; the corrected result is the current one. Expected pages are a narrow frozen set, and citation-page accuracy remains a material quality limit. Outputs are ignored under `data/eval-results.json`.
- A real FastAPI process using the isolated database served `/api/health`, one ready book in `/api/books`, a nonempty study payload, and a live `/chat` stream with `delta` and `done` events and no error. The process was stopped cleanly. Final backend gate after the router fix: **64 passed**. Total recorded isolated real-provider spend after this smoke: **USD 0.090651505**, including evaluation, chat, routing and one estimated error reservation; below the USD 10.00 cap. The physical machine-reboot observation remains open under A5. The browser E2E checks remain fake-provider checks; there was no new real-provider browser screenshot.

## Configuration continuation — user effort levels

The user then requested ingest `low`, ordinary chat `medium`, and all remaining efforts `high`, followed by completion of any remaining plan phases. This supersedes the earlier all-`high` private setting. The accepted v5 defaults in `.env.example` remain unchanged; only the ignored private `backend/.env` was edited, preserving the existing key. Effective `Settings.from_env()` now reports `ingest_chapter=low`, `chat_answer=medium`, `chat_deep=high`, `chat_router=high`, Luna as both default models, chat output cap 1,500, and router timeout 10 seconds. The timeout had reverted to 3 seconds in the private file; restoring 10 seconds is necessary for the observed `high` router. The file remains mode 600 and Git-ignored; key presence was checked as a boolean only.

- A live provider check on a short excerpt of the openly licensed test book returned parsed chapter JSON at **`low`** (USD **0.000341425**, 48 reasoning tokens), followed by a nonempty answer with one validated page citation at **`medium`** (USD **0.000437925**, first token **1,194 ms**). Both calls were logged `ok` with their requested efforts in the isolated `llm_calls` ledger. Total isolated verification spend is now **USD 0.091430855**, below the USD 10.00 cap. These are smoke tests, not a fresh full-book evaluation at the new effort settings; previously generated high-effort study results remain stored until an explicit reprocess.
- Repeated local gates after the configuration change: backend **64 passed**, frontend production build/typecheck passed, and **2 Playwright tests passed** using FakeProvider and temporary data. The browser test port was closed. The frozen golden hash was unchanged. The production frontend build still warns about a large JavaScript chunk; no new error was reported.
- Reconciliation with `plan.md` §13: M1–M4 implementation and their executable acceptance checks are complete. §10 lists deferred post-MVP ideas, not remaining milestones. A5's physical machine-reboot observation remains unverified; A1's commit wording is intentionally unmet because the user's explicit no-commit/no-push instruction remains in force. No commit or push occurred.

## Continuation — Claude fixes reviewed, Markdown chat, and citation trial

Status on 2026-10-08: the Desktop shortcut `~/Desktop/Book Study Assistant` resolves to this project. Claude's fixes listed in `handoff.md` were read against the source and rerun through the existing gates. The review found four reproducible issues and a streaming Markdown gap; all five were repaired as recorded in [review.md](review.md). No user test book was deleted, no commit or push was made. The user's server on port 8765 (PID 2370 at verification) was left running; it still needs a restart to load the new backend.

- Chat answers, including text as it streams, now render Markdown headings, emphasis, lists and fenced code through `react-markdown` and `remark-gfm`. Raw HTML is skipped, unsafe links are not navigable, images do not fetch remote content, and verified `[p.N]` tags remain clickable PDF chips. E2E verifies no raw `**` or `###` in a completed answer, a non-clickable unverified citation, inert `<script>`, and a fallback chip for a page tag inside code. Visual inspection used the [desktop](screenshots/book-study-markdown-desktop.png) and [mobile](screenshots/book-study-markdown-mobile.png) screenshots from the fake-provider browser run.
- After the review repairs: `.venv/bin/python -m pytest -q backend/tests` → **73 passed**, `npm --prefix frontend run test:e2e` → TypeScript/build passed and **2 Playwright tests passed**. Focused tests cover chat/delete concurrency, disconnect before a stream body starts, nested Index bookmarks, and the `.env` cache path. Warnings: 44 library deprecations and a large Vite bundle; no test or build failure. `shasum -a 256 -c eval/golden.sha256` → OK.

### Frozen real-model evaluation, one change at a time

Every new run used `DATA_DIR=./data/real-verification`, `gpt-6-luna`, chat/router effort `high`, the unchanged 20-question golden file SHA-256 `3620b5cd75de8b9a75f471ed509d5542c5fcab132186a1cf0f201f5af4bd41d1`, and the same 244-page PDF. The single candidate changed only `prompts/chat-v2.txt`: for a whole-book comparison, cover each named concept with its most direct page and use a relevant chapter-summary page when no excerpt covers that concept. No retrieval algorithm, golden file or scoring rule was changed. Per-run full JSON is kept in ignored `data/real-verification/eval-runs/`.

| Run | Prompt | Strict citation precision | Question hit rate | Book-scope precision | Citations/answer | Result |
|---|---|---:|---:|---:|---:|---|
| Claude v1, run 1 | v1 | 0.500 | 1.00 per handoff | 0.33–0.36 across the pair | ~2.6 | Superseded; summary in `handoff.md` |
| Claude v1, run 2 | v1 | 0.489 | 1.00 per handoff | 0.33–0.36 across the pair | ~2.6 | Superseded; summary in `handoff.md` |
| Claude v2, run 1 | v2 | 0.588 | ~0.95 per handoff | 0.39–0.42 across the pair | ~1.8 | Historical result; no per-run JSON retained here |
| Claude v2, run 2 | v2 | 0.600 | 18/19 (0.947) | 0.421 | 1.842 | Historical best, [JSON](../../data/real-verification/eval-runs/claude-v2-existing.json) |
| Claude diversified retrieval, run 1 | v2 plus diversified chunks | 0.576 | Not recorded in handoff | Not recorded | Not recorded | Reverted by Claude; summary in `handoff.md` |
| Claude diversified retrieval, run 2 | v2 plus diversified chunks | 0.562 | Not recorded in handoff | Not recorded | Not recorded | Reverted by Claude; summary in `handoff.md` |
| Codex baseline 1 | unchanged v2 | 0.528 | 17/19 (0.895) | 0.350 | 1.895 | Baseline, [JSON](../../data/real-verification/eval-runs/codex-v2-baseline-1.json) |
| Codex candidate A, run 1 | comparison instruction | 0.633 | 17/19 (0.895) | 0.467 | 1.579 | Higher strict precision, hit rate equal to fresh baseline; [JSON](../../data/real-verification/eval-runs/codex-candidate-a-1.json) |
| Codex candidate A, run 2 | identical comparison instruction | 0.677 | 18/19 (0.947) | 0.533 | 1.632 | Higher strict precision and higher hit rate than fresh baseline; [JSON](../../data/real-verification/eval-runs/codex-candidate-a-2.json) |

Candidate A was retained because both measured runs improved strict precision over the fresh unchanged baseline and neither lowered its 17/19 question hit rate. The second run also matched the historical 18/19 hit rate and exceeded its 0.600 strict precision. Run 1 did **not** match that historical hit rate, so the gain is provisional, not a guaranteed model behavior. Claude's older rows come only from its handoff summary where per-run details were not archived; unknown cells are left blank rather than inferred. Isolated cumulative real-provider spend after these runs was **USD 0.216035115** under the **USD 10.00** cap. The output file `data/eval-results.json` contains the latest run; the archived JSONs preserve every Codex run.

The golden set remains **Codex-authored, not user-reviewed, and narrow**: chapter questions use one expected page. Case 13 expects pages 96, 112 and 137, while all recorded candidate and baseline answers cite page 143; page 143 itself discusses how strings, lists and tuples compare in mutability, so a strict miss there does not by itself prove an unsupported answer. The evaluator checks whether a cited page was in allowed context, not whether its text semantically entails each sentence. Real-model variability and this annotation limit prevent a claim of general citation accuracy beyond this frozen set.

## Local hardening and Finder launcher continuation (2026-10-08)

This checkpoint follows [Claude's read-only review](review-claude.md) and supersedes the earlier statement that the server still needed a restart. It preserves the prior measured runs above; **no real OpenAI call or new citation evaluation** was made in this continuation.

- Host validation: the review's pre-fix probe returned HTTP **200** for `GET /api/books` with `Host: attacker.example`. `create_app` now uses `TrustedHostMiddleware` with only `127.0.0.1` and `localhost`. The same foreign-Host API request returned **400** after the fix; the regression test also covers the reader root. On the running app at `127.0.0.1:8765`, `/api/health` returned `{"status":"ok"}` and `/` returned **200**.
- Budget visibility: `/api/settings` now returns `max_spend_usd` and `total_cost_usd`, the latter from the lifetime `llm_calls` ledger. Settings shows used / cap / remaining near the top to **four decimal places**. The remaining figure is clamped at zero; the text explains that the lifetime total can include estimated cost for failed calls and that in-flight calls may reserve additional budget. The refreshed [Settings screenshot](screenshots/book-study-settings.png) is from the generated-PDF/FakeProvider browser path; its displayed amounts are fixture values. A separate browser test overrides the settings response to $1.9990 used of a $2.0000 cap and checks the displayed $0.0010 remaining.
- A spend-cap refusal during a study job still pauses the job and preserves the exact message on the result, book and chapter: “Yêu cầu này vượt phần ngân sách API còn lại. Mở Cài đặt để xem mức đã dùng và giới hạn.” This is covered by a focused regression test.
- Final local gates: backend **75 passed**, **46 deprecation warnings**; frontend TypeScript check and Vite production build passed; **3 Playwright tests passed** with the fake provider. `shasum -a 256 -c eval/golden.sha256` returned **OK**. These checks add no real-provider quality measurement.
- Finder launcher was activated with `open -a`; the separate Stop app stopped server PID **35127**. Reopening the launcher started exactly one new server, PID **45904**, on port **8765**. At the final live check its health and home responses passed, and only status counts were inspected: **1 ready, 2 paused**, unchanged across the stop/reopen sequence. No book contents were printed. Menu actions and quit-while-processing were **not** tested.
- The private `DATA_DIR` was not relocated: moving it would move the user's data beyond the current plan. Router effort was not lowered: the user chose `high` and a 10-second timeout. A physical machine reboot remains unobserved. No commit or push occurred.

## v6 freeze before first Japanese evaluation (2026-10-08)

- `eval/golden-ja.jsonl`: 20 Japanese translations of the frozen English questions, with the same expected pages, scope, chapter, and selection fields. Codex-authored; **not user-reviewed**. SHA-256 frozen in `eval/golden-ja.sha256`: `b48f9af8c365c14f2ac717bdd78e16b293dbe937275f655c174e2e9748412d2f`. No Japanese measured run had started when this hash was recorded. The English `eval/golden.jsonl` hash still verifies unchanged.
- Anthropic key presence: **false** (boolean check only). OpenAI key presence: **true**. Private `.env` remains mode `600`; only its two non-secret default-model lines were changed to Haiku. The user's server on port 8765 was not touched.
- Official parameter references checked before implementation: [Citations](https://platform.claude.com/docs/en/build-with-claude/citations), [prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching), [structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs), [effort](https://platform.claude.com/docs/en/build-with-claude/effort), [Haiku 5.5 model and prices](https://platform.claude.com/docs/en/models/haiku-5-5/overview), and [Python SDK streaming/token counting](https://platform.claude.com/docs/en/api/sdks/python). The installed SDK accepts `output_config` on `messages.create` and `messages.count_tokens` (signature inspection, no network call).

## M5 checkpoint — structure C and Japanese (2026-10-08)

**Status: COMPLETE_WITH_CONCERNS.** The Anthropic adapter, Haiku model/prices/effort and structured ingest, book/retrieved document branches, citation-location mapping and SSE, Japanese/Vietnamese setting and UI, Luna fallback localization, language-aware study maps, and browser citation highlight/fallback are implemented. The private default model lines now select Haiku; the absent Anthropic key makes Luna the enabled fallback. No existing book was automatically reprocessed. Existing books retain their study-map language until an explicit reprocess.

- Focused v6 backend checks cover citation boundaries/exact pages and excluded pages, price tiers/reservation, Japanese routing and English query, cache-key effort/refusal accounting (including no-cache usage), language settings/Luna fallback, synthetic Japanese output, streamed citation persistence, and stripping citations from a canonical unsupported answer. Final backend gate: **87 passed** (`uv run pytest -q` in `backend/`). Frontend TypeScript and production build passed; Playwright **4 passed, 1 capture case skipped** on isolated port 8766, including Japanese leftover-text and highlight/fallback checks. The screenshot-only Playwright case separately passed **1/1** when enabled. Build retains the Vite large-chunk warning; tests retain dependency deprecation warnings.
- Independent in-session backend review found and prompted repairs to billed refusal logging, duplicate evaluation routing, cache-key identity, exact multi-block citation pages, Luna fallback language, the branch-1 metric source, and false cache-status optimism when Anthropic reports no cache tokens. Tests were rerun after those repairs. Claude's independent repository review remains the next separate gate.
- FakeProvider validates wiring and UI behavior only. Its Haiku-shaped default ingest and answer now return deterministic Japanese/Vietnamese strings for the relevant prompts, but its router translation is generic and citation output is synthetic; these checks **do not** establish Japanese quality, real Anthropic structured-output acceptance, prompt-cache reads, latency, or citation precision. Real-provider portions of A13–A16 remain **BLOCKED** by the absent `ANTHROPIC_API_KEY`; A17 real comparison is handled in M6. No paid v6 API call was made and the user's port-8765 server was untouched.

## M6 checkpoint — frozen sets and FakeProvider runs (2026-10-08)

The Japanese set was frozen by SHA-256 above **before** its first run. Both frozen hashes verify. The 244-page *Think Python 2e* PDF and the existing isolated `DATA_DIR=data/real-verification` were used; no paid v6 call was made. Recorded isolated lifetime spend remained **USD 0.216035115 / 10.00**. The 20 questions include **six answerable book questions** and one unsupported book question. The translation and expected pages are Codex-authored and not user-reviewed.

The nine archived v6 fake runs are listed below. Early runs are retained because the evaluator was corrected to reuse the existing route and to score pages actually supplied to branch 1; an intermediate C run also sorted blocks by page, which changed which synthetic block FakeProvider cited. The final scoring uses source order. A last Japanese run exercised localized deterministic fake output. All JSON files are under ignored `data/real-verification/eval-runs/`; no result was discarded or used to alter the frozen sets.

| Archived fake run | Branch-1 hit@5 | Router | Strict precision overall / book | Question hit | Unsupported | Interpretation |
|---|---:|---:|---:|---:|---|---|
| `v6-fake-baseline-en.json` | .923 | .95 | .158 / .167 | .158 | false | Superseded metric and duplicate router call |
| `v6-fake-c-en.json` | .923 | .95 | .526 / .167 | .526 | false | Superseded metric and duplicate router call |
| `v6-fake-c-ja.json` | .000 | .95 | .211 / .167 | .211 | false | Superseded metric and duplicate router call |
| `v6-fake-baseline-en-corrected.json` | .923 | .95 | .158 / .167 | .158 | false | Router call corrected; old global retrieval metric |
| `v6-fake-c-en-corrected.json` | .923 | .95 | .211 / .167 | .211 | false | Intermediate page sorting changed fake citation choice |
| `v6-fake-baseline-en-final.json` | **1.000** | .95 | .158 / .167 | .158 | false | Final v5-shaped fake pathway, English |
| `v6-fake-c-en-final.json` | **.923** | .95 | .526 / .167 | .526 | false | Final C fake pathway, English |
| `v6-fake-c-ja-final.json` | **.308** | .95 | .211 / .167 | .211 | false | Final C fake pathway, Japanese questions |
| `v6-fake-c-ja-localized.json` | **.308** | .95 | .211 / .167 | .211 | false | Same pathway with localized fake answer text |

`branch1_hit_at_5` now checks the first five excerpt page segments actually supplied to the answer path; selection anchors count. The separate global `retrieval_hit_at_5` in final JSON is .900 for both English runs and .000 for Japanese C because the fake classifier emits a generic English query. Synthetic citations always favor the first document block, so **no fake citation precision or question-hit difference is a model-quality comparison**. All final fake runs have TTFT p50 unavailable, USD 0.000 per question, cache-read share 0.000, and unsupported handling false. Those are fake behaviors, not estimates of real latency, cost, caching, or safety. The real baseline-versus-C EN/JA metrics, including Anthropic cache reads and pricing, remain **BLOCKED** until the key is added.

Three Japanese UI screenshots use *Think Python, 2nd Edition* by Allen B. Downey (CC BY-NC 3.0), with visible FakeProvider credit: [Library](screenshots/v6-ja-library-fake-provider.png), [Workspace with highlighted PDF sentence](screenshots/v6-ja-workspace-citation-fake-provider.png), and [Settings](screenshots/v6-ja-settings-fake-provider.png). The Workspace and Settings images also visibly say **Injected synthetic citation**; that response was inserted by the capture test to inspect the highlight UI, not generated by Haiku or the default fake answer. The capture test passed 1/1 on temporary port 8766. The normal browser test separately verified a found sentence highlights and a missing sentence jumps to its page while incrementing the fallback count by one. All three exported images were visually inspected; their Japanese UI text, citation highlight, contrast and content were legible.

After a final dictionary cleanup for the Japanese language option, frontend build/typecheck passed again and the focused Japanese Playwright path passed **1/1**. The earlier full Playwright run passed **4/4**; the capture-only case is intentionally skipped unless enabled. At the final port check, the user's process still owned 8765 (PID 45904), and no test server listened on 8766. Private `.env` permission remained `600`.

**M6 status: COMPLETE_WITH_CONCERNS.** The conditional real-provider parts of A13–A17 are **BLOCKED** because `ANTHROPIC_API_KEY` presence is false. Exact unblock: the user adds a valid key to private `backend/.env`, restarts the app **from the menu bar app**, then runs `scripts/evaluate.py --real-model claude-haiku-5-5 --set en` and `--set ja` with `DATA_DIR=./data/real-verification` under `MAX_SPEND_USD`. Rerun the real Luna EN baseline under the same evaluator, inspect the per-run JSON and `llm_calls` cache tokens, and report all metrics including any regression; do not change the frozen sets. Neither Codex nor the fake run touched the user server on port 8765. Claude's independent review remains outstanding; no commit or push.

## v6 repair after Claude review (2026-10-08)

**Status: COMPLETE_WITH_CONCERNS for the requested local repair.** The three Important findings in [Claude's v6 review](review-claude.md) were repaired; optional server-error localization was not part of this run. [Anthropic's Haiku migration guide](https://platform.claude.com/docs/en/models/haiku-5-5/migration-guide) confirms adaptive thinking counts toward `max_tokens`, and its [stop-reason guide](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons) treats `max_tokens` as truncation. No real-provider call was made.

- **Output limits and stopping:** Haiku now gets a minimum `max_tokens` of **2,048** for routing, **4,096** for chat/evaluation answers and **8,192** for structured ingest JSON, including thinking. A `max_tokens` response records its actual usage/cost and `stop_reason` in `llm_calls` via migration `008_llm_stop_reason.sql`. A truncated router/JSON response raises a retryable user error instead of falling through to the book branch or JSON repair; a truncated stream leaves the partial chat message `interrupted`. The book-branch estimate and spend reservation use the raised Haiku allowance. Synthetic regression tests cover router and chapter JSON `FakeReply`, the SSE chat/ledger path, and migration from an existing ledger. The first authorized real run must inspect `max_tokens_stop_count` and ledger stop reasons; these counts are **unmeasured for Haiku** here.
- **Citation text checks:** For book citations, normalized `cited_text` must equal the mapped character slice; for retrieved citations it must occur in the cited content blocks. In-range disagreement is saved with `verified=false` and shown as a non-clickable unverified citation. An invalid or excluded location is rejected without guessing a page. Eval JSON now reports `citation_text_mismatch_count`, `citation_location_rejection_count`, and per-question values. A truncated router or answer still produces eval JSON with `max_tokens_stop_count` and `truncated_question_count`; that question counts as unanswered in accuracy metrics. Regression tests cover matching and mismatching quotes, bad offsets, API representation, both truncated eval paths, and the branch-1 denominator. No new quality measurement was run.
- **Settings:** The effort values now follow the open book's ingest/chat models, or the selected defaults when no book is open. When an OpenAI chat model can route through Haiku, both router efforts are labeled by provider. The Playwright regression changes the book chat model independently of the default and checks the displayed values. The final [Japanese Settings screenshot](screenshots/v6-ja-settings-fake-provider.png) shows ingest `低`, chat `中`, deeper chat `高`, router `高`, all labeled Anthropic. It is a **FakeProvider UI demonstration** on *Think Python, 2nd Edition* (Allen B. Downey, CC BY-NC 3.0), not evidence of a Haiku response. Only that screenshot was recaptured; the Library and Workspace image hashes remained `51ab854b...` and `21a187e1...`.

**Final local gates:** `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` → **93 passed**, 56 dependency deprecation warnings. `npm --prefix frontend run typecheck` and production build passed; Vite still warns about the large chunk. `npm --prefix frontend run test:e2e` → **5 passed, 1 capture-only case skipped** on temporary port 8766. The Settings-only capture case separately passed **1/1** and its image was visually inspected. Both frozen golden hashes verified unchanged (the Japanese check was run from `eval/`, as its hash file names the local file). Port 8766 was free after capture.

The current boolean-only configuration check returned **`ANTHROPIC_API_KEY` present = true**, different from the earlier v6 checkpoint and the assumption in the repair request. No key value was printed or copied, validity was not checked, and the explicit **no-paid-API-calls** instruction still blocks real-provider parts of A13–A17. A later, separately authorized real run must report `max_tokens_stop_count`, `citation_text_mismatch_count`, and `citation_location_rejection_count`, alongside the original A17 metrics. No command in this repair stopped or restarted port 8765. Its listener was observed with PID 45904 earlier in the turn and PID 69412 at the final check; the reason for that external state change was not observed. No commit or push; `review-claude.md` was not edited.
