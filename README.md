# Gujarat Agriculture Information System (Team 9, CS F407)

A multi-agent system that collects Gujarat's agricultural statistics from government spreadsheets, statistical
PDFs, daily IMD reports, university variety reports and a weather API, extracts every value with its exact
source location, links it to official LGD district codes, and answers questions in plain English with the
page or cell each number came from.

| | |
|---|---|
| Facts in the database | **107,213** (crops 2017-18 to 2024-25 by district, rabi crop map 2019-20, land use, irrigation, markets, IMD and ERA5 rainfall/weather, varieties) |
| Locations | 34 LGD districts, 283 towns, 5 regions |
| Sources | 14 inventory sources mapped; 5 done, 3 partial, 4 pending, 2 superseded ([map](docs/source_agent_map.csv)) |
| Agents | supervisor + document, tabular, web/API, spatial and query agents |
| Models | Qwen2.5-7B-Instruct (Ollama) as agent brain; Qwen2.5-1.5B-Instruct + our LoRA adapter as extractor |
| Evaluation | 51 held-out cases: macro field F1 0.998, provenance 64/64, 21/21 inputs without manual steps; LoRA adapter F1 0.000 → 0.976 (n=177); query agent 6/10 questions ([metrics](eval/phase3_metrics.csv)) |

## Architecture

```mermaid
flowchart LR
    IN[file / URL / API request] --> SUP{Supervisor}
    SUP -->|identify source, fetch, route| DOC[Document agent<br/>PDF, OCR, HTML]
    SUP --> TAB[Tabular agent<br/>Excel, CSV]
    SUP --> WEB[Web/API agent<br/>Open-Meteo, IMD]
    DOC -->|known layout| PROF[(Verified profiles<br/>fixed code)]
    TAB --> PROF
    WEB --> PROF
    DOC -->|unknown layout| LLM[LLM extractor<br/>Qwen2.5-1.5B + LoRA]
    TAB -->|unknown columns| MAP[LLM column mapping<br/>Qwen2.5-7B]
    PROF --> SPA[Spatial agent<br/>LGD codes, aliases, coordinates]
    LLM --> SPA
    MAP --> SPA
    SPA --> VAL[Validation<br/>units, ranges, periods, grounding]
    VAL --> DB[(SQLite<br/>observations + provenance)]
    Q[question] --> QA[Query agent<br/>Qwen2.5-7B tool calling] -->|read-only SQL, provenance| DB
    SUP -.->|every step| LOG[trace: steps table, JSONL, automation log]
```

The model proposes; fixed code decides what is stored. A value is stored only if the number appears in a quote
that appears in the cited page, cell or JSON record. See [docs/agents/](docs/agents/) for which decisions each
agent leaves to the model and which to fixed code, and [docs/challenge.md](docs/challenge.md) for the
literature and tool tests.

## Setup (fresh Windows machine)

```powershell
git clone https://github.com/varprabhlite/AI-Agriculture-Gujarat.git
cd AI-Agriculture-Gujarat
powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1   # venv, packages, database, tests
```

