# Eval breadth — evidence (2026-10-11)

Status: **COMPLETE_WITH_CONCERNS**. Stages 1–2 were committed before Stage 3; Stage 3 is local and uncommitted. All real calls used the isolated `data/real-verification` database with `MAX_SPEND_USD=17.60`. No answering prompt, retrieval policy, answering model, frozen golden file, private `.env`, live `data/app.db`, frontend file, or app launcher was changed.

## Reproduction and gates

- Frozen source checks: all eight existing `eval/golden*.jsonl` files matched their sibling `.sha256`; the support prompt matched SHA-256 `a99deceb070480d2709485c14ee5b6790d3c6cae60828692b08264fbc384cf51`. The evaluator refuses a changed golden set or judge prompt before book or model access.
- Fake-provider book smoke runs: `DATA_DIR=./data/real-verification PYTHONPATH=backend .venv/bin/python scripts/evaluate.py --fake-structure-c --set atbs-en --output data/real-verification/eval-runs/fake-atbs-en.json` and the corresponding `atbs-vi` command produced 16 cases each, with no API spend. The existing four sets remain accepted by the same CLI and its offline tests.
- Real answer and support commands, run sequentially for `en`, `vi`, `book-extra-en`, `book-extra-vi`, `atbs-en`, and `atbs-vi`:

  ```sh
  DATA_DIR=./data/real-verification MAX_SPEND_USD=17.60 BOOK_BRANCH_MODE=select PYTHONPATH=backend \
    .venv/bin/python scripts/evaluate.py --real-model claude-haiku-5-5 --judge \
    --set <set> --output data/real-verification/eval-runs/v9-<set>.json
  ```

- Quiz commands: `DATA_DIR=./data/real-verification MAX_SPEND_USD=17.60 PYTHONPATH=backend .venv/bin/python scripts/regenerate_eval_quiz.py`, then `PYTHONPATH=backend .venv/bin/python scripts/export_quiz_questions.py` → 15 rows in [quiz-grading-questions.jsonl](../../eval/quiz-grading-questions.jsonl). The six generation IDs and per-chapter ledger checkpoints are in the ignored private [manifest](../../data/real-verification/eval-runs/v9-quiz-generations.json).
- Final gates: `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` → **158 passed**, 56 dependency deprecation warnings (the final Stage 2 run recorded in `codex-run-stage2.log`); `npm --prefix frontend run typecheck` and `npm --prefix frontend run build` → pass (build reports an existing large-chunk warning); `git diff --check` and `py_compile` of the four evaluation scripts → pass. No frontend edit, so E2E was not required. Stage 1's recorded gate was 142 backend tests passing before these changes.

## Second book and citation capture

The second private PDF's content SHA-256 is `cca4ea15f6acc395b297fa4123396a2b1c082bddba1762aa633c839c01a5b508`. Registration used the app's own copy into the isolated data directory and exactly 453 frozen included physical pages from a 505-page PDF. The regular `estimate_ingest` estimated **USD 0.0876886** and 416,086 tokens. One normal Haiku `run_study` completed **22/22** chapters; isolated ledger cost was **USD 0.0711843**. The resulting study map was used for the real `select` book-scope branch.

Each of the **92** real answer rows stores the answer text. Across the six final results, all **542/542** citation records have a verified physical-page mapping, nonempty cited passage, the complete provider text block to which the citation was attached, a block index, and a Sonnet verdict. There were zero `cited_text` mismatches, location rejections, truncated questions, or evaluation errors. These checks prove quote and location consistency with the selected PDF pages; they do not prove semantic support. App-persisted chat messages were not changed.

## Real Haiku answer metrics

Each row links to its full ignored result file. `Strict` compares cited physical pages with the short golden page key; `±1` allows a one-page offset. Values are **real-model measurements**, not user-validated answer quality. The main Think Python and ATBS rows appear next to each other by language; the extra set contains book-scope Think Python questions only.

