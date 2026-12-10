# A8 evaluation source: Think Python, second edition

- **Book:** Allen B. Downey, *Think Python: How to Think Like a Computer Scientist*, second edition, version 2.4.0 (Green Tea Press).
- **Official book page:** https://greenteapress.com/wp/think-python-2e/
- **Exact official PDF:** https://greenteapress.com/thinkpython2/thinkpython2.pdf
- **License:** Creative Commons Attribution-NonCommercial 3.0 Unported (CC BY-NC 3.0), https://creativecommons.org/licenses/by-nc/3.0/. The publisher's book page states this, and physical PDF page 4 carries the license notice. Attribution is required; commercial use is excluded.
- **Downloaded:** 2026-10-08 to ignored `data/eval-book.pdf`. The PDF is not a repo fixture and must not be committed.
- **PDF identity:** 244 physical pages; 921,415 bytes; SHA-256 `9d923cacf1b07e88a6314395a5afafae1aa01cd1aa0ce16b1851d38b18542487`.
- **Structure:** text layer present, official outline/table of contents present, index on physical pages 233–244. The PDF explicitly labels physical pages 1–22 with Roman numerals and restarts decimal numbering at physical page 23 (printed page 1).
- **Evaluation selection:** physical pages 23–232, inclusive. This includes Chapter 1 through the end of Appendix B while excluding front matter, contents and the back-of-book index from answer context. Expected pages in the golden set are physical, 1-based PDF pages.
- **Golden set:** Authored during development, not independently reviewed. It contains 20 questions and must remain unchanged after the SHA-256 is recorded below and in [docs/evaluation.md](../docs/evaluation.md), before any measured evaluation run.

## Manual page evidence for each question

The anchors below were checked against the downloaded PDF's actual page text, not inferred from printed pagination or search snippets. They are compact evidence descriptions, not answer keys.

| ID | Physical page evidence |
|---|---|
| Q01 | p.24, §1.1: complex programs are broken into smaller subtasks made from basic instructions. |
| Q02 | p.33, §2.4: an expression displays a value interactively but has no visible effect alone in a script. |
| Q03 | p.41, §3.3: composition combines building blocks; function arguments can be expressions or calls. |
| Q04 | p.54, §4.4: square-drawing statements are placed in `square(t)` and called with a turtle. |
| Q05 | p.74, §6.1: a missing return path in `absolute_value` yields `None`; fruitful paths should return. |
| Q06 | p.87, §7.3: while-loop termination, an infinite loop, and the decreasing `countdown` variable. |
| Q07 | p.127, §11.2: a dictionary stores per-character counters for a histogram. |
| Q08 | p.164, §14.7: `dbm` value restriction and `pickle.dumps` conversion. |
| Q09 | p.188, §17.7: `Time.__add__` allows addition with `+` and returns a `Time` value. |
| Q10 | p.207, §19.2: list comprehensions can be concise and faster but harder to debug than loops. |
| Q11 | p.225, §B.1: Big-O groups functions with the same leading growth order. |
| Q12 | p.23, Chapter 1's problem-solving goal; p.215, Appendix A's error categories for debugging. |
| Q13 | p.96, strings are immutable; p.112, lists are mutable; p.137, tuples are immutable. |
| Q14 | p.41, composition; p.54, encapsulation; p.57, refactoring for improved interfaces and reuse. |
| Q15 | p.126, dictionary key-value lookup; p.159, persistent versus transient programs; p.164, pickling database values. |
| Q16 | p.169, programmer-defined classes organize code and data; p.193, inheritance modifies an existing class. |
| Q17 | p.87, iterative while loop; pp.224–225, runtime by input size and order of growth. |
| Q18 | p.65, exact selected recursion sentence and the `countdown` example. |
| Q19 | p.112, exact selected mutability sentence and bracket-assignment example. |
| Q20 | No expected page. Whole-PDF word search found no standalone `Kubernetes` or `Helm`; the question tests an unsupported topic. |

The two selection cases include an exact `selection_text` and physical `selection_page`. Chapter cases include `current_page`; the runner should attach these fields when testing router scope. `expected_pages: []` means the answer should indicate that the selected content does not cover the topic.

## Golden set freeze

SHA-256 of `eval/golden.jsonl`: `3620b5cd75de8b9a75f471ed509d5542c5fcab132186a1cf0f201f5af4bd41d1`.
SHA-256 of `eval/golden-book-extra.jsonl`: `526ab5d58a99de099543db85549115cfb00a287c502cbd8b358128ec7f79e26a`.

Frozen before any evaluation run. The canonical checksums are also in `eval/golden.sha256` and `eval/golden-book-extra.sha256`; do not edit the frozen files after this point.
