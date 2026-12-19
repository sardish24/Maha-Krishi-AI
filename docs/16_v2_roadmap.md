# Phase 8: v2 roadmap

The build order, with what can start now first and everything that waits for data last. Every step must pass the
offline gate in doc 15 §5. Its core is the full v1 test suite (248 passed, 2 skipped today), plus the step's new
tests. Work stays on the local branch `maha-v2` with small commits and no push.

Effort: **S** about 1 to 3 days, **M** about 1 to 2 weeks, **L** about 2 to 4 weeks, for one student working part
time. These are rough estimates.

## Steps that can start now (synthetic data)

### R0: Migration framework (S)
- **Goal:** schema versioning, so that every later step can add tables and columns without touching v1.
- **Files:** `agri/storage/db.py` (`migrate`, called from `init_db`), `db/migrations/000_baseline.sql`,
  `run.py status` (prints the version), `db/dictionary.md`, `tests/test_migrations.py`.
- **Acceptance:**
  - a database built by v1 code from a synthetic fixture, after `migrate`, has identical v1 rows
    (`EXCEPT` both ways) and identical `facts`
  - `migrate` twice is a no-op
  - the full suite passes
- **Data:** none.

### R1: Evaluation harness skeleton (M)
- **Goal:** the gate exists before the features it gates.
- **Files:**
  - `eval/qa_eval.py`
  - `eval/gates.yaml`
  - `eval/cases/qa_synthetic_v1.json`: about 60 cases covering blocks A, B, D, F, G, H, I and J, in mr, en,
    mixed and romanised
  - H1 and H2 in `eval/run_eval.py::answer_states` (generalised, with v1 behaviour kept for old cases)
  - `agri/cli.py` (`eval --offline --gate`)
  - `tests/test_qa_eval.py`
- **Acceptance:**
  - the gate runs and reports Q1 to Q14 rows, with v2 features shown as `not_built` and not counted as failures
  - Q14 compares against the 248/2 baseline
- **Data:** synthetic only (`synthetic_*`).

### R2: Location hierarchy, new variables, freshness (M)
- **Goal:** close the silent gaps in the schema (doc 10 §3 to §5).
- **Files:**
  - `db/migrations/001_locations.{sql,py}`, `002_variables.sql`, `003_freshness.sql`
  - `configs/variables.yaml` (new groups, ranges `TODO(data)`)
  - `agri/core/units.py` (price, currency, ph, conductivity, nutrient_rate, length_m)
  - `agri/storage/db.py` (seeding of talukas, circles, villages and markets from new reference files when
    present; `fact_key` with stage appended only when set)
  - `agri/tools/location_resolver/v2.py` (candidates, level hints, former names)
  - `facts_v2` view, plus tests
- **Acceptance:**
  - synthetic LGD-shaped fixtures (`synthetic_lgd_subdistricts.json`) seed talukas under districts
  - ambiguous-name tests return candidates
  - a rename fixture resolves both names to one id
  - v1 `fact_key` values are byte-identical (test over the fixture set)
  - an advance and a final estimate are both stored, with `superseded_by` set on the older one
  - the v1 resolver tests are unchanged
- **Data:** synthetic now; the real LGD sub-district list (MH01/MH03) arrives in R9.

### R3: Model and embedding providers (S)
- **Goal:** swap models by config only, including running with no model.
- **Files:**
  - `agri/llm/client.py` (read `llm.provider`: `ollama` as today, `openai_compatible`, `none`)
  - `agri/llm/embeddings.py` (`none` | `ollama` | `sentence_transformers`, lazy imports)
  - `configs/settings.yaml` (new keys, v1 defaults)
  - `scripts/benchmark_llm.py` (latency on this machine)
- **Acceptance:**
  - existing `chat_model` tests pass unchanged
  - with `provider: none`, `ask` fails with a clear message, while the template path (R6) works
  - provider selection is tested with fakes
- **Data:** none.
- **Needs approval before the benchmark runs:** pulling `qwen2.5:7b` (4.7 GB, VERIFIED size) and optionally
  `qwen2.5:3b` (1.9 GB) or `bge-m3` (1.2 GB). The code can be built without them.

