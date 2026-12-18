# AI-Agriculture-Maharashtra

## Purpose
An exact functional replica, for Maharashtra, of the Gujarat agriculture AI system
(https://github.com/varprabhlite/AI-Agriculture-Gujarat): same architecture, modules, behavior and
interfaces, with Gujarat-specific content replaced and Marathi/Devanagari properly supported.
Sources are in English and Marathi, so the Tesseract OCR path is a first-class part of the pipeline.
After replication: a bug-hunt and optimization loop on all code that runs without Maharashtra data.

Full phase-by-phase brief: `docs/00_brief.md`. Read it with this file.

## Layout
- This repo: `./AI-Agriculture-Maharashtra/` in the workspace folder. All paths below are relative to it.
- Reference (read-only): `../reference/AI-Agriculture-Gujarat/`, cloned at commit `fdde3e7`.

## On "proceed to Phase N"
Re-read this file, `PROGRESS.md` and the previous phase's docs first. Do not rely on earlier chat.

## Operating rules (every phase)
- Never modify the reference project. If it is missing and cannot be cloned, stop and ask.
- Never write outside the workspace folder. Do not push anywhere. Commit locally in small, well-named commits.
- Do not invent data, URLs, dataset names, statistics, or district/crop facts. Anything needing real
  Maharashtra data or an unverifiable fact gets a clearly marked `TODO(data)` entry; then move on.
  Generated test fixtures are named `synthetic_*` and never mixed with real data paths.
- Don't scrape or download third-party sites unless the user approves each source. Respect licenses and robots rules.
- No secrets in code or git. Use `.env` plus a committed `.env.example`.
- Keep `PROGRESS.md` current at the end of every phase and loop iteration: done, next, open questions, current commit.
- **Phase gates (hard rule):** when a phase is complete, stop. Update `PROGRESS.md`, commit, post a short
  phase report (what was done, key results, open questions, exact name of the next phase) and end with:
  "Phase N complete. Switch models if you want, then tell me to proceed to Phase N+1." Wait.
- Within a phase, work autonomously. Ask only when truly blocked or a choice is irreversible; otherwise
  decide and record it in `docs/decisions.md` with a one-line reason.
- Assume Python until Phase 1 proves otherwise; adapt tooling to what the repo uses.
- Use a task list, keep narration short, show results at the gates.

## Component tiers (assigned in Phase 1)
- **Tier A, independent:** runs and is testable with no Maharashtra data (OCR wrapper, image preprocessing,
  text normalization, chunking, language handling, config loaders, utils, retrieval/ranking logic,
  model-serving glue, API/UI layer, logging, CLI, packaging). This is the refinement-loop scope.
- **Tier B, config-coupled:** generic structure, Gujarat-specific values (district lists, crop lists,
  zone maps, UI strings, prompts). Gets Maharashtra values; testable with fixtures.
- **Tier C, data-dependent:** needs real Maharashtra data to be meaningful (source-specific adapters,
  training on real data, evaluation against real ground truth, vector-store contents).

Module-by-module tier assignment: `docs/01_gujarat_audit.md` §5. Tier A = `agri/` engine (core, config,
llm client, storage engine, orchestrator, agents' generic logic, tools, CLI), `eval/scoring.py`, generic parts of
`eval/run_eval.py`, `scripts/sample_queries.py`, `run.py`. The six `agri/profiles/gj0x/gj10` profiles are Tier C.

## Commands
Stack confirmed in Phase 1: Python only (reference pins 3.12; its suite passes on 3.13), SQLite, argparse CLI.
Reference commands (the replica keeps them; exact venv paths are fixed in Phase 4):
```
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pytest -q                     # tests (offline, no LLM, synthetic inputs)
.venv\Scripts\python.exe run.py --help                    # CLI
.venv\Scripts\python.exe scripts\sample_queries.py --check
```
Phase 4 additions (baseline in `docs/baseline.md`):
```
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -r requirements-optional.txt
.venv\Scripts\ruff.exe check .
.venv\Scripts\mypy.exe
.venv\Scripts\vulture.exe agri eval/scoring.py eval/run_eval.py scripts/sample_queries.py run.py --min-confidence 60
.venv\Scripts\deptry.exe . --extend-exclude tests
.venv\Scripts\bandit.exe -q -r agri eval/scoring.py eval/run_eval.py scripts run.py
.venv\Scripts\radon.exe cc agri eval -n C -s
.venv\Scripts\python.exe -m pytest -q --cov=agri --cov-branch
.venv\Scripts\python.exe scripts\baseline.py           # import and OCR-path timing on synthetic pages
```
