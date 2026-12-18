# Final report: Maharashtra replica of the Gujarat agriculture system

Date: 2026-12-18. Tag: `v1-refined`. Nothing was pushed.

## In short

The replica is built, tested on synthetic inputs and hardened. **It has never processed real Maharashtra data, run
real OCR or called a real language model**, so no accuracy figure exists. The next work is supplying data:
[03_pending_data_work.md](03_pending_data_work.md).

## What was built

The reference (`varprabhlite/AI-Agriculture-Gujarat`, commit `fdde3e7`, left unmodified) with the same parts: a
supervisor routing to document, tabular, web/API and spatial agents; fixed-code validation that stores a value only
if it appears in a quote on the cited page, cell or record; SQLite with provenance; a query agent with tool calling;
the same CLI commands; and the evaluation and training code. Credits are kept in `CONTRIBUTIONS.md`.

## Deviations from the reference

The brief expected only the configuration hoist and the Marathi/OCR upgrades. There are also removals and the
behaviour changes made by bug fixes.

**Configuration hoist.** State-specific values moved from Python and SQL to
`configs/state_profile/maharashtra.yaml`; identifiers renamed (`name_gu` -> `name_mr`, `GJ` -> `MH`, ids `MHxx`).

**Marathi and OCR.** Devanagari-safe normalisation and digits; Marathi/Hindi/English language identification;
image preprocessing; Tesseract wrapper with language checks, timeout and orientation; image input (PNG, JPEG,
TIFF); Marathi place, season and unit words; CLI messages in English and Marathi (`AGRI_UI_LANG`).

**Removed or not ported.** The Gujarat-specific document profiles, the daily-rainfall parser, the gold-label and
case builders, the Gujarat-only figures and data-dependent tests (decisions 12, 20, 24).

**Changed default.** The extractor uses Ollama rather than a Hugging Face model with an adapter, until a
Maharashtra adapter exists (decision 9).

**Behaviour changes from bug fixes** (command names and options unchanged):

- A document with no readable text now fails instead of finishing "complete" with no facts.
- `restore` and `export` replace the old file only after the new one is verified; read commands on a missing
  database print a message instead of creating an empty one.
- Stricter input: CSV must be UTF-8 or UTF-16; a unit must appear as its own word.
- Model-written SQL is interrupted after 10 seconds; very large PDF pages are rendered at lower resolution; image
  DPI of 96 or less is ignored.
- Spreadsheet cell addresses are written correctly (`C2`, was `2C`).
- Added dependency: `cryptography` (AES-encrypted PDFs).

**Worth telling the reference authors:** the reversed spreadsheet cell address is also in the Gujarat code
(`agri/agents/tabular_agent.py`, line 117 at `fdde3e7`).

## Refinement results

Seven iterations (1-3 bulk clean-up, 4-7 independent re-check with a different model). Iterations 6 and 7 found no
new Critical, High or Medium issue. Details: [refinement_ledger.md](refinement_ledger.md).

| Severity | Found | Fixed | Open |
|---|---|---|---|
| Critical | 0 | 0 | 0 |
| High | 5 | 5 | 0 |
| Medium | 40 | 34 | 6 |
| Low | 37 | 4 | 33 |

The sixth open Medium was found while writing this report: **download approval is recorded but not enforced**
(D-7). The Phase 2 plan described it as a gate, and seven review iterations did not notice that the code has none.
Read the "no new findings" result with that in mind.

## Before and after

`baseline` (end of Phase 4) against the final code, both measured on 2026-12-18 on the same laptop and packages.
Timings are the median of three alternating runs on synthetic pages.

| Measure | Baseline | Final |
|---|---|---|
| Tests (passed / skipped) | 178 / 2 | 248 / 2 |
| Branch coverage (`agri`, scoring, run_eval, sample_queries) | 97% | 97% |
| ruff, baseline rules | 135 | 123 (104 are long lines) |
| ruff, final rules (long lines and Tier B/C excluded) | - | 0 |
| mypy errors | 47 | 0 |
| vulture findings | 9 | 8 |
| bandit high / medium / low | 1 / 8 / 8 | 1 / 8 / 6 |
| Average complexity (radon) | B (5.42) | B (5.45) |
| Scan preprocessing, mean per page | 1668 ms | 1535 ms (-8%: below the 10% bar, not claimed) |
| Peak traced memory, scan preprocessing | 260 MB | 135 MB |
| Peak working set, benchmark script | 377 MB | 252 MB |
| Import of the supervisor | 921 ms | 968 ms (within noise) |

- Baseline tests are as recorded in Phase 4; re-running that code today gives 177 / 3, because one test skips when
  `cryptography` is installed.
- The bandit "high" is SHA-1 used as a de-duplication key, not for security.
- deptry reports 18 items (17 at baseline), from training and figure scripts that declare their packages in other
  requirements files, and `pytest` in `requirements.txt`.
- Absolute timings vary widely on this machine: `baseline.md` recorded 1.6-2.6 s per page, one later run under 1 s.
- Specific speed-ups measured in isolation: checking answer numbers 18 s -> 0.08 s; unit check for 200 model
  proposals on a 300-page text 26.6 s -> 0.2 s.
- The large complexity hot spots remain (`run_eval.main`, `district_tables.extract`); they were not refactored.

## Verification status

| Area | State |
|---|---|
| Fixed-code logic (parsing, units, periods, validation, storage, CLI) | tested on synthetic inputs |
| Real Tesseract recognition, Marathi or English | **not run** |
| Real LLM (routing, column mapping, extraction, answers) | **not run**; stand-ins only |
| Network fetches (`weather`, `imd`, URL ingest) | **not run** |
| Hugging Face backend, LoRA training, Playwright | **not run** |
| Real Maharashtra files | **none available** |
| Marathi wording | written without a reviewer |
| Fresh install from the final requirements files | not repeated after Phase 5 |

## Remaining risks

1. **Extraction accuracy is unknown.** OCR quality on Marathi scans and the model's handling of Marathi decide
   whether the system is useful; neither has been tried.
2. **Answer checking is permissive** (D-1): a wrong small number can pass.
3. **Downloads are not gated by approval** (D-7).
4. **Revised official figures are ignored** (D-6).
5. **The OCR path fix for folders with spaces** was verified by inspecting the launch arguments, not with Tesseract.
6. **Thresholds and seasons are placeholders or national conventions**, not calibrated or confirmed for Maharashtra.
