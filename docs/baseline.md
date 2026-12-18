# Baseline (Phase 4, before refinement)

Recorded 2026-12-18 on Windows 11, 12th Gen Intel i5-1235U, 15.7 GB RAM, Python 3.13, a virtualenv rebuilt from
`requirements-dev.txt` + `requirements-optional.txt`. Git tag `baseline`. All inputs are synthetic.

## Parity

No code changes were needed to install, import or run. Every CLI command was exercised:

| Command | Result |
|---|---|
| `ingest` (weather JSON), `status` (en, mr), `trace`, `export`, `backup`, `sources`, `check-licenses`, `query` | work |
| `ingest` with `--no-llm` on PDF/PNG without a profile | fails cleanly (expected, as in the reference) |
| `ingest` (CSV), `ask` | fail cleanly: no Ollama model is pulled |
| `status` on a database that does not exist | raw traceback (reference behaviour, F21) |
| `scripts/make_figures.py` without a database | raw traceback |
| `training/train_lora.py`, `eval/adapter_eval.py` | need `torch` (not declared, as in the reference, F22) |

**Not verified:** OCR recognition (Tesseract not installed), the real LLM path (no model), `weather`/`imd` network
calls (no source approved), anything on real Maharashtra data.

## Tests and coverage

`pytest`: **178 passed, 2 skipped** (the two need Tesseract), about 15 s.

Branch coverage of `agri`, `eval/scoring.py`, `eval/run_eval.py`, `scripts/sample_queries.py`: **97%**.
Reproduce: `pytest --cov=agri --cov=eval.scoring --cov=eval.run_eval --cov=scripts.sample_queries --cov-branch`

Coverage counts executed lines; OCR, Ollama, Hugging Face, Playwright and HTTP are exercised through fakes, so it
says nothing about how those real components behave.

Characterization tests (`tests/characterization/`) lock current behaviour, including known bugs. Golden values are
in `golden/pure.json`.

## Static analysis

| Tool | Count | Notes |
|---|---:|---|
| ruff 0.17.8 (`ruff.toml`: E,F,W,B,I, 120 columns), whole repo | 135 | 96 long lines, 13 lambda assignments |
| mypy 2.5.0 (`mypy.ini`) | 47 errors, 14 files | 52 files checked |
| vulture 2.16 (confidence >= 60) | 9 | some are false positives (`row_factory`, unused tuple fields) |
| deptry 0.25.1 | 17 | torch/transformers/peft undeclared; matplotlib and playwright declared only in the optional file |
| bandit 1.9.4 | 1 high, 8 medium, 6 low | high = SHA-1 used as a dedupe key (B324), not for security |
| secrets scan (`git grep` patterns) | 0 | |

These are leads, not confirmed defects.

## Complexity (radon)

241 blocks, average B (5.3). Hot spots (D or worse):

| Function | CC |
|---|---:|
| `eval/run_eval.py main` | 68 (F) |
| `agri/profiles/district_tables.py extract` | 45 (F) |
| `agri/agents/query_agent.py ask` | 27 (D) |
| `agri/agents/tabular_agent.py apply_mapping` | 27 (D) |
| `agri/storage/db.py _seed_locations` | 23 (D) |
| `agri/core/observation.py validate` | 21 (D) |

## Import time (median of 5 fresh processes)

| Import | ms |
|---|---:|
| `agri.cli` | 181 |
| `agri.tools.pdf_extractor.preprocess` | 276 |
| `agri.orchestrator.supervisor` | 1646 |
| `agri.agents.query_agent` | 2255 |

## OCR path (`python scripts/baseline.py`)

Six synthetic 2500x1250 px pages, median of 5.

| Measure | Value |
|---|---|
| Preprocess, `scan` preset (the default) | 1.6 - 2.6 s per page |
| Preprocess, `light` preset | 115 - 145 ms per page |
| `read_pages`, PDF text layer only | 19 ms |
| Peak traced memory, `scan` preset | 260 MB |
| Peak process working set for the whole script | 375 MB |
| Tesseract recognition | **not measured** |

Step breakdown of `scan` on one page: non-local-means denoise 1485 ms, Sauvola 169 ms, deskew 112 ms,
closing 11 ms. Denoise is the hot spot.

Timings moved by up to about 20% between two runs on this laptop, so a claimed 10% gain in Phase 5 needs repeated
runs under the same conditions. Speed says nothing about accuracy: no preset change should be accepted without OCR
measurements.

## Leads for the Phase 5 ledger (found in Phase 4, not fixed)

| Severity | Where | Finding |
|---|---|---|
| High | `agri/agents/tabular_agent.py:117` | spreadsheet cell locators are reversed (`sheet!2C`, not `sheet!C2`); trace-back raises, so `eval/run_eval.py` would crash on a database holding such rows. Same line in the reference. |
| Medium | `eval/run_eval.py trace_back` | no branch for `csv:` locators, so CSV values always count as not traceable |
| Medium | dependencies | AES-encrypted PDFs raise `DependencyError` (`cryptography` not declared), even with an empty password |
| Medium | tests with `-W default` | `ResourceWarning: unclosed database` - connections are not closed somewhere (app or tests, not yet located) |
| Medium | `agri/cli.py cmd_export` | writes to `db/dump/` under the project whatever `--db` or `AGRI_SANDBOX` say |

Audit findings F4-F26 (`docs/01_gujarat_audit.md` §6) also still apply unless noted.
