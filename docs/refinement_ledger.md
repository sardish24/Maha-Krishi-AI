# Refinement ledger (Phase 5)

Scope: Tier A. `file:line` is the first changed code line as of the fix commit (open items: current location).
Severity is the reviewer's judgement, not a tool's label.

| id | iteration | file:line | category | severity | finding | fix commit | status |
|---|---|---|---|---|---|---|---|
| L01 | 1 | agri/agents/tabular_agent.py:121 | bug | High | Spreadsheet cell locators written row-then-column, so stored facts pointed at the wrong cell | 72bae58 | fixed |
| L02 | 1 | eval/run_eval.py:35 | bug | Medium | CSV values could not be traced back by the evaluation | b1e20cb | fixed |
| L03 | 1 | agri/agents/document_agent.py:96 | robustness | High | A document with no readable page (or all below the OCR floor) finished as 'complete' with no facts | 8bf268f | fixed |
| L04 | 1 | agri/agents/query_agent.py:62 | robustness | High | Model-written SQL (endless recursive query) ran without a time limit | fa810e2 | fixed |
| L05 | 1 | agri/agents/query_agent.py:15 | robustness | Medium | Database connections left open (Windows file locks) | 26c0d86 | fixed |
| L06 | 1 | agri/agents/query_agent.py:16 | robustness | Medium | Missing database gave a traceback or created an empty file (F4, F21) | f3a556c | fixed |
| L07 | 1 | agri/orchestrator/supervisor.py:12 | robustness | Medium | Unwritable log folder or locked automation log crashed ingest (F5, F6) | db4bec3 | fixed |
| L08 | 1 | agri/agents/tabular_agent.py:40 | robustness | Medium | Bad column mapping or non-UTF-8 CSV gave unclear errors (F9, F10) | 0507598 | fixed |
| L09 | 1 | eval/run_eval.py:206 | bug | Medium | Fault injection scored an unknown source id as unhandled (F7) | 2afde06 | fixed |
| L10 | 1 | agri/core/indic.py:19 | bug | Medium | Danda repair turned roman numerals and letter labels into full stops | ce36bc9 | fixed |
| L11 | 1 | agri/core/observation.py:82 | bug | Medium | A unit counted as 'written' when it sat inside a Devanagari word | 3284318 | fixed |
| L12 | 1 | agri/core/indic.py:27 | bug | Medium | Acronyms with Marathi suffixes marked a good text layer as garbled | 32c3dce | fixed |
| L13 | 1 | agri/config.py:24 | bug | Medium | UTF-8 byte-order mark broke type detection, .env and the LGD JSON | 101e710 | fixed |
| L14 | 1 | requirements.txt:5 | bug | Medium | AES-encrypted PDFs with an empty password could not be opened | ac1db74 | fixed |
| L15 | 1 | agri/cli.py:282 | bug | Medium | export ignored the sandbox and configured dump path | 50b50fa | fixed |
| L16 | 1 | agri/cli.py:138 | bug | Medium | build resolved manifest paths against the current folder | 95e6b2c | fixed |
| L17 | 1 | agri/tools/pdf_extractor/preprocess.py:13 | bug | Medium | Placeholder screen DPI (72/96) upscaled photos and screenshots | a16dd5d | fixed |
| L18 | 1 | agri/agents/query_agent.py:15 | performance | Medium | Answer-number grounding took 18.04 s on large evidence; now 0.08 s | 1e66d7e | fixed |
| L19 | 1 | eval/run_eval.py:132 | robustness | Medium | Malformed locator crashed the evaluation | 4ee417b | fixed |
| L20 | 1 | agri/agents/base.py:4 | maintainability | Medium | ruff and mypy findings on Tier A; duplicate unit keys | 21d35dd | fixed |
| L21 | 1 | agri/cli.py:301 | robustness | Medium | Remaining open connections in export and the evaluation | 6f53d6d | fixed |
| L22 | 2 | agri/cli.py:10 | data loss | High | restore --force deleted the database before reading the dump; missing or corrupt dump left none | 44895ed | fixed |
| L23 | 2 | agri/cli.py:267 | data loss | Medium | Two backups in the same second overwrote each other | dfb7c2a | fixed |
| L24 | 2 | agri/cli.py:126 | robustness | Medium | backup/export on a missing database created an empty one; build --force with an empty manifest deleted the database | f189020 | fixed |
| L25 | 2 | agri/tools/location_resolver/core.py:13 | bug | Medium | Marathi place names with 'जिल्हा' / 'तालुका' did not resolve | eebd1bd | fixed |
| L26 | 2 | agri/cli.py:90 | robustness | Medium | weather --location all did nothing silently when no district had coordinates | fd25dc8 | fixed |
| L27 | 2 | agri/agents/tabular_agent.py:46 | robustness | Medium | Unusable header_row / variable from the model, and empty CSV, gave unclear results | 7f21fcc | fixed |
| L28 | 2 | agri/agents/web_api_agent.py:42 | robustness | Medium | Short or coordinate-less weather response raised IndexError / TypeError | d3d8c84 | fixed |
| L29 | 2 | agri/tools/pdf_extractor/core.py:57 | robustness | Medium | Very large PDF pages rendered at 300 dpi without a size limit | df5b8be | fixed |
| L30 | 2 | agri/tools/fetcher/core.py:75 | security | Medium | A URL could name the downloaded file '.' or '..' | f7a71fd | fixed |
| L31 | 3 | agri/agents/query_agent.py:340 | robustness | Medium | ask crashed on an unwritable log folder and left the run 'running' | 3f692b9 | fixed |
| L32 | 3 | agri/cli.py:310 | data loss | Medium | A failed export destroyed the previous dump | edf7ced | fixed |
| L33 | 1 | agri/agents/query_agent.py:96 | design | Medium | Number grounding is permissive: with ~400 evidence numbers the derived set is so large that most small numbers pass | - | pending (D-1) |
| L34 | 1 | agri/core/periods.py:66 | bug | Medium | Season-first periods ('खरीप २०२३-२४', 'Kharif 2023-24') are rejected | - | pending (D-2) |
| L35 | 1 | agri/tools/pdf_extractor/preprocess.py:96 | performance | Medium | nlm denoise is the slowest step; changing it needs an OCR accuracy measurement | - | deferred (D-3) |
| L36 | 2 | agri/tools/llm_extractor/core.py:64 | security | Medium | Hugging Face models load without a pinned revision (bandit B615) | - | pending (D-4) |
| L37 | 3 | agri/storage/db.py:165 | bug | Medium | Re-ingesting a file keeps the old stored page text; facts from a better re-read may not trace | - | pending (D-5) |
| L38 | 1 | agri/core/text.py:number_tokens | bug | Low | '10-20' and '2023-24' yield negative tokens; a real value written after a hyphen is rejected | - | open |
| L39 | 1 | agri/agents/spatial_agent.py:54 | design | Low | Region names match as substrings (F25) | - | open |
| L40 | 1 | eval/run_eval.py | bug | Low | Spreadsheet groundedness join never matches xlsx unit locators | - | open |
| L41 | 2 | agri/cli.py:main | robustness | Low | A file that is not a database gives a raw DatabaseError traceback | - | open |
| L42 | 2 | agri/cli.py:cmd_query | robustness | Low | Unknown query id prints nothing and exits 0 | - | open |
| L43 | 3 | agri/tools/llm_extractor/core.py:_parse | robustness | Low | Unparsable model output counts as zero facts without a warning | - | open |
| L44 | 3 | agri/agents/document_agent.py:chunk_units | robustness | Low | A single very long line is not split and is truncated at max_page_chars | - | open |
| L45 | 3 | agri/cli.py:cmd_imd | robustness | Low | A network error gives a traceback | - | open |
| L46 | 3 | scripts/sample_queries.py:main | robustness | Low | Missing database or results file gives a traceback | - | open |
| L47 | 3 | agri/tools/fetcher/core.py:http_get | robustness | Low | Download size limit is checked after the whole body is read | - | open |
| L48 | 3 | agri/core/units.py:ALIASES | maintainability | Low | Gujarati unit words are still built in rather than in a state profile | - | open |
| L49 | 1 | agri/storage/db.py:missing_marker | maintainability | Low | Unused code: missing_marker, extraction_target, DIMENSION_CANONICAL (F20); static/dynamic/smart scrapers unused (F11, F12) | - | open (removal changes the module surface) |
| L50 | 1 | requirements.txt | maintainability | Low | torch/matplotlib undeclared (F22); assert used for verification in cmd_export; git check-ignore has no timeout (F21) | - | open |
| L51 | 1 | agri/storage/db.py:206 | security | Low | bandit B324 (SHA1) and B113/B608: reviewed, not defects (dedupe key; timeout is passed; SQL fragments are fixed) | - | no change needed |
| L52 | 1 | scripts/make_figures.py | robustness | Low | Tier B: crashes without a database | - | report only |
| L53 | 4 | agri/storage/db.py:54 | bug | Medium | Read-only open used an unescaped file: URI; a folder with '#' opened another file ('no such table'), with '%xx' failed | c042197 | fixed |
| L54 | 4 | agri/core/text.py:73 | robustness | Medium | A run of 309+ digits in a quote raised OverflowError in number_tokens, failing the whole document run | c79d932 | fixed |
| L55 | 4 | agri/tools/fetcher/core.py:118 | bug | Medium | Manifest saved with a byte-order mark (Excel 'CSV UTF-8') made build crash with KeyError 'source_id' | effb093 | fixed |
| L56 | 4 | agri/cli.py:296 | robustness | Low | export verified the dump with assert (skipped under python -O; traceback on failure) | 9ff6a1c | fixed |
| L57 | 4 | eval/run_eval.py:284 | robustness | Low | Files opened inline without closing (lines 284, 437, 463); temp work folder never removed | - | open |
| L58 | 4 | eval/run_eval.py:main | robustness | Low | Missing production database, automation log or metrics file gives a traceback | - | open |
| L59 | 4 | agri/tools/pdf_extractor/preprocess.py:27 | bug | Low | 32-bit float images (mode F, values 0-1) convert to an all-black page | - | open |
| L60 | 4 | agri/profiles/district_tables.py:127 | bug | Low | Repeated column-number header row is not recognised when printed in Devanagari digits | - | open |
| L61 | 4 | configs/settings.yaml | maintainability | Low | llm.provider and paths.reference are defined but never read (inherited) | - | open |
| L62 | 4 | agri/core/periods.py:93 | robustness | Low | An empty seasons.aliases map makes every 'YYYY x' period raise KeyError | - | open |
| L63 | 4 | agri/profiles/open_meteo_daily.py:57 | robustness | Low | A daily variable that is not a list raises TypeError instead of a clear message | - | open |
| L64 | 5 | agri/tools/pdf_extractor/preprocess.py:119 | performance | Medium | Sauvola thresholding kept ~6 float64 copies of the page: +1.7 GB on a 35-megapixel scan (A4 page peak 516 MB) | d2373dc | fixed (+872 MB, A4 peak 307 MB; output bit-identical) |
| L65 | 5 | agri/tools/pdf_extractor/ocr.py:20 | bug | High | On Windows pytesseract splits the recognition config without removing quotes: a tessdata folder with a space (C:\Program Files\..., this project folder) reached Tesseract as 'C:/...' and every page would fail OCR while the language check passed | cfc7dfc | fixed (folder passed as TESSDATA_PREFIX; verified by capturing the launch arguments, not with a real Tesseract) |
| L66 | 5 | agri/profiles/district_tables.py:46 | bug | Medium | isdigit() accepts footnote markers ('3²') that int() rejects: one footnoted serial number aborted the whole table | bd753b5 | fixed |
| L67 | 5 | agri/core/observation.py:77 | performance | Medium | The unit check for model proposals re-normalised the whole document per proposal: 200 proposals on a 300-page text took 26.6 s | a546b41 | fixed (0.2 s) |
| L68 | 5 | agri/tools/pdf_extractor/ocr.py:47 | robustness | Low | `tesseract --list-langs` (pytesseract.get_languages) runs without a timeout | - | open |
| L69 | 5 | agri/orchestrator/supervisor.py:117 | robustness | Low | init_db / start_run run before the error handling in ingest and ask: a locked or non-database file gives a traceback | - | open |
| L70 | 5 | agri/orchestrator/supervisor.py:route_rule | robustness | Low | An empty file is reported as "No agent handles media type 'unknown'" rather than as empty | - | open |
| L71 | 5 | docs/02_migration_map.md:254 | maintainability | Low | Planning doc still says the tessdata folder is passed as --tessdata-dir (superseded by L65) | - | open (historical doc) |
| L72 | 6 | agri/core/observation.py:86 | maintainability | Low | Comment claimed digits may precede a unit; \w excludes them (behaviour as in the reference) | 4ecfe5a | fixed |
| L73 | 6 | agri/core/text.py:46 | robustness | Low | Unicode minus ('−3.2') and a trailing point ('12.') are not read as numbers | - | open |
| L74 | 6 | agri/cli.py:_backup | robustness | Low | An unwritable backups folder gives a traceback in backup / build --force (nothing is lost) | - | open |
| L75 | 6 | configs/state_profile/maharashtra.yaml:51 | data | Low | Marathi unit abbreviations 'हे.' and 'मे. टन' are not in unit_aliases | - | pending (language review) |
| L76 | 6 | agri/storage/db.py:insert_observations | design | Low | A later edition that revises a value has the same natural key: the first stored value is kept and the revision is only counted as a duplicate | - | pending (D-6) |
| L77 | 7 | requirements-dev.txt | maintainability | Low | Development tools were unpinned: a new ruff/mypy adds rules and breaks before/after comparability | d231b8d | fixed |
| L78 | 7 | agri/tools/pdf_extractor/ocr.py:36 | bug | Low | A relative ocr.tessdata_dir was resolved against the current folder, not the project folder as settings.yaml states | 503ea87 | fixed |
| L79 | 7 | agri (74 functions) | maintainability | Low | 74 public functions have no docstring (mostly cmd_* handlers and one-line helpers) | - | open |
| L80 | 7 | agri/cli.py:cmd_weather | robustness | Low | An invalid date range is reported once per district for `--location all` | - | open |
| L81 | 7 | agri/agents/tabular_agent.py:read_table | data | Low | Formula cells saved without cached values (non-Excel tools) read as empty; such rows are skipped | - | open |
| L82 | 8 (Phase 6) | agri/tools/fetcher/core.py:acquire | security | Medium | Download approval (`approved`, `robots_checked`) is recorded and reported but not enforced: any URL given to ingest or imd is downloaded | - | pending (D-7) |

