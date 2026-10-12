# Evidence: citation-repair

Status: COMPLETE_WITH_CONCERNS · 2026-10-12

## Delivered behavior

- After a completed Claude chat answer, the app checks each citation-bearing text block sentence
  against the pages allowed for that answer and the actual citable document. It adds a citation only
  for an eight-word or longer verbatim run found exactly once, including overlapping occurrences in
  the uniqueness check. The already-cited passage check and uniqueness count ignore letter case;
  a quote already present in that sentence's cited passages is left alone.
- A single-page citation can grow by one included physical page only when its quoted tail reaches
  the page end (a short folio may follow) and the next page starts with a matching sentence or
  labelled-list continuation. A running chapter header may precede that continuation. The existing
  `cited_text` stays intact for first-page PDF highlighting; the chip gets the page range. The repair
  returns the combined quote in its change list, which the replay writes to its report; it is not
  added to the public citation JSON.
- The repair never removes an original citation or changes answer text. The chat path is the only
  caller; quiz, deconstruct, book-question, prompt, model, retrieval, and routing behavior were not
  changed. [README](../../README.md) describes the visible behavior, and the choice is recorded in
  [decisions.md](../book-study-mvp/decisions.md).

## Claude review and repair

[Claude's review](review-claude.md) found one false addition in `book-extra-en` case 5. Before the
fix, two new synthetic tests failed: the repair added page 2 both when a cited passage held the
same words with an initial capital and when two source pages differed only by capitalisation.
The old exact-case containment and occurrence checks caused both errors. After folding case for
those two checks, both tests passed; the quoted source text and the existing answer/citation JSON
shape were left intact. A complete-page replay changed from **4 additions, 2 extensions** before
the fix to **3 additions, 2 extensions** after it, with `book-extra-en` case 5 absent.

## Acceptance evidence

| Requirement | Result |
|---|---|
| R1 synthetic cases | Tests cover unique, duplicate, overlapping duplicate, differently capitalised duplicate, already-cited words with different capitalisation, short and excluded-page runs; same-page and two-run additions; list and unfinished-sentence continuation; a running header; a finished sentence or substantive footer that must not extend. A fake-provider chat test checks final persisted citations. |
| R2 complete-page replay | [Replay script](../../scripts/replay_citation_repair.py) with `--database` wrote the [full change list](../../data/citation-repair/full-source-replay.json) under ignored `data/`, without a model call. Each change records set, case, sentence, old and new pages, and quoted text. Counts and cases are below. |
| R3 original citations | **540/542 unchanged; 2 extended; none removed** in complete-page replay. The repair copies input citation records, and all 542 originals remain represented. |
| R4 backend suite | `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests`: **311 passed**, 70 dependency/deprecation warnings, exit 0. `git diff --check` and Python compile checks passed. |

| Complete-page set | Cases | Original | Added | Extended | Unchanged original |
|---|---:|---:|---:|---:|---:|
| en | 20 | 102 | 2 | 1 | 101 |
| vi | 20 | 103 | 0 | 1 | 102 |
| book-extra-en | 10 | 88 | 0 | 0 | 88 |
| book-extra-vi | 10 | 87 | 0 | 0 | 87 |
| atbs-en | 16 | 70 | 1 | 0 | 70 |
| atbs-vi | 16 | 92 | 0 | 0 | 92 |
| **Total** | **92** | **542** | **3** | **2** | **540** |

| Set, case | Action | Old pages → new pages |
|---|---|---|
| en 1 | extend | 23 → 23–24 |
| en 10, two sentences | add | 206 → 207 |
| vi 1 | extend | 23 → 23–24 |
| atbs-en 4 | add | 135 → 134 |

The five remaining changes are the five Claude checked against complete pages as correct in its
review. The `book-extra-en` case 5 false addition is absent. The script reads the isolated evaluation
`app.db` **in place**, using SQLite `mode=ro` plus `PRAGMA query_only=ON`. Book-branch answers use
all included pages; other answers use cited pages and their next page. This complete-page proxy may
be broader than the retrieved blocks available to the original model answer. The database SHA-256
was identical before and after the fresh replay. The full replay took 2.07 seconds wall time on this
machine; Claude's earlier separate replay script took 1.9 seconds. The six frozen answer files were
also checked unchanged by their SHA-256 hashes.

The default cited-passage-only replay remains available and still reports **3 additions, 0
extensions, 542 unchanged originals** in its separate [excerpt report](../../data/citation-repair/replay.json).
Its missing page-top text cannot reconstruct the en/vi page 23→24 continuations; the complete-page
mode supplies those pages. This follow-up did not write database page text or result files to tracked
files.

## Remaining validation

No new live answer was generated with the fix, and the extended citation chip and PDF highlight
were not inspected in a browser. For an extended citation, the existing PDF highlight still uses
the original first-page quote. No files were committed or pushed.
