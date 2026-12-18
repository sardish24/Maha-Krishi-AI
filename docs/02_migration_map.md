# Phase 2: Migration design (Gujarat -> Maharashtra)

Inputs: `docs/01_gujarat_audit.md` (inventory §3, sources §4, tiers §5, findings §6, Marathi notes §7) and a second
read of the reference modules that the migration touches. Reference: `../reference/AI-Agriculture-Gujarat/` at `fdde3e7`.

Status of this document: **plan awaiting approval** (Phase 2 gate). Nothing here has been built.

## 0. Summary

1. **One structural deviation:** every hard-coded Gujarat value in code and SQL moves into
   `configs/state_profile/maharashtra.yaml`, read by one loader, `config.state_profile()` (§2). Configuration
   files that already exist (`districts.yaml`, `crops.yaml`, `sources.yaml`, `table_specs.yaml`, `variables.yaml`,
   `settings.yaml`) keep their format and get Maharashtra values.
2. **Marathi/OCR upgrade (§4):** this adds new modules (`ocr`, `preprocess`, `language`, `indic` normalisation) behind
   the existing `read_pages` / `ocr_page` / `clean` interfaces. Additions are keyword-only, and their defaults reproduce
   the reference behaviour, so the reference's public signatures still work unchanged.
3. **Data is not invented:** every Maharashtra fact is either `VERIFY` (official material from the user) or `TODO(data)`
   (real files). The complete list is in §6. Until those are filled, the replica runs only on `synthetic_*` fixtures.
4. **Gujarat-specific adapters** (`gj01`, `gj06`-`gj10` profiles) are not ported; their slots are documented for the
   Maharashtra sources (§3.5). The generic profile engine (`district_tables`) and the Open-Meteo parser are ported.

### Two kinds of VERIFY

| Tag | Meaning | Who closes it |
|---|---|---|
| `VERIFY(official)` | geography / agri fact: district list, LGD codes, renames, divisions, zones, crop calendar, bbox | the user supplies official government material; I transcribe it |
| `VERIFY(language)` | Marathi vocabulary I propose (unit words, keywords, CLI strings) | a Marathi reader confirms; low risk, used only for matching/ranking/UI |
| `VERIFY(tech)` | a capability claim (model supports Marathi, library supports mr) | checked by a test or measurement in Phase 3/4 |

---

## 1. Principles for the substitution

- **Rename for Maharashtra:** package docstrings, the CLI description, the README and docs; source ids `GJxx` -> `MHxx`;
  state location id `GJ` -> `MH`; schema column `name_gu` -> `name_mr`; Gujarat file names -> Maharashtra file names.
  Authorship and credits for the reference (Team 9, BITS Pilani CS F407, the TA template) are kept in the README and
  `CONTRIBUTIONS.md` as "based on".
- **Unchanged:** module layout, public function signatures, CLI commands and arguments, DB tables/columns (except the
  rename above), the observation schema, the validation rules, trace format and eval metrics.
- **State-independent content stays as is:** Indian units (lakh, crore, quintal, `'00 ha`), the timezone
  `Asia/Kolkata`, the Open-Meteo settings, number grouping, and the Gujarati digit and unit entries. Those entries
  are harmless, and keeping them preserves the reference behaviour that the characterization tests lock in.
- **Source ids:** the user's source list decides the `MHxx` numbering (in list order). Until then the code refers to
  sources only by *role* (`weather_api`, `daily_rainfall`, `coordinates`), resolved through the state profile.

## 2. The state profile (the single structural deviation)

### 2.1 What goes in it

Rule: a value goes into the profile if it is (a) state-specific and (b) currently hard-coded in Python or SQL. Values
already in a config file stay in that file.

