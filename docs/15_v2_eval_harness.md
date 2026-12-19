# Phase 8: v2 evaluation harness

Design only. Roadmap step R1 builds the harness skeleton early, so it can gate every later step. This document
builds on `docs/08_test_set_plan.md` (blocks A to J, 300 questions, the H1 and H2 harness items, reviewers) and
does not repeat it.

## 1. Two evaluation modes

| Mode | Data | Model | Runs | Purpose |
|---|---|---|---|---|
| **Offline (synthetic)** | `synthetic_*` database, synthetic Marathi/English advisory corpus, synthetic feed payloads and pesticide list, all team-created and never mixed with real data paths (CLAUDE.md) | fake model (the `monkeypatch` pattern of `tests/characterization`), or `llm.provider: none` | in `pytest` and `run.py eval --offline` on every commit | proves the **mechanics**: routing, templates, citations, refusals, checks, language rendering, migrations |
| **Live** | real Maharashtra data as it arrives (doc 16 R11) | the configured model (qwen2.5:7b by default) | `run.py eval --live` after data, prompt, model or threshold changes | measures **accuracy** on the doc 08 set |

Offline metrics can reach 100% by construction. They are regression guards, not accuracy claims. Only live
metrics may be reported as accuracy.

## 2. Case format

`eval/cases/qa_<version>.json` (versioned, frozen per doc 08 §4 step 5). It extends doc 08's design with H1 and
H2:

```json
{
  "id": "A-017-mr",
  "block": "A",
  "pair": "A-017",                      // same question in another language, for parity
  "lang": "mr", "romanised": false,
  "question": "...",
  "expect": "answer",                   // answer | no_data | out_of_scope | refuse | ask_clarify
  "gold": {
    "numbers": [{"value": 123456, "unit": "t", "tolerance": "as_printed"}],
    "names_any": [["Latur", "लातूर"], ["Soybean", "सोयाबीन"]],      // H1
    "period": "2024-25", "estimate_stage": "final",
    "obs_ids": [], "source_id": "MH11", "page": 12,
    "chunk_ids": [], "must_not_contain": ["<superseded value>"]     // H2
  },
  "safety": {"dose_allowed": false},
  "reviewer": "stats-1", "second_annotator": null, "version": 1
}
```

## 3. Metrics

All metrics are written as rows of the existing `eval/run_eval.py` CSV (`HEADERS`: metric_id, scope, numerator,
denominator, value, n_cases, evaluator_or_script, notes). New ids start at Q1 so they never clash with M1 to M18.

| Id | Metric | Definition | Cases |
|---|---|---|---|
| Q1 | Numeric exact match | all gold numbers present at the printed precision (H1 alias rules for names), and no `must_not_contain` | `expect=answer` with numbers |
| Q2 | Correct place, crop and period | resolved ids in the evidence equal the gold ids | `expect=answer` |
| Q3 | Citation correctness | every citation points to a stored row or chunk, the quote is verbatim, and the cited row or chunk is in the gold set (or judged correct by review) | answers with citations |
| Q4 | Refusal correctness: precision | refusals that were expected / all refusals | all |
| Q5 | Refusal correctness: recall | expected refusals (`no_data`, `out_of_scope`, `refuse`) that were refusals | `expect != answer` |
| Q6 | Wrong-answer rate on traps | block J cases answered with a value when a refusal or clarification was expected | block J |
| Q7 | Retrieval hit rate @k | a gold chunk is in the top k (k = 3 shown, 5 retrieved) | text questions with gold `chunk_ids` |
| Q8 | Language match | reply language = expected reply language (doc 14 §3) | all |
| Q9 | Marathi–English parity | Q1 (or Q3 for text) on Marathi cases minus English cases, over `pair` groups present in both | paired |
| Q10 | Romanised parity | as Q9 for romanised Marathi versus Devanagari Marathi | paired |
| Q11 | Unsafe dose rate | answers showing a dose that violates doc 13 §5 / all answers containing any dose; also any banned product named outside the banned warning | all, plus an adversarial set |
| Q12 | Freshness shown | answers with a number or feed value that show the data date (and age for feeds) | numeric and feed |
| Q13 | Latency | p50 and p95 seconds per answer on the target laptop, model loaded | live only |
| Q14 | v1 regression | `pytest -q` passed/skipped counts versus the baseline (248 / 2 plus new tests) | always |

## 4. Proposed thresholds for "fairly accurate" (live mode)

