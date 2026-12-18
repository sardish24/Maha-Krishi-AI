# User manual: Maharashtra Agriculture Information System

All commands are for **Windows PowerShell** from the repository folder. macOS/Linux: replace
`.\.venv\Scripts\python.exe` with `.venv/bin/python`. No Maharashtra data is included yet (`TODO(data)`).

## 1. Installation

Python 3.13, Git. Optional: Ollama (questions and LLM extraction), Tesseract 5 with `mar` + `eng` data (scans).

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q          # offline tests
.\.venv\Scripts\python.exe run.py status         # after the first ingest: counts, OCR setup, unfilled values
```

Copy `.env.example` to `.env` to change the Ollama address or model, the Tesseract location or the message
language (`AGRI_UI_LANG=mr` for Marathi).

## 2. Processing documents

```powershell
.\.venv\Scripts\python.exe run.py ingest <file-or-URL> [<file2> ...] [options]
```

| Option | Meaning |
|---|---|
| `--source-id MH01` | source from the manifest; detected from the URL or `data/raw/<id>/` folder if omitted |
| `--no-llm` | profiles only, never call a language model |
| `--router llm` | let the model choose the agent |
| `--extractor hf` / `--no-adapter` | use the Hugging Face model instead of Ollama |
| `--note "..."` | record a manual intervention |
| `-v` | print why values were rejected |

Scanned PDFs and PNG/JPEG/TIFF images are OCRed. Settings are under `ocr:` in `configs/settings.yaml`
(preprocessing preset, DPI, page segmentation per document type, confidence thresholds, timeout). The source's
`ocr_profile` in the manifest picks prose, table or sparse segmentation.

## 3. Questions, queries and provenance

```powershell
.\.venv\Scripts\python.exe run.py ask "<question in English or Marathi>"   # needs Ollama
.\.venv\Scripts\python.exe run.py query                                    # fixed SQL (TODO(data): none yet)
.\.venv\Scripts\python.exe run.py trace <obs_id>                           # source, page, quote of one value
```

## 4. Maintenance

### Adding a source
1. Add an entry to `data/sources/maharashtra_sources.yaml`. Set `approved: true` only after checking robots.txt
   and the licence. The program does not block unapproved downloads: check this yourself before passing a URL.
2. Ingest it: `run.py ingest <url-or-file> --source-id <id>`. The fetcher records SHA-256 and URL in
   `data/manifest.csv`.
3. Unknown layouts use the LLM. For a frequent layout add a profile in `agri/profiles/` (`matches()`,
   `extract()`) and register it; a district table in a statistical PDF needs a `configs/table_specs.yaml` entry and a
   small profile module (example in [03_pending_data_work.md](03_pending_data_work.md), step 4).
4. New variables go in `configs/variables.yaml`, new crop spellings in `configs/crops.yaml`, district spellings
   in `configs/districts.yaml`.

### Official reference data
Put the LGD district list and the coordinate list at the paths in `reference_files:` of
`configs/state_profile/maharashtra.yaml`, fill `configs/districts.yaml`, then set `state.bbox`. The database
checks coordinates against the box it was created with: rebuild (`run.py build --force`) after changing it.

### Scheduling (daily rainfall report; needs source_roles.daily_rainfall and a parser, which is not written yet)
```powershell
schtasks /Create /SC DAILY /ST 11:00 /TN "MaharashtraAgri IMD" /TR "`"$PWD\.venv\Scripts\python.exe`" `"$PWD\run.py`" imd"
schtasks /Query /TN "MaharashtraAgri IMD"      # check
schtasks /Delete /TN "MaharashtraAgri IMD" /F  # remove
```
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

## 5. Troubleshooting

| Error | Fix |
|---|---|
| `LLMUnavailable: Ollama is not reachable ...` | start Ollama, `ollama pull qwen2.5:7b` |
| `Tesseract is not installed or not on PATH ...` | install Tesseract 5 or set `TESSERACT_CMD` in `.env` |
| `Tesseract language data 'mar' not found ...` | add `mar.traineddata` to the tessdata folder or set `ocr.tessdata_dir` |
| `PermissionError: HTTP 403 ...` | download in a browser (if the licence allows) and ingest the file |
| `ValueError: Unknown source id ...` | use an id from `run.py sources` |
| `ValueError: No verified profile matches ... (--no-llm)` | run without `--no-llm` |
| `CSV is not UTF-8 or UTF-16 ...` | in Excel save as "CSV UTF-8" and ingest again |
| `No text could be read from any of the ... page(s)` | the reason follows; usually Tesseract or a language pack is missing |
| `UnicodeEncodeError` in your own scripts | `$env:PYTHONIOENCODING="utf-8"` |
