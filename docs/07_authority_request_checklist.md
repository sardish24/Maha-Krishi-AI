# Phase 7, Step 4: request checklist for Maharashtra authorities

What to ask each authority for, and why. IDs refer to `docs/06_data_source_catalogue.md`, which has the evidence
(tags, URLs, availability). Nothing has been sent. **No contact details are given:** find them on each
authority's official site and check them before writing.

Each item has two separate fields:
- **Priority** (P1/P2/P3): how much the item matters for answering farmers' questions correctly.
- **Code support today:** `yes` (the current tables and variables can store it), `partial`, or `new: <what>` (needs a
  code change first, e.g. a price variable, a taluka level or a store for advice text). An item can be P1 even when
  the code cannot use it yet; collecting it now avoids a second round of requests later.

## 0. Standard asks (include in every request)

1. **Machine-readable files** (Excel/CSV, or the original Word/Excel files), not PDF printouts.
2. **Originals, not scans.** Where a document exists only on paper, a clean scan at 300 dpi or more.
3. **Marathi originals** of anything published in Marathi, with the English version where one exists.
4. **A data dictionary:** column meanings, units (e.g. "00" ha), period conventions (agricultural year, season
   dates), district and taluka codes used, and the date of each edition (advance, revised or final estimate).
5. **Written permission** to use the data in a non-commercial academic AI advisory tool, to store it, and to
   **quote** short passages and figures in its answers with the source named.
6. **Licence and credit wording:** the exact attribution line to show.
7. **Update frequency** and where new editions will appear.
8. **No personal data:** no farmer names, survey numbers, Aadhaar, phone numbers, bank details or any record
   about an identifiable person. Aggregated figures only.

## 1. Commissionerate of Agriculture, Maharashtra (Krishi Ayuktalaya), Pune

| # | Item | ID | Level | Years | Format, language | Feeds | Priority | Code support today |
|---|---|---|---|---|---|---|---|---|
| 1.1 | District-wise area, production and productivity: the **Excel originals** of the published PDFs, all seasons, with advance/revised/final status per file | MH11 | district | 2010-11 to latest, incl. advance estimates | XLSX; English | `area`, `production`, `yield`; trend and ranking questions | P1 | yes |
| 1.2 | Land use classification (भूमि उपयोग वर्गीकरण), all categories | MH15 | district | last 10 years | XLSX; en/mr | 9 land-use variables | P1 | yes |
| 1.3 | Official agro-climatic zone list: zone names (English and Marathi) and the districts/talukas in each | MH07 | district, taluka | current | XLSX or PDF; en + mr | `locations.region`, regional questions | P2 | yes (district); `new: taluka level` |
| 1.4 | Crop names as used in departmental statistics, in English and Marathi (spellings used in reports) | MH10 | - | current | XLSX; en + mr | `configs/crops.yaml` synonyms | P2 | yes |
| 1.5 | Crop sowing reports (पीकपेरणी अहवाल) | MH13 | district (taluka if available) | last 5 seasons | XLSX; en/mr | `area` in season | P2 | yes (district); `new: taluka level` |
| 1.6 | Crop-cutting experiment results, taluka-wise productivity | MH14 | taluka | last 10 years | XLSX | yield below district | P2 | `new: taluka level` |
| 1.7 | Circle- and taluka-wise daily rainfall archive (Maharain / Mahavedh), with normals | MH36, MH37 | revenue circle, taluka | from 2013 (circle level) | CSV | local rainfall questions | P2 | `new: circle/taluka level`; district totals yes |
| 1.8 | Agriculture Census and Input Survey district tables (if held by the department; otherwise ask DES) | MH16 | district | latest two rounds | XLSX | `fertilizer_consumption`, irrigated area by source (empty in Gujarat) | P2 | yes |
| 1.9 | CROPSAP pest surveillance: pest incidence and the advisories issued | MH48 | district, taluka | last 5 seasons | CSV + advisory text (Marathi originals) | pest questions | P2 | `new: pest data and advice text store` |
| 1.10 | Soil Health Card results aggregated (mean/class shares of N, P, K, pH, EC, OC, micronutrients) | MH43 | district, taluka | latest cycle | CSV | soil questions | P2 | `new: soil variables` |
| 1.11 | Scheme guidelines and the GRs in force for farmer schemes, with start and end dates and status | MH60, MH61 | state | current + schemes ended in the last 5 years | Word/PDF originals; Marathi | scheme questions; "ended scheme" traps (doc 08) | P1 | `new: text store with dates and status` |
| 1.12 | Horticulture district area and production (if the Directorate of Horticulture is within the Commissionerate) | MH70 | district | last 5 years | XLSX | fruit and vegetable questions; `crops.yaml` | P2 | yes (after `crops.yaml` entries) |
| 1.13 | Extension leaflets and the farmer magazine (शेतकरी मासिक): a sample of 20-50 pages, as **both** the typed original and a scan | MH59, MH72 | - | recent | DOCX + PDF scan; Marathi | OCR calibration (D2) and the text-layer problem F2 | P1 | yes (OCR path) |
| 1.14 | Minimum support prices as circulated to districts | MH28 | state | last 5 years | XLSX | price questions | P2 | `new: price variable` |

