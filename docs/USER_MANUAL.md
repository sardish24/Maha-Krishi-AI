# User manual: Gujarat Agriculture Information System

Chapters (the video walkthrough follows the same order):

1. [Installation on a fresh machine](#1-installation-on-a-fresh-machine)
2. [Quick start](#2-quick-start-5-minutes)
3. [Processing documents](#3-processing-documents)
4. [Asking questions and running the sample queries](#4-asking-questions-and-running-the-sample-queries)
5. [Tracing a value back to its source](#5-tracing-a-value-back-to-its-source)
6. [Evaluation](#6-evaluation)
7. [Maintenance](#7-maintenance): adding a source, updating the model or adapter, scheduling, backup and restore, logs, licence checks
8. [Troubleshooting](#8-troubleshooting): real problems with exact error text
9. [FAQ](#9-faq)

All commands are for **Windows PowerShell** from the repository folder. macOS/Linux: replace
`.\.venv\Scripts\python.exe` with `.venv/bin/python`.

---

## 1. Installation on a fresh machine

**Requirements:** Windows 10/11 (or macOS/Linux), Python 3.12, Git, ~2 GB free disk.
Optional: Ollama (natural-language questions and LLM extraction, +5 GB), an NVIDIA GPU with 6 GB
(only for training or running the LoRA adapter), Tesseract with Gujarati data (only for scanned PDFs).

| Step | Command | Expected output |
|---|---|---|
| 1. Get the code | `git clone https://github.com/varprabhlite/AI-Agriculture-Gujarat.git` then `cd AI-Agriculture-Gujarat` then `git checkout phase3-submission` | `HEAD is now at …` |
| 2. Create the environment | `py -3.12 -m venv .venv` | no output |
| 3. Install packages | `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` | ends with `Successfully installed …` |
| 4. Create the database from the dump | `.\.venv\Scripts\python.exe run.py restore` | `Restored 107213 observations into …\db\agriculture.sqlite (integrity: ok)` |
| 5. Check it | `.\.venv\Scripts\python.exe run.py status` | one line per source, e.g. `GJ01  tabular_agent    …` and `runs: {…}` |
| 6. Run the tests | `.\.venv\Scripts\python.exe -m pytest -q` | `42 passed` (no network, no GPU, no LLM needed) |

Or run all six steps at once: `powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1`.

**Optional: the language model (needed for `ask`, `--router llm` and documents without a profile)**

| Step | Command | Expected output |
|---|---|---|
| 7. Install Ollama | download from https://ollama.com/download, or `winget install Ollama.Ollama` | Ollama icon in the system tray |
| 8. Download the model (4.7 GB) | `ollama pull qwen2.5:7b` | `success` |
| 9. Check | `ollama list` | a line starting `qwen2.5:7b` |

**Optional: the fine-tuned extraction adapter (NVIDIA GPU)**

| Step | Command | Expected output |
|---|---|---|
| 10. PyTorch with CUDA | `.\.venv\Scripts\python.exe -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cu124` | `Successfully installed torch-2.6.0+cu124` |
| 11. LoRA packages | `.\.venv\Scripts\python.exe -m pip install -r requirements-lora.txt` | `Successfully installed …` |
| 12. Adapter weights | nothing to do: downloaded automatically from https://huggingface.co/varprabh/qwen2.5-1.5b-gujarat-agri-lora on first use (≈75 MB) | – |

Copy `.env.example` to `.env` only if you need to change the Ollama address, the model, or add API keys.

## 2. Quick start (5 minutes)

```powershell
.\.venv\Scripts\python.exe run.py query Q01          # top-5 rainfall districts, monsoon 2024 (no LLM)
.\.venv\Scripts\python.exe run.py trace 28851        # where one stored number came from
.\.venv\Scripts\python.exe run.py ingest data\raw\GJ07\nau_varieties.html
.\.venv\Scripts\python.exe run.py ask "Which districts had the most rainfall in July 2024?"   # needs Ollama
```

Expected for the ingest line: `COMPLETE GJ07 document_agent proposed=4 inserted=0 duplicates=4 …` (the
facts are already in the restored database, so they are recognised as duplicates, not stored twice).

## 3. Processing documents

```powershell
.\.venv\Scripts\python.exe run.py ingest <file-or-URL> [<file2> …] [options]
```

| Option | Meaning |
|---|---|
| `--source-id GJ10` | inventory source; detected automatically from the URL or `data/raw/<source>/` folder |
| `--no-llm` | profiles only, never call a language model |
| `--router llm` | let the model choose the agent (logged as a model decision) |
| `--extractor hf` / `--no-adapter` | use the Hugging Face model with (default) or without the LoRA adapter |
| `--note "changed path"` | record a manual intervention in the automation log |
| `-v` | print the reasons values were rejected |

Each run prints one line, e.g.

```
district_profile_gujarat_2019.pdf  COMPLETE GJ10 document_agent proposed=683 inserted=678 duplicates=5 rejected=0 llm_calls=0 3.8s
         trace: logs\9b2…jsonl
```

`proposed` = values the agent found, `inserted` = new facts stored, `duplicates` = already stored,
`rejected` = failed validation (unit, range, grounding, place outside Gujarat).

Other data commands:

```powershell
.\.venv\Scripts\python.exe run.py weather --location all --start 2024-06-01 --end 2024-09-30   # Open-Meteo, all districts
.\.venv\Scripts\python.exe run.py weather --location Rajkot --start 2025-07-01 --end 2025-07-31
.\.venv\Scripts\python.exe run.py imd                         # today's IMD district rainfall report
.\.venv\Scripts\python.exe run.py build --force               # rebuild the database from every file in data/manifest.csv
```

## 4. Asking questions and running the sample queries

```powershell
.\.venv\Scripts\python.exe run.py ask "Which source and page did Banaskantha's 2018-19 micro irrigation area come from?"
```

Expected (about 15-30 s): an answer naming GJ10, page 44, table 8, 22,607 ha and the URL, then the SQL used and
the trace file. Without Ollama use the fixed SQL of the 10 sample queries:

```powershell
.\.venv\Scripts\python.exe run.py query          # all 10 (spatial, temporal, provenance)
.\.venv\Scripts\python.exe run.py query Q07      # one query
.\.venv\Scripts\python.exe scripts\sample_queries.py --check   # compare with db/sample_query_results.json
```

## 5. Tracing a value back to its source

```powershell
.\.venv\Scripts\python.exe run.py trace 28851
```

prints the source, document URL, local file, SHA-256, page and locator (`page:44/table:8/sn:5/column:4`) and
the exact quote. Open the local file at that page to see the number. In SQL: `SELECT * FROM facts WHERE obs_id=28851`.

## 6. Evaluation

```powershell
.\.venv\Scripts\python.exe eval\build_cases.py            # held-out cases + review checklist
.\.venv\Scripts\python.exe eval\run_eval.py --skip-llm    # metrics without the LLM cases (~2 min)
.\.venv\Scripts\python.exe eval\run_eval.py --queries     # everything incl. LLM documents and the 10 questions
.\.venv\Scripts\python.exe eval\adapter_eval.py           # base vs LoRA adapter on identical held-out examples (GPU)
```

Results: `eval/phase3_metrics.csv` (standard format), `eval/adapter_comparison.csv`,
`eval/results/` (per-case scores, errors with categories, trajectories, summary). See `eval/README.md`.

## 7. Maintenance

### Adding a source
1. Add an entry to `configs/sources.yaml` (id, name, url, agent, status, language, licence).
2. Put the file in `data/raw/<ID>/` or ingest its URL: `run.py ingest <url> --source-id <ID>`.
   The fetcher stores the file, its SHA-256 and the URL in `data/manifest.csv`.
3. If the layout is new, the agent uses the LLM. For a frequent layout, add a profile in `agri/profiles/`
   (module with `matches()` and `extract()`) and register it in `agri/profiles/__init__.py`; for another
   district table in a statistical PDF, only add an entry to `configs/table_specs.yaml`.
4. New variables go in `configs/variables.yaml`, new crop spellings in `configs/crops.yaml`.
5. `run.py sources --export` refreshes `docs/source_agent_map.csv`.

### Updating the model or adapter
* Change the agent model: `OLLAMA_MODEL=` in `.env` (or `llm.model` in `configs/settings.yaml`), then `ollama pull <model>`.
* Retrain the adapter: `.\.venv\Scripts\python.exe training\train_lora.py` (about 35 min on a 6 GB GPU;
  writes `adapters/qwen2.5-1.5b-agri-lora/` and `training/results/train_summary.json`), then
  `eval\adapter_eval.py` to compare it with the base model on the held-out split.
* Use the adapter for extraction: `EXTRACTOR_BACKEND=hf` in `.env` (or `--extractor hf`).

### Scheduling (daily IMD report and weather)
```powershell
schtasks /Create /SC DAILY /ST 11:00 /TN "GujaratAgri IMD" /TR "`"$PWD\.venv\Scripts\python.exe`" `"$PWD\run.py`" imd"
schtasks /Query /TN "GujaratAgri IMD"      # check
schtasks /Delete /TN "GujaratAgri IMD" /F  # remove
```
IMD replaces its daily report around mid-morning, so one run per day keeps the history growing.

### Backup and restore
```powershell
.\.venv\Scripts\python.exe run.py backup            # -> backups\agriculture_YYYYMMDD_HHMMSS.sqlite
.\.venv\Scripts\python.exe run.py export            # -> db\dump\agriculture.sql.gz (verified by re-loading)
.\.venv\Scripts\python.exe run.py restore --force   # replace the database from the dump (backs up first)
```

### Logs
* `logs/automation_log.csv`: one row per input (status, counts, LLM calls, manual intervention, error).
* `logs/<run_id>.jsonl`: every step of one run (agent, tool, arguments, result, who decided, duration).
* In the database: tables `runs` and `steps` (`SELECT * FROM steps WHERE run_id='…' ORDER BY seq`).

### Licence checks
```powershell
.\.venv\Scripts\python.exe run.py check-licenses
```
lists every source's licence status (`open`, `gov_unstated`, `restricted`, `team_created`) and fails if a
file from a restricted source is in the corpus. Restricted sources (e.g. GJ12, a copyrighted journal
article) are kept as link + hash only.

## 8. Troubleshooting

| # | Error text (exact) | Cause | Fix |
|---|---|---|---|
| 1 | `LLMUnavailable: Ollama is not reachable at http://localhost:11434 with model 'qwen2.5:7b'. Start it with: ollama serve  (and: ollama pull qwen2.5:7b)` | Ollama not running or model not downloaded | start Ollama from the Start menu (or `ollama serve`), then `ollama pull qwen2.5:7b` |
| 2 | `PermissionError: [WinError 32] The process cannot access the file because it is being used by another process: '…\db\agriculture.sqlite'` | the database is open in another program (e.g. DB Browser) during `build --force` / `restore --force` | close the other program and run again |
| 3 | `PermissionError: HTTP 403 from www.data.gov.in: access refused or rate limited; not retrying (download manually and pass the local file)` | the server refuses scripted downloads | download in a browser, then `run.py ingest <file> --source-id GJ02` |
| 4 | `FileNotFoundError: Input file not found: …` | wrong path | check the path; use quotes around paths with spaces |
| 5 | `ValueError: Unknown source id 'GJ99'; see configs/sources.yaml` | typo in `--source-id` | use an id from `run.py sources` or omit the option |
| 6 | `RuntimeError: CUDA error: out of memory` (training) | Ollama's model or another program is using the GPU | `ollama stop qwen2.5:7b`, close other GPU programs, or lower `--max-len` |
| 7 | `RuntimeError: CUDA error: an illegal memory access was encountered` (training with `--quantize-4bit`) | bitsandbytes 4-bit kernel problem on Windows | train without `--quantize-4bit` (bf16 LoRA, the default) |
| 8 | `zipfile.BadZipFile: File is not a zip file` | the "xlsx" is an old Excel/HTML file (seen for the DAG 2016-17 edition) | open it in Excel and save as `.xlsx`, then ingest |
| 9 | `ValueError: No verified profile matches this document and LLM extraction is disabled (--no-llm)` | new layout and `--no-llm` given | run without `--no-llm` (Ollama needed) |
| 10 | `.venv\Scripts\Activate.ps1 cannot be loaded because running scripts is disabled on this system` | PowerShell execution policy | you do not need to activate: call `.\.venv\Scripts\python.exe` directly, or `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| 11 | `py : The term 'py' is not recognized …` | Python launcher missing | install Python 3.12 from python.org with "py launcher" ticked |
| 12 | `UnicodeEncodeError: 'charmap' codec can't encode characters …` (own scripts printing Gujarati) | old console code page | `$env:PYTHONIOENCODING="utf-8"` before running (run.py already does this) |
| 13 | `SystemExit: Refusing to train: 1 held-out file(s) in the training set` | a held-out file was added to training | fix `training/split.yaml`; the check protects the evaluation |

## 9. FAQ

**Data**
* *Where does a number come from?* Every row has `source_id`, `document_id` (SHA-256), `locator`, `page` and `quote`; `run.py trace <obs_id>` shows them.
* *Why are some periods "missing"?* The source does not state the observation year (e.g. a variety's release year is not a trial year); we never guess.
* *Why is cotton production missing for DAG?* It is in bales of 170 kg at an unstated scale; storing it as tonnes would be wrong.
* *What units are values in?* `value`/`unit` are canonical (ha, t, kg/ha, mm…); `value_raw`/`unit_raw` are as printed.
* *Is the Open-Meteo weather measured?* No, ERA5 reanalysis (model-derived). IMD (GJ09) is the observed rainfall source.

**Locations**
* *How are district names matched?* Official LGD codes plus aliases (English variants, Gujarati, towns); see `configs/districts.yaml`.
* *Why is Vav-Tharad empty?* It was created in 2025, after all our sources were published.

**Models**
* *Which decisions does the model make?* Routing with `--router llm`, values in documents without a profile, column meaning of unknown tables, and SQL for questions. Everything else is fixed code (see `docs/agents/`).
* *Can the model invent a number?* It can propose one, but validation rejects any value that is not in a quote found in the source unit.
* *Why two models?* Qwen2.5-7B (Ollama) is the agent brain; Qwen2.5-1.5B + LoRA is the fine-tuned extractor that fits a 6 GB GPU. Both are Apache-2.0.

**Operation**
* *Does it work offline?* Yes for everything except downloading new data; the corpus and dump are in the repository.
* *How long does a rebuild take?* `build --no-llm` about 4 minutes; documents that need the LLM add seconds per page.
* *Can I run it without a GPU?* Yes. Only adapter training and the HF extractor need one; Ollama also runs on CPU (slower).