or step by step (expected outputs in [docs/USER_MANUAL.md](docs/USER_MANUAL.md#1-installation-on-a-fresh-machine)):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py restore        # database from db/dump/agriculture.sql.gz
.\.venv\Scripts\python.exe -m pytest -q          # offline tests
```

Natural-language questions and LLM extraction need [Ollama](https://ollama.com) with `ollama pull qwen2.5:7b`.
The adapter needs an NVIDIA GPU, `requirements-lora.txt` and the adapter weights (below).

## Demo

```powershell
.\.venv\Scripts\python.exe run.py ingest data\raw\GJ09\imd_daily_rainfall_2026-11-24.pdf   # one input, full trace
.\.venv\Scripts\python.exe run.py ask "Which districts within 100 km of Rajkot grew the most groundnut in 2023-24?"
.\.venv\Scripts\python.exe run.py query          # the 10 sample queries (no LLM)
.\.venv\Scripts\python.exe run.py trace 28851    # source, URL, page, quote of one value
.\.venv\Scripts\python.exe run.py --help         # all commands
```

## Repository layout

```
run.py                     entry point (python run.py <command>)
agri/
  config.py                settings, .env and registries (configs/*.yaml)
  orchestrator/            supervisor workflow and trace recorder
  agents/                  document, tabular, web_api, spatial, query agents
  tools/<capability>/      core.py functions (fetcher, pdf_extractor, open_meteo, location_resolver,
                           llm_extractor, static/dynamic/smart scrapers from the TA template)
  profiles/                verified parsers for known source layouts
  core/                    observation + validation, units, periods, text helpers
  llm/                     Ollama client and the shared extraction prompt
  storage/db.py            SQLite schema, seeding, runs/steps, observations
configs/                   sources, variables, districts, crops, table specs, settings
data/raw/<source>/         original files (SHA-256 in data/manifest.csv); data/reference/ LGD codes
db/                        schema.sql, dictionary.md, sample_queries.yaml (+ expected results), dump/
eval/                      held-out cases, scoring, run_eval.py, adapter_eval.py, results/
training/                  train/held-out split, example builder, LoRA training script and summary
docs/                      user manual, agent cards, challenge note, source map
tests/                     pytest suite (offline)
```

## Sources

| ID | Source | Agent | Status | What we extract |
|---|---|---|---|---|
| GJ01 | DAG area/production/yield workbooks | tabular | done | 5 editions, 2017-18 to 2024-25, state + every district, all crops |
| GJ02, GJ03 | data.gov.in grain / oilseed estimates | tabular | pending | server returns HTTP 403 to scripts |
| GJ04 | Agmarknet prices | web/API | pending | no stable machine-readable endpoint |
| GJ05 | CEDA (Ashoka) | web/API | superseded | mirror of GJ04 |
| GJ06 | JAU varieties report | document | partial | groundnut variety yields (profile); other crops via LLM |
| GJ07 | NAU varieties page | document | partial | verified variety yields (profile); other entries via LLM |
| GJ08 | ICRISAT rabi crop map report | document | partial | district irrigated/rainfed and crop-wise rabi area 2019-20 (tables 3-4); downloaded manually (HTTP 403 to scripts) |
| GJ09 | IMD daily district rainfall | web/API | done | actual, normal, departure for all districts per day |
| GJ10 | DES district profile 2019 + district indicator sheets 2024-25 | document | done | land use, rainfall, micro irrigation, cold storage, markets; 2024-25 indicators |
| GJ11 | Scribd coordinates | spatial | superseded | replaced by GJ14 |
| GJ12 | Gujarati article on food crops | document | pending | HTTP 406; copyrighted (link and hash only) |
| GJ13 | Open-Meteo ERA5 archive | web/API | done | daily weather, monsoon 2023 and 2024, 33 district HQs |
| GJ14 | Team coordinate list | spatial | done | 283 towns and district HQs with coordinates |

Every downloaded file is listed in [data/manifest.csv](data/manifest.csv) with URL, collection date, language,
licence status and SHA-256.

## Database

SQLite, schema in [db/schema.sql](db/schema.sql), fields and conventions in [db/dictionary.md](db/dictionary.md),
10 sample queries with expected results in [db/sample_queries.yaml](db/sample_queries.yaml) and
[db/sample_query_results.json](db/sample_query_results.json), compressed dump in `db/dump/`.

## Evaluation

```powershell
.\.venv\Scripts\python.exe eval\run_eval.py --queries   # all metrics M1-M18 and the 10 questions
.\.venv\Scripts\python.exe eval\adapter_eval.py          # base vs adapter, identical held-out examples
```

Held-out files are never used to develop profiles or train the adapter (split by SHA-256,
[training/split.yaml](training/split.yaml)). Protocol and normalisation: [eval/README.md](eval/README.md).

## Adapter weights

LoRA adapter for Qwen2.5-1.5B-Instruct (Apache-2.0), trained with [training/train_lora.py](training/train_lora.py);
training summary in [training/results/train_summary.json](training/results/train_summary.json).
**Weights: https://huggingface.co/varprabh/qwen2.5-1.5b-gujarat-agri-lora** (not stored in Git). The code
loads them from there automatically when `adapters/qwen2.5-1.5b-agri-lora/` is absent.

## Licensing, ethics and privacy

Government data is used for academic research with attribution; licence status per source is in the manifest
and checked with `run.py check-licenses`. Copyrighted material (GJ11, GJ12) is not redistributed. No personal
or beneficiary-level data is collected. Downloads use an identifying user agent, one request per second per
host and no retries after a refusal. Open-Meteo data is CC BY 4.0. Code reused from the TA template is
attributed in [agri/tools/ATTRIBUTION.md](agri/tools/ATTRIBUTION.md).

## Team

Atharva Sonwane (2024A7PS0604P), Ishaan Sardeshmukh (2024A7PS0563P), Varun Prabhudesai (2024A7PS0614P).
Contributions: [CONTRIBUTIONS.md](CONTRIBUTIONS.md).