## 2. Directorate of Economics and Statistics (DES), Planning Department, Mumbai

| # | Item | ID | Level | Years | Format, language | Feeds | Priority | Code support today |
|---|---|---|---|---|---|---|---|---|
| 2.1 | District socio-economic review / abstract for every district (agriculture, irrigation, livestock, markets, cold storage tables) | MH22 | district | latest edition + one 5 years older | XLSX or the source Word/Excel; en + mr | the Gujarat GJ10 slot (land use, irrigation, markets, cold storage) | P2 | yes |
| 2.2 | Economic Survey of Maharashtra: the statistical annex tables as Excel | MH21 | state, district | latest 3 editions | XLSX; en + mr | district indicators | P2 | yes |
| 2.3 | Agriculture Census and Input Survey district tables (if held by DES) | MH16 | district | latest two rounds | XLSX | as 1.8 | P2 | yes |

## 3. Revenue Department: Settlement Commissioner and Director of Land Records, Pune

**Aggregated figures only.** Ask for crop-wise sown area totals. **Do not** ask for 7/12 extracts, survey-number or
holding-level records, owner or cultivator names, or any record about an individual farmer; say so in the letter.

| # | Item | ID | Level | Years | Format, language | Feeds | Priority | Code support today |
|---|---|---|---|---|---|---|---|---|
| 3.1 | e-Peek Pahani crop survey: **aggregated** sown area by crop and season | MH19 | district; also taluka and revenue circle if possible | kharif 2021 onward | CSV; en + mr crop names | current crop area; crops outside the APY list | P2 | district: yes; taluka/circle: `new: location level` |
| 3.2 | Gazette notifications of district, taluka and village renames (old name, new name, date in force) | MH05 | district, taluka | since 2011 | PDF originals; mr + en | `location_aliases` (F3) | P1 | yes |
| 3.3 | List of talukas and revenue circles with codes (LGD or census) and Marathi names | MH03 | taluka, circle | current | XLSX | recognising sub-district names | P2 | partial (aliases); `new: taluka level` |

## 4. Maharashtra Remote Sensing Applications Centre (MRSAC), Nagpur

| # | Item | ID | Level | Years | Format, language | Feeds | Priority | Code support today |
|---|---|---|---|---|---|---|---|---|
| 4.1 | Coordinates of district headquarters and taluka headquarters (and main towns) | MH08 | town | current | CSV (name, district, type, lat, lon) | `locations` coordinates, `districts_near`, state bbox | P1 | yes |
| 4.2 | MahaAGRITECH crop area estimates (crop-wise, season-wise) with method notes | MH20 | district (taluka if available) | all seasons available | XLSX + method note | remote-sensing `area` (Gujarat GJ08 slot) | P2 | yes (district, with a qualifier); `new: taluka level` |
| 4.3 | District and taluka boundary files with the licence for use in figures | MH09 | district, taluka | current | GeoJSON/Shapefile | `scripts/make_figures.py` | P3 | yes (figures only) |
| 4.4 | Agro-climatic zone boundary layer | MH07 | zone | current | GeoJSON | regional questions | P3 | partial |

## 5. State agricultural universities (MPKV Rahuri, Dr. PDKV Akola, VNMKV Parbhani, Dr. BSKKV Dapoli)

