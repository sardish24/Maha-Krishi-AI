# Maharashtra Agriculture Information System

A multi-agent system that collects agricultural statistics from spreadsheets, statistical PDFs, scanned pages
(English and Marathi), web pages and a weather API, stores every value with its exact source location, links it
to official LGD district codes, and answers questions in English or Marathi with the page or cell each number
came from.

It is a replica of the [Gujarat Agriculture Information System](https://github.com/varprabhlite/AI-Agriculture-Gujarat)
(Team 9, CS F407, BITS Pilani); see [CONTRIBUTIONS.md](CONTRIBUTIONS.md).

## Status: code ready, data not yet supplied

No Maharashtra data is in this repository. The source list, district reference, coordinates, crop synonyms and
sample questions are marked `TODO(data)` or `VERIFY`. `python run.py status` lists the unfilled profile values.
The tests run on generated `synthetic_*` fixtures only, so **no accuracy figure for Maharashtra exists yet**.
See the [final report](docs/04_final_report.md) and the [data checklist](docs/03_pending_data_work.md).

## Architecture

```mermaid
flowchart LR
    IN[file / URL / API request] --> SUP{Supervisor}
    SUP -->|identify source, fetch, route| DOC[Document agent<br/>PDF, image OCR, HTML]
    SUP --> TAB[Tabular agent<br/>Excel, CSV]
    SUP --> WEB[Web/API agent<br/>Open-Meteo, reports]
    DOC -->|known layout| PROF[(Verified profiles<br/>fixed code)]
    TAB --> PROF
    WEB --> PROF
    DOC -->|unknown layout| LLM[LLM extractor]
    TAB -->|unknown columns| MAP[LLM column mapping]
    PROF --> SPA[Spatial agent<br/>LGD codes, aliases, coordinates]
    LLM --> SPA
    MAP --> SPA
    SPA --> VAL[Validation<br/>units, ranges, periods, grounding]
    VAL --> DB[(SQLite<br/>observations + provenance)]
    Q[question] --> QA[Query agent<br/>LLM tool calling] -->|read-only SQL, provenance| DB
    SUP -.->|every step| LOG[trace: steps table, JSONL, automation log]
```

The model proposes; fixed code decides what is stored. A value is stored only if the number appears in a quote
that appears in the cited page, cell or JSON record.

## Setup (Windows)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1    # venv, packages, tests
```

or:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
```

- **OCR:** install Tesseract 5 with the `mar` and `eng` language data (`hin`, `osd` optional), preferably from
  [tessdata_best](https://github.com/tesseract-ocr/tessdata_best). Set `TESSERACT_CMD` / `TESSDATA_PREFIX` in `.env`
  if they are not in the default place. `run.py status` reports whether the packs are found.
- **Models:** questions and LLM extraction need [Ollama](https://ollama.com) with `ollama pull qwen2.5:7b`.
  The Marathi ability of this model has not been measured yet.

See [docs/USER_MANUAL.md](docs/USER_MANUAL.md).

## Repository layout

```
run.py                        entry point (python run.py <command>)
agri/                         config, core rules, agents, orchestrator, storage, tools, i18n, profiles
configs/state_profile/        every state-specific value (maharashtra.yaml)
configs/                      settings, variables, districts, crops, table specs
data/sources/                 source manifest (maharashtra_sources.yaml)
db/                           schema, data dictionary, sample queries
eval/, training/, scripts/    evaluation harness, LoRA training, utilities
tests/                        offline tests on synthetic fixtures
docs/                         audit, migration map, decisions, agent notes, manual
```
