# Progress

## Current phase
Phase 6 (Final report and handoff): complete. Tag `v1-refined`. All phases done.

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

## Not verified
- Real OCR recognition (Marathi or English): Tesseract is not installed.
- The local LLM path: Ollama runs but has no model pulled; tests use a fake model.
- Nothing has run on real Maharashtra data.
- Marathi UI strings (`agri/i18n/mr.yaml`) are marked VERIFY(language).

## Next
Supply data: `docs/03_pending_data_work.md`, starting with decision D-7, installation and official reference files.

## Open questions (for the user)
- D-7 (block unapproved downloads?), D-1 (answer checking), D-6 (revised figures), D-5; D-2 to D-4 need real files.
- Approval to download Tesseract 5 + language data, Noto Sans Devanagari and `qwen2.5:7b` (not given).
- No Maharashtra sources yet. The user reads Marathi and will check the Marathi strings when sources arrive.

## Current git commit
See `git log -1` (tag `v1-refined`); Phase 4 is tag `baseline`.
