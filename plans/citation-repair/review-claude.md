# Review: citation-repair (Claude)

2026-10-12 · Reviewer: Claude · Reviewed: uncommitted working tree on `lane/l-citation-repair`

> Tóm tắt (VI): Tôi chạy lại bước sửa trích dẫn trên toàn văn các trang sách (không chỉ các đoạn đã lưu).
> Kết quả: 6 thay đổi trên 92 câu trả lời, trong đó 5 đúng (gồm cả hai lỗi mà hai lần kiểm toán đã chỉ
> ra) và 1 sai. Cái sai do so khớp phân biệt chữ hoa/thường. Trả lại Codex sửa.

## Verdict

`CHANGES_REQUESTED` — one finding.

## What I ran

[full-source-replay.py](full-source-replay.py): the same repair function and the same 92 saved answers
as your replay, but the page text is the **complete** Markdown of every included page, read read-only
from the isolated evaluation database (`data/real-verification/app.db` in the main checkout). Book-branch
answers are allowed every included page; other answers the cited pages and the page after each.

```
.venv/bin/python plans/citation-repair/full-source-replay.py "$PWD" /Users/nambob/Projects/portfolio/03-book-study-assistant
{"cases": 92, "original": 542, "added": 4, "extended": 2}
```

| Set, case | Change | My check against the complete pages |
|---|---|---|
| en 1 | extended 23 → 23–24 | Correct. The fifth list item is the first paragraph of page 24. This is the audited boundary case. |
| vi 1 | extended 23 → 23–24 | Correct. Same passage; this is the Vietnamese audited case your replay could not reconstruct. |
| en 10 (two sentences) | added 207 | Correct. Each sentence occurs once in the book, on page 207. This is the audited adjacent-passage case. |
| atbs-en 4 | added 134 | Correct. The sentence starts at the bottom of page 134 and continues on 135, which was already cited. |
| book-extra-en 5 | added 147 | **Wrong.** See finding 1. |

Your replay's three additions are confirmed: each quote occurs exactly once in the complete book, on the
proposed page.

## Finding 1. Case-sensitive matching relocates a quote that is already cited (blocking)

Answer sentence: "… and to count the total number of words in the file, we can add up the frequencies
in the histogram." It cites pages 149–150, whose passage begins "**T**o count the total number of words
in the file, we can add up the frequencies in the histogram:". The repair compares with exact case. It
therefore does not see the run inside the cited passage, finds the lower-case run "to count the total
number of words in the" once, on page 147 (an exercise: "…modify the program to count the total number
of words in the book…"), and adds a citation to page 147. That page does not support the sentence.

Required:

1. The test "is this run already inside a passage cited for the sentence" ignores letter case.
2. The uniqueness count ignores letter case as well, so a run printed on two pages with different
   capitalisation is not unique and nothing is added.
3. A synthetic test reproduces this case (cited passage starts with a capital, another page has the
   same words in lower case) and expects no change.
4. Give `scripts/replay_citation_repair.py` an option to take complete page text from an SQLite
   database opened read-only, so the replay is no longer limited to saved passages; you may adapt my
   script. Rerun it on the isolated evaluation database, read in place, and report the change list.
   Expected after the fix: 3 additions and 2 extensions, without `book-extra-en` case 5.

## Accepted

- Only adds or extends; original citations, answer text and excluded pages are untouched.
- `backend/tests/test_v6.py` gained a test; no existing test was changed.
- Cost of the step on a 505-page book-branch answer set: the whole 92-answer replay on complete pages
  took 1.9 s on this machine.

## Not verified

No live answer was generated with the repair in place, and I did not look at the citation chips or the
PDF highlight for an extended citation in the browser.

---

# Round 2 (2026-10-12, after the repair)

Verdict: `ACCEPTED` for merge.

| Check, run by Claude | Result |
|---|---|
| [full-source-replay.py](full-source-replay.py) on the repaired code, complete pages, 92 saved answers | `{"cases": 92, "original": 542, "added": 3, "extended": 2}` |
| The five changes | `en` 1 and `vi` 1 extended 23 → 23–24; `en` 10 two additions on 207; `atbs-en` 4 addition on 134. All five were checked against the complete pages in round 1. |
| The false addition (`book-extra-en` case 5, page 147) | gone |
| `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` | 311 passed |
| `git diff --check` | clean; `backend/tests/test_v6.py` has additions only |

What this shows: on the 92 saved answers the step makes five changes, all correct, and repairs both
defects found by the two audits. What it does not show: behaviour on new answers. The sample holds
five positive cases, so a false-positive rate cannot be estimated from it. Still unverified: a live
answer with the step in place, and the chip and PDF highlight of an extended citation in the browser.
