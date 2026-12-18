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