Ask each university's Director of Research and Director of Extension Education (send one letter per university).

| # | Item | ID | Level | Years | Format, language | Feeds | Priority | Code support today |
|---|---|---|---|---|---|---|---|---|
| 5.1 | Joint Agresco research recommendations, all years, **Marathi and English** originals | MH50-MH53 | region/zone | last 10 years | DOCX/PDF originals | advisory questions | P2 | `new: advice text store` (numbers: partial) |
| 5.2 | VNMKV dryland recommendations 2011-12 to 2023-24 (English + Marathi); the published link now returns 404 | MH54 | region | 2011-2024 | original file | dryland advice; Marathi text for the OCR path | P2 | `new: advice text store` |
| 5.3 | Varieties released: crop, variety, year, recommended area/zone, average yield, duration | MH58 | zone | all released varieties | XLSX | variety yield questions (GJ06/07 slot); fixes silent gap 2 (no period/place) | P2 | yes |
| 5.4 | Package of practices (crop production guides) for major crops | (new) | zone | current editions | Marathi + English originals | advisory questions | P2 | `new: advice text store` |
| 5.5 | Archive of district agromet advisory bulletins (agromet field units) | MH39 | district | last 3 years | DOCX originals; Marathi and English | weather and crop-stage advice | P2 | partial (observed weather); `new: forecast/advice` |
| 5.6 | Farmer questions with expert answers (ATIC helplines), anonymised | MH67 | district | last 2 years | CSV; Marathi | test set gold (doc 08) | P2 | yes (evaluation) |
| 5.7 | Help with expert review of the test set (doc 08) | - | - | - | - | answer checking | P1 | yes (evaluation) |

## 6. Krishi Vigyan Kendras and ICAR-ATARI Pune (Zone VIII)

| # | Item | ID | Level | Years | Format, language | Feeds | Priority | Code support today |
|---|---|---|---|---|---|---|---|---|
| 6.1 | Common farmer questions per district with the KVK's answers, anonymised | MH67 | district | last 2 years | CSV; Marathi | test set (doc 08) | P2 | yes (evaluation) |
| 6.2 | District action plans / contingency notes | MH57 | district | current | originals | contingency questions | P3 | `new: advice text store` |
| 6.3 | Updated district agriculture contingency plans (the online ICAR-CRIDA plans are dated 2011) — ask ICAR-CRIDA or ATARI | MH55 | district | latest | originals | contingency questions; stale-plan trap | P2 | `new: advice text store` |

## 7. India Meteorological Department (RMC Mumbai; IMD Pune: Agricultural Meteorology, Climate Research and Services)

