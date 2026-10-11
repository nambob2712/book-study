# Review: eval-breadth (Claude, independent)

Reviewer: Claude · 2026-10-11 · Reviews stages 1 and 2 against [plan.md](plan.md) and [evidence.md](evidence.md), and records the two checks the handoff left to Claude.

> Tóm tắt (VI): Chấp nhận phần đã làm. Chấm bài: Haiku khớp đáp án mẫu 44/45. Phép đo "trích dẫn có
> chứng minh không" thì chưa dùng được như đã báo: khi tôi chấm mù 40 cặp, tôi chỉ đồng ý với model chấm
> ở 18 cặp, vì nó được đưa những mẩu chữ rời (như `sort` hay `'73'`) thay vì cả câu. Ước tính của tôi:
> khoảng 2% trích dẫn không chứa đủ điều câu trả lời nói, không phải 10%.

## Verdict

**Accept the implementation. Do not quote the judged support shares as they stand.** Blocking: 0 ·
Important: 2 · Informational: 4.

## Checks Claude ran

- Backend suite on the stage 2 tree: **158 passed**. Every frozen golden file and the judge prompt still
  match their recorded hashes. The app's answering path is unchanged: the only app edits add an opt-in
  flag that reports text-block boundaries while streaming, off by default.
- Ledger: 1,940 calls, USD 4.768061 before Claude's run; new spend in stage 2 USD 2.152465, as reported.

### Quiz grading benchmark (real `claude-haiku-5-5`)

45 cases frozen in `eval/quiz-grading-cases.jsonl` (SHA-256 `4ffb2e3e…f899`): for each of the 15
exported questions, one answer Claude wrote to be correct, one partly correct, one wrong.

| Expected ↓ / given → | correct | partly | not_yet |
|---|---:|---:|---:|
| correct | 15 | 0 | 0 |
| partly | 0 | 14 | 1 |
| not_yet | 0 | 0 | 15 |

Exact agreement **44/45**; within one step **45/45**; cost USD 0.006593. The one difference is a
borderline answer ("set `self.cards = []` after creating the object"). A follow-up question was asked
in 9 of 24 Vietnamese cases and 10 of 21 English ones, so the follow-up fix from stage 1 works on real
output. All 45 feedback sentences end at a sentence terminator.
Limits: Claude wrote the answers to be clear-cut; 15 questions from one book; one rater.

### Blind audit of the citation-support judge

Claude labelled the 40 audit pairs without the key, then compared.

| Judge ↓ / Claude → | supported | partly | unsupported |
|---|---:|---:|---:|
| supported (16) | 16 | 0 | 0 |
| partly (16) | 13 | 2 | 1 |
| unsupported (8) | 7 | 0 | 1 |

Agreement **19/40** after correcting one of Claude's own labels on a second look (pair `v9-vi:1:2`:
the passage stops one item short of the five the statement lists, so "partly" is right).
Every pair the judge called supported is supported. Of its 24 negative verdicts, Claude finds 4 real:
- `v9-vi:1:2`: the cited passage ends at the page boundary before the last listed item.
- `v9-en:10:1`: the quoted sentence is on the next page; the cited passage is the section before it.
- `v9-book-extra-vi:7:7`: the text says printing calls `__str__`; the passage only says `+` calls `__add__`.
- `v9-atbs-vi:8:4`: "fail fast" does not appear in the cited passage.

The other 20 are false alarms. In most of them the "statement" is a fragment the provider attached the
citation to (`sort`, `'73'`, `process_line`, a line of code, half a sentence), or a verbatim quote of
the passage, which the judge still marked down.

Rough estimate from the strata: 44 × 3/16 + 8 × 1/8 ≈ 9 of 542 citations (about 2%) point at a passage
that does not fully contain what the text says. This is one rater on 40 pairs; the true rate among the
490 judge-supported pairs is bounded only loosely by 0 of 16.

## Findings

### Important

