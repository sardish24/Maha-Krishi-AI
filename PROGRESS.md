# Progress

## Current phase
Phase 2 (Migration design): plan written, waiting at the gate for plan approval.

## Done
- Phase 0: reference cloned to `../reference/AI-Agriculture-Gujarat/` (commit `fdde3e7`, still clean); repo initialized.
- Phase 1: `docs/01_gujarat_audit.md` (architecture, stack, coupling inventory, 14-source registry, tiers, findings F1-F26).
- Phase 2: `docs/02_migration_map.md`: state profile design and hoist map (§2), substitution map for every inventory
  item (§3), adapter slots (§3.5), Marathi/OCR upgrade plan (§4), source manifest design (§5), VERIFY/TODO list
  V1-V16, D1-D3 (§6), test strategy (§7), risks R1-R11 (§8), Phase 3 build order (§9). Decisions 8-16.

## Next
Phase 3: Build the replica (after the user approves the plan). Follow `docs/02_migration_map.md` §9.

## Open questions (for the user)
- Plan approval, and in particular: profile path `configs/state_profile/` (decision 8), not porting the Gujarat
  profiles (decision 12), image input support (PNG/JPEG/TIFF) as part of the OCR upgrade.
- Approval to download: Tesseract 5 for Windows + tessdata_best `mar`, `eng`, `hin`, `osd`; Noto Sans Devanagari.
- The Maharashtra source list (D1) and official material for V1-V9, V11-V12.

## Current git commit
See `git log -1` (Phase 2 commit: "docs: phase 2 migration design").
