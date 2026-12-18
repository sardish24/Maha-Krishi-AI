# Evaluation protocol

## Held-out data

TODO(data): there are no Maharashtra evaluation cases yet, so `eval/run_eval.py` has nothing to score.

* Split by **file**: no file used to develop a profile or to train the adapter is used as a test case.
  `training/split.yaml` fixes the split; `training/train_lora.py` and `eval/adapter_eval.py` refuse to run if a
  training file's SHA-256 also appears in the held-out set.
* Files met during development are excluded from the held-out cases.

| Agent | Held-out inputs |
|---|---|
| document_agent | TODO(data): district-level PDF / scanned sheets, English and Marathi |
| tabular_agent | TODO(data): the newest edition of a workbook or CSV not used in development |
| web_api_agent | TODO(data): weather API responses for held-out districts |
| spatial_agent | TODO(data): place names as written in sources -> official LGD district code |
| query_agent | TODO(data): questions for `db/sample_queries.yaml` |

References must be read directly from the source (cell address, JSON pointer, PDF line), listed with
"where to check" in `eval/cases/review_checklist.csv`, and ticked against the original file by a person.

## Normalisation (declared before scoring)

* Crop and variety: case and spacing ignored; synonyms from `configs/crops.yaml`.
* Location: resolved to the location reference (LGD district code, listed town, or state) with
  `configs/districts.yaml` aliases (old and variant spellings count as the same district; a town counts as its district for spatial cases).
* Period: compared as start and end dates after parsing (conventions in `db/dictionary.md`); `missing` matches only `missing`.
* Units: values converted to the variable's canonical unit before comparison (`'00 Ha.` = 100 ha, `'000 MT.` = 1000 t, …).

## Field match rule (protocol)

A field is correct only if variable, crop, variety, location and period all match after normalisation **and**
the value is exact for integers, or within ±1 % relative for decimals, after explicit unit conversion. A correct
number with a wrong unit is wrong. Matching is one-to-one. Precision = TP/(TP+FP), recall = TP/(TP+FN),
F1 = 2TP/(2TP+FP+FN). The scored M3 is the **macro-average** of per-agent F1. Implementation: `eval/scoring.py`
(self-test: scoring the references against themselves gives F1 = 1.0; a wrong unit or a 0.5 % error on an
integer scores 0 - see `tests/test_regressions.py`).

## Metrics and how they are computed (`eval/run_eval.py`)

| ID | Computed as |
|---|---|
| M1, M2 | from `configs/sources.yaml` (inventory sources; TODO(data) until the manifest is filled) |
| M3 | field-level F1 per agent, per source group and macro-average on the held-out cases |
| M4 | random stored records (10 per source) re-opened in the original file at their page / cell / JSON pointer |
| M5 | instructor's surprise items (live) |
| M6 | correct agent and extraction tool vs the reference trajectory |
| M7 | fetch called on the case file and the correct source identified |
| M8 | trajectory match, **ordered-subset** mode (every reference step present, in order) |
| M9 | runs completing with schema-valid records |
| M10 | groundedness: stored value in its quote and quote in the stored source unit (rule check, no LLM judge) |
| M11 | multi-agent runs reaching `complete`; fault injection: missing file, corrupt PDF, unsupported type, unknown source id, LLM service down |
| M12 | held-out inputs completed without manual intervention (automation log) |
| M13 | (tool + LLM calls − reference calls) / calls |
| M14-M16 | SQL checks on the production database |
| M17 | automatic trace-back rehearsal (one random row per source); the live score is the evaluator's 3 rows |
| M18 | F1(adapter) − F1(base) on identical held-out examples, same prompt and decoding (`eval/adapter_eval.py`) |

## Evaluators chosen and skipped

* **Rule-based groundedness instead of an LLM judge:** every stored value can be checked exactly against its
  quote and source unit, so a judge would add cost and calibration error without adding evidence. No judge
  was used, so no judge calibration is needed.
* **Own trajectory matcher instead of AgentEvals/LangSmith:** our traces are already structured (`steps`
  table); the ordered-subset match is the AgentEvals "superset/ordered" idea implemented in 10 lines,
  with no external service.
* **Extra evaluators:** unit consistency (canonical units per variable, M15) and cross-file duplicate
  detection (M16); query answers checked for required facts (`answer_must_contain`).

## Outputs

`eval/phase3_metrics.csv`, `eval/adapter_comparison.csv`, `eval/results/case_scores.csv`,
`eval/results/errors.csv` (every unmatched field with an error category), `eval/results/trajectories.csv`,
`eval/results/summary.json` (fault injection, provenance sample, query answers, per-input run stats),
`eval/results/traces/` (JSONL trace and automation log of every evaluation run).
