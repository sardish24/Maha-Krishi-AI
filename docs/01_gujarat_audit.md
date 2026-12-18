# Phase 1: Audit of the Gujarat reference project

Reference: `../reference/AI-Agriculture-Gujarat/` at commit `fdde3e7` (read-only; `git status` clean after the audit).
Method: every Python module, config, schema, test, eval and training script was read in full; a scripted,
case-insensitive scan (`docs/audit/coupling_scan.py`) produced the coupling inventory; the reference test suite
was run on a scratch copy (not in the reference folder).

## 0. Summary

- **What it is.** A multi-agent *ingestion and question-answering* system, not a predictive model. A supervisor routes
  each input file (PDF, HTML, Excel, CSV, JSON) to a document, tabular or web/API agent; verified **profiles**
  (fixed parsers) or an **LLM extractor** propose observations; a spatial agent links places to LGD districts;
  fixed-code validation (units, ranges, periods, grounding) decides what is stored in SQLite; a query agent
  (LLM tool calling over read-only SQL) answers questions with provenance.
- **Stack.** Python (3.12 pinned; 42/42 tests pass on 3.13.2), SQLite, LangChain + Ollama (`qwen2.5:7b`), Hugging Face
  `Qwen/Qwen2.5-1.5B-Instruct` + a LoRA adapter, pypdf/PyMuPDF/openpyxl/BeautifulSoup, optional Tesseract.
  CLI only (`run.py`), no web UI, no embeddings or vector store, no language identification.
- **OCR was never exercised.** No test touches OCR, Tesseract is optional, OCR runs only when a page's text layer has
  fewer than 20 characters, and no recorded run in `eval/results/` used it. For Maharashtra this path is effectively new code.
- **Coupling.** 12,887 scan hits in 177 files. In code and config the coupling is concentrated in: `db/schema.sql`
  (Gujarat lat/long CHECK bounds, `name_gu`), `agri/storage/db.py` (state row, file names, LGD code 24),
  `configs/*.yaml`, four LLM prompts, `spatial_agent.REGIONS`, `open_meteo` bounding box, the OCR language default
  `guj+eng`, and source ids `GJxx` hard-coded across CLI, prompts, eval and tests.
