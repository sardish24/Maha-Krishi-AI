# Pending data work and decisions

Checklist for plugging real Maharashtra sources into the system, in order. Nothing here has been done: the
repository holds no Maharashtra data. Fill values only from official or supplied material; never from memory.
`python run.py status` lists the state-profile values still unfilled.

**Phase 7 (2026-12-19):** what the system needs and where to get it:
- `docs/05_data_coverage_matrix.md`: every table, variable and module against its sources; silent gaps.
- `docs/06_data_source_catalogue.md`: 70 Maharashtra sources (MH01-MH72) and 12 general ones, with tags, URLs,
  availability, OCR need, priority and adapter. IDs below refer to it.
- `docs/07_authority_request_checklist.md`: what to ask each authority, and letter templates.
- `docs/08_test_set_plan.md`: the question set and the two harness additions it needs (H1, H2).
- `data/sources/maharashtra_sources.yaml` now holds 22 entries (all `approved: false`).

## 0. Decisions to take first

- [ ] **D-7. Should the software itself block unapproved downloads?** `approved: false` in the source manifest is
  only checked for consistency and listed by `run.py sources`. `run.py ingest <url>` and `run.py imd` download
  whatever they are given. Options: refuse a manifest URL whose source is not approved; also refuse URLs that match
  no source; or leave it to the operator. **Until decided, check approval yourself before passing a URL.**
- [ ] **D-1. How strict should answer checking be?** (`agri/agents/query_agent.py`, `ungrounded_numbers`)
  Differences, percentages and ratios of any two retrieved numbers are accepted, so with many results most small
  numbers pass. Options: keep; derive only from numbers in the same result row; accept no derived numbers.
  Decide before relying on `ask`.
- [ ] **D-6. Revised figures.** Facts are de-duplicated by source, variable, crop, place and period. When a later
  edition revises a number, the first stored value stays and the revision counts as a duplicate. Options: keep
  first (current, as in the reference); keep latest; store both with the edition.
- [ ] **D-5. Re-ingesting the same file with a better reading** keeps the old stored page text, so new facts may not
  trace to it. Options: replace the text (older facts may stop tracing) or version it (schema change).

- [ ] **D-8. Devanagari text layers with wrong vowel-sign order (found in Phase 7, 06 finding F2).** IMD's Marathi
  agromet bulletin and climate statement extract as Unicode Devanagari but with matras out of order ("ववभाग" for
  "विभाग"). The garbled-text check (decision 18) looks only for letters of another script, so such pages are
  trusted. Options: add a Devanagari ordering check to the text-layer quality score; OCR every Devanagari page;
  or request the Word originals (07 §7.3). Decide before ingesting Marathi PDFs.
- [ ] **D-9. New capabilities (06, "Code support today: new").** Price variables, a taluka/circle location level,
  and a store for advice and scheme text with dates and status. Data is being requested for them anyway (07).

D-2, D-3 and D-4 need real files or a chosen model; they appear in the steps below. **D-6 is now P1:** the district
statistics (MH11) publish advance and final estimates for the same year (06 finding F5).

## 1. Install the parts that were never run

- [ ] Tesseract 5 with `mar`, `eng` (optional `hin`, `osd`) from tessdata_best; Noto Sans Devanagari; Ollama
  `qwen2.5:7b`. None was downloaded (no approval given).
- [ ] `python -m pytest -q`: the two OCR tests should now run instead of skipping.
- [ ] `python run.py status` after the first ingest: the OCR line should report the language packs as found.

## 2. Official reference data

Sources for each row: 06 §T1 (MH01 LGD, MH03 talukas, MH05 renames, MH06 IMD subdivisions, MH07 zones, MH08
coordinates, MH09 boundaries, MH10 Marathi words). The `LGD` entry in `configs/sources.yaml` still has `url: TODO(data)`:
use https://lgdirectory.gov.in/downloadDirectory.do (06, MH01) once the download is approved.

| Done | What | Where | Format |
|---|---|---|---|
| [ ] | LGD district list (V1, V11) | `data/reference/lgd_maharashtra_districts.json` | JSON list: `districtCode`, `districtNameEnglish`, `districtNameLocal` |
| [ ] | District details (V1-V5) | `configs/districts.yaml` | per LGD code: `name`, `mr`, `region`, `imd_subdivision`, `aliases`. **Every code in the LGD list needs an entry, or seeding stops with an error.** A `division` key is not read by the code |
| [ ] | Renamed districts, old and new names (V2) | `aliases` in the same file | from official notifications |
| [ ] | District HQ / town coordinates (V12) | `input/Maharashtra_Location_Coordinates.csv` | columns `Location Name`, `Parent District`, `Classification Type` (contains `HQ` for headquarters), `Latitude`, `Longitude` |
| [ ] | LGD state code (V7), bounding box (V8) | `state.lgd_state_code`, `state.bbox` in the state profile | rebuild (`run.py build --force`) after changing `bbox` |
| [ ] | LGD reference URL | `configs/sources.yaml`, the `LGD` entry | |
| [ ] | Divisions / agro-climatic zones as region names (V3, V4) | `regions` in the state profile | a place naming a region is stored at state level |
| [ ] | Season windows and agricultural year (V6) | `seasons` in the state profile | national convention filled in now |
| [ ] | Crop names and Marathi synonyms as printed (V9) | `configs/crops.yaml` | model-proposed crops outside this list are rejected |
| [ ] | District boundary file and licence (V13) | `data/reference/boundaries/maharashtra.json` | figures only |