### R4: Language layer and glossary (M)
- **Goal:** Marathi-first handling of questions and replies (doc 14).
- **Files:**
  - `agri/core/language.py` (`detect_query`, keeping `detect` unchanged)
  - `agri/core/glossary.py`, `configs/glossary/*.yaml` (shapes and seed entries from `crops.yaml` and the state
    profile, all VERIFY(language))
  - `agri/core/normalise_query.py` (folds and light stems)
  - `agri/i18n/{mr,en}.yaml` (answer templates), plus tests
- **Acceptance:**
  - a labelled set of 100 short synthetic questions (40 mr, 20 en, 20 mixed, 10 romanised, 10 hi), written by
    the team and checked by the Marathi reviewer, reaches at least 0.95 correct `reply_lang`
  - every fold has a test that it does not merge two glossary entries
  - v1 `detect` tests are unchanged
- **Data:** the Marathi reviewer's time for wording (user).

### R5: Text layer ingestion and index (L)
- **Goal:** documents become tagged, citable chunks (doc 11 §1 to §4).
- **Files:**
  - `db/migrations/004_text.sql`
  - `agri/agents/text_agent.py`, `agri/text/{chunker,tagger,index}.py`
  - `agri/orchestrator/supervisor.py` (route `--as text`; the v1 routes are untouched)
  - `agri/cli.py` (`ingest --as text --doc-type`)
  - a synthetic corpus `tests/fixtures/synthetic_advisories/` (team-written Marathi and English advisories with a
    table of doses, a superseded issue and an undated issue; rendered to PDF, one also as an image for OCR when
    Tesseract is present)
- **Acceptance:**
  - every chunk's text equals `source_units.text[char_start:char_end]`
  - table chunks repeat the header and never split a row
  - the tokenizer test (the doc 11 §3 sentence gives whole words)
  - tags on the synthetic corpus match a hand-made gold list
  - a garbled text layer and a vowel-order fixture are flagged
  - the OCR tests still skip cleanly without Tesseract
- **Data:** synthetic now; real advisories in R9.

### R6: Router, template answers, retrieval answers (L)
- **Goal:** the v2 question path (doc 09 §4) in the `llm.provider: none` and `ollama` modes.
- **Files:**
  - `agri/answer/{router,templates_sql,retriever,composer}.py`
  - `agri/cli.py` (new command `answer`; `ask` keeps v1 behaviour)
  - prompts for the optional summary, plus tests
- **Acceptance (offline gate):**
  - template SQL answers the synthetic A/B/C cases without a model
  - text questions return quotes with pages and status labels
  - out-of-scope and no-data cases return refusals in the question's language
  - incomplete slots hand over to the v1 `ask` loop (fake model)
  - Q3, Q8 and Q12 at 100% offline
- **Data:** synthetic.

### R7: Answer checker v2 (M)
- **Goal:** doc 13 in full.
- **Files:**
  - `agri/checking/*.py`
  - reference loader `pesticide_products` (from a CSV; the synthetic list for now)
  - wiring into `agri/answer/composer.py`, plus tests per doc 13 §8
- **Acceptance:**
  - every rule has a passing positive and negative test
  - Q11 = 0 on an adversarial synthetic set (doses in summaries, banned products, unapproved sources, conversions)
  - `ungrounded_numbers` tests are unchanged
- **Data:** synthetic list now; the real MH49 list in R9.

### R8: Feed framework and weather forecast adapter (M)
- **Goal:** live data with age, cache and fallback (doc 12).
- **Files:**
  - `db/migrations/005_feeds.sql`
  - `agri/feeds/{base,cache,service,open_meteo_forecast,prices_csv}.py`
  - `configs/feeds.yaml`
  - `agri/cli.py` (`feeds refresh|status`)
  - fixtures `tests/fixtures/feeds/synthetic_*.json`
- **Acceptance:**
  - cache states fresh, stale and missing are tested with a frozen clock
  - wrong-data checks reject bad fixtures
  - offline mode makes no network calls (asserted by a guard)
  - a price CSV import goes through the v1 tabular agent into `market` observations
- **Data:** synthetic fixtures.
- **Live use waits** for approval of the Open-Meteo forecast source, a final `identity.user_agent`, and district HQ
  coordinates (MH08).

## Steps that wait for real data

### R9: Load real reference data and sources (L)
- **Goal:** fill the layers built in R0 to R8 with Maharashtra data, breadth first.
- **Order:**
  1. LGD districts and sub-districts (MH01, MH03)
  2. district metadata
  3. coordinates (MH08)
  4. renames (MH05)
  5. zones (MH07)
  6. APY (MH11, MH12)
  7. rainfall, including circle level (MH34 to MH36)
  8. land use (MH15)
  9. CIB&RC list (MH49)
  10. advisories (MH38, MH39, MH48 to MH55)
  11. soil (MH43)
  12. groundwater (MH45)
  13. insurance (MH62)
  14. prices (the approved feed or CSV)
