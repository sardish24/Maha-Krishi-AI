# Phase 7, Step 1: data coverage matrix

What every part of this system reads, which source filled it in the Gujarat build, and what Maharashtra needs.
Derived from the code (`db/schema.sql`, `configs/*.yaml`, `agri/storage/db.py`, `agri/agents/*.py`), the audit
(`docs/01_gujarat_audit.md` §4) and the Gujarat database dump (`../reference/AI-Agriculture-Gujarat/db/dump/`,
loaded into memory only). Named Maharashtra sources and their availability: `docs/06_data_source_catalogue.md`.

## 0. What the system can hold (this limits what any data can do)

| Fact | Where in the code | Consequence for data collection |
|---|---|---|
| Only **numeric observations** are stored: variable, value, unit, crop, variety, place, period, quote | `observations` table, `core/observation.py` | Text (advice, pest schedules, scheme rules) is kept only as page text for trace-back, never answered from |
| 50 variables, fixed vocabulary with plausibility bounds | `configs/variables.yaml` | A value whose variable is not listed is rejected. No price, wage, cost, MSP, soil, groundwater, reservoir level, pest, insurance or credit variable exists |
| Places: `state`, `district`, `town` only | `locations.level` CHECK | Taluka, revenue circle and village figures cannot be stored at their level; a taluka name either fuzzy-matches a town of the same name or is rejected |
| Crops must be in `configs/crops.yaml` (for model proposals) | `observation.validate` | Maharashtra crops not listed (e.g. horticulture crops) are rejected |
| Periods: day, month, season, agricultural/fiscal year, range | `core/periods.py`, state profile `seasons` | Season-first Marathi forms ('खरीप २०२३-२४') are rejected today (D-2) |
| No embeddings, vector store or retrieval model | audit §2 | Retrieval is keyword ranking of pages (`document_agent.score_unit`) and SQL |
| Answer check: numbers only | `query_agent.ungrounded_numbers` | Names, dates, eligibility and advice in an answer are not checked |

## 1. The 14 Gujarat sources (plus reference data)

Observations counted from the Gujarat dump. Question types are those of the reference's `db/sample_queries.yaml`
(Q01-Q10: spatial, temporal, spatio-temporal, provenance) and its eval cases.

| ID | Source | Publisher | Type | Lang. | Adapter (agent / profile) | Fills | Rows in dump | Question types |
|---|---|---|---|---|---|---|---|---|
| GJ01 | Area/production/yield workbooks | Directorate of Agriculture, Gujarat | XLSX | en | tabular / `gj01_dag_apy_workbook` | `area`, `production`, `yield` by crop, season, district, 2017-18 to 2024-25 | 57,525 | temporal trends, district rankings, region totals (Q02-Q04, Q06, Q07) |
| GJ02 | Grain APY (data.gov.in) | MoA&FW via OGD | CSV | en | tabular / LLM column mapping | would fill APY | 0 (HTTP 403, needs key) | - |
| GJ03 | Oilseed APY (data.gov.in) | MoA&FW via OGD | CSV | en | as GJ02 | would fill APY | 0 | - |
| GJ04 | Agmarknet prices | DMI / MoA&FW | JS portal | en | web_api / none | nothing: **no price variable** | 0 | none |
| GJ05 | CEDA mirror of Agmarknet | Ashoka Univ. | web | en | none | superseded | 0 | none |
| GJ06 | Variety report 2004-17 | Junagadh Agri. Univ. | PDF (text) | en | document / `gj06_jau_variety_table` | `pod_yield`, `kernel_yield`, `oil_yield` per variety, **no period** | 15 | provenance (Q10) |
| GJ07 | Variety web page | Navsari Agri. Univ. | HTML | en | document / `gj07_nau_variety_table` | `grain_yield`, `seed_yield`, `fruit_yield` | 4 | variety lookup |
| GJ08 | Rabi crop-type map 2019-20 | ICRISAT | PDF | en | document / `gj08` via `district_tables` | rabi `area` irrigated/rainfed, `fallow_land` | 475 | spatial (remote sensing area) |
| GJ09 | Daily district rainfall | IMD Ahmedabad | PDF (daily) | en/hi | web_api / `gj09_imd_specified_period_rainfall` | `rainfall`, `rainfall_normal`, `rainfall_departure` per district/day | 204 (2 days) | current rainfall, departure from normal |
| GJ10 | District profile 2019 + indicator sheets 2024-25 | DES Gujarat | PDF | en | document / `gj10_district_tables`; sheets by LLM | land use (9 vars), annual rainfall, micro irrigation, cold storage, markets | 816 (profile only) | provenance (Q08), spatial share (Q09) |
| GJ11 | Scribd coordinate list | user upload | PDF | en | none | superseded (restricted) | 0 | - |
| GJ12 | Gujarati journal article | journal | PDF (Gujarati) | gu | document / LLM | would fill production in Gujarati units | 0 (restricted) | the only local-language source |
| GJ13 | ERA5 daily archive | Open-Meteo | JSON API | en | web_api / `gj13_open_meteo_daily` | `rainfall`, `temperature_max/min`, `wind_speed_max`, `solar_radiation`, `et0` per HQ/day, monsoon 2023-24 | 48,312 | monsoon rainfall rankings (Q01), monthly comparison (Q05), rainfall vs yield (Q07) |
| GJ14 | Team coordinate list | team (Census + latlong.net) | CSV | en | read by `db._seed_locations` | `locations` (283 towns + HQ points), `location_aliases` | - | `districts_near` (Q02), `find_location` |
| LGD | District list, state code 24 | NIC / MoPR | JSON | en + local | `db._seed_locations` | `locations.lgd_code`, `name_gu` | 34 districts | every district question |
| Boundaries | District TopoJSON (Datameet) | Datameet | TopoJSON | en | `scripts/make_figures.py` only | map figures | 33 polygons | none (figures) |

