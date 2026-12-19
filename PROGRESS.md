# Progress

## Current phase
Phase 8 (Maharashtra v2 design, design only, no code changed): complete, on branch `maha-v2` (made from `Ishaan`
at `ed56b8e`; local commits, not pushed). Phase 7 is on `Ishaan`; Phase 6 handoff is tag `v1-refined`.

## Done
- Phase 0: reference cloned to `../reference/AI-Agriculture-Gujarat/` (commit `fdde3e7`, still clean); repo initialized.
- Phase 1: `docs/01_gujarat_audit.md` (architecture, coupling inventory, tiers, findings F1-F26).
- Phase 2: `docs/02_migration_map.md` (approved).
- Phase 3: reference imported and ported (state profile `configs/state_profile/maharashtra.yaml`, source manifest
  `data/sources/maharashtra_sources.yaml`, Marathi/Devanagari normalisation, language ID, preprocessing, OCR wrapper,
  image input, UI strings en/mr). Synthetic fixtures and tests: 60 passed, 2 skipped (OCR, Tesseract not installed).
  Decisions 17-25.

- Phase 4: clean venv; every CLI command exercised (no parity fixes needed); characterization tests
  (`tests/characterization/`): 178 passed, 2 skipped, 97% branch coverage; `docs/baseline.md`. Decisions 26-29.

- Phase 5 stage 5a: 32 findings fixed (4 High, 28 Medium, 0 Critical); iteration 3 found no new Critical/High.
  `docs/refinement_ledger.md`, `docs/03_pending_data_work.md`. Decisions 30-36.
- Phase 5 stage 5b, iteration 4: code re-read from scratch, 5a fixes re-checked (none wrong); 3 new Medium
  fixed (database path with '#'/'%', long digit runs, manifest byte-order mark), 1 Low fixed, 7 Low logged.
- Iteration 5: 1 High fixed (OCR on Windows with a tessdata folder containing a space), 3 Medium fixed
  (Sauvola memory halved, footnoted table serials, unit-check time 26.6 s -> 0.2 s), 4 Low logged.
- Iteration 6: no new Critical/High/Medium (5 Low; design item D-6 added).
- Iteration 7: no new Critical/High/Medium (2 Low fixed: dev tool pins, relative tessdata path; 3 Low logged).
  Stopping rule met. Final: 248 passed, 2 skipped, 98% branch coverage; ruff and mypy clean. Decisions 37-40.
- Phase 6: `docs/04_final_report.md`, `docs/03_pending_data_work.md` (ordered checklist). Found: download approval
  is not enforced (L82, D-7). Decision 41.
- Phase 7 (read-only research, nothing downloaded): `docs/05_data_coverage_matrix.md` (what the code needs, silent
  gaps), `docs/06_data_source_catalogue.md` (MH01-MH72 and G1-G12: 82 sources, 35 VERIFIED / 38 LISTED / 9
  UNCHECKED; download and API proposals in Appendix A; spot-check of 15 VERIFIED entries in Appendix B, all held),
  `docs/07_authority_request_checklist.md` (every request item with Priority and Code support; land records
  aggregated only; English and Marathi letter templates), `docs/08_test_set_plan.md` (300 questions, 40 traps).
  `data/sources/maharashtra_sources.yaml`: 22 entries, none approved. Pending-work D-8, D-9 added. Decisions 42-44.
  Tests unchanged: 248 passed, 2 skipped.
- Phase 8 (design only; read-only research; no installs, downloads or code changes): `docs/09_v2_architecture.md`
  (hardware, gap analysis of the six capabilities, v1/v2 diagrams, weak-model strategy, minimum viable level per
  layer, risks, stronger-model triggers), `10_v2_schema_changes.md` (migrations 001-004: taluka/circle/village/market
  levels, price/soil variables, freshness columns, text chunks + FTS5), `11_v2_text_layer_design.md` (ingestion,
  chunking, tags, keyword vs embedding vs hybrid retrieval; the Marathi FTS5 tokenizer was tested in memory),
  `12_v2_live_feeds.md`, `13_v2_answer_checking.md` (entity/date/support checks, dose guard, refusal table),
  `14_v2_marathi_language.md`, `15_v2_eval_harness.md` (metrics Q1-Q14, thresholds, regression gate),
  `16_v2_roadmap.md` (R0-R11, data-dependent steps last, depth backlog). Decisions 45-50; open decisions V-1 to V-12.
  Tests unchanged: 248 passed, 2 skipped.

## Not verified
- Real OCR recognition (Marathi or English): Tesseract is not installed.
- The local LLM path: Ollama runs but has no model pulled; tests use a fake model.
- Nothing has run on real Maharashtra data.
- Marathi UI strings (`agri/i18n/mr.yaml`) are marked VERIFY(language).

## Next
Decide the open decisions V-1 to V-12 (`docs/decisions.md`), then roadmap step R0 (migration mechanism, doc 16).
In parallel: approve (or not) the download proposals in 06 Appendix A and send the requests in 07.

## Open questions (for the user)
- Phase 8: V-1 to V-12 (answer command, retrieval method, trigram index, thresholds, D-6 stages, language-ID models,
  reply form and digits, price source, pesticide scope, non-commercial licences, stronger-model triggers, summary
  default). Approval to pull an embedding model and to call Open-Meteo forecast live.
- D-6 (revised figures; now P1, advance estimates are revised), D-7 (block unapproved downloads?), D-8 (Devanagari
  text layers come out in the wrong order), D-9 (new capabilities: prices, taluka level, advice text), D-1, D-5;
  D-2 to D-4 need real files.
- Which manifest entries to approve; a data.gov.in API key; the boundary licence conflict (06, MH09);
  review of the Marathi letter template (07 §20).
- Approval to download Tesseract 5 + language data, Noto Sans Devanagari and `qwen2.5:7b` (not given).
- No Maharashtra sources yet. The user reads Marathi and will check the Marathi strings when sources arrive.

## Current git commit
See `git log -1` on branch `maha-v2` (Phase 8, local only); Phase 7 is on `Ishaan` (local only); tag
`v1-refined` is Phase 6, `baseline` is Phase 4.
