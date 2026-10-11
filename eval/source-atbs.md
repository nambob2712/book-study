# Second evaluation source: Automate the Boring Stuff with Python

- **Book:** Al Sweigart, *Automate the Boring Stuff with Python*, first edition (No Starch Press, 2015).
- **License:** the author publishes the book's text under CC BY-NC-SA 3.0 on automatetheboringstuff.com.
  This was not re-checked in this session. The PDF itself is the user's private copy: it stays in
  ignored `data/` and must not be committed or copied elsewhere.
- **PDF identity:** 505 physical pages; 17,627,122 bytes; SHA-256
  `cca4ea15f6acc395b297fa4123396a2b1c082bddba1762aa633c839c01a5b508`. It is already in the user's library
  under that book ID.
- **Structure as ingested in the user's library on 2026-10-08:** 22 chapters (Introduction, Chapters
  1–18, Appendices A–C); 453 included pages, physical pages 25–492. Printed labels differ from physical
  pages by 24 in the body (physical 74 is printed 50).
- **Why this book:** the first source is one 244-page textbook. This one is twice as long, by another
  author, and organised as tasks and modules instead of concepts, so it tests whether the measured
  behaviour carries over.
- **Golden set:** `golden-atbs.jsonl`, 16 questions: 9 chapter, 5 book (answerable), 1 selection,
  1 unsupported. **Authored by Claude, not by the implementer (Codex) and not reviewed by the user.**
  Expected pages are physical, 1-based PDF pages.
- **Vietnamese set:** `golden-atbs-vi.jsonl`. Only `question` is translated, by Claude. IDs, scopes,
  expected pages, current and selection pages, and the verbatim English selection text are identical.

## Page evidence

Each anchor was checked against the page text stored for this book (`pages.markdown`), by keyword
search and by reading the surrounding passage. They describe where the answer is, not the answer.

| ID | Physical page evidence |
|---|---|
| A01 | p.74, "continue Statements": execution jumps back to the start of the loop and re-evaluates the condition. |
| A02 | p.94, "The global Statement": use it to modify a global variable from inside a function. |
| A03 | p.125: use `copy.deepcopy()` when the list being copied contains lists. The section heading is on p.124. |
| A04 | p.134, "The setdefault() Method": set a value for a key only if the key has no value yet. |
| A05 | p.180 (section start) and p.181 (the greedy and nongreedy `(Ha){3,5}` example). |
| A06 | p.208, "Saving Variables with the shelve Module": save variables to binary shelf files and restore them. |
| A07 | p.225: `shutil.rmtree()` deletes irreversibly, so `send2trash` is safer; p.226: it does not free disk space. |
| A08 | p.243, "Assertions": a sanity check; a failed check raises `AssertionError`. |
| A09 | p.439, "Pauses and Fail-Safes": `pyautogui.PAUSE` and moving the mouse to the corner to raise `FailSafeException`. |
| A10 | p.291 `openpyxl.load_workbook()`; p.321 `PyPDF2.PdfFileReader`; p.331 `docx.Document`. |
| A11 | p.224: run first with delete calls commented out and `print()` added; p.225: `send2trash`; p.439: pauses and fail-safe. |
| A12 | p.97: `try` and `except` handle an error at run time; p.243: assertions as sanity checks. |
| A13 | p.208: shelf files store Python variables; p.344: CSV values have no types, everything is a string; p.352: JSON holds a fixed list of data types. |
| A14 | p.467, Appendix B "Shebang Line" and running programs outside IDLE; p.378: Task Scheduler, launchd and cron. |
| A15 | p.262: the selected sentence about `raise_for_status()`, verbatim in the page text. |
| A16 | No expected page. A search of every page for "PyTorch", "neural network" and "TensorFlow" found nothing. |

Known limits of this set: it is small; the author also designed the metric review it feeds; several
topics appear on more pages than the ones listed (for example `raise_for_status()` on ten pages), so
strict page precision against these anchors understates relevant citations, as it does for the first
book.

## Freeze

- `eval/golden-atbs.jsonl`: SHA-256 `c02047cbf3ae11166cac4fc561a91fb605282fcb0ffa600160d498ed7f3bd09b`
- `eval/golden-atbs-vi.jsonl`: SHA-256 `04656abb3951d0f11705331227641ccac767e160cf55238a2c74258c35716ca8`

Frozen on 2026-10-11 before any run on this book. Do not edit either file after this point; create a
separately named set for revisions.
