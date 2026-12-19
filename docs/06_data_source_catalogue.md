# Phase 7, Steps 2-3: data source catalogue (Maharashtra)

Every source this system needs, with what was checked online on 19 December 2026 (read-only: web search and page
reads; nothing was downloaded for use, no API was called). Requirements come from `docs/05_data_coverage_matrix.md`.
Request wording for sources that are not open: `docs/07_authority_request_checklist.md`.

## How to read this catalogue

**Tag** (on every row):
- **VERIFIED**: the page or file was opened and the stated contents were seen. For PDFs, "seen" means the text
  was read (with PyMuPDF on a fetched copy) or the index page listing them was read.
- **LISTED**: seen in search results only, **or** opened but the contents could not be read (blocked with HTTP 403,
  certificate error, DNS failure, a JavaScript-only page, or a file over 10 MB). The reason is given.
- **UNCHECKED**: from general knowledge; the URL and the facts need checking.

**Availability:** `open` = open now; `open-hard` = open but hard to use (PDF tables, JavaScript portal, CAPTCHA,
no bulk export); `request` = must be requested; `paid`; `not-found` = not found online.
**OCR:** `no` = digital text layer; `check` = Devanagari text layer with problems (see F2 below) or not yet
seen; `yes` = scanned or image-based.
**Priority** (for farmers' questions, independent of the code): **P1** the system cannot answer properly without
it; **P2** large accuracy gain; **P3** nice to have.
**Code support today:** `yes` = existing tables, variables and levels hold it; `partial` = some of it;
`new: <what>` = needs a new capability (variable, level or text store). See 05 §0.
**Adapter:** the ingest route in this code (`docs/03_pending_data_work.md` §4).

IDs `MH01`... are used here, in 07 and in `data/sources/maharashtra_sources.yaml`. Only sources with code support
`yes` or `partial` are in the manifest (decision 43).

## Key findings from the checks

- **F1. Official district crop statistics are open and current.** The Commissionerate of Agriculture publishes
  district-wise area, production and productivity PDFs from 2005-06 to 2025-26, plus a 2026-27 first advance
  estimate. They have a text layer, area in "00" ha and production in "00" tonnes, with division subtotal rows
  ("Konkan Dn.") and spreadsheet errors (`#DIV/0!`) in cells. The layout is close to the Gujarat district-table
  sources, so `district_tables` + `table_specs.yaml` should fit (to be checked on the files).
- **F2. A Devanagari text layer can be present but wrong.** IMD's Marathi agromet bulletin and its 2024 climate
  statement extract as Unicode Devanagari, but the vowel signs come out in the wrong order ("ववभाग" for "विभाग",
  "ललए" for "लिए"). The current garbled-text check (decision 18) looks only for letters of another script, so these
  pages would pass as good text. **This needs a code decision before ingesting Marathi PDFs** (07 asks for originals;
  the 03 checklist §5 gets a new item).
- **F3. Old and new district names are both in use.** IMD's daily rainfall PDF (19 Dec 2026) prints AHILYANAGAR,
  CHH. SAMBHAJINAGAR, DHARASHIV and SHOLAPUR; the agriculture statistics of 2016-18 print Aurangabad, Osmanabad,
  Ahmednagar and Nasik. Aliases are P1.
- **F4. Out-of-state rows:** IMD's Konkan & Goa block includes North Goa and South Goa. The spatial agent rejects
  them (correct), but the rejections will show in every run.
- **F5. Advance estimates are revised** (first and third advance estimates sit beside the final figures for the same
  year). This makes decision D-6 (keep first / keep latest / keep both) a P1 decision, not a corner case.
- **F6. Several Maharashtra sources are below district level** (circle-wise rainfall, taluka-wise crop-cutting
  productivity, village crop survey). The code has no taluka or circle level (05 §0).
- **F7. Blocked or broken from a script** (a browser may work; recorded, not retried): data.gov.in (HTTP 403 on
  every page), ICAR-CRIDA (expired certificate), desagri.gov.in and CGWB (certificate errors), KCC Chakshu, ATARI
  Pune and KVK portal (DNS failure), MRSAC and ICRISAT DLD (timeouts), the VNMKV dryland recommendation PDF (HTTP
  404; its "Dryland Publications" page shows 0 items).

---

## Step 2: taxonomy (does the system need it?)

| # | Category | Needed? | What it feeds (05) |
|---|---|---|---|
| T1 | Administrative reference (LGD codes, local names, renames, taluka list, IMD subdivisions, zones, coordinates) | **Yes, first** | `locations`, `location_aliases`, `districts.yaml`, state profile; every question |
| T2 | Crop area, production, yield (district, season, year; advance estimates; crop-cutting; crop survey) | **Yes** | `area`, `production`, `yield` (GJ01/GJ10 slot) |
| T3 | Land use and irrigation statistics | **Yes** | 9 land-use variables, irrigated-area variables (empty in Gujarat) |
| T4 | Weather and climate (IMD district rainfall, state circle rainfall, ERA5, agromet advisories) | **Yes** | weather variables; advisories need a text store |
| T5 | Market prices, arrivals, MSP, costs, sugarcane, wages | Partly: market infrastructure yes; **prices need a new variable** | `market_committees`, yards, cold storage; prices `new` |
| T6 | Soil, groundwater, reservoirs | `new` except dam count and capacity | `dam_*` variables; soil and water `new` |
| T7 | Remote sensing and geospatial (state centre crop maps, boundaries, zones) | Partly | `area` (as GJ08); boundary file for figures only |
| T8 | Pests, diseases, plant protection | `new: text store` | pest advice questions (out of scope today) |
| T9 | Agronomy and advisory documents, variety releases | Variety yields yes; advice `new: text store` | variety variables; advice questions |
| T10 | Schemes, insurance, credit, government resolutions | `new: text store` | scheme questions (out of scope today) |
| T11 | Farmer queries and evaluation data | **Yes** (evaluation only) | `eval/cases`, `db/sample_queries.yaml` (doc 08) |
| T12 | Horticulture and allied sectors (milk, livestock, cold storage) | Yes | `milk_production`, `livestock_count`, cold storage; horticulture crops need `crops.yaml` entries |
| T13 | Post-harvest and market infrastructure | Yes | market yards, committees, cold storage |
| T14 | OCR calibration material (real Marathi and English scans) | **Yes** | OCR thresholds (D2), F2 above |
| T15 | Boundaries and coordinates | Coordinates yes; boundaries for figures | `latitude/longitude`, `districts_near`, `scripts/make_figures.py` |

---

## Step 3: catalogue of named Maharashtra sources

### T1. Administrative reference data

| ID | Source | Publisher | Tag | URL | Contents and coverage | Format, language | Licence | Availability | OCR | Priority | Code support | Adapter |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MH01 | LGD download directory | Ministry of Panchayati Raj (NIC) | VERIFIED | https://lgdirectory.gov.in/downloadDirectory.do | form for state, district, sub-district, village, block lists; Maharashtra in the dropdown; date-range fields | PDF, HTML, XLS, ODT (no CSV); English labels; local names not seen on the form | not stated | open-hard (CAPTCHA, one manual download) | no | **P1**: seeding stops without the district list | yes | `db._seed_locations` reads `data/reference/lgd_maharashtra_districts.json`; convert the XLS (proposal) |
| MH02 | LGD lists on data.gov.in (villages, local bodies) | MoPR via OGD | LISTED (HTTP 403) | https://www.data.gov.in/resource/local-government-directory-lgd-villages | village list; search snippet says updated monthly | CSV/API (not seen) | not seen | open-hard | no | P3: backup for MH01 | partial | as MH01 |
| MH03 | Sub-districts in Maharashtra (OSM wiki) | OpenStreetMap community | VERIFIED | https://wiki.openstreetmap.org/wiki/Subdistricts_in_Maharashtra | table of talukas: English and Marathi names, Census 2001/2011 codes, district; some Marathi names missing | HTML; en + mr | CC BY-SA 2.0 per page footer (seen in a summary, not verbatim) | open | no | P2: taluka names for aliases and for recognising taluka rows | partial (aliases; `new: taluka level`) | aliases in `districts.yaml`; not ingested |
| MH04 | Census 2011 Administrative Atlas, Maharashtra Vol. II | ORGI / DCO Maharashtra | VERIFIED | https://censusindia.gov.in/nada/index.php/catalog/35 | 2011 jurisdictions and boundary changes to sub-district level; Census 2001-2011 code concordance; published 2012 | PDF; English | "Rights: ORGI Map Division" | open | check | P3: history of boundary changes | partial | reference only |
| MH05 | District rename notifications (Aurangabad, Osmanabad 2023; Ahmednagar 2024) | Government of Maharashtra (Revenue) | LISTED (news reports; gazette text not seen) | https://www.deccanherald.com/india/maharashtra/maharashtra-govt-issues-notification-on-change-of-names-of-aurangabad-osmanabad-districts-2689050 | news of the notifications; dates differ between reports | news HTML | - | request (gazette copies) | check | **P1**: F3; `location_aliases` | yes | `aliases` in `districts.yaml` |
| MH06 | IMD subdivision of each district | IMD Mumbai | VERIFIED (via MH34) | https://mausam.imd.gov.in/mumbai/mcdata/Daily.pdf | the daily PDF groups districts under Konkan & Goa, Madhya Maharashtra, Marathwada (seen) and a fourth block (cut off in the part read) | PDF; English | not stated | open | no | **P1**: `imd_subdivision` | yes | `districts.yaml` |
| MH07 | Agro-climatic zones of Maharashtra (district list) | ICAR-ATARI Pune; Dept. of Agriculture | LISTED (DNS failure) | https://ataripune.icar.gov.in/Images/latest/agroclimaticzone.pdf | zone map; POCRA district plans cite zones as "MR-7" etc.; sources disagree on 3, 9 or 10 zones | PDF | not seen | request (official list) | check | P2: `region`, regional questions | yes | `regions`, `districts.yaml: region` |
| MH08 | District HQ and town coordinates | none official found | UNCHECKED | - | GJ14 role: HQ + towns with lat/long; no open official list found | - | - | not-found (team-compiled list possible, as Gujarat did) | no | **P1**: `districts_near`, bbox | yes | `input/Maharashtra_Location_Coordinates.csv` |
| MH09 | India district boundaries | DataMeet | VERIFIED | https://projects.datameet.org/maps/districts/ | district polygons from ECI data; "some shift in the data"; vintage not stated | Shapefile/GeoJSON; English | **conflict:** page says CC BY 2.5 India, repository README says CC BY 4.0 | open | no | P3: figures only | yes (figures) | `data/reference/boundaries/maharashtra.json` |
| MH10 | Marathi crop, unit and season words as printed | sources below (MH34, MH38) and requests | VERIFIED (examples seen in MH38) | https://mausam.imd.gov.in/mumbai/mcdata/advisory-marathi.pdf | Marathi agronomic text (crop names, doses) | PDF; mr | not stated | open | check (F2) | P2: `crops.yaml` synonyms, unit aliases | yes | `crops.yaml`, state profile |

### T2-T3. Crop statistics, land use and irrigation

| ID | Source | Publisher | Tag | URL | Contents and coverage | Format, language | Licence | Availability | OCR | Priority | Code support | Adapter |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MH11 | District-wise area, production and productivity (जिल्हानिहाय क्षेत्र, उत्पादन व उत्पादकता) | Commissionerate of Agriculture, Pune | VERIFIED | https://krishi.maharashtra.gov.in/Site/Common/ViewGr.aspx?Doctype=01ce19af-d065-4817-ac1a-71c1c0f8874d?MenuID=2911 | one PDF per year: seen 2005-06, 2010-11, 2012-13, 2015-16, 2016-17, 2017-18, 2025-26, 2026-27 first advance estimate (index page 1 of 6); kharif, rabi, summer crops; district rows + division subtotals; 2017-18 = "final estimates" | PDF with text layer (Excel-made); English tables, Marathi site | not stated (site terms page not read) | open-hard (PDF tables; index pages 2-6 need clicks) | no | **P1**: `area`, `production`, `yield`, the core question type | yes | `district_tables` + `table_specs.yaml` + a profile module (GJ10 pattern); division rows map to the state or are skipped |
| MH12 | State-level area, production and productivity | Commissionerate of Agriculture | VERIFIED | https://krishi.maharashtra.gov.in/Site/Common/ViewGr.aspx?Doctype=5c55795d-4857-4d80-a183-278f7a74e030?MenuID=2910 | seen: 2000-01, 2020-21, 2025-26, 2025-26 third advance estimate, 2026-27 first advance estimate | PDF; English | not stated | open-hard | no | P2: state totals and trend questions | yes | as MH11 (state rows) |
| MH13 | Crop sowing report (पीकपेरणी अहवाल) | Commissionerate of Agriculture | LISTED (menu link seen, not opened) | https://krishi.maharashtra.gov.in/Site/Common/ViewGr.aspx?Doctype=e8bdd10e-d33d-4ea0-865f-140a5284a2bc?MenuID=2906 | in-season sowing progress (contents not seen) | not seen | not stated | open (to check) | check | P2: current-season area | partial (`area` with a week period) | document agent / table spec |
| MH14 | Crop-cutting experiments: taluka-wise productivity (पिक कापणी प्रयोग) | Commissionerate of Agriculture | LISTED (menu link seen) | https://krishi.maharashtra.gov.in/Site/Common/ViewGr.aspx?Doctype=fb6d505e-eeda-4003-8656-916e7616bd23?MenuID=2929 | taluka yields (contents not seen) | not seen | not stated | open (to check) | check | P2: yield below district | `new: taluka level` | - |
| MH15 | Land use classification (भूमि उपयोग वर्गीकरण) | Commissionerate of Agriculture | LISTED (menu link seen) | https://krishi.maharashtra.gov.in/Site/Common/ViewGr.aspx?Doctype=ed92df94-b405-46a1-9078-5896b5c87b51?MenuID=2953 | land-use categories (contents not seen) | not seen | not stated | open (to check) | check | **P1**: 9 land-use variables (one year only in Gujarat) | yes | `table_specs.yaml` |
| MH16 | Agriculture Census and Input Survey, Maharashtra district tables | DES (MoA&FW) / state agriculture census cell | LISTED (portal not reached; only aggregators) | https://agcensus.da.gov.in/ (UNCHECKED URL) | holdings, irrigation by source, fertilizer use (structure seen in a Goa report) | not seen | not seen | request | check | P2: `fertilizer_consumption`, irrigated area (empty in Gujarat) | yes | `table_specs.yaml` / CSV mapping |
| MH17 | District Level Data (DLD) / VDSA meso data | ICRISAT | VERIFIED (VDSA page); DLD LISTED (timeout) | https://vdsa.icrisat.org/vdsa-mesodoc.aspx | Maharashtra among 19 states; 1966-67 to 2011-12 apportioned to 1966 district boundaries | login download | "@ICRISAT. All Rights Reserved" | open-hard (login) | no | P3: long history only; **trap**: 1966 boundaries | partial | CSV mapping, with a qualifier |
| MH18 | UPAg (Unified Portal for Agricultural Statistics) | MoA&FW | LISTED (JavaScript shell only) | https://upag.gov.in/ | national portal; district data claimed by a secondary source | JS portal | not seen | open-hard | no | P3: cross-check of MH11 | partial | - |
| MH19 | e-Peek Pahani crop survey (aggregated) | Revenue Department / Settlement Commissioner | LISTED (news only) | https://www.freepressjournal.in/mumbai/maharashtra-extends-e-peek-pahani-registration-deadline-to-march-31-aims-for-100-farmer-coverage | farmer-recorded crop survey, all villages; no public crop-wise table found | - | - | request (**aggregates only**) | no | P2: current crop area, crops beyond the APY list | district: yes; village/circle: `new: level` | CSV mapping |
| MH20 | MahaAGRITECH crop maps and statistics | MRSAC with NRSC and the Dept. of Agriculture | LISTED (site timed out twice) | https://mrsac.gov.in/MRSAC/flipbook/project/mahaagritech | crop mapping, drought monitoring (per search snippets) | not seen | not seen | request | no | P2: remote-sensing area (GJ08 slot) | partial (`area` with a qualifier) | `table_specs.yaml` |
| MH21 | Economic Survey of Maharashtra 2025-26 (English) and 2024-25 (Marathi) | DES Maharashtra, Planning Dept. | LISTED (files over 10 MB) | https://mls.org.in/PDF2026/budjet/ESM_25_26_Eng%20Book.pdf | annual; district indicator annex per search snippets | PDF; en and mr editions | not seen | open-hard | check (Marathi edition) | P2: district indicators; Marathi edition for the OCR path | yes | document agent (LLM) |
| MH22 | District socio-economic review / abstract, per district | DES Maharashtra (district statistical offices) | UNCHECKED | - | expected: district land use, irrigation, livestock, markets (GJ10 role) | - | - | request | check | P2: the GJ10 slot | yes | `table_specs.yaml` |
| MH23 | IndiaStat / IndiaStatDistricts | Datanet India (commercial) | LISTED | https://www.indiastatdistricts.com/MAHARASHTRA/all-districts/agriculture/totalfoodgrains | district tables compiled from official sources | web | commercial | paid: **learn the structure only, do not build on it** | no | - | - | - |

### T4. Weather and climate

| ID | Source | Publisher | Tag | URL | Contents and coverage | Format, language | Licence | Availability | OCR | Priority | Code support | Adapter |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MH34 | Daily district rainfall (actual, normal, departure) | IMD, Regional Met Centre Mumbai | VERIFIED | https://mausam.imd.gov.in/mumbai/mcdata/Daily.pdf | the current day only (19 Dec 2026 when read); all districts grouped by subdivision; includes Goa districts; new district names | PDF with text layer; English | not stated (site © RMC Mumbai) | open (daily snapshot; no archive seen) | no | **P1**: rainfall questions (GJ09 role) | yes | **new parser needed** (layout differs from GJ09); `run.py imd` |
| MH35 | Weekly, monthly and seasonal district rainfall | IMD RMC Mumbai | LISTED | https://mausam.imd.gov.in/mumbai/mcdata/Seasonal.pdf | same layout per period (search snippets) | PDF | not stated | open | no | P2: seasonal totals without daily history | yes | same parser |
| MH36 | Circle-wise and taluka-wise rainfall (Rainfall Recording Analysis) | Dept. of Agriculture (Maharain / Mahavedh) | VERIFIED (one report) | https://cdnbbsr.s3waas.gov.in/s3c30fb4dc55d801fc7473840b5b161dfa/uploads/2025/08/20250825304429370.pdf | Jalna district, 25 Aug 2025: circle and taluka rows with normal, actual, % of normal, day and progressive totals; portal address not confirmed (MH37) | PDF with text layer; English | not stated | open-hard (one PDF per district per day on district sites) | no | P2: local rainfall; taluka totals | `new: circle/taluka level` | - |
| MH37 | Mahavedh / state rainfall portal | Dept. of Agriculture | LISTED (menu link seen; india.gov.in page is a 404) | https://krishi.maharashtra.gov.in/Site/Common/ViewGr.aspx?Doctype=867f1278-04e2-4ab5-a0ce-6fe6556bbc25?MenuID=1075 | automatic weather stations per revenue circle (news) | not seen | not seen | request (archive) | no | P2 | `new: circle level` | - |
| MH38 | Agromet advisory for Maharashtra (कृषी हवामान सूचना) | IMD Pune, Agricultural Meteorology Division | VERIFIED | https://mausam.imd.gov.in/mumbai/mcdata/advisory-marathi.pdf | bulletin 101/2026 of 18.12.2026: rainfall summary by subdivision, crop advice by region with doses, credited to the agromet field units | PDF, Unicode text with **wrong vowel-sign order (F2)**; Marathi | not stated | open (current issue only) | **check** | P2: advisory questions; P1 as OCR/text-layer test material | `new: text store` | - |
| MH39 | District agromet advisory bulletins (Gramin Krishi Mausam Sewa) | Agromet field units at the universities (e.g. AMFU Kolhapur, hosted by MPKV) | VERIFIED (Satara, 23.06.2026) | https://mpkv.ac.in/Uploads/Weather/Satara_English_23.06.2026_20260624121238.pdf | per district, twice weekly: last week's weather, 5-day forecast, crop advice | PDF with text layer; English (Marathi editions not seen) | not stated | open-hard (one file per district per issue) | no | P2: district weather and advice | partial (observed weather yes; forecast and advice `new`) | document agent |
| MH40 | Statement on climate of Maharashtra 2024 | IMD Pune, Climate Research and Services | VERIFIED | https://imdpune.gov.in/Reports/Statewise%20annual%20climate/2024/Climate_Statement_2024_Maharashtra_Draft.pdf | annual climate summary, 18 pages | PDF; Hindi and English (Hindi text shows F2) | not stated | open | check | P3 | partial | document agent |
| MH41 | Hydrology Project: daily rainfall, river gauge, dam storage; data dissemination | Hydrology Project (SW), Nashik | VERIFIED (home page and links) | https://www.mahahp.gov.in/ | data pages and a data request process (policy page not read) | HTML; English | "© 2011 All Rights Reserved" | request (dissemination process) | no | P3 | partial | - |
| MH42 | ERA5 daily weather via Open-Meteo | Open-Meteo (ECMWF ERA5) | VERIFIED (terms) | https://open-meteo.com/en/terms | daily rainfall, temperature, wind, radiation, ET0 for any point (ERA5 from 1940 per search) | JSON API; English | data CC BY 4.0; **free tier non-commercial only** (public research and education listed as non-commercial) | open | no | **P1**: daily weather variables (works today) | yes | `open_meteo_daily` profile, `run.py weather`; needs MH08 coordinates |

### T5, T13. Markets, prices, economics, infrastructure

| ID | Source | Publisher | Tag | URL | Contents and coverage | Format, language | Licence | Availability | OCR | Priority | Code support | Adapter |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MH24 | Daily APMC market prices | MSAMB, Pune | VERIFIED (page; price table not seen) | https://fpc.msamb.com/ | "prices are being updated on daily basis", links to msamb.com; English/Marathi | HTML | not stated (disclaimer not read) | open-hard (no export seen) | no | P1 for price questions | `new: price variable` | - |
| MH25 | MSAMB Annual Report 2023-24 | MSAMB | VERIFIED | https://www.msamb.com/Documents/AR_2023_24_English.pdf | 41 pages; board activities; market tables not yet checked | PDF with text layer; English | not stated | open | no | P2: market committees and yards (GJ10 variables) | yes | document agent |
| MH26 | Agmarknet 2.0 | DMI, MoA&FW | LISTED (JavaScript shell) | https://agmarknet.gov.in/ | national daily prices and arrivals | JS portal | not seen | open-hard | no | P2 | `new: price variable` | - |
| MH27 | Current daily mandi prices (data.gov.in) | MoA&FW via OGD | LISTED (HTTP 403; snippet: API "does not exist") | https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi | daily mandi prices | CSV (not seen) | GODL (UNCHECKED) | open-hard | no | P2 | `new: price variable` | tabular agent |
| MH28 | Minimum support prices list | Commissionerate of Agriculture | LISTED (menu: a 2022 PDF) | https://krishi.maharashtra.gov.in/ | MSP table | PDF | not stated | open | no | P2 | `new: price variable` | - |
| MH29 | Farm harvest prices / cost of cultivation | DES, MoA&FW; CACP | LISTED (certificate error) | https://desagri.gov.in/wp-content/uploads/2025/06/Farm-Harvest-Prices-of-Principal-Crops-in-India-2023-24-PDF.pdf | state-level prices and costs | PDF | not seen | open-hard | no | P3 | `new: price/cost variables` | - |
| MH30 | Sugarcane crushing, recovery, FRP | Sugar Commissionerate, Pune | LISTED (site returned an empty page; only news aggregators) | https://sugar.maharashtra.gov.in/ | factory and division crushing reports (news) | not seen | not seen | request | check | P2: sugarcane questions | `new: crushing/recovery variables` | - |
| MH31 | Agricultural wage rates | Labour Bureau | UNCHECKED | - | rural wages by occupation | - | - | request / open (to check) | no | P3 | `new: wage variable` | - |

### T6. Soil, groundwater, reservoirs

| ID | Source | Publisher | Tag | URL | Contents and coverage | Format, language | Licence | Availability | OCR | Priority | Code support | Adapter |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MH43 | Soil Health Card dashboard | DA&FW | LISTED (JavaScript shell) | https://soilhealth.dac.gov.in/ | district drill-down per a parliament answer | JS portal | not seen | open-hard / request | no | P2: soil questions | `new: soil variables` | - |
| MH44 | Soil Series of Maharashtra (NBSS Publ. 79, 1999) | NBSS&LUP, Nagpur | LISTED | https://agris.fao.org/search/en/records/65dde5564c5aef494fd6aed7 | soil series descriptions | book | not seen | request | yes (likely print) | P3 | `new` | - |
| MH45 | Groundwater levels, observation wells | GSDA | VERIFIED (home page) | https://gsda.maharashtra.gov.in/ | "भूजल पाणी पातळी" section; PDFs of observation wells (3698), DWLR stations; Power BI dashboard; updated 16 Dec 2026 | HTML + PDF; Marathi | terms link not read | open-hard | check | P2 | `new: groundwater variable` | - |
| MH46 | Groundwater Year Book Maharashtra 2023-24 | CGWB | LISTED (certificate error) | https://gwdata.cgwb.gov.in/download/Yearbook/Maharashtra_GWYB%202023-24.pdf | district tables of monitoring wells (snippet) | PDF | not seen | open-hard | check | P3 | `new` | - |
| MH47 | Today's reservoir storage (आजचा पाणीसाठा) and dam dashboard | Water Resources Department | VERIFIED (home page and links) | https://wrd.maharashtra.gov.in/ | daily storage PDF list; flood reports 2026-27; dashboard https://mwrdpravah.in/damstorage (weekly) | PDF, dashboard; Marathi + English | copyright policy not read | open | check | P2: water availability | partial (`dam_count`, `dam_storage_capacity` yes; live storage `new`) | document agent |

### T7. Remote sensing and geospatial
MH20 (MahaAGRITECH), MH09 (boundaries), MH07 (zones) and MH04 (atlas) above. Bhuvan (NRSC) layers: UNCHECKED, P3.

### T8-T9. Pests and plant protection; agronomy and advisory documents

| ID | Source | Publisher | Tag | URL | Contents and coverage | Format, language | Licence | Availability | OCR | Priority | Code support | Adapter |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MH48 | CROPSAP pest surveillance and advisories | Dept. of Agriculture with ICAR-NCIP(M) | LISTED (descriptions only; no portal found) | https://krishi.icar.gov.in/jspui/bitstream/123456789/22404/1/Tbu_Crp_Information%20and%20Communication%20Technology%20based%20Pest%20Surveillance.pdf | pest incidence by village/taluka for soybean, cotton, tur, rice, gram and fruit crops (per sources) | not seen | not seen | request | check | P2: pest questions | `new: pest data + text store` | - |
| MH49 | Registered, banned and restricted pesticides | DPPQS / CIB&RC | VERIFIED (list page) | https://ppqs.gov.in/divisions/cib-rc/registered-products | registered formulations (as on 31.03.2026); banned/refused/restricted (as on 31.10.2026) | PDF lists; English | not stated | open | no | **P1 for any pest advice** (never advise a banned product) | `new: text store` | - |
| MH50 | MPKV research recommendations 2025 | Mahatma Phule Krishi Vidyapeeth, Rahuri | VERIFIED | https://mpkv.ac.in/Uploads/Research/2025-English_20250808061909.pdf | 8 pages; agronomy, nutrient schedules (kg/ha tables), animal husbandry | PDF with text layer; English | not stated | open | no | P2 (advice); numbers ungrounded without a variable | `new: text store`; yields partial | document agent |
| MH51 | PDKV research recommendations, yearly 2017-2025 | Dr. PDKV, Akola | LISTED (2025 file over 10 MB) | https://www.pdkv.ac.in/Circulars/Recom-2025English.pdf | Joint Agresco recommendations, varieties | PDF; English | not seen | open | check | P2 | as MH50 | document agent |
| MH52 | DBSKKV Joint Agresco recommendations (2010-2023) | Dr. BSKKV, Dapoli | LISTED (URL returned the site footer, not the PDF) | https://www.dbskkv.org/assets/pdf/recommendations/Joint%20Agresco-2022%20English%20Recommendations.pdf | Konkan recommendations, varieties | PDF; English | site "© All Rights Reserved" | open (to check) | check | P2 | as MH50 | document agent |
| MH53 | VNMKV Recommended Technologies 2017-2021 | VNMKV, Parbhani | VERIFIED (index page) | https://vnmkv.ac.in/research_ResearchRecommendation.php | five yearly PDFs, latest 2021 | PDF; English | "Copyright ©2026. All Rights Reserved" | open | check | P2 | as MH50 | document agent |
| MH54 | VNMKV dryland recommendations 2011-12 to 2023-24 (English + Marathi) | VNMKV AICRP Dryland | LISTED (**HTTP 404 now**; dryland page lists 0 items) | https://vnmkv.ac.in/Content/Home/pdf/research/Dryland_Recommendation_All_24.07.2024.pdf | per search snippet: English and Marathi columns | PDF | not seen | request | check (Marathi column) | P2; Marathi text for the OCR path | as MH50 | document agent |
| MH55 | District agriculture contingency plans | ICAR-CRIDA with the universities | LISTED (certificate expired; KVK copy DNS failure) | https://icar-crida.res.in/CP/Maharastra/MAU,%20Parbhani/Maharashtra%2029-Nanded-%2031-12-2011.pdf | per district; many dated 2011; updates under way per ICAR news (2022) | PDF; English | not seen | open-hard | check | P2: contingency questions; **stale-data trap** | `new: text store` | - |
| MH56 | POCRA project documents: PIP (2017) and district SREPs | PoCRA / NDKSP, Dept. of Agriculture | VERIFIED (PIP, project district list); SREPs LISTED (over 10 MB) | https://mahapocra.gov.in/project_village | 21 NDKSP 2.0 districts listed; PIP 329 pages (2017 draft) | PDF; English, Marathi GRs | "सर्व अधिकार सुरक्षित" | open | check | P3 (SREPs: district agronomy profiles, zones) | `new: text store`; zones yes | - |
| MH57 | KVK district information and ATARI Pune | ICAR-ATARI Zone VIII | LISTED (DNS failure) | https://kvk.icar.gov.in/ | KVK list, district action plans | not seen | not seen | request | check | P3 | `new` | - |
| MH58 | Variety release lists with yields | MPKV, PDKV, VNMKV, DBSKKV | LISTED (inside MH50-MH53, annual reports) | https://mpkv.ac.in/Uploads/Publication/Annual%20Report%202022-23%20English_20240618035515.pdf | varieties released per year | PDF | not seen | open-hard | check | P2: variety yields (GJ06/07 slot) | yes (variety variables) | document agent / profile |
| MH59 | Department farmer magazine and leaflets (शेतकरी मासिक, माहितीपत्रक) | Commissionerate of Agriculture | LISTED (menu) | https://krishi.maharashtra.gov.in/ | Marathi extension material | not seen | not stated | open | yes/check | P2: Marathi OCR calibration (T14) | `new: text store` | - |

### T10. Schemes, insurance, credit, government resolutions

| ID | Source | Publisher | Tag | URL | Contents and coverage | Format, language | Licence | Availability | OCR | Priority | Code support | Adapter |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MH60 | Government resolutions (शासन निर्णय) | Government of Maharashtra | VERIFIED (home page only) | https://gr.maharashtra.gov.in/ | GR search at /1145/Government-Resolutions (not opened) | HTML + PDF; Marathi | disclaimer link not read | open-hard | check/yes (older GRs likely scanned: UNCHECKED) | P1 for scheme questions; Marathi OCR material | `new: text store with dates and status` | - |
| MH61 | MahaDBT farmer schemes | Government of Maharashtra (MahaIT) | VERIFIED | https://mahadbt.maharashtra.gov.in/ | scheme list incl. PMKSY micro irrigation, NFSM, Birsa Munda Krishi Kranti, MIDH, RKVY; application needs login | HTML; English + Marathi | terms link not read | open | no | P1 for scheme questions | `new: text store` | - |
| MH62 | PMFBY data (NCIP); Maharashtra taluka claims Kharif 2020 (data.gov.in) | MoA&FW | LISTED (portal shell; data.gov.in 403) | https://www.data.gov.in/resource/talukadistrict-wise-ip-state-gov-maharashtra-under-pmfby-kharif-2020-season-eligible | insured area, claims | not seen | not seen | open-hard / request | no | P2 | `new: insurance variables` | - |
| MH63 | Potential Linked Credit Plans (district) | NABARD Maharashtra RO | LISTED (other states' PLPs found; Maharashtra not found) | https://www.nabard.org/ | district credit potential, agriculture profile | PDF | not seen | request | check | P3 | `new: credit variables` | - |
| MH64 | SLBC Maharashtra annual credit plan minutes | SLBC (Bank of Maharashtra) | LISTED | https://bankofmaharashtra.bank.in/writereaddata/documentlibrary/8507e20d-3f6c-4e31-bc8e-65ee1e83e575.pdf | 169th SLBC meeting minutes (Dec 2025) | PDF | not seen | open | check | P3 | `new` | - |

### T11. Farmer queries and evaluation data

| ID | Source | Publisher | Tag | URL | Contents and coverage | Format, language | Licence | Availability | OCR | Priority | Code support | Adapter |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MH65 | Kisan Call Centre transcripts (official) | MoA&FW (data.gov.in, AIKosh); ICAR KCC Chakshu | VERIFIED (AIKosh page); data.gov.in LISTED (403); Chakshu LISTED (DNS failure) | https://aikosh.indiaai.gov.in/home/datasets/details/kisan_call_centre_kcc_transcripts_of_farmers_queries_and_answers.html | district- and month-wise queries and answers; AIKosh shows "File size 0", "No Version(s) Found" | CSV/API (not seen) | "Open Government License, India" (AIKosh) | open-hard / request | no | **P1 for the test set** (real questions) | eval only | `eval/`, doc 08 |
| MH66 | KCC Maharashtra rows on Hugging Face ("Vrushali/MH") | an individual uploader | VERIFIED | https://huggingface.co/datasets/Vrushali/MH | 3.3 million rows; fields BlockName, Crop, DistrictName, QueryType, QueryText, KccAns; no provenance; **phone numbers appear in text** | parquet; English | **none stated** | open, but **learn the structure only, do not build on it** | no | - | - | - |
| MH67 | Expert question-answer sets (university helplines, ATIC, KVK) | universities, KVKs | UNCHECKED | - | expert-checked answers | - | - | request | check | P2: gold answers | eval only | doc 08 |

### T12. Horticulture and allied sectors

| ID | Source | Publisher | Tag | URL | Contents and coverage | Format, language | Licence | Availability | OCR | Priority | Code support | Adapter |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MH68 | 20th Livestock Census, district tables | DAHD; Commissionerate of Animal Husbandry | LISTED (DAHD 403) | https://dahd.gov.in/schemes/programmes/animal-husbandry-statistics | district-wise species counts (2019) | PDF | not seen | open-hard | check | P3: `livestock_count` | yes | document agent |
| MH69 | District-wise milk production, Maharashtra 2016-17 to 2020-21 | data.gov.in | LISTED (403) | https://www.data.gov.in/resource/district-wise-total-milk-production-000-mt-maharashtra-2016-17-2020-21 | milk production by district | CSV (not seen) | GODL (UNCHECKED) | open-hard | no | P3: `milk_production` | yes | tabular agent |
| MH70 | District horticulture area and production | Directorate of Horticulture, Maharashtra | UNCHECKED (only national NHB state totals found) | https://www.nhb.gov.in/statistics/Publication/Horticulture%20Statistics%20at%20a%20Glance-2018.pdf (state level, LISTED) | fruit and vegetable area/production | - | - | request | check | P2: Maharashtra fruit crops (grape, pomegranate, mango, banana, orange); also `crops.yaml` | yes (after `crops.yaml` entries) | `table_specs.yaml` |
| MH71 | Cold storage list and capacity | MSAMB / NHB | UNCHECKED | - | cold storages by district | - | - | request | check | P3: `cold_storage_*` | yes | - |

### T14. OCR calibration material
MH38 and MH40 (Unicode text with wrong vowel-sign order), MH54 (Marathi column), MH59 (Marathi leaflets), MH60
(GRs), MH21 (Marathi Economic Survey) and scans requested in 07 (MH72 below).

| ID | Source | Publisher | Tag | URL | Contents | Availability | OCR | Priority | Code support |
|---|---|---|---|---|---|---|---|---|---|
| MH72 | Sample scanned Marathi and English pages (statistical tables, GRs, leaflets) with their typed originals | any authority in 07 | UNCHECKED | - | 20-50 pages with known text for measuring OCR error | request | yes | **P1**: OCR thresholds (D2), F2 | yes (OCR path) |

---

## General public sources (national or global)

| ID | Source | Publisher | Tag | URL | Use | Licence | Availability | Priority |
|---|---|---|---|---|---|---|---|---|
| G1 | ERA5 via Open-Meteo | ECMWF / Open-Meteo | VERIFIED | https://open-meteo.com/en/terms | daily weather (MH42) | CC BY 4.0; free tier non-commercial | open | P1 |
| G2 | LGD | MoPR | VERIFIED | https://lgdirectory.gov.in/downloadDirectory.do | codes (MH01) | not stated | open-hard | P1 |
| G3 | DataMeet maps | DataMeet | VERIFIED | https://projects.datameet.org/maps/districts/ | boundaries (MH09) | CC BY 2.5 IN / CC BY 4.0 (conflict) | open | P3 |
| G4 | OpenStreetMap | OSM contributors | VERIFIED (wiki) | https://wiki.openstreetmap.org/wiki/Subdistricts_in_Maharashtra | taluka names (MH03); OSM data itself is ODbL (UNCHECKED) | CC BY-SA 2.0 (wiki) | open | P2 |
| G5 | Census of India 2011 (PCA, village directory, atlas) | ORGI | VERIFIED (atlas) | https://censusindia.gov.in/nada/index.php/catalog/35 | codes, villages | not stated | open | P3 |
| G6 | data.gov.in (OGD) | NIC / ministries | LISTED (403 to scripts) | https://data.gov.in/ | APY, mandi, KCC, LGD, milk | GODL (UNCHECKED) | open-hard (API key) | P2 |
| G7 | AIKosh | IndiaAI | VERIFIED (one page) | https://aikosh.indiaai.gov.in/ | KCC (MH65) | "Open Government License, India" | open-hard | P2 |
| G8 | ICRISAT DLD / VDSA | ICRISAT | VERIFIED (VDSA) | https://vdsa.icrisat.org/vdsa-mesodoc.aspx | long district series (MH17) | All Rights Reserved; login | open-hard | P3 |
| G9 | DES (MoA&FW) statistics | DES, MoA&FW | LISTED (certificate error) | https://desagri.gov.in/ | national APY, farm harvest prices | not seen | open-hard | P3 |
| G10 | IMD national portal and gridded rainfall | IMD | UNCHECKED | https://mausam.imd.gov.in/ | gridded rainfall (0.25°) | not seen | open (to check) | P3 |
| G11 | Bhuvan | NRSC / ISRO | UNCHECKED | https://bhuvan.nrsc.gov.in/ | land use / land cover layers | not seen | open (to check) | P3 |
| G12 | IndiaStat, commercial mandi APIs (e.g. Actowiz) | commercial | LISTED | https://www.indiastatdistricts.com/ | - | commercial | paid: **learn the structure only, do not build on them** | - |

---

## Counts by availability class

Named Maharashtra sources MH01-MH72 (70 rows; the IDs MH32-MH33 are not used) and G1-G12 general sources, by the
first value in their Availability column (counted by script from the tables above):

| Class | MH | G | Examples |
|---|---|---|---|
| open now | 25 | 6 | MH34 IMD rainfall, MH42 ERA5, MH49 pesticide lists, MH50 MPKV recommendations, MH61 MahaDBT |
| open but hard to use | 23 | 5 | MH01 LGD (CAPTCHA), MH11 district statistics (PDF tables, paged index), MH24 MSAMB prices, MH36 circle rainfall, MH65 KCC |
| request needed | 19 | 0 | MH05 rename gazettes, MH07 zones, MH19 crop survey aggregates, MH20 MRSAC, MH30 sugar, MH48 CROPSAP, MH72 scans |
| paid | 1 | 1 | MH23 IndiaStat, G12 |
| not found online | 1 | 0 | MH08 official coordinates |
| learn structure only (no licence) | 1 | 0 | MH66 |

Tags over all 82 rows: 35 VERIFIED, 38 LISTED, 9 UNCHECKED (before the spot-check in Appendix B).

---

## Appendix A: proposals (not done; need the user's approval)

1. One manual download from MH01 (LGD districts of Maharashtra, XLS) and conversion to the JSON the seeder reads.
2. Downloading the MH11 district APY PDFs (2015-16 to 2026-27 first advance estimate) for a `table_specs.yaml` entry.
3. Fetching a daily IMD Mumbai PDF (MH34) on several days to write the rainfall parser.
4. A data.gov.in API key (`DATA_GOV_IN_API_KEY`) for MH27, MH62, MH65, MH69: all return 403 to scripts.
5. Open-Meteo requests for HQ points once MH08 exists (free tier, non-commercial use only).

## Appendix B: spot-check of VERIFIED entries (19 December 2026)

15 VERIFIED entries were opened again and the stated contents checked. **All held; nothing was downgraded.**

| ID | Checked | Result |
|---|---|---|
| MH01 | district/sub-district/village options, XLS format, CAPTCHA | held |
| MH03 | Devanagari taluka names and Census 2011 codes | held; the licence line was seen only in a summary of the page end (already noted) |
| MH04 | Census 2011 Administrative Atlas, Maharashtra | held (Volume II) |
| MH09 | licence sentence on the page | held: "Creative Commons Attribution 2.5 India" (README conflict stays) |
| MH11 | 2025-26 and 2026-27 first advance estimate files listed | held |
| MH12 | state APY 2025-26 listed | held |
| MH42 | free tier non-commercial; CC BY 4.0 | held; wording: free tier "You accept to the CC-BY 4.0 licence", the data-licence sentence sits under the paid tier |
| MH45 | groundwater level section and observation-well PDFs | held (3698 wells, DWLR NHP 351, DWLR Atal 1133) |
| MH47 | "आजचा पाणीसाठा" link | held |
| MH49 | banned/refused/restricted list and date | held: as on 31.10.2026 |
| MH53 | Recommended Technologies 2017-2021, nothing later | held |
| MH56 | project districts | held: 21 |
| MH61 | farmer scheme list (NFSM, Birsa Munda Krishi Kranti, MIDH) | held |
| MH65 | AIKosh licence | held: "Open Government License, India" |
| MH66 | licence on the dataset card | held: none shown |

Also read directly from fetched copies with PyMuPDF (first pass): MH11 (2005-06, 2016-17, 2017-18 files), MH25,
MH34, MH36, MH38, MH39, MH40, MH50, MH56 (PIP). Tags after the spot-check: unchanged (35 VERIFIED, 38 LISTED,
9 UNCHECKED).