| Book / set | Questions | Retrieval@5 | Router | Strict all / book | ±1 all / book | Question hit all / book | Citations / answer |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Think Python EN](../../data/real-verification/eval-runs/v9-en.json) | 20 | 95.0% | 100% | 47.0% / 40.0% | 66.3% / 56.7% | 100% / 100% | 4.37 |
| [ATBS EN](../../data/real-verification/eval-runs/v9-atbs-en.json) | 16 | 87.5% | 100% | 46.7% / 37.0% | 77.8% / 70.4% | 93.3% / 80.0% | 3.00 |
| [Think Python VI](../../data/real-verification/eval-runs/v9-vi.json) | 20 | 95.0% | 100% | 45.2% / 35.5% | 63.1% / 53.2% | 100% / 100% | 4.42 |
| [ATBS VI](../../data/real-verification/eval-runs/v9-atbs-vi.json) | 16 | 93.8% | 100% | 56.3% / 54.3% | 84.4% / 82.6% | 93.3% / 80.0% | 4.27 |
| [Think Python extra EN](../../data/real-verification/eval-runs/v9-book-extra-en.json) | 10 | 100% | 100% | 74.4% / 74.4% | 86.0% / 86.0% | 100% / 100% | 8.60 |
| [Think Python extra VI](../../data/real-verification/eval-runs/v9-book-extra-vi.json) | 10 | 100% | 100% | 70.5% / 70.5% | 87.5% / 87.5% | 100% / 100% | 8.80 |

Branch-1 hit@5 was 100% in all four mixed-scope sets and is inapplicable to the two extra book-only sets. Unsupported-question handling passed in the four mixed-scope sets; the extra sets had no unsupported case. Book follow-up cache-read share was 0 in all runs. Median time to first text was 1,913 / 4,440 ms (retrieved / book) for Think Python EN, 1,635.5 / 3,129.5 ms for ATBS EN, 2,210 / 4,672 ms for Think Python VI, and 1,678 / 3,793 ms for ATBS VI; extra book-only runs were 3,369 and 3,523.5 ms. Mean answer-side ledger cost per question / per expected book question (USD) was 0.002918 / 0.006643, 0.003313 / 0.007374, 0.003134 / 0.006799, and 0.003890 / 0.008343 in the same mixed-set order; extra EN and VI were 0.006523 and 0.007031 per question. The full files retain all definitions and per-case costs.

ATBS used `fallback_retrieved`, not `fallback_whole`, for EN cases **11** (USD 0.0047197) and **13** (USD 0.0047845), and VI case **10** (USD 0.0051397). These costs are included in the corresponding run totals.

## Sonnet citation-support judgment

The frozen judge prompt classifies each attached statement and cited passage as supported / partly / unsupported. Percentages below are **LLM-judged**, rounded to one decimal; `book` filters questions whose expected scope is book. The judged pairs are not independent human labels.

| Book / set | All pairs | All supported / partly / unsupported | Book pairs | Book supported / partly / unsupported | Judge USD |
|---|---:|---:|---:|---:|---:|
| Think Python EN | 102 | 97.1% / 2.9% / 0% | 60 | 100% / 0% / 0% | 0.191988 |
| ATBS EN | 70 | 94.3% / 5.7% / 0% | 29 | 96.6% / 3.4% / 0% | 0.167294 |
| Think Python VI | 103 | 85.4% / 12.6% / 1.9% | 61 | 86.9% / 9.8% / 3.3% | 0.199928 |
| ATBS VI | 92 | 89.1% / 8.7% / 2.2% | 46 | 93.5% / 2.2% / 4.3% | 0.202004 |
| Think Python extra EN | 88 | 92.0% / 6.8% / 1.1% | 88 | 92.0% / 6.8% / 1.1% | 0.126216 |
| Think Python extra VI | 87 | 85.1% / 11.5% / 3.4% | 87 | 85.1% / 11.5% / 3.4% | 0.131802 |

Overall there were **490 supported, 44 partly, and 8 unsupported of 542** judged pairs. With fixed seed `20261011`, the blind audit has [40 pairs without verdicts](support-audit-pairs.jsonl) and a separate [verdict key](support-audit-key.jsonl): 16 supported, 16 partly, 8 unsupported (all available unsupported pairs). IDs are unique and match across files. Claude's subsequent blind review agreed with the v1 judge on **19/40** after correcting one human label; only **4/24** sampled negative verdicts reflected passages that did not fully support the text, so the v1 shares should not be quoted as support accuracy. The review estimates roughly 2% incomplete support across all 542 citations from this stratified sample, with substantial uncertainty from one rater and 40 pairs; see [the independent review](review-claude.md). A post-run `--judge-existing` check on EN, after the other same-book runs, left its USD 0.191988 judge cost and the ledger unchanged; a regression test covers that cost boundary.

## Quiz regeneration and export

The app's current real Sonnet generation and Haiku passage-support path produced these six latest quiz generations in the isolated database. `Kept + dropped` equals three requested candidates per chapter. Counts show filtering, not learning effectiveness or grading accuracy.