- **Tiering.** Tier A is the engine (core, storage engine, orchestrator, agents' generic logic, tools, CLI, eval scoring).
  Tier B is values: configs, prompts, keyword lists, schema bounds. Tier C is the seven `gjXX` profiles, the corpus,
  the eval cases/gold, the LoRA training data and adapter, and most tests.

---

## 1. Architecture

### 1.1 Entry points

| Entry point | What it does |
|---|---|
| `run.py` -> `agri/cli.py:main` | argparse CLI: `ingest`, `weather`, `imd`, `build`, `ask`, `query`, `trace`, `sources`, `status`, `backup`, `export`, `restore`, `check-licenses` |
| `agri/orchestrator/supervisor.py:ingest` | one input through the whole pipeline (called by CLI, tests, eval) |
| `agri/agents/query_agent.py:ask` | natural-language question -> LLM tool-calling loop over SQL |
| `eval/run_eval.py`, `eval/adapter_eval.py`, `eval/build_cases.py` | evaluation (metrics M1-M18, base vs adapter, held-out cases) |
| `training/train_lora.py` | LoRA fine-tuning of the extractor |
| `scripts/*.py` | figures, sample-query check, indicator gold labels, PDF tool comparison, Windows setup |
| `.github/workflows/tests.yml` | CI: install, `run.py restore`, `pytest`, `scripts/sample_queries.py --check` |

### 1.2 Module map

```
agri/
  config.py                settings.yaml + .env + registries (sources, variables, districts); AGRI_SANDBOX path redirect
  core/text.py             clean (NFC, Indic digits -> ASCII), compact, missing tokens, parse_number, number_tokens
  core/units.py            unit table, aliases (English + Gujarati), to_canonical
  core/periods.py          period text -> start/end dates (agri year, season, fiscal, day, month, range)
  core/observation.py      Observation dataclass + validate() (vocabulary, units, ranges, periods, grounding)
  llm/client.py            Ollama availability check + ChatOllama factory
  llm/prompts.py           extraction prompt shared by live extraction, training and eval
  storage/db.py            SQLite connect (haversine_km SQL function), schema init, seeding, runs/steps, inserts, fact_key
  orchestrator/supervisor.py  identify source -> fetch -> route -> agent -> spatial -> validate -> persist
  orchestrator/trace.py    step trace to DB + JSONL; automation_log.csv
  agents/base.py           AgentContext, AgentResult, ExtractionAgent (profile first, then fallback)
  agents/document_agent.py PDF/HTML: read pages (pypdf -> PyMuPDF -> Tesseract), chunk, rank, LLM extract
  agents/tabular_agent.py  xlsx/csv: read table, LLM column mapping, apply mapping
  agents/web_api_agent.py  JSON API / IMD PDF profiles; hands plain web documents to the document agent
  agents/spatial_agent.py  location text -> location_id (alias, stripped alias, fuzzy, region -> state)
  agents/query_agent.py    LLM tools: get_schema, list_values, find_location, districts_near, run_sql,
                           find_source_of_value, trace_provenance; grounding check of answer numbers
  tools/fetcher            acquire file/URL, polite HTTP (UA, rate limit, size cap), media type sniffing, manifest
  tools/pdf_extractor      per-page text with OCR fallback, word-position rows
  tools/llm_extractor      ollama or HF(+LoRA) generation, JSON parsing, value/unit split
  tools/location_resolver  alias/fuzzy resolver, nearby districts
  tools/open_meteo         Open-Meteo archive request URL + fetch
  tools/static_scraper, dynamic_scraper, smart_scraper   TA-template scrapers (unused, see §6)
  profiles/                registry + district_tables engine + 7 source profiles (gj01, gj06-gj10, gj13)
configs/                   settings, sources, variables, districts, crops, table_specs
db/                        schema.sql, dictionary.md, sample_queries.yaml (+results), dump/agriculture.sql.gz
data/                      raw corpus per source, manifest.csv, reference (LGD JSON, district TopoJSON)
input/                     source inventory CSV, team coordinate list (GJ14)
eval/, training/, scripts/, tests/, docs/, deliverables/, phase1/
```

### 1.3 Data flow

```mermaid
flowchart TD
    IN["input: local file / URL / API request<br/>(cli ingest, weather, imd, build)"] --> ID["identify_source<br/>--source-id, URL match, data/raw/&lt;ID&gt;/ folder"]
    ID --> FETCH["fetcher.acquire<br/>polite HTTP, SHA-256, media type, manifest.csv"]
    FETCH --> FP{"profile fingerprint?<br/>profiles.matching"}
    FP -->|"none and no id"| EXT["source = EXT"]
    FP --> ROUTE{"route: rule (profile/media type)<br/>or LLM hand-off tools"}
    EXT --> ROUTE
    ROUTE --> DOC["document_agent<br/>pdf, html"]
    ROUTE --> TAB["tabular_agent<br/>xlsx, csv"]
    ROUTE --> WEB["web_api_agent<br/>json, IMD pdf"]
    WEB -->|"plain web document"| DOC
    DOC --> PROF["verified profile<br/>gj06, gj07, gj08, gj10 (district_tables + table_specs.yaml)"]
    TAB --> PROF2["profile gj01 (DAG workbook)"]
    WEB --> PROF3["profiles gj09 (IMD PDF), gj13 (Open-Meteo JSON)"]
    DOC -->|"no profile"| READ["pdf_extractor.read_pages<br/>pypdf -> PyMuPDF -> Tesseract guj+eng<br/>(OCR only if text &lt; 20 chars)"]
    READ --> CHUNK["chunk_units (800 chars) + score_unit<br/>(numbers + EN/GU keywords), top 12"]
    CHUNK --> LLMX["llm_extractor<br/>Qwen2.5-1.5B + LoRA (hf) or qwen2.5:7b (Ollama)"]
    TAB -->|"no profile"| MAP["LLM column mapping (qwen2.5:7b) -> apply_mapping"]
    PROF --> OBS["proposed Observations + source units"]
    PROF2 --> OBS
    PROF3 --> OBS
    LLMX --> OBS
    MAP --> OBS
    OBS --> SPA["spatial_agent: alias / stripped / fuzzy (0.88) / region -> state 'GJ'"]
    SPA --> VAL["validate(): vocabulary, unit dimension, range, period, grounding<br/>LLM proposals: unit written in document, crop in crops.yaml"]
    VAL --> DB[("SQLite: documents, source_units, observations,<br/>runs, steps, locations, aliases, view facts")]
    Q["question"] --> QA["query_agent: LLM tool calling<br/>read-only SQL, provenance, answer-number grounding check"] --> DB
    ID -.-> TR["trace: steps table + logs/&lt;run&gt;.jsonl + automation_log.csv"]
    VAL -.-> TR
```

There is no feature-engineering, embedding or predictive-model stage. "Model" means (a) LLM extraction of numbers
from text and (b) LLM tool calling for questions. Everything stored passes deterministic validation.

## 2. Stack

| Item | Value |
|---|---|
| Language | Python only (plus SQL, one PowerShell setup script, one GitHub Actions workflow) |
| Python | 3.12 pinned in README/CI/setup script; full suite passes on 3.13.2 (`42 passed in 14.18s`) |
| Storage | SQLite file `db/agriculture.sqlite`, schema `db/schema.sql`, gzipped SQL dump in Git (107,213 observations) |
| Interface | CLI (argparse). No web/API server, no GUI, no i18n |
| Agent LLM | Ollama `qwen2.5:7b`, temperature 0, `num_ctx` 4096 (query agent 12288), via `langchain-ollama` |
| Extractor | `Qwen/Qwen2.5-1.5B-Instruct` + LoRA adapter (rank 16, all linear layers), weights on Hugging Face `varprabh/qwen2.5-1.5b-gujarat-agri-lora`, loaded automatically if `adapters/...` is absent. Default backend `hf` |
| Model files in Git | none (adapter ignored by `.gitignore`; `training/results/train_summary.json` only) |
| Embeddings / vector store / retrieval model | none. "Retrieval" = keyword-and-number page ranking (`score_unit`) and SQL |
| Language identification | none. OCR language is one global setting `ocr.languages: guj+eng` |
| Tests | pytest 8.3.4, 42 tests, offline, no LLM; all except a few unit tests need the real Gujarat corpus |
| Lint / type check | none configured (no ruff, mypy, flake8 config, no pre-commit) |

### 2.1 Dependencies (pinned)

| File | Packages |
|---|---|
| `requirements.txt` | requests==2.32.3, beautifulsoup4==4.12.3, pypdf==5.1.0, PyMuPDF==1.24.14, openpyxl==3.1.5, PyYAML==6.0.3, langchain-core==0.3.29, langchain-ollama==0.2.2, pytest==8.3.4 |
| `requirements-optional.txt` | pytesseract==0.3.13, pillow==11.0.0, playwright==1.49.1 (Tesseract binary + `guj` traineddata installed separately) |
| `requirements-lora.txt` | transformers==5.24.0, peft==0.22.0, accelerate==1.16.0, bitsandbytes==0.50.2, datasets==5.2.0; torch==2.6.0 cu124 installed by hand |
| Undeclared | `matplotlib` (imported by `scripts/make_figures.py`), `torch` (top-level import in `eval/adapter_eval.py`) |

### 2.2 External services

| Service | Used by | Notes |
|---|---|---|
| Ollama at `http://localhost:11434` | `llm/client.py` | agent model; availability probed with `/api/tags` before every chat model creation |
| Hugging Face Hub | `llm_extractor.adapter_location`, `_hf_model` | base model + adapter download |
| Open-Meteo archive API `archive-api.open-meteo.com/v1/archive` | `tools/open_meteo`, `run.py weather` | ERA5 daily, CC BY 4.0 |
| IMD Ahmedabad daily rainfall PDF | `run.py imd` (`sources.yaml` GJ09 `data_url`) | daily download |
| LGD web service (stateCode=24) | reference only; JSON snapshot committed | not called at runtime |
| data.gov.in | none yet (GJ02/GJ03 pending); `DATA_GOV_IN_API_KEY` read but unused | |
| Source portals (DAG, JAU, NAU, ICRISAT, DES) | `fetcher.acquire` when a URL is ingested | UA `Team9-Gujarat-AgriAgent/1.0`, 1 req/s/host, 30 MB cap, no retry on 403/406/429 |

### 2.3 How to run (reference, as documented and verified)

```
py -3.12 -m venv .venv                       # 3.13 also works
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe run.py restore      # database from db/dump/agriculture.sql.gz
.venv\Scripts\python.exe -m pytest -q        # 42 passed (offline)
.venv\Scripts\python.exe scripts\sample_queries.py --check
.venv\Scripts\python.exe run.py ingest <file> [--source-id GJxx] [--no-llm]
.venv\Scripts\python.exe run.py ask "<question>"   # needs Ollama + qwen2.5:7b
```

## 3. Gujarat coupling inventory

**Full machine-generated list:** `docs/audit/coupling_hits_all.tsv` (file, line, pattern, category, match, excerpt;
12,887 rows). **Code/config lines only, de-duplicated per line:** `docs/audit/coupling_hits_code.txt` (461 lines).
Patterns (case-insensitive): `gujarat|gujarati`, `guj`, `gu`/`name_gu`, `GJ`/`GJnn`, Gujarati script U+0A80-0AFF,
Devanagari U+0900-097F, all 34 district names + aliases + LGD spellings, 270 GJ14 town names, region/zone names,
institutions (DAG, DES, JAU, NAU, ICRISAT, IMD Ahmedabad), every crop name and synonym in `configs/crops.yaml`,
lat/long bounds, LGD state code 24, boundary file names, URLs, Indian units/currency (lakh, crore, quintal, `'00 ha`,
₹/Rs/INR), seasons, `Asia/Kolkata`, team/course strings. Binary files (PDF, XLSX, XLS, DOCX, PPTX, PNG, GIF, GZ) were not
text-scanned: they are Gujarat data or deliverables and are replaced wholesale.
Known false positives: crop `Math` matches `math.` in `agri/storage/db.py:7,27-30`; `mm`-style unit words are not hits.

Categories: **L** language, **G** geography, **A** agri-domain, **S** data source, **U** UI text / credits, **M** model/prompt.

### 3.1 Code (`agri/`, `run.py`)

| file:line | What | Cat |
|---|---|---|
| `agri/__init__.py:1` | package docstring "Gujarat agricultural ..." | U |
| `agri/config.py:84-86` | `districts()` loads `configs/districts.yaml` (Gujarat LGD codes) | G |
| `agri/core/text.py:11-12,16,24` | `_DIGITS` maps Gujarati and Devanagari digits to ASCII; comments name Gujarati | L |
| `agri/core/units.py:57-64` | Gujarati unit words (લાખ મેટ્રિક ટન, હજાર ટન, હેક્ટર, ટન, કિ.ગ્રા./હેક્ટર, મિ.મી. incl. OCR-garbled variants) | L, A |
| `agri/core/units.py:12-56` | Indian units: `'00 ha`, `"00" MT`, quintal, lakh, `'000 MT` (shared by all Indian states; keep) | A |
| `agri/core/periods.py:3-9,20,73-85` | Kharif 1 Jul-31 Oct, Rabi 1 Nov-31 Mar, Summer 1 Apr-30 Jun, agri year 1 Jul-30 Jun (national MoA convention, to VERIFY for Maharashtra) | A |
| `agri/core/observation.py:33-41` | crop vocabulary from `configs/crops.yaml` | A |
| `agri/llm/prompts.py:12` | `EXTRACTION_SYSTEM` "agricultural statistics for Gujarat (India)" | M |
| `agri/llm/prompts.py:19` | unit examples `'00 ha` | M, A |
| `agri/agents/document_agent.py:1,4,6` | docstring: Gujarati documents, `guj+eng` OCR | L |
| `agri/agents/document_agent.py:22-24` | `KEYWORDS` English + 11 Gujarati keywords for page ranking | L, A |
| `agri/agents/tabular_agent.py:26` | `MAPPING_PROMPT` "table from Gujarat (India)"; unit examples | M |
| `agri/agents/spatial_agent.py:1-8,17-18` | `REGIONS` = saurashtra, kutch, kachchh, north/south/central/middle gujarat, gujarat -> state | G |
| `agri/agents/spatial_agent.py:43,48,51` | state id `"GJ"`, message "not in the Gujarat reference", `"gujarat"` literal | G, U |
| `agri/agents/query_agent.py:25-62` | `SYSTEM` prompt: "Gujarat agriculture", regions (Saurashtra, Kutch, North/Central/South Gujarat), source ids GJ01/06/07/09/10/13, crop names (Bajra, Total Wheat, Total Cotton (Lint), Groundnut, Total Rice), example SQL | M, G, S, A |
| `agri/agents/query_agent.py:65,83` | `SCALES` lakh/crore number check (India-wide; keep) | A |
| `agri/agents/query_agent.py:183` | tool docstring "any spelling, Gujarati, town" | M, L |
| `agri/agents/query_agent.py:236` | tool docstring variable list | M |
| `agri/agents/web_api_agent.py:11,19,25,29-30` | imports `gj13_open_meteo`; GJ14 wording | S |
| `agri/orchestrator/supervisor.py:45-46` | host `open-meteo.com` -> `"GJ13"` | S |
| `agri/orchestrator/supervisor.py:73` | routing tool docstring "Gujarati documents" | M, L |
| `agri/storage/db.py:75` | reads `lgd_gujarat_districts.json` | G, S |
| `agri/storage/db.py:79,107,109` | column `name_gu`; `meta["gu"]` | L |
| `agri/storage/db.py:83-85` | state row `("GJ","Gujarat","state",None,24,"ગુજરાત",...)`; aliases Gujarat / Gujarat State / ગુજરાત | G, L |
| `agri/storage/db.py:88` | reads `input/Gujarat_Location_Coordinates.csv` (GJ14) | G, S |
| `agri/storage/db.py:102-104` | HQ fallback because Gandhinagar is labelled "State Capital" | G |
| `agri/tools/pdf_extractor/core.py:21,57` | default `languages="guj+eng"` | L |
| `agri/tools/open_meteo/core.py:1,26-27` | bbox `20<=lat<=25, 68<=lon<=75`, "Coordinates are outside Gujarat" | G |
| `agri/tools/open_meteo/core.py:39` | source id `"GJ13"` | S |
| `agri/tools/smart_scraper/core.py:17-27` | agri keyword set (kharif, rabi; generic) | A |
| `agri/cli.py:75,85-87,105,281,287,298,304` | ids GJ09/GJ13/GJ14 in commands and build order; `imd_daily_rainfall_` file name; description "Gujarat agriculture ..." | S, U |
| `agri/profiles/__init__.py:8-12` | registry of `gj01..gj13` modules | S |
| `agri/profiles/district_tables.py:132-133` | state-total row names `gujaratstate`, `gujarat` -> location "Gujarat" | G |
| `agri/profiles/gj01_dag_apy.py` (whole file; `:46,142,151,162`) | fingerprint requires "gujarat" in the header; state row names; location "Gujarat"; cotton bales rule | S, G, A |
| `agri/profiles/gj06_jau_varieties.py` (whole; `:39,48-77`) | "junagadh agricultural university" fingerprint, Groundnut-only rows, "Recommended area outside Gujarat" | S, G, A |
| `agri/profiles/gj07_nau_varieties.py` (whole; `:25-29`) | `CURATED` NAU entries with South Gujarat / Gujarat locations | S, G, A |
| `agri/profiles/gj08_icrisat_crop_map.py` | ICRISAT Gujarat rabi report; data-origin qualifier | S |
| `agri/profiles/gj09_imd_rainfall.py:1,11,29-31` | IMD Ahmedabad layout; `SUBDIVISIONS` gujaratregion, saurashtrakutch; `VALUE_X=330`, code x<110 (layout coordinates) | S, G |
| `agri/profiles/gj10_district_profile.py` | DES "Districtwise Profile of Gujarat State, 2019" | S |
| `agri/profiles/gj13_open_meteo.py` | `SOURCE_ID="GJ13"` only (parser is state-independent) | S |

### 3.2 Configuration, schema, packaging

| file:line | What | Cat |
|---|---|---|
| `configs/districts.yaml` (all 40 lines) | 34 LGD codes, English name, `gu` Gujarati name, `region` (5 Gujarat zones), `imd_subdivision`, aliases | G, L |
| `configs/crops.yaml` (all) | 44 canonical crops with English, DAG and Gujarati synonyms | A, L |
| `configs/sources.yaml` (all) | 14 inventory sources + LGD + EXT: names, URLs, licences, notes | S |
| `configs/table_specs.yaml` (all) | GJ10/GJ08 table titles, fingerprints ("DISTRICTWISE PROFILE OF GUJARAT STATE, 2019"), columns, periods, crops | S, A |
| `configs/variables.yaml:9-14` | groundnut-specific variable descriptions (pod/kernel yield) | A |
| `configs/settings.yaml:31` | `adapter_repo: varprabh/qwen2.5-1.5b-gujarat-agri-lora` | M |
| `configs/settings.yaml:37` | `ocr.languages: guj+eng` | L |
| `configs/settings.yaml:40` | `user_agent: "Team9-Gujarat-AgriAgent/1.0 (academic research; BITS Pilani CS F407)"` | U |
| `configs/settings.yaml:48` | `timezone: Asia/Kolkata` (same for Maharashtra; keep) | G |
| `db/schema.sql:1,29,31` | comments "Gujarat", location id `'GJ'` | U, G |
| `db/schema.sql:36` | column `name_gu` | L |
| `db/schema.sql:39-40` | `CHECK latitude BETWEEN 20 AND 25`, `longitude BETWEEN 68 AND 75` (Gujarat bbox; would reject Maharashtra rows) | G |
| `db/sample_queries.yaml` (all 10) | questions, required answers and SQL on Gujarat districts, crops, regions, source ids | S, G, A |
| `db/dictionary.md`, `db/sample_query_results.json`, `db/dump/agriculture.sql.gz` | Gujarat data and its description | S |
| `.env.example:11` | GJ02/GJ03 comment | S |
| `.gitignore:45-46` | `data/raw/GJ12/` | S |
| `requirements-optional.txt:1-2` | "Gujarati PDFs", `guj` language data | L |
| `scripts/setup_windows.ps1` | `py -3.12` | - |
| `.github/workflows/tests.yml` | restores the Gujarat dump, checks Gujarat sample results | S |

### 3.3 Eval, training, scripts, tests

| file:line | What | Cat |
|---|---|---|
| `eval/build_cases.py:39-43,73-78,132-135,140` | hard-coded Gujarat crops/districts, IMD district names, spatial cases with LGD codes, Gujarati name, `lgd_gujarat_districts.json` | G, A, S |
| `eval/run_eval.py:48-61,186-204,313` | profile names, GJ01/09/10/13 expected tools, GJ07/GJ10 fixture files, `"GJ"` state | S |
| `eval/cases/*.json`, `eval/gold/*.json`, `eval/results/**` | Gujarat references, predictions and traces (data) | S, G, A |
| `training/split.yaml` | held-out Gujarat district slugs | G |
| `training/examples.py:41-99` | GJ10/GJ13/GJ06/GJ07 files, `{"anand": "aanand"}` slug fix | S, G |
| `training/train_lora.py` | generic except it trains on the Gujarat examples | M |
| `scripts/make_figures.py:3,29-37,56,121-252` | `boundaries/gujarat.json`, region colours, titles, Calibri font, Gujarat SQL | G, U, A |
| `scripts/make_indicator_labels.py:26-53,80` | DES indicator names -> variables, district slug fixes, GJ10 path | S, G |
| `scripts/compare_pdf_tools.py:26-34` | GJ10/GJ09 files, district names | S, G |
| `tests/conftest.py:14-26,46` | corpus file paths GJ01/06/07/09/10/13 | S |
| `tests/test_core.py:39-45` | Gujarati digit test (`૧૨૩`), `Ahmedabad` compaction | L, G |
| `tests/test_pipeline.py`, `tests/test_profiles.py`, `tests/test_regressions.py` | counts and values from Gujarat files, LGD 672 Aravalli, GJ12 Gujarati strings | S, G, L |

### 3.4 Data and documents (counts only; replaced wholesale)

| Path | Hits | Content |
|---|---|---|
| `data/raw/**` (text files: HTML, JSON) | 2,537 | GJ07 HTML, 66 Open-Meteo JSON named by Gujarat district; PDFs/XLSX not scanned |
| `data/manifest.csv` | 540 | 116 rows: URLs, hashes, licence per file |
| `data/reference/**` | 148 | `lgd_gujarat_districts.json` (34 districts, state code 24), `boundaries/gujarat.json` (TopoJSON, 33 districts, Datameet) |
| `input/*.csv` | 694 | GJ14 coordinates (283 towns/HQs), Phase 1 source inventory |
| `eval/cases`, `eval/gold`, `eval/results`, `training/results` | 6,983 | see 3.3 |
| `README.md`, `docs/**/*.md`, `CONTRIBUTIONS.md` | ~200 | prose, credits, figures captions |
| `deliverables/`, `phase1/`, `docs/figures/` | binary | team report, poster, slides, manual (Team 9), figures |

## 4. Data source registry (the 14 inventory sources)

All profiles produce the same schema: `Observation(source_id, variable, value_raw, unit_raw, locator, quote, crop,
variety, location_raw, period_raw, period_kind, page, unit_locator, method, qualifiers)` -> table `observations`
(after validation adds `value`, `unit`, `period_*`, `location_id`), plus `source_units` (text kept for trace-back) and
`documents` (SHA-256).

| ID | Source | Format in repo | Access / ingest | Agent | Adapter | Produces | Status |
|---|---|---|---|---|---|---|---|
| GJ01 | DAG Gujarat area/production/yield | 6 `.xlsx` + 1 legacy `.xls` (unsupported) | download; `run.py ingest`/`build` | tabular | `gj01_dag_apy_workbook` (layout-driven: year header + metric row, units line, SUMMARY + district blocks) | `area` (100 ha), `production` (100 t), `yield` (kg/ha) by crop, season, state/district, agri year; cotton production rejected (bales) | done |
| GJ02 | data.gov.in grain APY | none (HTTP 403) | would be CSV via API key | tabular | none -> LLM column mapping | (would be area/production/yield) | pending |
| GJ03 | data.gov.in oilseed APY | none | as GJ02 | tabular | none -> LLM column mapping | as GJ02 | pending |
| GJ04 | Agmarknet prices | none | JS portal | web_api | none | none (no price variable exists) | pending |
| GJ05 | CEDA mirror of Agmarknet | none | - | web_api | none | none | superseded |
| GJ06 | JAU varieties report 2004-05 to 2016-17 | 1 PDF (text layer) | download | document | `gj06_jau_variety_table` (groundnut rows, pypdf layout mode); other rows -> LLM | `pod_yield`, `kernel_yield`, `oil_yield` (kg/ha) per variety, period missing | partial |
| GJ07 | NAU varieties page | 1 HTML | download | document | `gj07_nau_variety_table` (4 curated entries) ; other rows -> LLM | `fruit_yield`, `seed_yield`, `grain_yield` | partial |
| GJ08 | ICRISAT rabi crop map 2019-20 | 1 PDF (manual download) | manual | document | `gj08_icrisat_district_tables` -> `district_tables` + `table_specs.yaml` (tables 3, 4) | rabi `area` (irrigated/rainfed per crop), `fallow_land` by district | partial |
| GJ09 | IMD Ahmedabad daily district rainfall | 2 PDFs | daily download `run.py imd` | web_api | `gj09_imd_specified_period_rainfall` (PyMuPDF word rows, x-position columns) | `rainfall`, `rainfall_normal` (mm), `rainfall_departure` (%) per district/day | done |
| GJ10 | DES district profile 2019 + 33 district indicator sheets 2024-25 | 34 PDFs | download | document | profile 2019: `gj10_district_tables` (tables 6-10 via `table_specs.yaml`); indicator sheets: **no profile -> LLM extractor** (gold labels from `scripts/make_indicator_labels.py`) | land use, rainfall, micro irrigation, cold storage, markets; indicators (irrigation, fertilizer, milk, dams, livestock, production of foodgrains etc.) | done |
| GJ11 | Scribd coordinates | none | - | spatial | none | - | superseded (restricted) |
| GJ12 | Gujarati journal article | none in Git (restricted; manifest row `restricted-local`) | manual | document | none -> read pages (text layer; OCR only if near-empty) -> LLM | production values in Gujarati units | pending; **the only Gujarati source** |
| GJ13 | Open-Meteo ERA5 archive | 66 JSON (33 HQs x monsoon 2023, 2024) | API `run.py weather` | web_api | `gj13_open_meteo_daily` | `rainfall`, `temperature_max/min`, `wind_speed_max`, `solar_radiation`, `et0` per HQ/day | done |
| GJ14 | Team coordinate list | `input/Gujarat_Location_Coordinates.csv` | committed CSV | spatial | not ingested; read by `db._seed_locations` | `locations` (283 towns, district HQ points), `location_aliases` | done |

Reference data outside the 14: `LGD` (district codes JSON, seeded), `EXT` (unregistered input), district TopoJSON (figures only).

## 5. Component tiering

| Module / function group | Tier | Why |
|---|---|---|
| `agri/config.py` (settings, .env, path sandbox, registries loader) | A | generic loader; values come from configs |
| `agri/core/text.py` | A | normalization, number parsing; digit map already covers Devanagari |
| `agri/core/periods.py` | A | generic parser; season dates are a convention to VERIFY (Tier B value inside A code) |
| `agri/core/units.py` | A (table) + B (`ALIASES` Gujarati words) | conversion logic generic; Marathi unit words needed |
| `agri/core/observation.py` | A | validation/grounding |
| `agri/llm/client.py` | A | model-serving glue |
| `agri/llm/prompts.py` | B | state name in prompt |
| `agri/storage/db.py` connect, init, runs/steps, documents, inserts, `fact_key`, `haversine_km` | A | generic |
| `agri/storage/db.py` `_seed_locations` | B | state row, file names, LGD code, local-language column |
| `db/schema.sql` | A structure + B values | lat/long CHECK bounds, `name_gu` |
| `agri/orchestrator/supervisor.py`, `trace.py` | A (`identify_source` host->GJ13 and routing docstring: B) | |
| `agri/agents/base.py`, `web_api_agent.py` | A | |
| `agri/agents/document_agent.py` | A (`chunk_units`, `document_context`, `score_unit`, `html_units`, fallback) + B (`KEYWORDS`) | |
| `agri/agents/tabular_agent.py` | A (`read_table`, `_letter_index`, `_preview`, `apply_mapping`) + B (`MAPPING_PROMPT`) | |
| `agri/agents/spatial_agent.py` | A (resolution flow) + B (`REGIONS`, state id, messages) | |
| `agri/agents/query_agent.py` | A (tools, `run_sql` guard, `diagnose_empty`, `ungrounded_numbers`, provenance, `ask` loop) + B (`SYSTEM` prompt) | |
| `agri/tools/fetcher` | A | |
| `agri/tools/pdf_extractor` (OCR wrapper, page rows) | A (default `guj+eng`: B) | the OCR path to harden |
| `agri/tools/llm_extractor` | A (B: adapter repo name in settings) | |
| `agri/tools/location_resolver` | A | |
| `agri/tools/open_meteo` | A + B (bounding box, source id) | |
| `agri/tools/static_scraper`, `dynamic_scraper`, `smart_scraper` | A | unused (see §6) |
| `agri/cli.py`, `run.py` | A + B (source ids, description) | |
| `agri/profiles/__init__.py` (registry), `district_tables.py` (engine) | A (+ B: state-total names) | generic table engine driven by `table_specs.yaml` |
| `agri/profiles/gj13_open_meteo.py` | B | parser is state-independent; only source id; testable with synthetic JSON |
| `agri/profiles/gj01, gj06, gj07, gj08, gj09, gj10` | C | layouts and fingerprints of specific Gujarat documents |
| `configs/settings.yaml`, `variables.yaml` | B (mostly generic) | OCR languages, UA, adapter repo |
| `configs/districts.yaml`, `crops.yaml` | B | Maharashtra values needed (VERIFY) |
| `configs/sources.yaml`, `table_specs.yaml` | C | depend on the real Maharashtra sources |
| `data/**`, `input/**`, `db/dump`, `db/sample_queries.yaml` (+results), `db/dictionary.md` | C | |
| `eval/scoring.py` | A | |
| `eval/run_eval.py` | A (harness, metrics, trace-back, fault injection) + C (case constants, expected tools) | |
| `eval/build_cases.py`, `eval/cases`, `eval/gold`, `eval/results` | C | |
| `eval/adapter_eval.py` | C (GPU + held-out data); generic harness | |
| `training/examples.py`, `split.yaml`, `train_lora.py`, adapter | C | training on real data |
| `scripts/sample_queries.py`, `setup_windows.ps1` | A | |
| `scripts/make_figures.py` | B/C | boundaries, font, Gujarat SQL |
| `scripts/make_indicator_labels.py`, `compare_pdf_tools.py` | C | |
| `tests/test_core.py`; regression tests `fact_key`, `field_match_rule`, `value_unit_split`, `ungrounded_numbers`, `model_proposals_need_written_units` | A | no corpus needed |
| `tests/test_pipeline.py`, `test_profiles.py`, rest of `test_regressions.py`, `conftest.built_db` | C | need the Gujarat corpus |
| `.github/workflows/tests.yml` | A + C (restores dump) | |
| `README.md`, `docs/**`, `CONTRIBUTIONS.md`, `deliverables/`, `phase1/` | B/C | prose; credits kept |

Tier A is the Phase 5 refinement scope: ~2,100 lines across `agri/` (minus the six Gujarat profiles), `eval/scoring.py`,
the generic parts of `eval/run_eval.py`, `scripts/sample_queries.py`, `run.py`.

## 6. Broken, half-finished or duplicated in the reference (reported, not fixed)

Severity is a first estimate for the Phase 5 ledger.

| # | Where | Finding | Sev. |
|---|---|---|---|
| F1 | `db/schema.sql:39-40` | Latitude/longitude CHECK hard-codes the Gujarat bounding box. Any location outside it fails on insert. | High (for the replica) |
| F2 | `tools/pdf_extractor/core.py:47`, `settings.yaml:36` | OCR runs only when the text layer has < 20 characters. Indic PDFs often carry garbled text layers (legacy fonts; `tests/test_regressions.py:90` stores `ચોખાનુું` from GJ12), which are trusted without any quality check. | High (Marathi) |
| F3 | `tools/pdf_extractor/core.py:57-70` | OCR: no preprocessing, no confidence, no timeout, re-opens the PDF and calls `get_languages` on every page, tessdata path not configurable, single global language string. No test covers OCR; no recorded run used it. | High (Marathi) |
| F4 | `agents/query_agent.py:305-309` | `ask()` connects (creating an empty file if the DB is missing) and calls `start_run` before `try`, without `init_db`: on a fresh checkout `run.py ask` crashes with a raw `sqlite3.OperationalError` and leaves an empty DB file. | Medium |
| F5 | `orchestrator/supervisor.py:109-113` | `connect`/`init_db`/`start_run`/`Trace()` run before `try`: an unwritable logs or DB folder raises uncaught and leaks the connection; an exception in `finally` (automation log) masks the original error. | Medium |
| F6 | `orchestrator/supervisor.py:201` | automation log `started_at` is set to the finish time (`db.utc_now()` in `finally`). | Low |
| F7 | `eval/run_eval.py:183-197` | fault-injection scorer expects `ingest` to raise for an unknown source id, but `ingest` returns a failed run: scored "not handled". | Medium |
| F8 | `eval/run_eval.py:198-212` | "LLM unavailable" fault redirects Ollama, but the default extractor backend is `hf`, so the run does not exercise the fault; scored "not handled" (`eval/results/summary.json`: M11 notes 3/5). | Medium |
| F9 | `agents/tabular_agent.py:83` | `re.search(...).group(0)` raises `AttributeError` when the model returns no JSON object (unclear error). | Medium |
| F10 | `agents/tabular_agent.py:39` | CSV decoded as UTF-8 only; other encodings crash with `UnicodeDecodeError`. | Medium |
| F11 | `tools/fetcher/core.py:58-67` | download size cap checked after the whole body is in memory (no streaming). | Low |
| F12 | `tools/static_scraper`, `dynamic_scraper`, `smart_scraper` | dead code: `scrape_with_fallback` has no caller; the static scraper uses its own UA ("StudentAgentDemo") and bypasses the polite fetcher. `dynamic_scraper` does not close the browser on error. | Low |
| F13 | three tools | `_clean`/`_clean_text` duplicated in `pdf_extractor`, `static_scraper`, `dynamic_scraper`. | Low |
| F14 | `profiles.matching` | run up to 3 times per ingest (fingerprint id, `route_rule`, `agent.run`); each loads the workbook / parses PDF pages; `district_tables.specs()` re-reads YAML on every call; `config.inventory_sources()` uncached. | Low (perf) |
| F15 | `orchestrator/trace.py:43-45` | every step commits to SQLite and re-opens the JSONL file. | Low (perf) |
| F16 | `llm/client.py:31` | `ollama_available()` HTTP probe before every `chat_model()` (once per LLM unit). | Low (perf) |
| F17 | `core/units.py:40-63` | repeated dict keys (`"thousand tonnes"`, `"'00 mt"`, `"lakh ha"`); `"c"` aliased to °C. | Low |
| F18 | `core/periods.py:63` | redundant condition `not text[5:7] in ("00",)` after the 1-12 check. | Low |
| F19 | `configs/settings.yaml` | keys defined but never read: `paths.dump`, `llm.provider`; `secrets.data_gov_in_api_key`, `secrets.hf_token` loaded but unused. `.env.example` sets `EXTRACTOR_BACKEND=hf` while `llm_extractor` docstring says Ollama is the default. | Low |
| F20 | dead functions | `db.missing_marker`, `location_resolver.resolve` (module-level) have no callers. | Low |
| F21 | `cli.py:263-268` | `git check-ignore` via `subprocess.run` without timeout; fails if Git is absent. `cmd_export` verifies with `assert` (removed under `-O`). `cmd_query`/`cmd_status` crash with an unclear error when the DB does not exist. | Low |
| F22 | packaging | `matplotlib` and `torch` imported but not declared; no lint/type-check config; setup script pins `py -3.12`. | Low |
| F23 | `training/split.yaml:3` | refers to `training/build_dataset.py`, which does not exist (`training/examples.py`). | Low |
| F24 | data | Vav-Tharad (LGD 789) is in `districts.yaml` and the LGD JSON, but has no HQ in GJ14 and no polygon in the 33-district TopoJSON (README says 34 districts, figures say 33). | Low |
| F25 | `agents/spatial_agent.py:41` | region match is a substring test over `REGIONS` incl. `"gujarat"`: any unresolved text containing "gujarat" or "kutch" silently becomes the state. | Low (design) |
| F26 | `scripts/make_figures.py:31` | font `Calibri` (Windows-only, no Devanagari glyphs). | Low (B) |

## 7. Notes for Phase 2 (Marathi / OCR)

- **Language identification:** the reference has none, by script or otherwise. The trap the brief warns about
  (script-based detection confusing Marathi and Hindi) does not exist yet. Phase 2 must design language ID from
  scratch for: OCR language choice per document/page, keyword ranking, and the per-source language field.
- **Digits:** `core/text.py` already maps Devanagari digits to ASCII inside `clean()` (always on, no switch).
- **Normalization:** NFC is applied; `compact()` drops ZWJ/ZWNJ (category Cf) for matching keys, which is fine for
  keys but must never be applied to stored quotes; danda (।) is not handled anywhere.
- **Models:** no embedding model exists. The LLMs are Qwen2.5 7B and 1.5B; their Marathi ability is **VERIFY**
  (not claimed here). The LoRA adapter was trained only on English Gujarat text: Tier C, retrain on Maharashtra data.
- **UI:** CLI only; i18n means CLI messages and figure text; figures need a Devanagari-capable font.
- **Schema:** `name_gu` becomes the local-name column; latitude/longitude bounds must come from the state profile.