1. **The support metric judges fragments, so its negative shares are mostly noise.** The unit sent to
   the judge is the provider's text block, which is often a word or a code fragment. Judge the sentence
   that contains the cited span against all passages cited for that sentence, then repeat the blind
   audit. Specified as stage 3 below; the prompt is `eval/prompts/citation-support-judge-v2.txt`.
2. **The README note reports the v1 shares** (for example 86.9 / 9.8 / 3.3%). It labels them as
   unaudited, which was true when written. It must now carry the audit result, or be replaced by the
   stage 3 numbers.

### Informational

1. **Near-duplicate quiz questions.** In chapters 3, 11 and 16 two of the three levels ask about the
   same passage with nearly the same model answer (for example "what is a local variable" and "why is
   it called local"). Each level is generated without seeing the others.
2. **The whole-book fallback did not occur** in 92 questions; `fallback_retrieved` occurred three times
   on the 453-page book. The earlier review's Important 3 is therefore a guard against a rare case.
   It is handled in `lane/d-selector-fallback`.
3. **Strict page precision moved down** against the short answer keys (book scope 35–54% in the main
   sets). With the audit above, this number says little about correctness.
4. **Time to first text** was measured while several other jobs loaded the machine; treat it as an
   upper bound.

## Stage 3 for Codex (small)

1. Build the judged unit per sentence: the full answer sentence containing each cited span, with the
   list of all passages cited within that sentence. Keep the v1 fields in the result files.
2. Re-judge the six `v9-` result files from their stored answers with `claude-sonnet-5-5` and the frozen
   v2 prompt (SHA-256 `8a192f0ea0a607ac1a28e86c0368321cb822c99412ea104342d0f5fd6a247868`). No new answer calls. Write the v2 shares
   beside the v1 shares, per run and for book-scope questions.
3. Draw a new blind audit sample of 40 sentences with a fixed seed, stratified by v2 verdict, pairs and
   key in separate files with a `-v2` suffix.
4. Update `evidence.md` and the README note: state the v1 audit result above in one sentence, give the
   v2 shares labelled as LLM-judged and awaiting audit.
5. Spend guard as in plan §2. Report the ledger before and after. No commit or push.

## Stage 3 audit (Claude, 2026-10-12)

Stage 3 accepted: backend suite **169 passed** on its tree; the only app change registers the judge's
JSON schema under a second task name. New spend USD 1.301206; ledger USD 6.075860.

Sentence-level judging gave **574 supported / 48 partly / 2 unsupported** of 624 sentences. Claude
labelled the 40-sentence sample without the key:

| Judge ↓ / Claude → | supported | partly | unsupported |
|---|---:|---:|---:|
| supported (19) | 19 | 0 | 0 |
| partly (19) | 12 | 6 | 1 |
| unsupported (2) | 0 | 0 | 2 |

Agreement **27/40** (19/40 for the first version). The judge's "supported" and "unsupported" labels
held in every sampled case. Its "partly" label mixes two things: 12 of 19 are sentences the passage
fully backs, marked down for framing the passage does not state ("Chapter 19 rewrites it as…",
"Appendix B studies…", a bold heading before the quote); 6 add a small detail the passage lacks (an
extra list item, "so comparing codes compares suits", "values are retrieved by key"); 1 cites the
neighbouring passage.

Rough estimate from the strata, one rater: 48 × 7/19 + 2 ≈ 20 of 624 sentences (about 3%) contain
something the cited passages do not back; 48 × 1/19 + 2 ≈ 4.5 (under 1%) cite a passage that lacks the
main point.

The real defects seen in both audits share two causes:
- **Adjacent passage.** One answer about list comprehensions quotes three sentences from physical page
  207 while its citations point at the passage on page 206 (sample items 2, 4 and 7).
- **Page boundary.** A list that continues on the next page is cited to the first page only.

Usable as: a screening metric whose "supported" share is a lower bound on full support. Not usable as:
an accuracy figure. A third prompt revision that tells the judge to ignore chapter attributions and
headings would likely remove most of the remaining false "partly" labels; not done.
