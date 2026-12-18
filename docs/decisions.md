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
