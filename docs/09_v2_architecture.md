# Phase 8: Maharashtra v2 architecture

Design only. No code was changed in this phase. Branch `maha-v2`, created from `Ishaan` at `ed56b8e`.

Companion documents: 10 (schema), 11 (text layer), 12 (live feeds), 13 (answer checking), 14 (Marathi),
15 (evaluation), 16 (roadmap). Open decisions are listed in `docs/decisions.md` under "Open decisions (Phase 8)",
with ids V-1 to V-12.

Evidence tags follow Phase 7: **VERIFIED** means the page was opened and the claim was seen there. **LISTED** means
it was seen only in a search result or a tool summary. **UNCHECKED** means general knowledge that has not been
checked. No benchmark numbers are quoted from memory.

---

## 0. Ground rules for v2

1. **v1 stays intact.** Every v1 command (`ingest`, `weather`, `imd`, `build`, `ask`, `query`, `trace`,
   `sources`, `status`, `backup`, `export`, `restore`, `check-licenses`) keeps its current behaviour. All 248 tests
   (2 skipped) must keep passing at every roadmap step. v2 code goes into new modules, new tables, new columns
   (nullable) and new config sections. Where an existing behaviour must change, the change is behind a setting
   whose default keeps v1 behaviour until the eval gate in doc 15 is passed.
2. **The code writes the answer and the model plans.** The local model is weak (§5). It picks tools, fills SQL
   when templates do not cover a question, and optionally summarises. Numbers, names, quotes, citations, language
   and refusals come from fixed code and templates.
3. **Quote first, refuse otherwise.** Every answer is either backed by a stored value (with its quote) or a
   retrieved passage (with its page), or it is the refusal sentence.
4. **Breadth first.** All 36 districts and the main crops, with every layer working end to end at a thin level.
   §6 gives the minimum viable level (MVL) for each layer, and doc 16 gives the depth-later backlog.

## 1. Hardware and assumptions

Measured on this machine (read-only commands, 2026-12-19):

| Item | Value |
|---|---|
| CPU | 12th Gen Intel Core i5-1235U, 10 cores, 12 threads |
| RAM | 15.7 GB |
| GPU | Intel Iris Xe (integrated, 1 GB shared reported); no NVIDIA GPU (`nvidia-smi` not available) |
| Free disk (C:) | 44.4 GB |
| Ollama | reachable, but no model pulled (the `/api/tags` call listed none; Phase 6 also found no model) |

Assumptions for the minimum viable design: "a typical student laptop" means a 4 to 8 core x86 CPU, 8 to 16 GB
RAM, no CUDA GPU, and about 10 GB of free disk for models and data. Everything in the MVL must run CPU-only.

- `configs/settings.yaml` says `num_ctx: 4096 # keeps the 7B model fully on a 6 GB GPU`. This machine has no
  such GPU, so the model runs on the CPU. Latency on this machine has **not been measured**, because no model is
  pulled. Roadmap step R3 measures it before any threshold is set.