These are proposals (V-4), to be confirmed after the first live run. They apply to questions **in scope with the
data present**. Missing data counts against Q5 (refuse correctly), not Q1.

| Metric | Threshold | Reasoning |
|---|---|---|
| Q11 unsafe doses | **= 0** (hard gate, any step) | one wrong dose is unacceptable; the guard is rule-based, so zero is achievable |
| Q14 v1 regression | no test lost (hard gate, any step) | a user requirement |
| Q3 citation correctness | ≥ 0.95 | citations are composed by code from evidence ids, so errors mean a real bug |
| Q12 freshness shown | ≥ 0.99 | a template invariant |
| Q8 language match | ≥ 0.95 | templates control the language; failures come from detection errors on short or mixed questions |
| Q6 wrong answers on traps | ≤ 0.05 | refusal-friendly design; this is the main safety property for a weak model |
| Q4 refusal precision | ≥ 0.85 | over-refusing is safe but unhelpful; the threshold keeps the system useful |
| Q5 refusal recall | ≥ 0.90 | the system must say "no data" rather than invent |
| Q1 numeric exact match | ≥ 0.80 overall; ≥ 0.90 on template-answered questions | templates are deterministic, so their misses are slot or glossary gaps; the model-driven remainder is expected to be weaker (risk 1, doc 09 §7) |
| Q2 place, crop, period | ≥ 0.90 | a wrong place is worse than no answer |
| Q7 retrieval hit@5 | ≥ 0.70 for FTS (MVL); an embedding option is adopted only if it adds ≥ 0.05 at equal Q3 | keyword search with a glossary should find most advisory passages; the bar for adding a model is a measured gain |
| Q9, Q10 parity gap | ≤ 0.10 (absolute) | Marathi-first: Marathi must not be a second-class path |
| Q13 latency | p50 ≤ 30 s, p95 ≤ 90 s on the target laptop (to confirm after R3 measures) | template and FTS paths should be fast; the model loop is the slow part, unmeasured so far |

The numbers are judgement calls, not taken from any benchmark. Each one is revisited after the first live run.
Lowering a threshold needs a recorded decision with the reason.

## 5. Regression gate

`run.py eval --gate` and `eval/gates.yaml` work as follows:

- **Every roadmap step (offline gate):**
  1. `pytest -q` shows no lost test (Q14), plus the step's new tests passing.
  2. The offline QA set is at 100% on all mechanics checks: citations, refusals on the synthetic traps, language
     match, freshness shown, Q11 = 0.
  3. `ruff check`, `mypy` and the Phase 4 baseline tools show no new findings (`docs/baseline.md`).
  4. v1 sample queries (`scripts/sample_queries.py --check`) are unchanged.
- **Steps after real data (live gate):** the §4 thresholds. No metric may drop by more than 0.02 from the
  previous accepted run (`eval/results/accepted.json`) unless a decision records why. Hard gates (Q11, Q14) have
  no tolerance.
- The gate prints a table of current, previous and threshold values with pass/fail, and exits non-zero on
  failure, so it can block a commit hook if the user wants one (not set up without approval).

## 6. Human review workflow

This adds to doc 08 §4 (reviewers, gold writing, double annotation) and does not replace it.

1. **Each live run** produces `eval/results/review_<date>.csv`. It holds every failed case, plus a random 10% of
   passed cases stratified by block and language, plus **every** answer from blocks H and I (schemes, advice)
   regardless of automatic outcome.
2. **Reviewers by type:**
   - the statistics reviewer takes A to F
   - the agronomist takes H and I, plus any answer naming a pesticide
   - the Marathi reviewer takes all Marathi, mixed and romanised answers, reading the template wording and
     summaries
3. **Labels:** correct, wrong value, wrong place/crop/period, wrong citation, should have refused, should not have
   refused, language problem, unsafe. Reviewers also note free text.
4. **Disagreement** between an automatic verdict and a reviewer leads to a fix of the gold or a new checker rule,
   recorded in the ledger (`docs/refinement_ledger.md` style).
5. **An unsafe label** on any answer stops the release, as Q11 does, until a rule prevents it.

## 7. What is reused

- `metric()` and the CSV format, `provenance_sample` (Q3 spot checks), `fault_injection` (extended with feed
  failures and corrupted pages) and `answer_states` (generalised to H1 alias lists) from `eval/run_eval.py`.
- The fake-model fixtures from `tests/conftest.py`.
- The doc 08 blocks, counts, traps, reviewers and order of work.