## 3. Source manifest (D1: the source list)

- [ ] For each source add an entry to `data/sources/maharashtra_sources.yaml` (template in the file): `id` MH01,
  MH02, ...; name, publisher, URL, language, format, licence. Set `robots_checked` and `approved` only after
  reading robots.txt and the terms.
- [ ] Add `data/raw/<id>/` to `.gitignore` for every restricted source. Other files under `data/raw/` are **not**
  ignored and will be committed by `git add -A`.
- [ ] Set `source_roles` in the state profile: `weather_api`, `daily_rainfall`, `coordinates`, `build_order`.
- [ ] Replace the contact text in `identity.user_agent`.

## 4. Adapters, by kind of source

| Source | What is needed |
|---|---|
| Open-Meteo weather | no code: set `source_roles.weather_api`; then `run.py weather --location <district> --start ... --end ...` |
| CSV / Excel | no code: column mapping by the model (needs Ollama). Check the mapping on the first file |
| PDF, scan or image, free layout | no code: model extraction (needs Ollama; Tesseract for scans) |
| Statistical PDF district table | an entry in `configs/table_specs.yaml` **and** a small profile module (below) |
| Daily rainfall report (`run.py imd`) | **a parser has to be written**: the reference's was specific to its source and was not ported |

A table profile (`agri/profiles/mh_example.py`), then add it to `PROFILES` in `agri/profiles/__init__.py`:

```python
from . import district_tables

NAME, SOURCE_ID, AGENT, MEDIA_TYPES = "mh_example", "MH01", "document_agent", {"pdf"}


def matches(document):
    return district_tables.matches(document, SOURCE_ID)


def extract(document):
    return district_tables.extract(document, SOURCE_ID, NAME)
```

`table_specs.yaml` keys per source: `fingerprint`, `fingerprint_pages`, `printed_page_offset`, and `tables`, each with
`title`, `number`, `unit`, `period`, `columns` (printed column number -> variable), optionally `columns_in_order`,
`title_anywhere`, `measure`, `period_kind`. This recipe was checked on a synthetic table only.

## 5. Calibrate on real scans (D2)

- [ ] `ocr.text_layer_min_quality`, `ocr.min_confidence`, `ocr.reject_below` (all placeholders).
- [ ] Compare preprocessing presets by OCR accuracy. Only then change the slow non-local-means step (**D-3**).
- [ ] Add Marathi unit abbreviations that appear (e.g. 'हे.', 'मे. टन') to `language.unit_aliases`.
- [ ] Check which period formats appear (**D-2**): season-first forms such as 'खरीप २०२३-२४' are rejected today.
- [ ] Check Marathi/Hindi language identification on real pages (V15).

## 6. First ingest and verification

- [ ] `run.py ingest <file> --source-id <id> -v`; read the rejection reasons.
- [ ] Trace a sample of stored values back to the page or cell (`run.py trace <obs_id>`) and compare by eye.
- [ ] CSV files must be UTF-8 or UTF-16.

## 7. Questions, evaluation and the query agent

- [ ] Write `db/sample_queries.yaml` entries (`id`, `type`, `question`, `sql`, `answer_must_contain`).
- [ ] Fill `prompts.query_regions_hint`, `query_source_hints`, `query_examples` in the state profile.
- [ ] Measure whether `qwen2.5:7b` handles Marathi (V14) before relying on `ask` or model extraction.
- [ ] Build held-out cases in `eval/cases/{document,tabular,web_api,spatial}_cases.json` with hand-checked
  references; then `python eval/run_eval.py`.

## 8. Components that need data before they mean anything (Tier C)

- [ ] LoRA adapter: gold labels, `training/split.yaml`, `requirements-lora.txt` (NVIDIA GPU recommended), pinned
  model revisions (**D-4**); then `eval/adapter_eval.py` and `extractor.backend: hf`.
- [ ] `scripts/make_figures.py`: needs a database and the boundary file (it crashes without a database).

## Language review (any time)

- [ ] Strings marked `VERIFY(language)`: `agri/i18n/mr.yaml`; in the state profile the season words, ranking
  keywords, place-noise words and unit aliases; the word list in `agri/core/language.py`.