- **Files:** reference files under `data/reference/`, manifest entries with `approved: true` (set by the user
  only), table specs and profiles for the new layouts.
- **Acceptance:**
  - `run.py status` shows every layer non-empty for all 36 districts (or lists which districts are missing and why)
  - the v1 extraction metrics (M1 to M18) on the new eval cases reach the levels agreed per source
- **Depends on:** doc 07 requests, the user's approvals, D-7.

### R10: Calibration (M)
- **Goal:** replace the placeholders with measured values.
- **What:**
  - OCR `min_confidence`, `reject_below` and `text_layer_min_quality` on MH72 scans (D-2 to D-4, D-8)
  - retrieval `min_score`
  - support `min_overlap`
  - feed `ttl` and change thresholds
  - FTS versus embedding comparison (V-2)
  - latency (Q13)
- **Files:** `configs/settings.yaml`, `configs/feeds.yaml`, decisions.
- **Acceptance:** each new value has a decision line with the measurement behind it.
- **Depends on:** real scans and documents, Tesseract with `mar` installed (approval), a model pulled (approval).

### R11: Gold set, live evaluation, review, go/no-go (L)
- **Goal:** measure "fairly accurate" (doc 15 §4) on the doc 08 set.
- **What:**
  - write and freeze `qa_v1.json` per doc 08 §4
  - run `eval --live --gate`
  - human review round (doc 15 §6)
  - fix, re-run, accept
- **Acceptance:** all hard gates pass; the thresholds pass or are revised by a recorded decision.
- **Depends on:** R9 data, reviewers' time (doc 08 §4: about 10 person-days for the first 300).

## Summary table

| Step | Effort | Can start now | Depends on |
|---|---|---|---|
| R0 Migrations | S | yes | none |
| R1 Eval harness skeleton | M | yes | R0 |
| R2 Locations, variables, freshness | M | yes (synthetic) | R0 |
| R3 Model and embedding providers | S | yes (benchmark needs model approval) | none |
| R4 Language and glossary | M | yes (needs Marathi review) | none |
| R5 Text ingestion and index | L | yes (synthetic corpus) | R0 |
| R6 Router and answer paths | L | yes | R2, R4, R5 |
| R7 Checker v2 | M | yes (synthetic list) | R6 |
| R8 Feeds | M | yes (fixtures); live use needs approvals and MH08 | R0, R2 |
| R9 Real data | L | **no** | doc 07 requests, approvals |
| R10 Calibration | M | **no** | R9, Tesseract, model |
| R11 Gold and live eval | L | **no** | R9, reviewers |

R3 and R4 can run in parallel with R0 to R2. R5 can run in parallel with R2.

## Depth-later backlog (not in the MVL)

- **Retrieval:**
  - embeddings and hybrid retrieval (V-2)
  - a multilingual reranker
  - table-cell QA
  - layout-aware parsing
  - image-only advisories
- **Language:**
  - IndicLID / fastText language ID (V-6, licences)
  - IndicXlit transliteration
  - Hindi replies
  - translated quotes
  - a glossary from KCC phrasing (MH65)
  - voice input
- **Places:**
  - village coordinates
  - circle and taluka polygons
  - point-in-polygon lookup
- **Answers:**
  - more SQL templates (trends, rankings, comparisons)
  - learned routing
  - an NLI-based support check (no Marathi NLI model verified)
  - crop-wise pesticide label claims (V-9)
- **Feeds:**
  - taluka forecast points
  - parsed IMD bulletins
  - e-NAM
  - alerts (UI and consent design)
- **Model:**
  - a stronger local model (14b at 9.0 GB, VERIFIED size, tight in 15.7 GB RAM)
  - hosted API via `openai_compatible` (V-11, a licence, privacy and cost decision)
  - fine-tuning or a LoRA on Maharashtra extraction (decision 9 path)
- **Product:**
  - a web or mobile UI (the CLI only today)
  - user feedback capture
  - usage analytics (privacy design first)
- **Data depth:**
  - cost of cultivation
  - wages
  - MSP history
  - livestock detail
  - more years per series
  - more crops per district