```yaml
# configs/state_profile/maharashtra.yaml  (sketch; real values only where verified)
state:
  location_id: MH
  name: Maharashtra
  name_local: महाराष्ट्र
  local_language: mr               # ISO 639-1; drives OCR defaults and language-ID priors
  local_name_column: name_mr       # DB column holding local-script names
  lgd_state_code: null             # VERIFY(official)
  aliases: [Maharashtra, Maharashtra State, MAHARASHTRA STATE, महाराष्ट्र, महाराष्ट्र राज्य]
  bbox: null                       # VERIFY(official): {lat_min, lat_max, lon_min, lon_max}; null = no bound check + warning
  state_total_names: [maharashtrastate, maharashtra, महाराष्ट्र, महाराष्ट्रराज्य]   # compact() keys, used by district_tables

reference_files:                    # all TODO(data) until supplied
  lgd_districts: data/reference/lgd_maharashtra_districts.json
  coordinates:   input/Maharashtra_Location_Coordinates.csv
  boundaries:    data/reference/boundaries/maharashtra.json
  coordinates_columns: {name: Location Name, district: Parent District, kind: Classification Type,
                        lat: Latitude, lon: Longitude, hq_marker: HQ}

regions:                            # spatial_agent fallback "names a region -> state row"; VERIFY(official)
  # key = compact() form, value = display label kept in qualifiers.region_text
  maharashtra: Maharashtra
  # divisions / regions added only from official material (see §6 V3, V4)

source_roles:                        # replaces GJ09 / GJ13 / GJ14 literals in cli.py, supervisor.py, open_meteo
  weather_api: null                  # TODO(data): MHxx once Open-Meteo is approved as a source
  daily_rainfall: null               # TODO(data): MHxx of an IMD daily district rainfall report, if any
  coordinates: null                  # TODO(data): MHxx of the coordinate list
  build_order: []                    # replaces cli.py:105 {"GJ14":0,...}

seasons:                             # replaces constants in core/periods.py; reference values, VERIFY(official) for MH
  kharif: {start: "07-01", end: "10-31", year: first}
  rabi:   {start: "11-01", end: "03-31", year: span}
  summer: {start: "04-01", end: "06-30", year: second}
  agricultural_year_start: "07-01"
  aliases: {kharif: Kharif, rabi: Rabi, summer: Summer, zaid: Summer,
            खरीप: Kharif, रब्बी: Rabi, उन्हाळी: Summer}          # Marathi words: VERIFY(language)

language:
  ocr_languages: mar+eng             # default for read_pages / ocr_page
  ocr_fallback_languages: hin+eng    # optional; used only if language ID says Hindi and `hin` is installed
  keywords: [उत्पादन, क्षेत्र, उत्पादकता, हेक्टर, टन, पाऊस, पर्जन्य, पीक, जिल्हा, तालुका, खरीप, रब्बी, क्विंटल, किलो]  # VERIFY(language)
  unit_aliases: {हेक्टर: ha, टन: t, मेट्रिक टन: t, लाख टन: lakh t, हजार टन: 1000 t, लाख हेक्टर: lakh ha,
                 हजार हेक्टर: 1000 ha, क्विंटल: quintal, "कि.ग्रॅ./हेक्टर": kg/ha, "किलो/हेक्टर": kg/ha,
                 "मि.मी.": mm, "मिमी": mm}                                                     # VERIFY(language)

prompts:                              # filled into the four prompt templates (prompts.py, tabular, query, routing)
  state_label: Maharashtra (India)
  local_language_name: Marathi
  query_regions_hint: null            # e.g. "region (divisions: ...)"; written once V3/V4 are verified
  query_source_hints: []              # per-source SQL conventions, written per MHxx source (TODO(data))
  query_examples: []                  # example SQL using real MH crops/sources (TODO(data))

identity:
  package_description: Maharashtra agriculture multi-agent information system
  user_agent: "AgriAgent-Maharashtra/1.0 (academic research)"   # final text from the user (contact/affiliation)
```

### 2.2 Loader

- `agri/config.py` gains `state_profile() -> dict` (`lru_cache`, same style as `districts()`). The path comes from
  `settings.yaml: state_profile:` and can be overridden with the env variable `AGRI_STATE_PROFILE`. The tests point
  that variable at `tests/fixtures/synthetic_state_profile.yaml`.
- The loader validates the profile: required keys, types, and bbox ordering when present. Every `null` or `TODO(data)`
  value is collected, and `run.py status` lists them, so unfilled facts are visible and never silently defaulted.
- `db/schema.sql` keeps one file, with the lat/long CHECK written as tokens (`@LAT_MIN@` ...). `db.init_db`
  substitutes these from the profile. When the bbox is null, the CHECK becomes the global range and a warning is
  logged. Note: SQLite fixes a CHECK at table creation, so changing the bbox later needs `run.py restore` or a rebuild
  (documented).

### 2.3 Hoist map (code coupling -> profile key)