| # | Item | ID | Level | Years | Format, language | Feeds | Priority | Code support today |
|---|---|---|---|---|---|---|---|---|
| 7.1 | Daily district rainfall (actual, normal, departure) as a **historical series**, not only today's PDF | MH34, MH35 | district | last 10 years | CSV | daily/seasonal rainfall questions (GJ09 role) | P1 | yes |
| 7.2 | District-to-subdivision mapping and the district normals used | MH06 | district | current | XLSX | `imd_subdivision`, `rainfall_normal` | P1 | yes |
| 7.3 | Marathi agromet advisory bulletins as the **original Word files** (the PDFs' text layer extracts with wrong vowel-sign order, F2) | MH38 | state, district | last 2 years | DOCX; Marathi | advisory questions; OCR/text-layer testing | P2 | `new: advice text store`; OCR path yes |
| 7.4 | Station daily weather (rainfall, Tmax, Tmin) for Maharashtra stations | (new) | station | last 10 years | CSV | weather questions with station (not reanalysis) data | P3 | yes (as district/town observations) |

## 8. Maharashtra State Agricultural Marketing Board (MSAMB), Pune

| # | Item | ID | Level | Years | Format, language | Feeds | Priority | Code support today |
|---|---|---|---|---|---|---|---|---|
| 8.1 | Daily arrivals and prices (min, max, modal) by APMC and commodity: bulk export | MH24 | APMC market | last 5 years | CSV; commodity names in en + mr | price questions | P1 | `new: price variable` |
| 8.2 | List of APMCs, main and sub-market yards, by district | MH25 | district | current | XLSX | `market_committees`, `main_market_yards`, `sub_market_yards` | P2 | yes |
| 8.3 | Cold storages by district (number, capacity) | MH71 | district | current | XLSX | `cold_storage_count`, `cold_storage_capacity` | P3 | yes |

## 9. Sugar Commissionerate, Pune

| # | Item | ID | Level | Years | Format, language | Feeds | Priority | Code support today |
|---|---|---|---|---|---|---|---|---|
| 9.1 | Season reports: cane crushed, sugar produced, recovery, by factory and division; FRP per season | MH30 | factory, division | last 5 seasons | XLSX | sugarcane questions | P2 | `new: crushing/recovery/FRP variables` |

## 10. Groundwater Surveys and Development Agency (GSDA), Pune

| # | Item | ID | Level | Years | Format, language | Feeds | Priority | Code support today |
|---|---|---|---|---|---|---|---|---|
| 10.1 | Observation-well water levels (pre- and post-monsoon) aggregated by taluka, with the comparison to the 5-year average | MH45 | taluka | last 10 years | XLSX; en + mr | groundwater questions | P2 | `new: groundwater variable, taluka level` |

## 11. Water Resources Department and Hydrology Project (SW), Nashik

| # | Item | ID | Level | Years | Format, language | Feeds | Priority | Code support today |
|---|---|---|---|---|---|---|---|---|
| 11.1 | Dam register: project, district, type, gross and live storage capacity | MH47 | dam, district | current | XLSX | `dam_count`, `dam_storage_capacity` (empty in Gujarat) | P2 | yes |
| 11.2 | Live storage series by project (the daily "आजचा पाणीसाठा") | MH47 | dam, division | last 5 years | CSV | water availability questions | P2 | `new: storage variable` |
| 11.3 | Hydrology Project daily rainfall and river gauge data, under its data dissemination policy | MH41 | station | last 10 years | CSV | weather questions | P3 | partial |

## 12. ICAR-NBSS&LUP, Nagpur

| # | Item | ID | Level | Years | Format, language | Feeds | Priority | Code support today |
|---|---|---|---|---|---|---|---|---|
| 12.1 | Soil resource maps and soil series of Maharashtra, with attribute tables | MH44 | district | latest | GeoJSON/Shapefile + XLSX | soil questions | P3 | `new: soil variables` |

## 13. NABARD, Maharashtra Regional Office, Pune

| # | Item | ID | Level | Years | Format, language | Feeds | Priority | Code support today |
|---|---|---|---|---|---|---|---|---|
| 13.1 | Potential Linked Credit Plans for all districts | MH63 | district | latest 2 years | PDF/XLSX | credit questions; district agriculture profiles | P3 | `new: credit variables`; profile tables partial |

## 14. Commissionerate of Animal Husbandry, Pune

| # | Item | ID | Level | Years | Format, language | Feeds | Priority | Code support today |
|---|---|---|---|---|---|---|---|---|
| 14.1 | Livestock census 2019 district tables | MH68 | district | 2019 | XLSX | `livestock_count` (empty in Gujarat) | P3 | yes |
| 14.2 | District milk production | MH69 | district | last 5 years | XLSX | `milk_production` (empty in Gujarat) | P3 | yes |

## 15. Ministry of Agriculture and Farmers Welfare (KCC data, through the open data portal's request route)

| # | Item | ID | Level | Years | Format, language | Feeds | Priority | Code support today |
|---|---|---|---|---|---|---|---|---|
| 15.1 | KCC transcripts for Maharashtra (query text, crop, category, district, month, answer), **anonymised** | MH65 | district | last 3 years | CSV | the test set: real farmer questions (doc 08) | P1 | yes (evaluation) |

## 16. Other authorities found

| # | Authority | Item | ID | Priority | Code support today |
|---|---|---|---|---|---|
| 16.1 | Labour Bureau | Agricultural wage rates, Maharashtra | MH31 | P3 | `new: wage variable` |
| 16.2 | PoCRA / NDKSP project unit | District SREP documents as originals (the online files are over 10 MB), zone assignment per village | MH56 | P3 | `new: advice text store`; zones yes |
| 16.3 | Any authority above | 20-50 scanned pages with their typed originals (statistics tables, GRs, leaflets) | MH72 | P1 | yes (OCR path) |

## 17. Already open: do not request (download only with approval, Appendix A of 06)

| ID | What | Where |
|---|---|---|
| MH11, MH12 | District and state crop statistics (PDF) — ask only for the Excel originals (1.1) | krishi.maharashtra.gov.in |
| MH34 | IMD daily district rainfall (today's PDF) — ask only for the history (7.1) | mausam.imd.gov.in/mumbai |
| MH42 | ERA5 daily weather (Open-Meteo, CC BY 4.0, non-commercial free tier) | open-meteo.com |
| MH49 | Registered, banned and restricted pesticide lists | ppqs.gov.in |
| MH50, MH53 | MPKV 2025 and VNMKV 2017-2021 recommendations — ask only for Marathi originals and missing years (5.1) | mpkv.ac.in, vnmkv.ac.in |
| MH61 | MahaDBT scheme list | mahadbt.maharashtra.gov.in |
| MH01 | LGD district/sub-district/village lists (one manual download) | lgdirectory.gov.in |
| MH03 | Taluka names with Marathi names (OSM wiki, CC BY-SA) | wiki.openstreetmap.org |
| MH04 | Census 2011 Administrative Atlas | censusindia.gov.in |
| MH09 | District boundaries (DataMeet; licence conflict to resolve) | projects.datameet.org |
| MH25 | MSAMB annual report | msamb.com |
| MH47 | Today's reservoir storage PDFs | wrd.maharashtra.gov.in |

## 18. Coverage check (every catalogue source with availability "request" or "not found")

| ID | Section | ID | Section | ID | Section | ID | Section |
|---|---|---|---|---|---|---|---|
| MH05 | 3.2 | MH20 | 4.2 | MH41 | 11.3 | MH63 | 13.1 |
| MH07 | 1.3, 4.4 | MH22 | 2.1 | MH44 | 12.1 | MH67 | 5.6, 6.1 |
| MH08 | 4.1 | MH30 | 9.1 | MH48 | 1.9 | MH70 | 1.12 |
| MH16 | 1.8, 2.3 | MH31 | 16.1 | MH54 | 5.2 | MH71 | 8.3 |
| MH19 | 3.1 | MH37 | 1.7 | MH57 | 6.2 | MH72 | 1.13, 16.3 |

Open-but-hard sources also requested in a better form: MH11 (1.1), MH13-MH15, MH24 (8.1), MH36 (1.7), MH38 (7.3),
MH39 (5.5), MH43 (1.10), MH45 (10.1), MH47 (11.1-11.2), MH55 (6.3), MH60 (1.11), MH65 (15.1), MH68-MH69 (14).

---

## 19. Letter template (English)

> **From:** [Your name], [Programme, year], BITS Pilani, Pilani Campus
> **Faculty mentor:** [Mentor name], [Designation], [Department], BITS Pilani
> **Date:** [Date]
>
> **To:** [Designation of the officer], [Office name], [City]
>
> **Subject:** Request for agricultural data for a non-commercial student research project (BITS Pilani)
>
> Respected Sir/Madam,
>
> I am a student at BITS Pilani working, under the guidance of [Mentor name], on an academic project that builds an
> information system to answer Maharashtra farmers' questions in Marathi and English, using official data with the
> source named in every answer. The project is non-commercial.
>
> We request the following data from your office:
>
> [Items from the checklist: item, geographic level, years, preferred format]
>
> Where possible, we request:
> 1. machine-readable files (Excel/CSV) or the original Word/Excel files instead of scanned printouts;
> 2. Marathi originals of documents published in Marathi;
> 3. a short description of the columns, units and codes used;
> 4. written permission to store and use the data in this non-commercial academic tool and to quote figures and short
>    passages from it, with your office named as the source, and the credit line you would like us to use;
> 5. the usual update frequency of each item.
>
> **We do not request any personal data.** We need only aggregated figures (for example, district- or taluka-level
> totals). Please do not include farmer names, survey numbers, 7/12 extracts, Aadhaar or phone numbers, or any record
> about an individual.
>
> [Optional: we have found [items already open] on your website and will use them as published; we ask only for
> the items above.]
>
> A letter from my faculty mentor is enclosed. We would be grateful for your guidance on the correct procedure if
> the request should be made in a different form.
>
> Thank you.
>
> Yours faithfully,
> [Your name], [ID number]
> [Email] · [Phone]
>
> Enclosure: letter from the faculty mentor

## 20. Letter template (Marathi) — VERIFY(language): check the wording before sending

> **प्रेषक:** [आपले नाव], [अभ्यासक्रम, वर्ष], बिट्स पिलानी, पिलानी परिसर
> **मार्गदर्शक प्राध्यापक:** [मार्गदर्शकांचे नाव], [पद], [विभाग], बिट्स पिलानी
> **दिनांक:** [दिनांक]
>
> **प्रति,** [अधिकाऱ्यांचे पद], [कार्यालयाचे नाव], [शहर]
>
> **विषय:** विनाव्यावसायिक विद्यार्थी संशोधन प्रकल्पासाठी कृषी माहिती मिळण्याबाबत विनंती (बिट्स पिलानी)
>
> महोदय/महोदया,
>
> मी बिट्स पिलानी येथील विद्यार्थी असून [मार्गदर्शकांचे नाव] यांच्या मार्गदर्शनाखाली एका शैक्षणिक प्रकल्पावर काम करत
> आहे. महाराष्ट्रातील शेतकऱ्यांच्या प्रश्नांची उत्तरे मराठी व इंग्रजीत, अधिकृत माहितीच्या आधारे आणि प्रत्येक उत्तरात
> स्रोताचा उल्लेख करून देणारी माहिती प्रणाली तयार करणे, हा या प्रकल्पाचा उद्देश आहे. हा प्रकल्प विनाव्यावसायिक आहे.
>
> आपल्या कार्यालयाकडून खालील माहिती मिळावी, अशी विनंती आहे:
>
> [यादीतील बाबी: माहिती, भौगोलिक स्तर, वर्षे, अपेक्षित स्वरूप]
>
> शक्य असल्यास:
> १. स्कॅन केलेल्या प्रतींऐवजी एक्सेल/सीएसव्ही किंवा मूळ वर्ड/एक्सेल फाइल्स;
> २. मराठीत प्रसिद्ध झालेल्या दस्तऐवजांच्या मूळ मराठी प्रती;
> ३. स्तंभ, एकके व वापरलेले संकेतांक यांचे थोडक्यात वर्णन;
> ४. ही माहिती या विनाव्यावसायिक शैक्षणिक प्रणालीत साठवून वापरण्याची आणि आपल्या कार्यालयाचा स्रोत म्हणून उल्लेख
>    करून आकडे व लहान उतारे उद्धृत करण्याची लेखी परवानगी, तसेच आपण सुचवाल ती श्रेय-ओळ;
> ५. प्रत्येक माहितीच्या अद्ययावतीकरणाची नेहमीची वारंवारता.
>
> **आम्हाला कोणतीही वैयक्तिक माहिती नको आहे.** आम्हाला फक्त एकत्रित आकडेवारी (उदा. जिल्हा किंवा तालुका स्तरावरील
> एकूण आकडे) हवी आहे. कृपया शेतकऱ्यांची नावे, सर्व्हे क्रमांक, ७/१२ उतारे, आधार किंवा दूरध्वनी क्रमांक किंवा कोणत्याही
> व्यक्तीविषयीची नोंद पाठवू नये.
>
> [पर्यायी: [आधीच उपलब्ध बाबी] आपल्या संकेतस्थळावर उपलब्ध असून त्या आम्ही प्रसिद्ध स्वरूपात वापरू; वरील बाबींचीच
> विनंती आहे.]
>
> मार्गदर्शक प्राध्यापकांचे पत्र सोबत जोडले आहे. ही विनंती वेगळ्या पद्धतीने करणे आवश्यक असल्यास कृपया योग्य
> प्रक्रियेबाबत मार्गदर्शन करावे.
>
> धन्यवाद.
>
> आपला/आपली विश्वासू,
> [आपले नाव], [ओळख क्रमांक]
> [ईमेल] · [दूरध्वनी]
>
> सोबत: मार्गदर्शक प्राध्यापकांचे पत्र