| Think Python chapter | Language | Generation ID | Kept | Dropped | Ledger USD |
|---|---|---:|---:|---:|---:|
| 1 | VI | 3 | 2 | 1 | 0.0683916 |
| 3 | VI | 4 | 3 | 0 | 0.0811982 |
| 11 | VI | 5 | 3 | 0 | 0.0941164 |
| 7 | EN | 6 | 1 | 2 | 0.0603761 |
| 16 | EN | 7 | 3 | 0 | 0.0502737 |
| 18 | EN | 8 | 3 | 0 | 0.0881720 |
| **Total** | | | **15** | **3** | **0.4425280** |

The export contains 15 unique content-derived IDs and exactly the 15 kept current-generation database questions, with chapter, level, language, question, model answer, rubric, quoted passage and included physical pages. It did not grade an answer or write to `quiz_attempts`. Stage 1's `scripts/evaluate_quiz_grading.py` is covered by fake-provider tests. Claude later froze 45 cases and measured **44/45 exact** and **45/45 within-one-step** agreement with Haiku, at USD 0.006593; the cases were authored to be clear-cut and cover one book, so this is not a broad grading-accuracy estimate. Details are in [the independent review](review-claude.md).

## Spend ledger

Every USD figure is from the isolated `llm_calls` ledger, including the preliminary EN run discarded from comparison after its first statement association proved inaccurate. The corrected final EN run was made afresh. No call was hidden or removed from the spend total.

| Step | Calls after | Ledger before USD | Ledger after USD | New USD |
|---|---:|---:|---:|---:|
| Starting point | 978 | — | 2.615595940 | — |
| ATBS study-map ingest | 1,049 | 2.615595940 | 2.686780240 | 0.071184300 |
| Preliminary EN, excluded | 1,178 | 2.686780240 | 2.934475340 | 0.247695100 |
| Final Think Python EN | 1,308 | 2.934475340 | 3.184815140 | 0.250339800 |
| Think Python VI | 1,458 | 3.184815140 | 3.447424540 | 0.262609400 |
| Think Python extra EN | 1,566 | 3.447424540 | 3.638874240 | 0.191449700 |
| Think Python extra VI | 1,683 | 3.638874240 | 3.840990840 | 0.202116600 |
| ATBS EN | 1,775 | 3.840990840 | 4.061297040 | 0.220306200 |
| ATBS VI | 1,905 | 4.061297040 | 4.325533340 | 0.264236300 |
| Six quiz chapters | 1,940 | 4.325533340 | 4.768061340 | 0.442528000 |
| **Total new spend** | | **2.615595940** | **4.768061340** | **2.152465400** |

The new spend is below the USD 15 task guard. Fake-provider calls are present in call counts but have zero API cost. The preliminary EN file remains under ignored evaluation data for cost provenance and must not be used as a final measurement.

## Limits and remaining independent work

The two books have different questions, selected-page sets and scope distributions, so these rows describe coverage rather than a controlled causal comparison. Golden-page overlap can penalize a valid citation outside a short answer key; a provider-exact quote can still fail to support its attached statement. The v1 blind audit found many false negative judge labels. Quiz kept counts do not validate learning effectiveness; the separate 45-case grading check has a narrow, one-book scope. The private PDF and ignored real result files are local evidence and are not staged for publication.

## Stage 3 — sentence-level citation support

Stage 3 reused the **six saved `v9-` answers**. No new answer, router, ingest or quiz calls were made. The frozen [v2 prompt](../../eval/prompts/citation-support-judge-v2.txt) has SHA-256 `8a192f0ea0a607ac1a28e86c0368321cb822c99412ea104342d0f5fd6a247868`; `claude-sonnet-5-5` judged JSON containing the original question, one complete answer sentence, and all distinct passages cited within that sentence. The v1 fields and verdicts remain beside new v2 fields in each ignored result file; a digest comparison against each pre-run file confirmed that v1 content did not change.

All **542/542** saved citation blocks were located in the corresponding answer. Of these, **96** blocks span two or three sentences. Associating each block with every sentence it overlaps yields **624 sentence units** and **650 citation–sentence associations**. This is the coverage implied by the stored block boundaries; the saved answer does not contain the citation event's exact position inside a block. Three units contain multiline code or a heading and bullet rather than one ordinary prose sentence. These limits matter when interpreting the v2 labels.

The following percentages are **LLM-judged and await a new blind human audit**. `S / P / U` means supported / partly / unsupported; v1 counts citation–block pairs while v2 counts sentence units, so their percentages have different denominators. `Book` filters questions whose expected scope is book.