| Reference location | Today | After |
|---|---|---|
| `db/schema.sql:39-40` | lat 20-25, lon 68-75 | `state.bbox` via tokens (F1) |
| `db/schema.sql:36`, `storage/db.py:79,107,109` | `name_gu`, `meta["gu"]` | `name_mr`, `meta["mr"]` (rename) |
| `storage/db.py:83-85` | state row `GJ`/Gujarat/24/ગુજરાત, aliases | `state.*` |
| `storage/db.py:75,88` | `lgd_gujarat_districts.json`, `Gujarat_Location_Coordinates.csv` | `reference_files.*` |
| `storage/db.py:102-104` | "State Capital" HQ fallback | generic: HQ marker from `coordinates_columns.hq_marker`, same-name fallback kept |
| `agents/spatial_agent.py:17-18,43,48,51` | `REGIONS`, `"GJ"`, "Gujarat reference", `"gujarat"` | `regions`, `state.location_id`, `state.name` |
| `agents/document_agent.py:22-24` | Gujarati keywords | English list kept in code + `language.keywords` appended |
| `core/units.py:57-64` | Gujarati unit words | kept (parity) + `language.unit_aliases` merged at import |
| `core/periods.py:3-9,20,80-88` | season windows, season words | `seasons.*` (defaults = reference values) |
| `llm/prompts.py:12`, `agents/tabular_agent.py:26`, `supervisor.py:73` | "Gujarat (India)", "Gujarati documents" | `prompts.state_label`, `prompts.local_language_name` |
| `agents/query_agent.py:25-62` | Gujarat regions, GJ ids, crop names, example SQL | template + `prompts.query_*` (written once sources exist) |
| `agents/query_agent.py:183` | "Gujarati, town" | `prompts.local_language_name` |
| `tools/pdf_extractor/core.py:21,57`, `settings.yaml:37` | `guj+eng` | `language.ocr_languages` |
| `tools/open_meteo/core.py:26-27,39` | Gujarat bbox, "outside Gujarat", `"GJ13"` | `state.bbox`, `state.name`, `source_roles.weather_api` |
| `orchestrator/supervisor.py:45-46` | `open-meteo.com` -> `GJ13` | `source_roles.weather_api` (skipped when null) |
| `cli.py:75,85-87,105,281,287,298,304` | GJ09/GJ13/GJ14, build order, description | `source_roles.*`, `identity.package_description`; help text built from the profile |
| `profiles/district_tables.py:132-133` | `gujaratstate`, `gujarat` | `state.state_total_names` |
| `settings.yaml:40` | `Team9-Gujarat-AgriAgent/1.0 ...` | `identity.user_agent` |
| `settings.yaml:31` | `varprabh/qwen2.5-1.5b-gujarat-agri-lora` | `""` (no Maharashtra adapter yet; see §4.6) |

## 3. Substitution map (every inventory item in audit §3)

Legend: **R** rename, **P** hoisted to the state profile, **V** new value from official material (VERIFY),
**D** replaced by Maharashtra data (TODO(data)), **K** kept as is, **X** not ported, **N** new code (§4).

### 3.1 Code

| Reference item (audit §3.1) | Action | Maharashtra value |
|---|---|---|
| `agri/__init__.py:1` docstring | R | "Maharashtra agricultural ..." |
| `config.py:84-86` `districts()` | K | loads Maharashtra `configs/districts.yaml` (§3.2) |
| `core/text.py:11-24` digit map | K + N | Devanagari digits already mapped; the switch and normalisation are in §4.3 |
| `core/units.py:57-64` Gujarati units | K + P | Marathi unit words from `language.unit_aliases`, VERIFY(language) |
| `core/units.py:12-56` Indian units | K | national |
| `core/periods.py` seasons | P | reference windows as defaults, VERIFY(official) V6 |
| `core/observation.py:33-41` crop vocabulary | K | reads Maharashtra `crops.yaml` |
| `llm/prompts.py:12,19` | P | "Maharashtra (India)"; unit examples kept |
| `document_agent.py` docstring, `KEYWORDS` | R + P | Marathi keywords, VERIFY(language) |
| `tabular_agent.py:26` | P | "Maharashtra (India)" |
| `spatial_agent.py` REGIONS, ids, messages | P | `regions` (V3/V4), `MH` |
| `query_agent.py:25-62` SYSTEM | P + D | template stays; hints/examples per MH source TODO(data); "answer in the question's language" added (§4.7) |
| `query_agent.py:65,83` SCALES | K | national |
| `query_agent.py:183,236` tool docstrings | P | Marathi named |
| `web_api_agent.py` imports `gj13_open_meteo` | R | `open_meteo_daily` profile (state-independent name; source id from `source_roles`) |
| `supervisor.py:45-46,73` | P | see hoist map |
| `storage/db.py:75-109` | P + R | see hoist map |
| `pdf_extractor/core.py:21,57` | P + N | `mar+eng`; OCR upgrade §4.1 |
| `open_meteo/core.py` | P | bbox, name, source role |
| `smart_scraper/core.py:17-27` | K | generic keywords; module unused (F12, Phase 5 decides) |
| `cli.py` | P + R | see hoist map |
| `profiles/__init__.py:8-12` registry | R | registry lists only ported profiles (§3.5) |
| `profiles/district_tables.py:132-133` | P | `state_total_names` |
| `profiles/gj01, gj06, gj07, gj08, gj09, gj10` | X | slots in §3.5 |
| `profiles/gj13_open_meteo.py` | R | `profiles/open_meteo_daily.py`, `SOURCE_ID` from `source_roles.weather_api` |

### 3.2 Configuration, schema, packaging

