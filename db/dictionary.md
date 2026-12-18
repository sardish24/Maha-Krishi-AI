# Data dictionary

Database: SQLite (`db/agriculture.sqlite`, built by `python run.py build` or restored from
`db/dump/agriculture.sql.gz` with `python run.py restore`). Schema: [`db/schema.sql`](schema.sql).

## Tables

| Table | One row per | Key | Filled by |
|---|---|---|---|
| `sources` | inventory source (GJ01–GJ14) plus reference sources (LGD, EXT) | `source_id` | `configs/sources.yaml` |
| `variables` | measured quantity (area, production, rainfall, …) | `variable` | `configs/variables.yaml` |
| `locations` | state, district (LGD code) or town (GJ14) | `location_id` | LGD web service + `configs/districts.yaml` + GJ14 |
| `location_aliases` | spelling of a place (English variants, Gujarati, towns) | `alias_key` | same as above |
| `documents` | downloaded file or API response | `document_id` = SHA-256 of the bytes | fetch tool |
| `source_units` | page / sheet row / JSON day / HTML row kept for trace-back | (`document_id`, `locator`) | agents |
| `runs` | one pipeline run (one input) or one question to the query agent | `run_id` (UUID) | supervisor |
| `steps` | one decision or tool call inside a run (the trajectory) | (`run_id`, `seq`) | trace recorder |
| `observations` | one extracted fact | `obs_id`; unique `fact_key` | supervisor after validation |
| view `facts` | observation joined with location and source | – | used by the query agent |

Relationships: `observations.source_id → sources`, `observations.document_id → documents`,
`observations.run_id → runs`, `observations.location_id → locations`, `observations.variable → variables`,
`locations.parent_id → locations` (town → district → state), `steps.run_id → runs`.

## `observations` fields

| Field | Meaning | Example |
|---|---|---|
| `obs_id` | row id | 28851 |
| `fact_key` | SHA-1 of the natural key (source, variable, crop, variety, location, period start/end, measure); prevents duplicates across re-downloads and overlapping workbook editions | – |
| `source_id` | inventory source | `GJ10` |
| `document_id` | SHA-256 of the original file the value was read from | `675deb…` |
| `run_id` | run that stored the fact | UUID |
| `agent` | agent that extracted it | `document_agent` |
| `method` | how: `profile:<name>` (fixed code), `llm:<model>` or `llm:<model>+adapter` (model), `llm-mapping:<model>` (model mapped columns, code read cells) | `profile:gj10_district_tables` |
| `crop`, `variety` | as stated, crop names normalised with `configs/crops.yaml`; `missing` if not applicable/stated | `Groundnut`, `GJG-31` |
| `location_raw` | place text exactly as in the source | `Arvalli` |
| `location_id` | resolved location (`GJ`, `D<LGD code>`, `T<n>`) | `D672` |
| `period_raw` | period as stated (normalised spelling) | `2023-24 Kharif` |
| `period_start`, `period_end` | ISO dates derived from the period (conventions below) | `2023-07-01`, `2023-10-31` |
| `season` | Kharif / Rabi / Summer or NULL | `Kharif` |
| `granularity` | day, month, season, agricultural_year, fiscal_year, year, range, missing | `season` |
| `variable` | controlled vocabulary (`variables` table) | `production` |
| `value_raw`, `unit_raw` | number and unit exactly as in the source | `6941.58`, `100 t` |
| `value`, `unit` | value converted to the variable's canonical unit; NULL when the source cell is blank | `694158`, `t` |
| `locator` | where in the document: page/table/row/column, sheet!cell, JSON pointer, HTML row | `page:44/table:8/sn:5/column:4` |
| `page` | physical PDF page (NULL for non-PDF) | 44 |
| `quote` | exact source text containing the value | `5 Banaskantha 15090 22607 206626 351465` |
| `qualifiers` | JSON with extra context (measure, sheet, IMD code, original crop name, data origin) | `{"measure": "cumulative since 2005-06"}` |
| `created_at` | UTC time stored | – |

## Identifiers

* **Districts**: official LGD district codes from the Local Government Directory web service
  (`data/reference/lgd_gujarat_districts.json`, 34 districts incl. Vav-Tharad created in 2025).
  `location_id = 'D' || lgd_code`.
* **Towns**: the 283 places of the team's coordinate list (GJ14), linked to their district.
  The Census codes in that file repeat and are not used as identifiers.
* **Documents**: SHA-256 of the original bytes; every file is listed in `data/manifest.csv`.

## Units (canonical unit per dimension)

area `ha`, mass `t`, yield `kg/ha`, depth/rainfall `mm`, temperature `°C`, speed `km/h`,
radiation `MJ/m²`, percent `%`, counts `count`, volume `MCM`. Source scales such as DAG's
`"00" ha` (= 100 ha), DES `'00 MT.` (= 100 t) and `'000 MT.` are converted explicitly
(`agri/core/units.py`). A unit of the wrong dimension is rejected, never guessed.
DAG cotton production is reported in bales of 170 kg at an unstated scale and is rejected.

## Periods

| Text | Start | End |
|---|---|---|
| `2020-21` (agricultural year) | 1 Jul 2020 | 30 Jun 2021 |
| `2020-21 Kharif` | 1 Jul 2020 | 31 Oct 2020 |
| `2020-21 Rabi` | 1 Nov 2020 | 31 Mar 2021 |
| `2020-21 Summer` | 1 Apr 2021 | 30 Jun 2021 |
| `2018-19` declared fiscal (e.g. scheme achievements) | 1 Apr 2018 | 31 Mar 2019 |
| `2024-07-01` | that day | that day |
| `2019` | 1 Jan 2019 | 31 Dec 2019 |
| `missing` | NULL | NULL |

A variety's release or invention year is never used as the observation period.

## Missing values

`missing` is written explicitly for crop, variety, location or period when the source does
not state them, and `value_raw='missing'` (value NULL) when a cell is blank (e.g. IMD
districts with no reported rainfall). Facts with a missing location or period are never
merged with facts from other documents.

## Validation rules (applied before any row is stored; counted in M15)

1. Required fields present (or explicitly `missing`).
2. Variable in the vocabulary; unit recognised and of the variable's dimension.
3. Value numeric and inside the variable's plausible range (`configs/variables.yaml`).
4. Period parsable into dates with the conventions above.
5. Grounding: the number appears in `quote`, and `quote` appears in the cited source unit.
6. Location resolves to the Gujarat reference (LGD district, GJ14 town or the state);
   places outside Gujarat (e.g. Daman, Diu) are rejected.

Rejected proposals are counted in `runs.records_rejected` and listed with reasons in the trace.