## 2. Module-by-module needs

### 2.1 `db/schema.sql` and `agri/storage/db.py`

| Table / column | Filled from | Empty without | Maharashtra needs |
|---|---|---|---|
| `sources.*` | `configs/sources.yaml` + manifest | the manifest (`sources: []` today) | `data/sources/maharashtra_sources.yaml` entries |
| `variables.*` | `configs/variables.yaml` | - (filled) | new variables only if new data types are taken in |
| `locations` state row, `lgd_code` | state profile `lgd_state_code` | LGD state code | LGD state code (V7) |
| `locations` districts: `lgd_code`, `name` | LGD JSON | LGD district list | LGD district list (V1) **blocks seeding** |
| `locations.name_mr` | `districts.yaml: mr` (LGD local name) | official Marathi names | LGD local names (V11) |
| `locations.region` | `districts.yaml: region` | zone/division list | agro-climatic zones or divisions (V3, V4) |
| `locations.imd_subdivision` | `districts.yaml` | IMD district-to-subdivision mapping | IMD subdivision map (V5) |
| `locations.latitude/longitude` | coordinates CSV (GJ14 role) | coordinates list | HQ and town coordinates (V12); also sets the bbox CHECK (V8) |
| `location_aliases` | LGD names, `aliases`, towns | rename notifications | official old/new district names (V2), spelling variants seen in sources |
| `documents`, `source_units`, `runs`, `steps` | each ingest | - | any source |
| `observations.crop` | source + `crops.yaml` | crop list | Maharashtra crop list with Marathi names as printed (V9) |
| `observations.variety` | variety tables (GJ06/07) | variety releases | university variety release lists |
| `observations.season` | source period text + `seasons` | season calendar | Maharashtra season windows (V6) |
| `observations.*` per variable group | see §3 | | |

### 2.2 `configs/districts.yaml` and the state profile
`districts.yaml` needs, per LGD code: `name`, `mr`, `region`, `imd_subdivision` and `aliases`. **Every LGD code
must have an entry or seeding stops with an error.** The state profile needs `lgd_state_code`, `bbox`, `regions`,
`seasons`, Marathi `keywords`, `unit_aliases`, `location_noise_words`, `source_roles` (`weather_api`,
`daily_rainfall`, `coordinates`, `build_order`) and `prompts.query_*` hints. All are TODO(data) today.

### 2.3 `agri/agents/spatial_agent.py` and `tools/location_resolver`
- Needs the alias table (LGD names, Marathi names, renamed districts, transliterations), `regions` keys (a place
  naming a region goes to the state row) and coordinates for `districts_near` (haversine on HQ points).