| Book / set | v1 pairs | v1 all S / P / U | v2 sentences | v2 all S / P / U | v1 book pairs | v1 book S / P / U | v2 book sentences | v2 book S / P / U | v2 judge USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [Think Python EN](../../data/real-verification/eval-runs/v9-en.json) | 102 | 97.1 / 2.9 / 0.0% | 119 | 90.8 / 8.4 / 0.8% | 60 | 100.0 / 0.0 / 0.0% | 60 | 86.7 / 13.3 / 0.0% | 0.254386 |
| [ATBS EN](../../data/real-verification/eval-runs/v9-atbs-en.json) | 70 | 94.3 / 5.7 / 0.0% | 90 | 98.9 / 1.1 / 0.0% | 29 | 96.6 / 3.4 / 0.0% | 35 | 100.0 / 0.0 / 0.0% | 0.228094 |
| [Think Python VI](../../data/real-verification/eval-runs/v9-vi.json) | 103 | 85.4 / 12.6 / 1.9% | 113 | 85.8 / 14.2 / 0.0% | 61 | 86.9 / 9.8 / 3.3% | 60 | 75.0 / 25.0 / 0.0% | 0.249636 |
| [ATBS VI](../../data/real-verification/eval-runs/v9-atbs-vi.json) | 92 | 89.1 / 8.7 / 2.2% | 107 | 97.2 / 2.8 / 0.0% | 46 | 93.5 / 2.2 / 4.3% | 50 | 94.0 / 6.0 / 0.0% | 0.254806 |
| [Think Python extra EN](../../data/real-verification/eval-runs/v9-book-extra-en.json) | 88 | 92.0 / 6.8 / 1.1% | 98 | 90.8 / 8.2 / 1.0% | 88 | 92.0 / 6.8 / 1.1% | 98 | 90.8 / 8.2 / 1.0% | 0.153300 |
| [Think Python extra VI](../../data/real-verification/eval-runs/v9-book-extra-vi.json) | 87 | 85.1 / 11.5 / 3.4% | 97 | 89.7 / 10.3 / 0.0% | 87 | 85.1 / 11.5 / 3.4% | 97 | 89.7 / 10.3 / 0.0% | 0.160984 |

Across all runs, v2 labelled **574 supported, 48 partly, and 2 unsupported of 624** sentence units. The new fixed-seed (`20261011`) [blind sample](support-audit-pairs-v2.jsonl) contains 40 sentences across all six runs with no verdicts; the separate [key](support-audit-key-v2.jsonl) holds 19 supported, 19 partly, and both unsupported labels. The sample is ready for Claude to audit without first opening the key. These labels are not ground truth or a measured product improvement.

### Reproduction, gates and spend

The real commands were run **sequentially**, checking the isolated ledger before and after each file:

```sh
DATA_DIR=./data/real-verification MAX_SPEND_USD=17.60 PYTHONPATH=backend \
  .venv/bin/python scripts/eval_support_v2.py --result <en|vi|book-extra-en|book-extra-vi|atbs-en|atbs-vi>
PYTHONPATH=backend .venv/bin/python scripts/eval_support_v2.py --audit
```

| Step | Calls after | Ledger before USD | Ledger after USD | New USD |
|---|---:|---:|---:|---:|
| Before Stage 3 (after Claude's 45-case grading check) | 1,985 | — | 4.774654340 | — |
| Think Python EN | 2,104 | 4.774654340 | 5.029040340 | 0.254386 |
| Think Python VI | 2,217 | 5.029040340 | 5.278676340 | 0.249636 |
| Think Python extra EN | 2,315 | 5.278676340 | 5.431976340 | 0.153300 |
| Think Python extra VI | 2,412 | 5.431976340 | 5.592960340 | 0.160984 |
| ATBS EN | 2,502 | 5.592960340 | 5.821054340 | 0.228094 |
| ATBS VI | 2,609 | 5.821054340 | 6.075860340 | 0.254806 |
| **Stage 3 total** | | **4.774654340** | **6.075860340** | **1.301206** |

All **624** new ledger calls were v2 judge tasks; there were **zero new answer calls**. The cumulative increase from the task's original USD 2.615595940 ledger is **USD 3.460264400**, including Stage 2, Claude's grading check, and Stage 3; it remains below the USD 15 new-spend guard and the USD 17.60 absolute cap. Remaining configured headroom is USD 11.524139660. The first EN attempt stopped before an API request because the new task lacked an Anthropic JSON schema; the schema was added and the same result resumed with zero charge for that stopped attempt.

Stage 3's offline gates: `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` → **169 passed** (56 dependency deprecation warnings); `npm --prefix frontend run typecheck` and `npm --prefix frontend run build` passed (the build retained its large-chunk warning); focused provider/support tests, `py_compile`, frozen v2 prompt hash, and `git diff --check` passed. No frontend file changed, so E2E was not rerun. Independent read-only review found no remaining blocker after the sentence-span, provenance, JSON-repair accounting and schema fixes.