## Summary

| severity | found | fixed | open / pending / report-only |
|---|---|---|---|
| Critical | 0 | 0 | 0 |
| High | 5 | 5 | 0 |
| Medium | 40 | 34 | 6 |
| Low | 37 | 4 | 33 |

## Iterations

| iteration | new Critical | new High | new Medium (fixed + open) |
|---|---|---|---|
| 1 | 0 | 3 | 21 |
| 2 | 0 | 1 | 9 |
| 3 | 0 | 0 | 3 |
| 4 | 0 | 0 | 3 |
| 5 | 0 | 1 | 3 |
| 6 | 0 | 0 | 0 |
| 7 | 0 | 0 | 0 |

Stage 5a stopped after iteration 3: it found no new Critical or High finding.

Stage 5b (independent verification, from iteration 4): the code was re-read from scratch and every 5a fix
re-checked by reading the code and its test, the riskiest also by probing; none was found wrong. The 5a test for byte-order-mark JSON only
checked type detection; the full Open-Meteo path was probed and works. All 22 unclosed SQLite connections
reported by the test run are opened by test code, not by application paths.
Iteration 5 lenses: Windows/locale behaviour, external calls, memory and time profiling on large inputs,
16 malformed files through the real ingest path (all fail with a readable reason).
Iteration 6 lenses: message catalogue consistency (59 keys, every placeholder, both languages), value-level checks
of Marathi/English/digit inputs (periods, seasons, units, numbers, language ID, validation), a regression read of
the whole Phase 5 diff, unwritable output folders. No new Critical/High/Medium.
Iteration 7 lenses: provenance of spreadsheet cell addresses (sheets not starting at A1), external-input safety,
reproducible setup and docstrings, configuration paths. No new Critical/High/Medium.

Phase 5 stopped after iteration 7 (cap 8): iterations 6 and 7 found no new Critical, High or Medium finding;
tests, ruff and mypy are green; every Tier A module was read in iteration 4 and by lens in iterations 5-7.

L82 was found afterwards, while writing the Phase 6 documents; it is not an eighth review iteration.

## Notes

- Spreadsheet facts ingested before 72bae58 hold reversed cell locators; rebuild such databases. None with real data exists.
- Not exercised: real Tesseract recognition and a real model (neither is installed). Orientation detection, OCR
  timeouts and model replies are tested with stand-ins only.
