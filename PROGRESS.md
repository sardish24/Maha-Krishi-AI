# Progress

## Current phase
Phase 5 (Refinement loop): complete after 7 iterations (5a: 1-3, 5b: 4-7), waiting at the gate.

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

## Not verified
- Real OCR recognition (Marathi or English): Tesseract is not installed.
- The local LLM path: Ollama runs but has no model pulled; tests use a fake model.
- Nothing has run on real Maharashtra data.
- Marathi UI strings (`agri/i18n/mr.yaml`) are marked VERIFY(language).

## Next
Phase 6: Final report and handoff.

## Open questions (for the user)
- Approval to download Tesseract 5 + `mar`, `eng`, `hin`, `osd`, Noto Sans Devanagari and `qwen2.5:7b` (not given yet).
- Decisions D-1 to D-6 in `docs/03_pending_data_work.md`.
- No Maharashtra sources yet. The user reads Marathi and will check the Marathi strings when sources arrive.

## Current git commit
See `git log -1` (end of Phase 5); Phase 4 is tag `baseline`.