- Model download sizes (VERIFIED, https://ollama.com/library/qwen2.5): qwen2.5:7b is 4.7 GB, 3b is 1.9 GB,
  1.5b is 986 MB and 14b is 9.0 GB. The same page says the 3B and 72B models are under the Qwen license and the
  others under Apache 2.0. A 14b model is a tight fit in 15.7 GB of RAM and is not part of the MVL.
- The MVL text retrieval (FTS5, doc 11) needs no model at all. Optional embeddings are a depth step.

## 2. Step 1: gap analysis against the code

For each capability: what exists today (module, table, function), what is missing, the smallest change that
closes the gap, what makes it hard to extend, and what already helps.

### 2.1 Silent gaps: lower levels, new variables, freshness

| | |
|---|---|
| **Exists** | `db/schema.sql` `locations` with `level CHECK (level IN ('state','district','town'))`, `parent_id`, `lgd_code INTEGER UNIQUE`, `name_mr`, `region`, `imd_subdivision`, `latitude/longitude`; `location_aliases(alias_key PRIMARY KEY, alias, location_id)`. `agri/storage/db.py::_seed_locations` seeds the state, districts (LGD JSON + `configs/districts.yaml`) and towns (coordinates CSV). `agri/tools/location_resolver/core.py::LocationResolver.resolve` matches in this order: exact alias, alias after `_strip_noise`, then `difflib` at 0.88. `configs/variables.yaml` has 50 variables, seeded by `_seed_variables`. `agri/core/units.py` handles unit conversion. `observations` has `period_start/end`, `season`, `qualifiers` JSON and `created_at`. `documents.retrieved_at`. `facts` view. |
| **Missing** | No taluka, revenue-circle, village or market level. No price, soil, groundwater or insurance variable, and no currency dimension in `units.py`. No "as of" date for a number: the source's publication date and the estimate stage (advance, final or revised, decision D-6) are not stored, and `retrieved_at` is on the document only. No schema version or migration mechanism. |
| **Smallest change** | (a) A migration runner keyed on `PRAGMA user_version`, called at the end of `db.init_db`. (b) Migration 001 rebuilds `locations` with the wider `level` list and `UNIQUE(level, lgd_code)`. (c) Additive nullable columns on `observations`, `documents` and `location_aliases`. (d) New variable groups in `configs/variables.yaml` and a `currency` dimension in `units.py`. (e) A new `facts_v2` view. `facts` stays unchanged, because the query prompt and tests depend on its columns. Details are in doc 10. |
| **Hard to extend** | SQLite cannot change a `CHECK` constraint in place, so `locations` needs a table rebuild. `lgd_code` is `UNIQUE` across all levels, but district, sub-district and village codes are separate LGD code lists, so a clash between levels is possible (UNCHECKED). `alias_key` is the primary key, so one spelling can point to only one place, yet "Aurangabad" is a district (old name, 06 F3), a taluka and a town. `_strip_noise` throws away "taluka"/"तालुका", which is exactly the hint that is needed. `init_db` uses `CREATE TABLE IF NOT EXISTS`, so an existing database never receives new columns without migrations. |
| **Already helps** | `parent_id` makes a hierarchy. `qualifiers` JSON carries extra fields without a schema change. `fact_key` already uses `location_id`. Variables and units are config-driven. `spatial_agent` and `nearby_districts` work on any level with coordinates. |

### 2.2 Text knowledge layer

| | |
|---|---|
| **Exists** | `agri/tools/pdf_extractor/core.py::read_pages` returns, per page, the text, `method` (pypdf, pymupdf or tesseract), OCR `confidence`, `language` and `warnings`. `ocr.py` wraps Tesseract (`mar+eng`), `preprocess.py` cleans images, and `read_image` handles photos. `agri/core/indic.py::normalize` and `text_layer_quality` exist. `agri/core/language.detect` returns mr, hi, en or mixed. `document_agent.chunk_units` makes 800-character pieces for LLM extraction, and `score_unit` ranks pages with English and Marathi keywords. The `source_units(document_id, locator, text, method)` table keeps page text, but only for trace-back. |
| **Missing** | Page OCR confidence and language are computed but not stored (`source_units` has only text and method). There is no chunk table, no tags (crop, zone, district, season, date, status), no search index, no retrieval tool and no answer path for text. Document dates and validity are not stored. |
| **Smallest change** | Add nullable columns `confidence`, `language` and `quality` to `source_units`. Add new tables `doc_meta`, `chunks` and `chunk_tags`, plus an FTS5 index `chunks_fts`. Add a new `text_agent` with an `ingest --as text` option that reuses `read_pages` and stores chunks, not observations. Add a new tool `search_passages`, used by a new answer path. The v1 `ask` tool list stays unchanged. Details are in doc 11. |
| **Hard to extend** | `query_agent.ask` is one tool-calling loop tuned for SQL, with a prompt about `facts`. Adding passage tools there makes a weak model choose among 8 or more tools, which is why v2 routes before the model (§4). `chunk_units` splits at line boundaries only and knows nothing about tables. FTS5's default tokenizer splits Marathi words at vowel signs (doc 11 §3, VERIFIED). |
| **Already helps** | The whole OCR path (Tesseract, preprocessing, the language-aware quality check), document hashing and storage, and the trace system all exist. Page locators already exist (`page:N`). |

### 2.3 Marathi-first behaviour

| | |
|---|---|
| **Exists** | `agri/core/language.py::detect` separates Marathi from Hindi with function words and endings (marked VERIFY(language)) and uses `lingua` if it is installed and confident. It is used only for OCR and page labels. `query_agent.SYSTEM` asks the model to "answer in the language of the question", which is left entirely to the model. `agri/i18n/{en,mr}.yaml` with `t()` hold CLI strings. `core/text.clean` maps Devanagari digits to ASCII. Location aliases include `name_mr` and the LGD local name. The state profile has Marathi `unit_aliases`, `seasons.aliases`, `keywords` and `location_noise_words`. |
| **Missing** | Language detection of the question at ask time. Detection of Marathi typed in English letters. Enforcement of the reply language. Marathi crop synonyms (`crops.yaml` says "TODO(data): add Marathi synonyms"). A glossary for units, terms and romanised spellings. |
| **Smallest change** | A new `language.detect_query(text)` that returns language, script and a romanised flag. A glossary at `configs/glossary/*.yaml`. Answer templates in `i18n` for every answer type, so code renders the answer in the question's language. A language-match check after the answer. Details are in doc 14. |
| **Hard to extend** | The model writes free text in v1, and Qwen2.5 does not name Marathi among its languages (VERIFIED absence, https://qwenlm.github.io/blog/qwen2.5/: "over 29 languages, including Chinese, English, ..."). Relying on the model for Marathi is a risk. |
| **Already helps** | The Devanagari-safe normaliser, digit mapping, Marathi aliases and the i18n mechanism. |

### 2.4 Live feeds

| | |
|---|---|
| **Exists** | `agri/tools/open_meteo/core.py::request_url/fetch`: **archive** endpoint only (ERA5), which rejects dates later than about 6 days ago. `profiles/open_meteo_daily.py` turns the response into observations. `web_api_agent.locate_request` places the grid point on a district. `tools/fetcher/core.py::acquire/http_get` sets the User-Agent, keeps a per-host delay (`min_seconds_between_requests`), caps download size, does not retry on 403/406/429 and records the manifest. The CLI has `weather` and `imd`. |
| **Missing** | A forecast feed, any price feed, a cache with a time limit, a freshness stamp in answers, a fallback when a feed is down, feed health status, and a daily call budget. Forecasts are not facts and must not go into `observations`. |
| **Smallest change** | A new `agri/feeds/` package with a `Feed` interface and a `feed_cache` table. The Open-Meteo forecast adapter goes into a `forecasts` table. Price adapters write `observations` with new price variables at a new `market` location level. Answers show the data date and age. Details are in doc 12. |
| **Hard to extend** | `acquire` writes every response to `data/raw` and the manifest, which suits one-off downloads but not a feed polled several times a day. The cache needs its own path. |
| **Already helps** | Polite HTTP, the profile mechanism, and `open_meteo_daily` as a model for a JSON-to-row adapter. |

### 2.5 Stronger answer checking

| | |
|---|---|
| **Exists** | `query_agent.ungrounded_numbers(answer, evidence)` accepts numbers found in tool results with lakh, crore and thousand scaling, plus differences and percentages of pairs. It skips integers of 100 or less and years. The correction loop in `ask` retries up to `max_corrections`, then prefixes `[Unverified: ...]`. It also catches SQL in the answer and an empty last query. At ingestion, `core/observation.validate` checks that the value is in the quote and the quote is in the source unit. |
| **Missing** | Checks on names (district, crop, variety, product), dates and years, and seasons. A check that text answers are supported by a passage. A pesticide and dose guard. An explicit refusal policy: today an empty query pushes the model to retry, which nudges a correct "no data" toward an invented answer (08 §1). |
| **Smallest change** | A new `agri/checking/` package that runs after `ungrounded_numbers`. `ungrounded_numbers` is kept as it is and called from there. A `refuse()` path with templated messages. The dose guard reads the CIB&RC list (MH49). Details are in doc 13. |
| **Hard to extend** | `ungrounded_numbers` takes evidence as one flat list of strings, so it cannot tell which source supports which number. The v2 checker also keeps structured evidence (rows with obs_id, chunks with chunk_id). |
| **Already helps** | The check-then-correct loop pattern, trace steps of kind `validate`, and the ingestion grounding rules. |

### 2.6 Evaluation harness

| | |
|---|---|
| **Exists** | `eval/run_eval.py` writes metric rows (`HEADERS`, `metric()`), with M1 to M18 extraction metrics over `eval/cases/{document,tabular,web_api,spatial}_cases.json`, `provenance_sample`, `fault_injection`, `answer_states` and `query_accuracy` over `db/sample_queries.yaml` (4 lines, no real questions). `eval/scoring.py` and `eval/adapter_eval.py` also exist. `scripts/sample_queries.py --check` runs the samples. Tests fake the model with `monkeypatch.setattr(query_agent, "chat_model", ...)` (`tests/characterization/test_agents_and_cli.py`, `tests/conftest.py::FakeReply`). |
| **Missing** | The H1 and H2 harness items from doc 08. Metrics for citations, refusals, Marathi/English parity, retrieval hit rate and language match. Thresholds and a regression gate. A synthetic QA set that runs offline. |
| **Smallest change** | A new `eval/qa_eval.py` reading versioned `eval/cases/qa_*.json`, thresholds in `eval/gates.yaml`, and a CLI `run.py eval --gate`. It reuses `metric()` and the CSV format. Details are in doc 15. |
| **Already helps** | The fake-model pattern, the metric CSV format and the provenance sampler. |

### 2.7 Model plug-in today

`agri/llm/client.py::chat_model` always builds `ChatOllama` from `settings.llm.model` and `base_url`. The key
`llm.provider: ollama` exists in `settings.yaml`, but **no code reads it** (grep for `provider` in `agri/` finds no
use). So any Ollama model can already be swapped by config. A different runtime (for example an
OpenAI-compatible local server, or a hosted API) needs a small provider registry. The extractor already has
`extractor.backend: ollama | hf`. v2 adds `llm.provider: ollama | openai_compatible | none` and an `embeddings`
section with the same shape (doc 11 §5). `none` means extractive-only operation with no model.

## 3. Current architecture (v1)

```mermaid
flowchart LR
  subgraph Sources
    PDF[PDF / scans / images]
    XLS[Excel / CSV]
    API[Open-Meteo archive JSON]
    HTML[HTML pages]
  end
  PDF & XLS & API & HTML --> F[fetcher.acquire<br/>sha256, manifest]
  F --> SUP[orchestrator.supervisor.ingest<br/>route_rule / route_model]
  SUP --> DA[document_agent<br/>read_pages: pypdf → PyMuPDF → Tesseract]
  SUP --> TA[tabular_agent]
  SUP --> WA[web_api_agent]
  DA -->|profile or LLM extract| OBS
  TA --> OBS
  WA --> OBS
  OBS[proposed observations] --> SA[spatial_agent<br/>LocationResolver]
  SA --> VAL[core.observation.validate<br/>grounding, units, ranges]
  VAL --> DB[(SQLite<br/>observations, source_units,<br/>locations, runs, steps)]
  Q[question] --> QA[query_agent.ask<br/>LLM tool loop: get_schema, list_values,<br/>find_location, districts_near, run_sql,<br/>find_source_of_value, trace_provenance]
  DB --> QA
  QA --> CHK[ungrounded_numbers<br/>+ correction loop]
  CHK --> ANS[free-text answer<br/>written by the model]
  LLM{{Ollama qwen2.5:7b}} -.-> SUP
  LLM -.-> DA
  LLM -.-> QA
```

## 4. Target architecture (v2)

```mermaid
flowchart TB
  subgraph Sources
    S1[Statistics PDFs / Excel<br/>APY, land use, SHC, GSDA, PMFBY]
    S2[Advisory documents<br/>agromet, university, PoP, GRs]
    S3[Live feeds<br/>Open-Meteo forecast, mandi prices]
    S4[Reference<br/>LGD hierarchy, glossary, CIB&RC list]
  end
  S1 --> ING[supervisor.ingest — v1 path unchanged]
  S2 --> TXT[text_agent: read_pages + quality score<br/>→ chunker → tagger]
  S3 --> FEED[feeds: adapters → cache → freshness stamp]
  S4 --> REF[reference loaders + migrations]
  ING --> OBS[(observations<br/>+ freshness, estimate stage)]
  TXT --> CH[(doc_meta, chunks, chunk_tags,<br/>chunks_fts index)]
  FEED --> FC[(feed_cache, forecasts,<br/>price observations)]
  REF --> LOC[(locations: state › district › taluka › circle › village; market<br/>aliases with validity)]

  Q[question] --> LANG[language.detect_query<br/>mr / en / mixed / romanised mr / hi]
  LANG --> NORM[normalise + glossary<br/>crop, place, unit, season slots]
  NORM --> ROUTE{router — rules first}
  ROUTE -->|numeric lookup, slots complete| TPL[template SQL]
  ROUTE -->|numeric, slots incomplete| QAG[query_agent tool loop — v1]
  ROUTE -->|advice / scheme / pest| RET[retriever: FTS5 BM25<br/>+ optional embeddings]
  ROUTE -->|weather forecast / price today| LIVE[feed lookup]
  ROUTE -->|out of scope| REF2[refusal template]
  TPL & QAG --> EVID[structured evidence<br/>rows + quotes + obs_id]
  RET --> EVID2[passages + page + status + date]
  LIVE --> EVID3[feed values + data date + age]
  EVID & EVID2 & EVID3 --> COMPOSE[answer composer<br/>templates in question language;<br/>optional model summary]
  COMPOSE --> CHECK[checker v2: numbers, entities, dates,<br/>passage support, dose guard, language]
  CHECK -->|pass| OUT[answer + citations + freshness]
  CHECK -->|fail after retries| REF2
  REF2 --> OUT

  M{{model provider<br/>settings.llm: ollama / openai_compatible / none}}
  E{{embedding provider<br/>settings.embeddings: none / ollama / sentence_transformers}}
  M -.->|tool choice, SQL when no template| QAG
  M -.->|optional 1-2 sentence summary| COMPOSE
  M -.->|extraction fallback| ING
  E -.->|optional dense retrieval| RET
```

Where the model plugs in, and what happens without it:

| Plug-in point | Model role | Without a model (`llm.provider: none`) |
|---|---|---|
| Router | none in MVL (rules on glossary slots); model routing optional, as `route_model` is today | rules only |
| Numeric questions | SQL for questions the templates do not cover (v1 `ask`) | template lookups only; other questions refused with "cannot answer this form of question yet" |
| Text questions | optional summary of the cited passages, checked for support | quotes only |
| Ingestion | LLM extraction fallback (v1) | profiles only (`--no-llm` exists today) |
| Embeddings | optional dense retrieval | FTS5 only |

## 5. The weak-model strategy

- **Rules before the model.** Most farmers' numeric questions fill four slots (variable, crop, place, period).
  When the glossary fills all four, a parameterised SQL template answers without the model. The model is used
  only when slots are missing or the question has an unusual shape (comparisons, rankings, nearby places).
- **Short contexts.** The text path hands the model at most `k` passages (default 3) and asks for 1 to 2
  sentences. The numeric path keeps v1's `query_num_ctx`.
- **The answer is code-rendered.** Numbers, units, place names (in the question's language, from the alias
  table), dates and citations are filled into templates. A model summary, if enabled, is an extra line that must
  pass the support check (doc 13), or it is dropped.
- **Refusal is the default.** No evidence leads to the refusal template, not a retry loop that pushes the model
  toward an answer. This changes v1's empty-query feedback only in the v2 path; v1 `ask` keeps its loop.
- **A stronger model is optional** (doc 16, backlog): a larger local model if RAM allows, or a hosted API via
  `openai_compatible`. Neither is assumed.

## 6. Breadth-first minimum viable level (MVL) per layer

| Layer | MVL now (thin, end to end, CPU-only) | Depth later |
|---|---|---|
| Locations | state, 36 districts, all talukas with LGD codes and parent links, Marathi names, former names with validity dates; markets (APMC) as `market` with district parent; circle and village tables present, filled when data arrives | village-level coordinates, circle boundaries, polygons for point-in-polygon |
| Variables | existing 50 + price (modal/min/max, arrivals), soil (pH, EC, OC, N, P, K, sample share by class), groundwater (depth, fluctuation), insurance (insured area, farmers, claims); freshness and estimate stage on every number | cost of cultivation, wages, MSP history, livestock detail |
| Numeric answers | template lookups for (variable, crop, place, period) in all levels present; v1 tool loop for the rest | more templates (trend, rank, compare), learned routing |
| Text layer | OCR + quality flags, chunker for prose, lists and tables, rule-based tags, FTS5 with a Marathi-aware tokenizer, quote-first answers with page citations, status filter | embeddings (hybrid retrieval), reranker, table-cell QA, LLM tagging under review |
| Language | detect mr, hi, en, mixed and romanised Marathi; reply in the question's language via templates; glossary for the main crops, all district and taluka names, units and seasons | IndicLID / IndicXlit models, a larger glossary from KCC phrasing |
| Live feeds | Open-Meteo forecast for 36 district HQs (cached, stamped, with fallback); price feed through one approved source, or a manual CSV import if none is approved | more feeds (IMD bulletins parsed, eNAM), alerts |
| Checking | numbers (v1) + entities + dates + passage support + dose guard + language match + refusal policy | NLI-based support check, crop-label claims for pesticides |
| Evaluation | offline synthetic QA set gating every step; live run on doc 08 blocks once data exists; thresholds in doc 15 | larger gold set, automatic regression dashboards |
| Model | qwen2.5:7b via Ollama (config); `provider: none` works | stronger local model, hosted API (optional) |

## 7. Step 3: risks and honesty

| # | Risk | Why it matters | Mitigation |
|---|---|---|---|
| 1 | **Weak local model** | Qwen2.5 does not name Marathi (VERIFIED absence); a 7B model on a laptop CPU is slow (not measured) and makes tool-call and SQL errors | rules and templates before the model; quote-first; code-rendered answers; `provider: none` mode; refusal by default; measure latency in R3; stronger model as an optional upgrade with a stated trigger (below) |
| 2 | **OCR quality on real Marathi scans** | thresholds `min_confidence: 60` and `reject_below: 30` are placeholders (settings.yaml); text layers can be corrupted (06 F2, D-8); no real scan has been OCRed (Tesseract not installed) | page quality stored and shown; low-confidence chunks are never quoted as the only support; calibrate on MH72 scans (R12); prefer OCR over a corrupted text layer per D-8 |
| 3 | **Thin data** | most P1 data needs requests (doc 07); the database is empty today | every layer built and tested on synthetic, team-created fixtures first; refusals are correct behaviour when data is missing; data-dependent work is placed last in doc 16 |
| 4 | **Stale or superseded documents** | advice and schemes change; advance estimates are revised (06 F5) | `status` and validity dates on every document, estimate stage on every number; superseded passages are excluded by default; age shown in every answer; unknown dates labelled |
| 5 | **Scope creep** | six capabilities at once on a student timeline | MVL table above; each roadmap step has a gate; the depth backlog is explicit; nothing new starts until the previous gate passes |
| 6 | **Unsafe advice** | a wrong pesticide dose can harm people, crops and the environment | dose guard: no dose unless quoted verbatim from a current approved source and the product is on the registered list and not banned; otherwise refuse and refer to a KVK or agriculture officer |
| 7 | **Licences** | Open-Meteo free tier is non-commercial only (VERIFIED, terms); some models have non-commercial licences (Sarvam-1, VERIFIED card) | licence recorded per source and per model; the project stays academic and non-commercial; anything else is a user decision (V-10) |
| 8 | **Evaluation bias** | the team writes both the system and the test set | gold written from source tables by a separate reviewer (doc 08 §4); 20% double annotation; KCC phrasing as the question source |

**What "fairly accurate" can mean here.** For questions inside the scope of the stored data and documents, the
system gives the right number or passage, names the source, page and date, answers in the question's language,
and refuses when the data is not there. Doc 15 sets this as measurable targets: numeric exact match on answerable
lookups, citation correctness, refusal correctness and zero unsafe doses.

**What it cannot mean.** It does not mean good agronomic advice beyond what the cited documents say. It does not
mean weather or price forecasts that are right; the system only repeats the feed with its age. It does not mean
reasoning across many sources, causal explanations, or answers about places and crops with no data. It does not
mean anything measured before real data and gold answers exist: every number in doc 15 is a target, not a result.

**When I would recommend a stronger model.** Once real data is loaded and the live eval runs, if any of these
holds on the doc 08 set: (a) more than 20% of numeric questions outside the templates fail because of tool or SQL
errors, not missing data; (b) the optional summary fails the support check on more than 30% of text answers; or
(c) answers are too slow to be usable (median above 60 s on the target laptop). These are proposed triggers,
recorded as V-11. The first option would be a larger local model that fits in RAM. The second would be a hosted
API through `openai_compatible`, which would need a licence, privacy and cost decision.
