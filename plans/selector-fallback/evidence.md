# Selector fallback — evidence (2026-10-11)

Status: **COMPLETE_WITH_CONCERNS**. This is local, uncommitted implementation evidence for [plan.md](plan.md). The checks below used fake providers and local fixtures; this work made no real model call.

## Acceptance evidence

| Gate | Evidence |
|---|---|
| S1 — keep a usable chapter selection | [`_select_chapters`](../../backend/app/chat_claude.py) keeps the first five distinct known indices in returned order; [`selected_chapter_pages`](../../backend/app/chat_types.py) accepts one to five. [`test_two_usable_chapters_are_selected`](../../backend/tests/test_v6.py), `test_more_than_five_usable_chapters_keep_relevance_order`, `test_partial_chapter_selection_uses_known_unique_chapters`, and `test_no_known_chapters_falls_back_to_whole_book` cover two chapters, seven reduced to five, unknown/duplicate removal, and no valid chapter. The existing selected-page test also checks that excluded and unselected pages stay out of the source. |
| S2 — bound fallback after selector failure | [`_prepare_claude`](../../backend/app/chat_claude.py) compares a counted whole-book prompt with `BOOK_FALLBACK_WHOLE_MAX_TOKENS`, default 150,000 in [`Settings`](../../backend/app/config.py) and [`.env.example`](../../.env.example). `test_selector_error_uses_counted_whole_or_retrieval` checks the threshold boundary, retrieved fallback above it, and Vietnamese/English labels. `test_failed_fallback_token_count_uses_retrieval`, `test_fallback_whole_limit_is_read_and_validated`, and the selector/count spend-cap tests cover count failure, settings validation, and exception propagation. `test_explicit_whole_mode_keeps_its_existing_guard` checks the new limit does not change an explicit `BOOK_BRANCH_MODE=whole` choice. |
| S3 — backend gate | `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` exited 0: **168 passed, 56 warnings** in the clean PTY run. The focused command `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests/test_v6.py -k '(chapter or selector or fallback or whole) and not luna'` exited 0: **16 passed, 15 deselected**. `.venv/bin/python -m py_compile backend/app/chat_claude.py backend/app/chat_types.py backend/app/config.py backend/tests/test_v6.py` and `git diff --check` both passed. |
| S4 — measured reason and decision | The new row in [decisions.md](../book-study-mvp/decisions.md) records the guard, partial-selection rule, and reason. The prior [evaluation evidence](../eval-breadth/evidence.md) has **92 real questions on two books**, no `fallback_whole`, and **three `fallback_retrieved` cases** on the book with 453 included pages. An earlier Vietnamese 30-question run recorded **one `fallback_whole`**. These are historical measurements, not a new real-provider check of this change. |

## Existing-test change and fixture correction

The one pre-existing selector test changed was `test_invalid_chapter_selection_falls_back_to_whole_book`, for input `[2,2,99]`. It previously expected `fallback_whole`, no selected chapters, all included pages `{1,2,3,5,6}`, a one-hour cache, and a label containing `không chọn được chương`. It is now `test_partial_chapter_selection_uses_known_unique_chapters` and expects `selected`, chapters `(2,)`, only page 2, no `cache_control`, and the exact label `Chương đã chọn: 2`. `test_no_known_chapters_falls_back_to_whole_book` separately preserves the whole fallback assertion for `[99,99]`.

The pre-existing Luna fallback test's English `ChatService` now receives a fake `Embedder()` so the test cannot start an unexpected FastEmbed download. Its behavior assertions did not change.

## Limits and process state

- On selector failure, the complete **included** book document is still sent to Anthropic `messages.count_tokens` before the branch decision. The new 150,000-token guard controls the answer-generation branch after counting; it does not bound that count request.
- The tests above are offline fake-provider checks. No real-provider latency, cost, or answer-quality result was measured for this change.
- Three earlier non-PTY pytest runs stalled during an unexpected FastEmbed download (PIDs **76476, 77702, 79605**), and the sandbox denied TERM at the time. A later live `lsof -a -p 76476,77702,79605 -d cwd -Fn` exited 1 with no output, so those processes are no longer present. The clean PTY full suite exited normally.
- No commit or push was made.