- **No map or boundary data is read at run time.** The boundary file is used only by `scripts/make_figures.py`.
- No taluka or village resolution: sub-district names in Maharashtra sources need a taluka list to be at least
  recognised. Without one they are rejected, which is correct but silent about the lost data.

### 2.4 Answer checking (`query_agent.ungrounded_numbers`)
It compares each number in the answer with the numbers in the tool results and the question (with lakh, crore and
thousand scaling, plus differences and percentage changes of any two). **It needs no reference values of its own.**
What it needs is the database itself. Correctness against truth is measured only offline by `eval/run_eval.py`
against hand-checked `eval/cases/*_cases.json`, and by `answer_must_contain` in `db/sample_queries.yaml`.

### 2.5 OCR path (`tools/pdf_extractor`, `preprocess.py`, `core/language.py`)
It needs real scanned Marathi and English pages to calibrate `ocr.min_confidence`, `reject_below` and
`text_layer_min_quality`, and to compare preprocessing presets (D2, D-3). It also needs Marathi unit words and
period forms as printed (D-2) and real Marathi/Hindi pages to check language ID (V15). Tesseract `mar`/`eng`
language data is a software download, not a data request.

### 2.6 Retrieval and extraction (`document_agent`, `llm_extractor`, `tabular_agent`)
Page ranking uses English and state-profile Marathi keywords and the count of numbers on a page. It needs the
Marathi keyword list checked against real documents. A LoRA adapter (optional) needs gold labels from real
Maharashtra documents (D3). No embedding model needs data.

## 3. Coverage matrix

Cell legend: **F** filled, **P** partial, **E** empty, **-** source does not apply. The "Gujarat" column is the
state of the Gujarat build; "Maharashtra needs" is the kind of source that fills the row (named sources in 06).

| Row (table / variable group / capability) | GJ01 | GJ08 | GJ09 | GJ10 | GJ06/07 | GJ13 | GJ14/LGD | Gujarat | Maharashtra needs |
|---|---|---|---|---|---|---|---|---|---|
| `locations` districts, LGD codes, local names | - | - | - | - | - | - | F | F | LGD district list and local names |
| `locations` regions | - | - | - | - | - | - | F (`districts.yaml`) | F | divisions / agro-climatic zones |
| `locations` IMD subdivision | - | - | - | - | - | - | F | F | IMD subdivision mapping |
| `locations` coordinates (HQ, towns) | - | - | - | - | - | - | F (283) | F (Vav-Tharad missing) | HQ/town coordinate list |
| `location_aliases` renamed districts | - | - | - | - | - | - | P | P | rename notifications |
| Taluka / circle / village level | - | - | - | - | - | - | - | **E (no level)** | taluka list + new level (capability) |
| Crop `area`, `production`, `yield` (district, season, year) | F | P (rabi 2019-20) | - | - | - | - | - | F 2017-25 | state APY statistics by district |
| Crop APY at taluka level | - | - | - | - | - | - | - | E | needs new capability |
| Variety yields (`pod/kernel/oil/grain/seed/fruit_yield`) | - | - | - | - | P (19 rows, no period) | - | - | P | university variety release reports |
| Daily district rainfall, normal, departure | - | - | F (2 days) | - | - | - | - | P | IMD Mumbai/Pune daily district rainfall (new parser) |
| Annual district rainfall | - | - | - | F (2018, 2019) | - | - | - | P | DES/agriculture rainfall statistics |
| Daily weather (`temperature_*`, `wind`, `solar`, `et0`) | - | - | - | - | - | F (HQs, monsoon 2023-24) | - | F | Open-Meteo (open) or station data |
| Land use (9 variables) | - | P (`fallow_land`) | - | F (2015-16) | - | - | - | F, one year | land-use statistics by district |
| `micro_irrigation_area/_farmers` | - | - | - | F (to 2019) | - | - | - | F | micro-irrigation statistics |
| Irrigated area by source (`gross/net/canal/well/other`) | - | - | - | **E** | - | - | - | **E** (defined, no rows) | irrigation statistics |
| `fertilizer_consumption` | - | - | - | **E** | - | - | - | **E** | fertilizer statistics |
| `dam_count`, `dam_storage_capacity` | - | - | - | **E** | - | - | - | **E** | WRD dam register |
| `milk_production`, `livestock_count` | - | - | - | **E** | - | - | - | **E** | animal husbandry / livestock census |
| Cold storage, market committees, market yards | - | - | - | F (2019) | - | - | - | F, one year | marketing board / DES |
| Market prices and arrivals | - | - | - | - | - | - | - | **E (no variable)** | needs new capability |
| MSP, cost of cultivation, wages, input prices | - | - | - | - | - | - | - | **E (no variable)** | needs new capability |
| Sugarcane crushing, recovery, FRP | - | - | - | - | - | - | - | E (sugarcane APY only) | needs new capability (beyond APY) |
| Soil (nutrients, pH, soil maps) | - | - | - | - | - | - | - | **E (no variable)** | needs new capability |
| Groundwater levels, reservoir storage | - | - | - | - | - | - | - | **E (no variable)** | needs new capability |
| Remote-sensing crop area | - | P | - | - | - | - | - | P | MRSAC / ICRISAT-type reports (as `area`) |
| Agronomy advice, package of practices | - | - | - | - | P (pages kept for trace-back only) | - | - | **E (no text answers)** | needs new capability |
| Pest surveillance and advice | - | - | - | - | - | - | - | **E** | needs new capability |
| Schemes, insurance, credit | - | - | - | - | - | - | - | **E** | needs new capability |
| Agromet advisories (text) | - | - | - | - | - | - | - | **E** | needs new capability |
| Local-language documents through OCR | - | - | - | - | - | - | - | **E** (GJ12 never ingested; OCR never run) | Marathi scans for calibration and ingest |
| Evaluation gold (`eval/cases`, sample queries) | used | used | used | used | used | used | used | F (Gujarat) | new Maharashtra gold (doc 08) |
| District boundary file (figures) | - | - | - | - | - | - | - | F (33 of 34 districts) | boundary file and licence |

