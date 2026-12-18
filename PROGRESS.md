# Progress

## Current phase
Phase 4 (Parity and baseline): complete, waiting at the gate. Tag `baseline`.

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

## Not verified
- Real OCR recognition (Marathi or English): Tesseract is not installed.
- The local LLM path: Ollama runs but has no model pulled; tests use a fake model.
- Nothing has run on real Maharashtra data.
- Marathi UI strings (`agri/i18n/mr.yaml`) are marked VERIFY(language).

## Next
Phase 5: Refinement loop, stage 5a (Tier A only). Seed the ledger from `docs/baseline.md`
leads and audit findings F4-F26.

## Open questions (for the user)
- Approval to download: Tesseract 5 for Windows + tessdata_best `mar`, `eng`, `hin`, `osd`; Noto Sans Devanagari;
  and the Ollama model `qwen2.5:7b`.
- The Maharashtra source list (D1) and official material for V1-V9, V11-V12.
- Should someone who reads Marathi review `agri/i18n/mr.yaml`?

## Current git commit
See `git log -1` / tag `baseline`.
