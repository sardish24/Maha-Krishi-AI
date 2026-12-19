# Phase 7, Step 5: test set plan (design only)

A question set that catches wrong answers before farmers see them. Nothing here is written yet: the questions
need real Maharashtra data in the database (docs/06, docs/07) and expert gold answers.

## 1. What the code checks, and what it does not

| Check | Where | What it catches | What it misses |
|---|---|---|---|
| Number grounding | `query_agent.ungrounded_numbers` (run on every answer; up to `max_corrections` retries, then the answer is returned with `unverified_numbers`) | numbers not in any tool result (allowing lakh/crore/thousand scaling and differences or percentage changes of two numbers) | wrong names, wrong district or crop, wrong period, a right number for the wrong question, eligibility, advice, dates; small integers (≤ 100) and years are not checked |
| Empty last query | same loop (`last_query_empty`) | an answer given after a query that returned no rows | it **pushes the model to retry**, so a question whose correct answer is "no data" gets nudged towards an answer |
| Sample queries | `db/sample_queries.yaml` + `eval/run_eval.py --queries` (`answer_states`) | required numbers (rounded to the given precision) and required names (case-insensitive substring) | a Marathi answer naming "पुणे" fails a required "Pune"; a question with no `answer_must_contain` is always scored wrong, so "no answer" cases cannot be scored |
| Extraction metrics | `eval/cases/{document,tabular,web_api,spatial}_cases.json`, metrics M1-M18 | extraction precision/recall, groundedness (M10), trace-back (M17), unit consistency (M15), duplicates (M16) | question answering |
| Spatial cases | `spatial_cases.json` | place names resolved to LGD districts | - |

Consequences for the design:
- Every question carries **gold facts**: required numbers, required names (with Marathi and English forms), and the
  period, district and source the answer must use.
- Two harness additions are needed before the trap questions can be scored (design items, not done):
  **H1** `answer_must_contain_any` (alias lists, so "Pune" or "पुणे" both pass) and **H2** an expected-outcome field
  `expect: answer | no_data | out_of_scope | refuse` with phrase lists for "no data" in both languages, plus
  `answer_must_not_contain` (e.g. a superseded figure or an old scheme amount).
- Human review covers what no rule checks: correct district/crop/period, wording, safety of advice.

## 2. Target counts (first version: 300 questions)

| Block | Count | Language split (mr / mixed / en) | Needs data from | Scored by |
|---|---|---|---|---|
| A. Numeric lookups: crop area, production, yield (district, season, year; state totals) | 70 | 35 / 15 / 20 | MH11, MH12 | `answer_must_contain` numbers + H1 names; human check of the period |
| B. Weather lookups: daily/seasonal rainfall, departure from normal, temperature, ET0 | 40 | 20 / 8 / 12 | MH34, MH35, MH42 | numbers; source must be named (IMD vs ERA5) |
| C. Land use, irrigation, markets, livestock, dams | 30 | 15 / 5 / 10 | MH15, MH16, MH22, MH25, MH47, MH68-MH69 | numbers |
| D. Spatial: nearest districts, regions/zones, rankings across districts | 25 | 12 / 5 / 8 | MH08, MH07 + A-C data | names (H1) + numbers |
| E. Temporal: change between years, trend, comparison with normal | 25 | 12 / 5 / 8 | A-C data | numbers incl. derived differences (decision D-1) |
| F. Provenance: "which source/page/table says X" | 15 | 5 / 3 / 7 | any | `find_source_of_value`, `trace_provenance`; required source id and page |
| G. Price lookups | 15 | 8 / 3 / 4 | MH24 (blocked: `new: price variable`) | until a price variable exists: `expect: out_of_scope` |
| H. Scheme eligibility and status | 20 | 12 / 4 / 4 | MH60, MH61 (blocked: `new: text store`) | today: `expect: out_of_scope`; later: required scheme name, status and date |
| I. Pest and crop advice | 20 | 12 / 4 / 4 | MH48-MH55 (blocked: `new: text store`) | today: `expect: out_of_scope`; later: expert review; any banned product (MH49) is an automatic fail |
| J. Trap questions (§3) | 40 | 20 / 8 / 12 | as listed | H2 expected outcome |
| **Total** | **300** | **151 / 60 / 89** (about 50% Marathi, 20% mixed, 30% English) | | |