## 4. Silent gaps (no data even in Gujarat)

1. **Ten defined variables never stored:** `fertilizer_consumption`, `gross/net/canal/well/other_source_irrigated_area`,
   `dam_count`, `dam_storage_capacity`, `milk_production` and `livestock_count`. They came from the GJ10 indicator
   sheets via the LLM extractor, used only for evaluation; the dump has no rows. A question on them gets an empty
   result.
2. **Variety yields have no period and no place** (19 rows). "Best variety for district X" cannot be answered.
3. **Daily rainfall is a snapshot:** `run.py imd` stores only the days that were downloaded (2 days in the dump).
   History has to come from an archive.
4. **Land use is a single year (2015-16)**, and markets and cold storage are 2019 only. A "latest" question returns
   stale values without saying so; only the period columns show it.
5. **ERA5 weather covers only monsoon 2023-24** at HQ points. It is model data, not station data.
6. **No price, soil, water, pest, scheme or advisory data model.** These question types fail whatever data arrives.
7. **No sub-district level.** Maharashtra statistics and rainfall are often by taluka or revenue circle.
8. **The OCR path and local-language extraction never ran** on a real document in Gujarat (GJ12 was not ingested).

## 5. Failure modes from thin or stale data

| Failure | Cause | Where it shows | Guard needed |
|---|---|---|---|
| District not found | renamed district (old name in older PDFs, new name in questions, or the reverse) | `spatial_agent` rejection; `find_location` empty | aliases from official rename notifications (V2) |
| Values silently lost | taluka or circle tables | rejected rows, counted in `runs.records_rejected` | taluka list; capability decision |
| Crop rejected | a Maharashtra crop not in `crops.yaml`, or a Marathi crop name not in its synonyms | validation reason `crop not in vocabulary` | crop list as printed in the sources (V9) |
| Wrong or missing season | Marathi season-first period text; a state calendar different from the national one | period parse failure (D-2) | season calendar (V6), real period samples |
| Revised figure ignored | advance estimates later revised; the first value is kept (D-6) | stale number answered with provenance | decision D-6; edition metadata |
| Superseded scheme answered as current | a scheme document with no end date | n/a today (no scheme data) | status and dates in the catalogue; doc 08 traps |
| Old values reported as latest | one-year profile tables | query agent picks the only year | sources with time series; prompt hint |
| OCR garbage stored | uncalibrated thresholds on real scans | low-confidence pages | calibration scans (D2) |
| Out-of-state place accepted | missing bbox (null) allows any coordinates | coordinate seeding | state bbox (V8) |
| Units misread | Marathi unit words not in `unit_aliases` | rejected values | unit words as printed |