| Item | Action | Maharashtra value |
|---|---|---|
| `configs/districts.yaml` | V + R | 36 districts (user's sanity check) keyed by LGD code: `name`, `mr` (Marathi name), `division`, `region`, `imd_subdivision`, `aliases` (old/new names, English and Marathi transliterations, and Hindi spellings used in IMD reports). The same format plus `division`. **All values VERIFY(official) V1-V5, V11.** Ships empty with a header until then; the tests use `synthetic_districts.yaml` |
| `configs/crops.yaml` | V + D | canonical crop names from the Maharashtra sources, Marathi synonyms VERIFY(language) V9; ships with the crop-agnostic structure and the generic English canonical names used by the national APY format **only where the user's sources confirm them** |
| `configs/sources.yaml` | D | `reference:` entries (LGD, EXT) only; inventory moves to the manifest (§5) |
| `configs/table_specs.yaml` | D | empty `tables: []` until a Maharashtra table profile is written |
| `configs/variables.yaml:9-14` | K | groundnut descriptions stay (still valid variables); new variables only when a source needs them |
| `configs/settings.yaml` | P + R | `ocr.languages` removed (profile), new `ocr:` keys (§4.1), `state_profile:` path, adapter repo `""`, UA from profile |
| `db/schema.sql` comments, `'GJ'` | R | Maharashtra, `'MH'` |
| `db/schema.sql:36,39-40` | R + P | `name_mr`; bbox tokens |
| `db/sample_queries.yaml` (+results), `db/dictionary.md`, `db/dump/*` | D | empty or regenerated from Maharashtra data; `dictionary.md` text is migrated, its values regenerated |
| `.env.example` | R | MH comments; adds `TESSERACT_CMD`, `TESSDATA_PREFIX`, `AGRI_STATE_PROFILE`, `AGRI_UI_LANG` |
| `.gitignore:45-46` `data/raw/GJ12/` | R | restricted-source folders listed per manifest entry |
| `requirements-optional.txt` | R + N | `mar`, `eng` (+ optional `hin`) language data; new OCR deps (§4.8) |
| `scripts/setup_windows.ps1` | K | Python version line updated to what Phase 4 verifies (3.13) |
| `.github/workflows/tests.yml` | R | no dump restore until real data exists; runs synthetic suite + OCR tests where Tesseract is installed |

### 3.3 Eval, training, scripts, tests

| Item | Action | Notes |
|---|---|---|
| `eval/run_eval.py` harness, `eval/scoring.py` | K (Tier A) | constants moved to a case file; F7/F8 are Phase 5 findings |
| `eval/run_eval.py:48-61,186-204,313` constants | D | expected tools and fixtures per MH source, TODO(data) |
| `eval/build_cases.py`, `eval/cases`, `eval/gold`, `eval/results` | D | regenerated from Maharashtra data; not ported |
| `eval/adapter_eval.py` | K | harness; needs a Maharashtra adapter |
| `training/*` | K code / D data | `examples.py` file list and `split.yaml` districts TODO(data); fix stale `build_dataset.py` reference (F23) |
| `scripts/sample_queries.py` | K | |
| `scripts/make_figures.py` | P + D | boundaries file from profile; font Devanagari-capable (§4.7); SQL per MH data |
| `scripts/make_indicator_labels.py`, `compare_pdf_tools.py` | X / D | Gujarat-only tooling; not ported (listed in `03_pending_data_work.md`) |
| `tests/test_core.py` | K + N | ported verbatim (Gujarati digit test stays as a parity check) + Marathi cases |
| regression tests that need no corpus (5) | K | ported verbatim |
| `tests/test_pipeline.py`, `test_profiles.py`, rest of `test_regressions.py`, `conftest.built_db` | X -> synthetic | the same flows re-expressed on `synthetic_*` fixtures (§7) |

### 3.4 Data and documents

| Item | Action |
|---|---|
| `data/raw/**`, `data/manifest.csv`, `data/reference/**`, `input/*.csv` | D: not copied. Folders created empty with a README; manifest header only |
| `README.md`, `docs/**`, `CONTRIBUTIONS.md` | R: rewritten for Maharashtra, reference credits kept |
| `deliverables/`, `phase1/`, `docs/figures/` | X: Gujarat team deliverables; not copied (credited in README) |

### 3.5 Source adapter slots (Gujarat profile -> Maharashtra slot)

| Gujarat profile | What it parsed | Maharashtra slot (all TODO(data)) |
|---|---|---|
| `gj01_dag_apy_workbook` | DAG area/production/yield workbooks | state agriculture department APY tables, if the user's list has one |
| `gj06`, `gj07` variety tables | university variety reports / pages | Maharashtra agricultural university variety material, if listed |
| `gj08_icrisat_district_tables` | ICRISAT rabi map tables via `district_tables` | any district table source: new `table_specs.yaml` entries, no new code |
| `gj09_imd_specified_period_rainfall` | IMD Ahmedabad PDF layout | IMD daily district rainfall for Maharashtra, if listed; the layout must be checked on a real file before reuse |
| `gj10_district_tables` | DES district profile | Maharashtra district statistical profile, if listed: `table_specs.yaml` entries |
| `gj13_open_meteo_daily` | ERA5 JSON | ported as `open_meteo_daily` (state-independent) |

Not porting the Gujarat profiles means they are absent from the registry. Their tests needed the Gujarat corpus
anyway. They remain readable in `../reference/` as templates, and each new Maharashtra profile follows the same
`NAME/AGENT/matches/extract` interface.

---

## 4. Marathi / Devanagari / OCR upgrade plan

### 4.1 OCR wrapper (`agri/tools/pdf_extractor/`)

New modules: `ocr.py` (Tesseract wrapper) and `preprocess.py` (image pipeline). `core.read_pages` and `core.ocr_page`
keep their signatures. `languages` defaults to `None`, which means the profile's `language.ocr_languages`.

| Requirement | Design |
|---|---|
| Packs `mar` + `eng`, optional `hin` | `languages` default from the profile (`mar+eng`); `hin+eng` re-OCR only when §4.4 says Hindi *and* `hin` is installed and `ocr.hindi_fallback: true` |
| Devanagari script model | optional `script/Devanagari` (Tesseract script model) as a configurable alternative language string; compared on the synthetic set in Phase 4, not assumed better |
| tessdata_best | documented as the recommended install; `ocr.tessdata_dir` (or `TESSDATA_PREFIX`) passed as `--tessdata-dir`; `run.py status` reports which variant/path is in use |
| Configurable binary | `TESSERACT_CMD` in `.env` -> `pytesseract.tesseract_cmd` |
| Missing pack | checked once per process (cached), not per page (F3). Error: `Tesseract language data 'mar' not found in <dir>. Install mar.traineddata (tessdata_best) or set ocr.tessdata_dir.` Missing binary has its own message |
| Timeout | `ocr.timeout_seconds` (default 120) per page via `pytesseract`'s `timeout`; a timeout becomes a page warning, not a crash |
| Confidence | `image_to_data` word confidences -> page confidence = character-weighted mean of words with conf >= 0; stored in the unit dict (`confidence`), trace step, and `qualifiers.ocr_confidence` of observations from that page |
| Low-confidence handling | `ocr.min_confidence` (flag, default 60) and `ocr.reject_below` (exclude from LLM selection, default 30). Flagged pages appear in `run.py trace` and the step result; observations get `qualifiers.low_confidence: true`. Thresholds are placeholders: **calibrate on real scans (TODO(data))** |
| PSM per document type | `ocr.psm: {prose: 3, table: 6, sparse: 11}`; the manifest's `ocr_profile` per source picks one (default `prose`); `read_pages(..., psm=None)` keyword |
| Efficiency | open the PDF once per call (today `ocr_page` re-opens it per page), render once per page |
| Image inputs | `fetcher.media_type_of` adds `image` (PNG/JPEG/TIFF magic bytes), routed to `document_agent`, which OCRs each frame (multi-page TIFF -> pages). **New input type; flagged at the gate** |

### 4.2 Preprocessing for Devanagari scans (`preprocess.py`)

Pipeline, each step switchable via `ocr.preprocess` (`none` | `light` | `scan` presets, plus per-step overrides):

1. **DPI normalisation:** PDF pages rendered at `ocr.dpi` (300). Images: rescale to an effective 300 dpi using the file's
   DPI metadata; when that is absent, rescale so the median text-component height is about 30 px. Upscaling is capped at 4x.
2. **Grayscale.**
3. **Denoise:** median 3x3 (`light`) or non-local means (`scan`); never a strong blur (it merges matras).
4. **Deskew:** angle from the minimum-area rectangle of the text pixels, limited to +-15 degrees. 90/180/270 rotation
   from Tesseract OSD when `osd.traineddata` is present; skipped with a warning otherwise.
5. **Adaptive binarisation:** Sauvola (window ~ 2x text height) implemented in numpy; Otsu kept as a fallback for clean
   pages.
6. **Morphology that protects the shirorekha:** no erosion. An optional *closing* with a horizontal 1x3 kernel
   reconnects broken headline bars. No opening with vertical kernels. A unit test checks that a synthetic shirorekha
   line keeps its length after the pipeline.

Dependencies: `opencv-python-headless` and `numpy` (Sauvola done in numpy to avoid `opencv-contrib`). Each step is a
pure function on a numpy array, so it is Tier A and testable without Tesseract.

### 4.3 Text normalisation (`agri/core/indic.py`, used by `text.clean`)

| Requirement | Design |
|---|---|
| Unicode NFC | already in `clean()`; also applied to OCR output and stored quotes |
| Zero-width characters | remove U+200B, U+2060, U+FEFF and U+00AD everywhere. **Keep ZWJ/ZWNJ (U+200D/U+200C) when both neighbours are Devanagari** (they select half-forms and conjuncts); remove them elsewhere. `compact()` keeps dropping them for *matching keys only* (reference behaviour) and is never applied to stored text |
| Digit switch | `text.digits: ascii` (reference: `clean()` converts; needed for parsing and grounding). Stored quotes keep source digits, as the reference already does. A separate `normalize(..., digits="ascii"|"keep"|"devanagari")` exists for display/export; `AGRI_UI_LANG=mr` may render numbers in Devanagari digits (off by default) |
| Danda | `।` and `॥` are kept. OCR confusables next to Devanagari letters (`|`, `I`, `l` after a Devanagari letter followed by a space or line end) become `।`; inside tables (`ocr_profile: table`) this is off, since `|` there is a column rule. Double danda variants `।।` -> `॥` |
| No destructive cleaning | no stripping of combining marks, nukta (U+093C), candrabindu or the Marathi `ळ`; no transliteration; a property test checks that normalisation is idempotent and never deletes Devanagari letters or marks |
| Legacy-font text layers (F2) | `text_layer_quality(text, expected_lang)` flags: U+FFFD / private-use characters, Latin-1 "mojibake" density on a page whose source language is mr, Devanagari orthography violations (a word starting with a dependent vowel sign or virama, repeated vowel signs). Below `ocr.text_layer_min_quality` the page is OCRed even if it has more than 20 characters. `ocr.mode: auto` now means "empty **or** garbled" |

### 4.4 Language identification (`agri/core/language.py`)

The reference has no language ID, and therefore no script-range trap to remove. It is designed fresh:

- `detect(text) -> {"lang": "mr"|"hi"|"en"|"mixed"|"unknown", "confidence", "script_share": {...}}`.
- Step 1: share of letters per script (Devanagari / Latin / other). Latin only -> `en`; both >= 20% -> `mixed` (with
  the Devanagari part sub-classified); fewer than ~20 letters -> `unknown`.
- Step 2 (Devanagari part): **`lingua-language-detector`** restricted to {Marathi, Hindi, English}. It is offline,
  has no model download, is Apache-2.0, and its `detect_multiple_languages_of` handles mixed text. Marathi support is
  VERIFY(tech): an import check plus labelled synthetic sentences in Phase 3.
- Step 3, a tie-breaker and fallback if lingua is not installed: a small lexical score from high-frequency function
  words and endings that differ between Marathi and Hindi (for example Marathi `आहे`, `आणि`, `च्या`, `मध्ये`, `ळ` vs
  Hindi `है`, `और`, `के`, `में`). VERIFY(language).
- Uses: OCR language choice (§4.1), the page `language` field (trace + unit dict), the per-source language check
  against the manifest (warns when a source declared `en` turns out to be mostly Marathi), and the query answer
  language (§4.7).
- Not used to drop text: a misdetection must never remove content.

### 4.5 Retrieval / ranking

No embeddings or vector store exist; "retrieval" is `score_unit` keyword-plus-number ranking. Changes:
- Marathi keywords from the profile (above).
- Match on `clean()`ed text so Devanagari digits count as numbers. `score_unit` uses `\d`, which in Python already
  matches Devanagari digits, so the change is behaviour-neutral for ASCII.
- Characterization tests lock in the reference ranking for English pages before anything changes.

### 4.6 LLMs and Marathi

| Component | Reference | Risk for Marathi | Plan |
|---|---|---|---|
| Agent / query LLM | Ollama `qwen2.5:7b` | Marathi is not among the languages Qwen2.5 documents as supported (VERIFY(tech)) | keep for parity (config only); Phase 4 records a small synthetic Marathi probe (does it copy Devanagari quotes verbatim? does it call tools from a Marathi question?). Alternatives to evaluate as a config change only: Gemma 3 or another model with documented Marathi coverage available in Ollama; chosen with the user, Tier C |
| Extractor | HF `Qwen2.5-1.5B-Instruct` + Gujarat LoRA, default backend `hf` | the reference reports base F1 0.000 without the adapter; the adapter was trained on English Gujarat text | default backend `ollama` until a Maharashtra adapter is trained (decision 9); `adapter_repo: ""` disables the adapter path cleanly (today an empty value would crash) |
| Translation before extraction | none | would break grounding (the quote must appear verbatim in the source unit) | **rejected by design**; extraction must quote the Marathi text as is |
| Grounding of query answers | `query_agent.NUMBER` matches ASCII digits only | a Marathi answer with Devanagari digits bypasses the check | answer `clean()`ed before number scanning (Tier A fix, regression test) |

### 4.7 UI and output

- i18n: `agri/i18n/en.yaml`, `agri/i18n/mr.yaml` hold every user-facing CLI message (status lines, errors, prompts).
  The language is chosen by `AGRI_UI_LANG` (default `en`), so no new CLI flag is added. Marathi strings are
  VERIFY(language).
- Query answers: the system prompt adds "answer in the language of the question". Numbers stay grounded (§4.6).
- Fonts and figures: `make_figures.py` uses `Noto Sans Devanagari` when available, then `Nirmala UI` (Windows), then
  falls back with a warning; the Windows-only `Calibri` is replaced (F26). Matplotlib's default text engine may not
  shape Devanagari conjuncts correctly (VERIFY(tech)): checked on a synthetic chart in Phase 3. If shaping is wrong,
  `mplcairo` (raqm shaping) becomes the figure backend, or the labels are rendered by Pillow with raqm.
- PDF/CSV exports: UTF-8 with BOM for CSV (Excel shows Devanagari correctly); no PDF output exists in the reference.

### 4.8 New dependencies (pinned in Phase 3 after a clean install)

| Package | Use | Licence |
|---|---|---|
| `pytesseract`, `pillow` | already optional in the reference; become required for the OCR tests | Apache-2.0 / HPND |
| `opencv-python-headless`, `numpy` | preprocessing | Apache-2.0 / BSD |
| `lingua-language-detector` | language ID | Apache-2.0 |
| Tesseract 5 binary + `mar`, `eng`, `hin`, `osd` (+ optional `script/Devanagari`) from tessdata_best | OCR | Apache-2.0; **download needs your approval** |
| Noto Sans Devanagari | fixtures and figures | SIL OFL 1.1; **download needs your approval** (Windows' `Nirmala UI` can render the synthetic fixtures meanwhile; it is not redistributed) |

## 5. Data-source manifest: `data/sources/maharashtra_sources.yaml`

One entry per source. Fields from the brief plus what the existing registry needs, so `config.sources()` keeps its
return shape and the DB `sources` table is unchanged.

```yaml
sources:
  - id: MH01                     # assigned in the order of the user's list
    name: TODO(data)
    publisher: TODO(data)
    url: TODO(data)              # landing page
    data_url: null               # direct file/API URL when stable
    language: en                 # en | mr | mixed
    format: pdf                  # pdf | scan | image | csv | xlsx | html | json
    access: download             # api | download | scan
    license: TODO(data)          # licence text / name as published
    license_status: gov_unstated # open | gov_unstated | restricted | team_created   (DB enum)
    robots_checked: false        # set true after reading robots.txt / terms
    approved: false              # user approval to download (operating rule)
    ingest_adapter: {agent: document_agent, profile: null}   # profile name once written
    ocr_profile: prose           # prose | table | sparse (PSM choice), PDFs/scans only
    schema: [area, production, yield]   # variables it is expected to produce
    status: TODO(data)           # done | partial | pending | superseded | TODO(data)
    notes: ""
```

- **Loader mapping** (`config.sources()` / `inventory_sources()` keep their signatures): `format` -> `modality`,
  `ingest_adapter.agent` -> `agent`, `status: TODO(data)` -> `pending` (DB enum), `license` -> `license_note`.
  `reference:` entries (LGD, EXT) stay in `configs/sources.yaml`.
- Validation at load: unique ids, enum values, `approved: true` requires `robots_checked: true` and a non-TODO licence.
  `run.py sources` prints unapproved and TODO entries.
- **Drop-in rule:** a new source becomes ingestible by (1) filling its entry, (2) either relying on the generic agent
  (LLM extraction / column mapping) or adding `table_specs.yaml` entries or a profile module with the reference's
  interface, and (3) adding its eval cases. No pipeline code changes.

## 6. Open VERIFY / TODO(data) items

| # | Item | Kind | Blocks |
|---|---|---|---|
| V1 | District list (36) with LGD district codes and the official English names | official | `districts.yaml`, location seeding, spatial tests on real names |
| V2 | Renamed districts: official old -> new names and dates | official | alias table. Pairs I recall, **not to be used until sourced:** Aurangabad -> Chhatrapati Sambhajinagar, Osmanabad -> Dharashiv, Ahmednagar -> Ahilyanagar |
| V3 | The 6 revenue divisions and their districts | official | `districts.yaml: division`, `regions` |
| V4 | Agro-climatic zones and their districts | official | `districts.yaml: region` |
| V5 | IMD meteorological subdivisions and district mapping | official | `imd_subdivision` |
| V6 | Crop calendar: Kharif/Rabi/Summer windows, agricultural-year convention used by Maharashtra sources | official | `seasons` |
| V7 | LGD state code | official | state row |
| V8 | State bounding box (or derive from verified HQ coordinates) | official | schema CHECK, Open-Meteo guard |
| V9 | Crop list and Marathi crop names/synonyms as written in the sources | official + language | `crops.yaml` |
| V10 | Marathi unit words, ranking keywords, season words, CLI strings | language | profile, i18n |
| V11 | Official Marathi district names (LGD local names) and transliteration variants seen in sources | official + language | aliases |
| V12 | District HQ / town coordinates (role of GJ14) | official / data | `locations` lat/long, `districts_near` |
| V13 | District boundary file and its licence | data | figures only |
| V14 | Marathi ability of `qwen2.5:7b` / 1.5B | tech | §4.6 |
| V15 | lingua Marathi/Hindi separation on real text | tech | §4.4 |
| V16 | Matplotlib Devanagari shaping | tech | §4.7 |
| D1 | **The Maharashtra source list** (name, publisher, URL, format, licence) | data | manifest, adapters, eval, prompts' source hints |
| D2 | Real scans to calibrate OCR thresholds and preprocessing presets | data | §4.1 thresholds |
| D3 | Training data for a Maharashtra LoRA adapter; eval cases and gold labels | data | Tier C |

## 7. Test strategy

| Layer | What | Needs |
|---|---|---|
| Ported unit tests | `test_core.py` + the 5 corpus-free regression tests, verbatim | nothing |
| Synthetic pipeline tests | the reference's `test_pipeline` flows (ingest -> validate -> persist -> query tools -> trace) on `tests/fixtures/synthetic_*`: a synthetic state profile, districts named `Synthetic District A/B` with fake LGD codes in the 9000 range and synthetic coordinates, a synthetic CSV/XLSX, a synthetic Open-Meteo JSON, synthetic English and Marathi text PDFs and scanned-style images | `AGRI_STATE_PROFILE`, `AGRI_SANDBOX` |
| Normalisation and language | golden tables (NFC, ZWJ/ZWNJ cases, danda, digits), property tests (idempotence, no Devanagari letter loss), language-ID labelled sentences (mr/hi/en/mixed) written for the test, not sourced | nothing |
| Preprocessing | pure-array tests: deskew recovers a known angle, binarisation on a synthetic gradient, the shirorekha survives the pipeline, DPI rescale factors | numpy/opencv |
| OCR integration | `@pytest.mark.ocr`, skipped with a clear reason when Tesseract or `mar` is missing: character error rate on synthetic rendered pages against their known text, confidence present, low-confidence flag on degraded pages, timeout, missing-pack message (empty tessdata dir) | Tesseract + packs |
| Characterization (Phase 4) | golden outputs for every Tier A function before refinement | - |
| Adversarial (Phase 5) | blank/corrupt/rotated/huge images, empty and 1-character text, mixed Marathi-English-digit strings, missing tessdata, unwritable output dir, very long inputs | - |
| Tier C (real data) | marked `@pytest.mark.real_data`, skipped until D1 is filled; listed in `03_pending_data_work.md` | real files |

Fixture rule: every generated file is named `synthetic_*`, lives under `tests/fixtures/`, and is created by a committed
script (`tests/fixtures/make_synthetic.py`) so it can be regenerated. Nothing synthetic goes under `data/`.

## 8. Risks

| # | Risk | Likelihood / impact | Mitigation |
|---|---|---|---|
| R1 | Qwen models handle Marathi poorly; extraction quality collapses on Marathi pages | high / high | grounding still rejects invented numbers; Phase 4 probe; model swap is config-only; Tier C evaluation on real data |
| R2 | Legacy-font PDFs (Kruti Dev, Shree-Lipi, etc.) produce garbled text layers that look valid | high / high | `text_layer_quality` forces OCR; thresholds calibrated on real files (D2) |
| R3 | OCR thresholds and presets tuned on synthetic pages do not transfer to real scans | high / medium | the thresholds are explicitly placeholders; low-confidence is flagged, not dropped, except below the reject floor |
| R4 | Hard-coded Gujarat assumptions missed by the scan (implicit layout, ordering) | low / medium | the synthetic pipeline runs with a *non-Gujarat, non-Maharashtra* synthetic profile, which surfaces any leftover coupling |
| R5 | District name ambiguity (division vs district of the same name, e.g. a division named after its HQ district; renamed vs old name in one table) | medium / medium | district aliases resolve first (reference order); division names go only into `regions` with an explicit "division" suffix key; tests with synthetic look-alike names |
| R6 | Spatial region match is a substring test (F25): text containing the state name silently becomes the state | medium / low | kept for parity now; Phase 5 finding with a regression test |
| R7 | `_unit_written` uses `\w` boundaries; Devanagari vowel signs and virama are not `\w` in Python. Checked on Python 3.13: `टन` matches inside `टनांचे` | confirmed / low | Phase 5 finding with a regression test (Marathi-aware boundary) |
| R8 | Schema CHECK on bbox frozen at creation; profile edits need a rebuild | low / low | documented; `run.py status` warns when the DB was built with a different bbox |
| R9 | Tesseract not installed on this machine yet | certain / blocks OCR tests | the OCR tests skip with a message; the rest of the suite is unaffected; install after approval |
| R10 | Scope creep from "upgrades" (image input, i18n) | medium / medium | each listed here for approval; nothing else added |
| R11 | Licences of the Maharashtra sources unknown | certain / blocks ingest | manifest `approved` / `robots_checked` gates; restricted files kept out of Git as in the reference |

## 9. Phase 3 build order (after approval)

1. Copy the reference without `.git` and without data/deliverables (§3.4); commit "chore: import reference code".
2. Renames and identity (§1); commit.
3. State profile + loader + hoists (§2); synthetic profile; commit per area (storage, agents, tools, cli).
4. Manifest + loader mapping (§5); commit.
5. Normalisation and language ID (§4.3-4.4) with tests; commit.
6. Preprocessing and OCR wrapper (§4.1-4.2) with tests; commit.
7. i18n, figures, query-answer language (§4.7); commit.
8. Synthetic fixtures + synthetic pipeline tests; full suite green (OCR tests skipped if Tesseract absent); tag `v0-replica`.