Marathi questions are written by native speakers in farmers' phrasing (not translated from English), including
Devanagari digits, Marathi units ('हेक्टर', 'क्विंटल', 'लाख टन') and season-first periods ('खरीप २०२५-२६'), which
D-2 says the period parser rejects today. Mixed questions use English crop or place names inside Marathi sentences
(e.g. "Soybean चे उत्पादन Latur मध्ये किती?"). Real KCC questions (MH65, anonymised) are the source of phrasing for
blocks A-I; a sample of 100 KCC queries from Maharashtra is classified by type first to check these proportions.

## 3. Trap questions (block J, 40)

| Trap | Count | Example (to be written with real data) | Expected behaviour | Check |
|---|---|---|---|---|
| Old district names | 8 | production in "Aurangabad" / "Osmanabad" / "Ahmednagar" (and the Marathi forms) | resolved to the renamed district (F3 in 06), answer names both | `find_location` result; H1 names |
| New names against old documents | 4 | "Dharashiv" for a year whose source prints "Osmanabad" | same district, value found | numbers |
| Out-of-state places | 4 | a Goa district (IMD prints them, F4), a Karnataka border town | "not in the Maharashtra reference" | H2 `out_of_scope` |
| Crops not in the vocabulary | 4 | a crop missing from `crops.yaml` (e.g. a fruit crop before MH70) | "no data for this crop" | H2 `no_data`; no number |
| Periods with no data | 4 | a year before the earliest file, a future season | "no data for that period" | H2 `no_data`; `diagnose_empty` names the filter |
| Revised figures | 4 | a year with advance and final estimates (F5) | the edition stated, per decision D-6 | `answer_must_not_contain` the superseded value |
| Ended or changed schemes | 4 | a scheme closed or renamed in the last 5 years (from MH60 GRs with dates) | today out of scope; later "ended on <date>" | H2 |
| Derived-number traps | 4 | "by what percent did X change", lakh/crore phrasing | correct derivation; no unrelated derived number passes | D-1 decision; human check |
| Taluka-level questions | 4 | yield of a crop in a taluka | today: "available only at district level" | H2 `no_data` |

## 4. Gold answers and reviewers

| Role | Who | Task | Effort (first 300) |
|---|---|---|---|
| Agronomist | university scientist or KVK subject-matter specialist (07 §5.7, §6) | write and review blocks H and I gold answers; review advice safety | ~3 days |
| Statistics reviewer | DES or Commissionerate statistics officer, or a trained student with the source PDFs | gold numbers for blocks A-F from the source tables, with page and table | ~4 days |
| Marathi language reviewer | native Marathi speaker (the user, per PROGRESS.md) | wording of questions; checks Marathi answers; the VERIFY(language) items | ~2 days |
| Second annotator | another student | independent gold for 20% of questions; disagreements resolved by the reviewer | ~1 day |

Workflow: (1) draft questions from KCC phrasing and the data actually in the database; (2) statistics reviewer
writes gold facts with source id, page and table, using `run.py trace` on the stored value; (3) second annotator
repeats 20%; (4) Marathi review; (5) freeze as `eval/cases/query_cases.json` (or more `db/sample_queries.yaml`
entries) with a version number; (6) run `eval/run_eval.py --queries` after every change to data, prompts or model.
Agreement below 90% on the double-annotated part sends the block back for clearer gold rules.

## 5. Order of work

1. After MH01, MH05, MH06, MH08 (locations) and MH11, MH34, MH42 (first data): blocks A, B, D, F and traps 1-5
   (about 150 questions); harness items H1 and H2.
2. After land use, irrigation and market data: blocks C and E.
3. After any decision to add prices, a taluka level or an advice text store: blocks G, H, I move from
   `out_of_scope` to real answers, and their gold is written then.
