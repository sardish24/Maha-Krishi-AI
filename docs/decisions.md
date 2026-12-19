# Decisions

| # | Phase | Decision | Reason |
|---|-------|----------|--------|
| 1 | 0 | Save the user's brief as `docs/00_brief.md`. | Later-phase instructions would otherwise be lost on a context clear or model switch. |
| 2 | 0 | Default branch is `main`. | Common convention; nothing is pushed. |
| 3 | 1 | Ran the reference test suite on a scratch copy (`git archive` into the session scratchpad), not in `../reference/`. | Running pytest in place writes caches; the reference must stay untouched. |
| 4 | 1 | Used Python 3.13 for the reference run instead of the pinned 3.12. | 3.12 is not installed; all 42 tests pass on 3.13, so parity is not affected. |
| 5 | 1 | Committed the scan script and its full output under `docs/audit/` (2.8 MB TSV). | The inventory must be reproducible and complete; the doc lists code/config lines and counts the data files. |
| 6 | 1 | Classified `gj13_open_meteo` as Tier B, the other six `gjXX` profiles as Tier C. | The Open-Meteo parser is state-independent (only its source id is coupled); the others fingerprint specific Gujarat documents. |
| 7 | 1 | Severity in the audit findings table is an estimate only; the Phase 5 ledger decides. | Phase 1 is report-only. |
| 8 | 2 | Proposed path `configs/state_profile/maharashtra.yaml` instead of the brief's `config/state_profile/`. | The repo already uses `configs/`; two config folders would confuse. Pending user confirmation at the gate. |
| 9 | 2 | Default extractor backend `ollama` (not `hf`) until a Maharashtra LoRA adapter exists; `adapter_repo: ""`. | The reference reports base 1.5B F1 0.000 without its adapter, and the adapter is trained on Gujarat text. |
| 10 | 2 | Profile holds only values hard-coded in Python/SQL; existing config files keep their format with Maharashtra values. | Smallest deviation that removes scattered find-and-replace. |
| 11 | 2 | Schema column `name_gu` -> `name_mr`; state id `GJ` -> `MH`; source ids `MHxx` in the order of the user's list. | "Rename identifiers for Maharashtra"; table shapes unchanged. |
| 12 | 2 | Gujarat document profiles (gj01, gj06-gj10) not ported; `district_tables` engine and Open-Meteo parser ported. | They fingerprint Gujarat files only; their tests need the Gujarat corpus. Pending user confirmation. |
| 13 | 2 | Language ID: script shares + `lingua-language-detector` (mr/hi/en) + lexical tie-breaker. | Offline, no model download, Apache-2.0; separates Marathi from Hindi, which a script test cannot. |
| 14 | 2 | No translate-then-extract for Marathi. | Grounding requires the quote verbatim in the source unit. |
| 15 | 2 | OCR thresholds and preprocessing presets are placeholders until real scans exist. | Tuning on synthetic pages alone would overfit. |
| 16 | 2 | UI language via `AGRI_UI_LANG`, not a new CLI flag. | Keeps CLI interfaces identical to the reference. |
| 17 | 3 | Lexical Marathi/Hindi markers run first; lingua is only a fallback at >= 0.80. | lingua labelled a short Marathi sentence as Hindi. |
| 18 | 3 | A Devanagari word containing another script's letter marks the PDF text layer as garbled. | A broken font map scored 1.0 (perfect) without it, so the page would never reach OCR. |
| 19 | 3 | Kept the English canonical crop names; removed Gujarati synonyms; Marathi synonyms are TODO(data). | Crop vocabulary must not be invented. |
| 20 | 3 | Removed `eval/build_cases.py`, `scripts/make_indicator_labels.py`, `scripts/compare_pdf_tools.py`, `docs/challenge.md` and the Gujarat-only figures. | Each depended entirely on specific Gujarat files or results. |
| 21 | 3 | No downloads (Tesseract, tessdata, Noto font); OCR tests on real recognition are skipped. | Downloads need the user's explicit approval. |
| 22 | 3 | Synthetic Marathi images/PDFs are rendered with PyMuPDF `insert_htmlbox`. | Pillow here lacks raqm and cannot shape Devanagari. |
| 23 | 3 | Tests use an invented state profile (`tests/fixtures/synthetic_state_profile.yaml`), not Maharashtra. | No real district data is available, and a third state exposes leftover coupling. |
| 24 | 3 | Reference tests that need the Gujarat corpus (weather replay, IMD parser, district tables, sample queries) were not ported. | TODO(data): re-create them when Maharashtra sources exist. |
| 25 | 3 | matplotlib 3.11.2 ships libraqm and shapes Devanagari with Nirmala UI (V16 closed). | Checked by viewing a rendered image. |
| 26 | 4 | Characterization tests lock current behaviour, including known bugs; each such test says so. | Phase 5 changes behaviour only deliberately, with the test updated in the same commit. |
| 27 | 4 | Did not fix the inherited bugs found in Phase 4. | Phase 4 allows parity fixes only; they are Phase 5 ledger entries. |
| 28 | 4 | Pinned lint and type settings in `ruff.toml` and `mypy.ini`; dev tools in `requirements-dev.txt`. | Ruff's default rules change between versions, which would make counts incomparable. |
| 29 | 4 | Did not download Tesseract, language data, fonts or an Ollama model. | No explicit approval; OCR and LLM accuracy stay unmeasured. |
| 30 | 5 | ruff ignores line length (E501), two test-only rules, and the Tier B/C files. | Line length is style only; Tier B/C is report-only in Phase 5. |
| 31 | 5 | A CSV that is not UTF-8 or UTF-16 is rejected, not guessed. | A wrong code page would silently corrupt Marathi text. |
| 32 | 5 | A document with no readable page fails the run. | 'Complete' with no facts hides an OCR problem. |
| 33 | 5 | Image DPI of 96 or less is ignored; PDF pages are rendered at most 89 million pixels. | Cameras write placeholder DPI; unbounded pages exhaust memory. |
| 34 | 5 | Model-written SQL is interrupted after 10 seconds. | An endless recursive query is otherwise unstoppable. |
| 35 | 5 | restore and export build a temporary file and replace the old one only after verification. | A failure must not destroy the only good copy. |
| 36 | 5 | Added `cryptography` to requirements. | pypdf needs it for AES-encrypted government PDFs. |
| 37 | 5 | The tessdata folder reaches Tesseract as TESSDATA_PREFIX, not as `--tessdata-dir`. | pytesseract keeps quotes on Windows, so a folder with a space broke recognition. |
| 38 | 5 | A performance change must give bit-identical output (checked by a test) or it is not taken. | No OCR accuracy measurement is possible without Tesseract and real scans. |
| 39 | 5 | Stage 5b stopped after iteration 7: iterations 6 and 7 found no new Critical/High/Medium. | Stopping rule of the brief; cap was 8. |
| 40 | 5 | Development tools pinned in requirements-dev.txt. | Before/after lint and type counts must be comparable. |
| 41 | 6 | Download approval not enforced in code: recorded as D-7 and the false header comment corrected; behaviour unchanged. | Blocking downloads changes the interface's behaviour and is the user's choice. |
| 42 | 7 | Each source gets a Priority (P1-P3, judged by farmers' questions) and a separate "Code support today" field; sources that need new capabilities are still catalogued and requested. | The user decides on code work separately; data value should not depend on today's schema. |
| 43 | 7 | The manifest lists only sources whose data the current code can store; the rest stay in docs 06 and 07. | `run.py build` reads the manifest; entries it cannot store would mislead. |
| 44 | 7 | Source tags: VERIFIED = page opened and seen; LISTED = search result only (including fetch failures); UNCHECKED = general knowledge. | No source, URL or licence is stated as fact without saying how it was seen. |
| 45 | 8 | v2 is additive: new modules, tables and nullable columns through a `PRAGMA user_version` migration runner; `facts`, `ask` and `location_aliases` keep their v1 behaviour. | The user requires the v1 tests to pass at every step. |
| 46 | 8 | New document, page and location fields go into side tables (`doc_meta`, `page_quality`, `location_extra`, `location_names`). | `save_document`, `_seed_locations` and the alias insert use positional `VALUES (?,...)`, so a new column would break them. |
| 47 | 8 | Forecasts are stored in a `forecasts` table, never in `observations`; answers read feeds from the cache only, and the network is never called while answering. | A forecast is not a published fact; a slow or down feed must not block an answer. |
| 48 | 8 | FTS5 index uses `unicode61 categories 'L* N* Co M*' remove_diacritics 0`. | Tested in memory on SQLite 3.45.3: the default tokenizer splits Marathi words at vowel signs (doc 11 §3). |
| 49 | 8 | Rules and templates before the model: code renders numbers, names, citations, language and refusals; the model plans and optionally summarises. | The local model is weak, and Qwen2.5 does not name Marathi among its languages (VERIFIED absence). |
| 50 | 8 | No dose is ever generated, converted or translated; a dose is shown only inside a verbatim quote from an approved, current document naming a registered, non-banned product. | Safety; doc 13 §5. |

## Open decisions (Phase 8)

Each has options and a recommendation. None blocks the design. The roadmap step that needs each answer is given.

| Id | Question | Options | Recommendation | Needed by |
|---|---|---|---|---|
| V-1 | How does v2 reach users? | (a) new `run.py answer` command, `ask` unchanged; (b) replace `ask` | (a); make `answer` the documented default only after the R11 gate | R6 |
| V-2 | Retrieval method | (a) FTS5 + glossary only; (b) embeddings only; (c) hybrid | (a) as the MVL behind a `Retriever` interface; compare (c) with bge-m3 via Ollama and multilingual-e5-small / IndicSBERT in R10, and adopt only if hit@5 gains ≥ 0.05 (doc 15) | R5, R10 |
| V-3 | Second index for romanised or OCR-noisy text | (a) none; (b) FTS5 trigram index | (a) first; add (b) only if the romanised eval block (Q10) misses its threshold | R10 |
| V-4 | Thresholds for "fairly accurate" | doc 15 §4 values; stricter; looser | doc 15 §4 values as targets, revisited after the first live run with recorded reasons | R11 |
| V-5 | D-6: advance and final estimates | (a) keep the latest only; (b) keep all stages and mark the current one | (b): append `estimate_stage` to `fact_key` only when set (v1 keys unchanged), set `superseded_by`, answer with the current stage unless asked | R2 |
| V-6 | Model-based language ID and transliteration | IndicLID (MIT, 1.4 GB full), fastText lid.176 (CC BY-SA 3.0), IndicXlit (MIT, ~11M); or rules only | rules and glossary in the MVL; revisit after Q8 and Q10 live results; fastText needs a share-alike licence check first | R10 |
| V-7 | Reply form for romanised Marathi and Hindi questions; digit style | romanised: Devanagari or romanised; Hindi: Marathi or Hindi; digits: ASCII or Devanagari | romanised → Devanagari Marathi; Hindi → Marathi with a note; digits ASCII by default (setting), user to confirm as the Marathi reviewer | R4 |
| V-8 | Price source | (a) MSAMB daily prices (terms not read); (b) data.gov.in API (key needed, GODL UNCHECKED); (c) manual CSV import only | (c) now; then (b) once a key is obtained and terms are read; (a) after its terms are checked | R8, R9 |
| V-9 | Pesticide scope | (a) registered and banned lists only; (b) also crop-wise label claims | (a) in the MVL; check whether CIB&RC label claims are published in usable form (UNCHECKED) before (b) | R7, R9 |
| V-10 | Licence stance | keep v2 academic and non-commercial; or plan for commercial use | non-commercial: Open-Meteo's free tier is non-commercial only (VERIFIED), and Sarvam-1 has a non-commercial licence (VERIFIED); any other use needs a fresh review | R8 |
| V-11 | When to move to a stronger model | proposed triggers in doc 09 §7; options: larger local model, hosted API | keep qwen2.5:7b; switch only if a trigger fires on the live eval; a hosted API needs a privacy and cost decision | R11 |
| V-12 | Model summary under quotes and values | off; on | off by default; turn on after the support check passes Q3 and Q11 on the live set | R11 |
