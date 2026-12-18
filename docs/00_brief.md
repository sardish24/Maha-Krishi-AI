# Project brief (as given by the user)

You are my senior engineer. We are building a Maharashtra replica of an existing project, then hardening it.

Reference project (read-only): https://github.com/varprabhlite/AI-Agriculture-Gujarat
A state-specific agriculture AI system built for Gujarat. In Gujarat we only found 14 data sources, and just 1 was in Gujarati, so OCR was barely used. For Maharashtra I have more and better sources in English and Marathi, so the Tesseract OCR path becomes a first-class part of the pipeline.

Goal: an exact functional replica for Maharashtra (same architecture, modules, behavior, and interfaces), with Gujarat-specific content replaced, Marathi/Devanagari properly supported, and then a rigorous bug-hunt and optimization loop on every part of the code that does not need the Maharashtra data to run.

## Operating rules (apply to every phase)
- Never modify the reference project. Clone it to ./reference/AI-Agriculture-Gujarat/ (inside the current workspace folder) and treat it as read-only. If the clone fails (private repo / auth), stop and ask me to place the folder there.
- The new project lives in ./AI-Agriculture-Maharashtra/ (a sibling of ./reference/, both inside the current workspace folder, never outside it) with its own fresh git init. All later paths in this prompt are relative to the new project folder unless stated otherwise. Do not push anywhere. Commit locally in small, well-named commits.
- Do not invent data, URLs, dataset names, statistics, or district/crop facts. If something needs real Maharashtra data or a fact you can't verify, create a clearly marked TODO(data) entry and move on. Any test fixtures you generate must be labelled synthetic in the filename (synthetic_*) and must never be mixed with real data paths.
- Don't scrape or download third-party sites unless I approve each source. When I later add sources, respect their licenses and robots rules.
- No secrets in code or git. Use .env plus a committed .env.example.
- Keep PROGRESS.md current at the end of every phase and every loop iteration: what's done, what's next, open questions, current git commit. This is your memory if the context is cleared.
- Phase gates (hard rule): When a phase is complete, stop. Do not start the next phase, even if it looks trivial. Update PROGRESS.md, commit, then post a short phase report (what was done, key results, open questions, the exact name of the next phase) and end with: "Phase N complete. Switch models if you want, then tell me to proceed to Phase N+1." Wait for my explicit instruction. I switch models between phases, so when I do say proceed, first re-read CLAUDE.md, PROGRESS.md, and the previous phase's docs instead of relying on earlier chat context.
- Within a phase, work autonomously. Ask me a question only when you are truly blocked or a choice is irreversible. Otherwise make the sensible call, record it in docs/decisions.md with a one-line reason, and keep going.
- Assume the stack is Python until Phase 1 proves otherwise; adapt the tooling named below to whatever the repo actually uses.
- Use a task list and keep narration short. Don't summarize every step to me; show me results at the gates.

## Phase 0: Setup
- Clone the reference (read-only), create the new project folder, git init.
- Create CLAUDE.md in the new project with: project purpose, the operating rules above, the tier definitions from Phase 1, and the commands to run tests/lint (fill in after Phase 1).
- Create PROGRESS.md and docs/decisions.md.
- STOP (phase gate). Report, then wait for me to say proceed to Phase 1.

## Phase 1: Deep discovery of the Gujarat project (read-only)
Produce docs/01_gujarat_audit.md covering:
- Architecture: entry points, module map, data flow from raw source -> OCR/ingest -> cleaning -> features/embeddings/model -> inference -> UI/API. Include a Mermaid diagram.
- Stack: languages, frameworks, model types, model files, dependency list with versions, external services/APIs, how to run it.
- Gujarat coupling inventory: grep exhaustively, case-insensitive, for gujarat, gujarati, guj, gu, GJ, every Gujarat district/city name, crop names, agro-climatic zone names, lat/long bounds or shapefiles, state codes, currency/unit assumptions, hardcoded URLs, file names, prompt templates, UI strings, and the Tesseract language code. List file:line, what it is, and what category it falls into (language, geography, agri-domain, data source, UI text, model/prompt).
- Data source registry: all 14 sources, the format of each (PDF, scanned image, CSV, API, HTML), how each is ingested, which adapter handles it, and what schema it produces.
- Component tiering. Classify every module/function group into:
  - Tier A, independent: runs and is testable with no Maharashtra data (OCR wrapper, image preprocessing, text normalization, chunking, language handling, config loaders, utils, retrieval/ranking logic, model-serving glue, API/UI layer, logging, CLI, packaging). This is the refinement-loop scope.
  - Tier B, config-coupled: structure is generic but values are Gujarat-specific (district lists, crop lists, zone maps, UI strings, prompts). Gets Maharashtra values; testable with fixtures.
  - Tier C, data-dependent: needs real Maharashtra data to be meaningful (data adapters for specific sources, training on real data, evaluation vs real ground truth, vector-store contents).
- Note anything that looks broken, half-finished, or duplicated in the reference. Report it; don't fix the reference.
- STOP (phase gate). Show me the tier table and the biggest findings, then wait for me to say proceed to Phase 2.

## Phase 2: Migration design, then GATE
Produce docs/02_migration_map.md:
- Substitution map (Gujarat -> Maharashtra) for every item in the coupling inventory. For facts I must supply or you can't verify (full district list, agro-climatic zones, crop calendars, official name changes), mark VERIFY and source them from official government material when I provide it; do not fill them from memory. As a sanity check only: Maharashtra has 36 districts in 6 revenue divisions, and several districts were renamed recently, so the district alias table must map old/new names and English/Marathi transliteration variants (data sources will use inconsistent spellings).
- Single permitted structural deviation: hoist hardcoded state-specific values into one config/state_profile/maharashtra.yaml (+ loader) instead of scattering find-and-replace edits. Everything else (module layout, public function signatures, data schemas, behavior) stays identical to the reference.
- Marathi/OCR upgrade plan (below), data-source manifest design, test strategy, and risk list.

Marathi / Devanagari requirements to plan for:
- Tesseract language packs: mar and eng (config as mar+eng; consider hin as an optional fallback and the Devanagari script model). Prefer tessdata_best for accuracy, make the tessdata path configurable, and fail with a clear message if a pack is missing.
- Preprocessing tuned for Devanagari scans: DPI normalization (~300), grayscale, denoise, adaptive binarization, deskew, morphology that doesn't erode the shirorekha (the Devanagari headline bar), page segmentation mode (PSM) selectable per document type (tables vs prose), and a confidence score per page with low-confidence pages flagged, not silently trusted.
- Text normalization: Unicode NFC, strip zero-width characters carefully (ZWJ/ZWNJ matter in Devanagari conjuncts), a switch for Devanagari digits (०-९) <-> ASCII digits, consistent punctuation (danda), and no destructive "cleaning" of valid Marathi.
- Language ID trap: Marathi and Hindi share the Devanagari script. If the reference detects language by script or Unicode range, replace it with a real language identifier that separates mr from hi and en, and handle mixed Marathi-English text.
- Tokenization/embeddings/retrieval: if the reference uses an embedding or LLM component, check it genuinely supports Marathi, and note an alternative if it doesn't. Do not silently keep an English-only model.
- UI: i18n string files (en + mr), a Devanagari-capable font (e.g. Noto Sans Devanagari), and correct rendering in any charts/PDF output.

STOP (phase gate + plan approval): Show me a compact summary of the substitution map highlights, the open VERIFY items, and your plan. Wait for my approval (and any changes) before Phase 3.

## Phase 3: Build the replica
- Copy the reference into the new project (without .git), then apply the migration map. Rename identifiers, package names, docs, and README for Maharashtra. Keep authorship/credits intact.
- Implement the Marathi/Devanagari upgrades from Phase 2.
- Create data/sources/maharashtra_sources.yaml: one entry per source with id, name, publisher, language (en|mr|mixed), format, access (api|download|scan), license, ingest_adapter, schema, status. Fill only what I've told you; everything else status: TODO(data). Reuse the reference's adapter interface so each new source is a drop-in.
- Make the pipeline run end-to-end on a tiny synthetic fixture set (for example, Marathi and English text rendered to images/PDFs with a Devanagari font, plus small fake CSVs) so smoke tests can pass without real data.
- Commit by logical unit. Tag the result v0-replica.
- STOP (phase gate). Report, then wait for me to say proceed to Phase 4.

## Phase 4: Parity and baseline
- Install deps in a clean virtualenv, run the app and the existing tests. Fix only what is needed for parity (imports, renamed paths, config).
- For every Tier A module, add characterization tests that lock in current behavior before any refinement (golden outputs for deterministic functions; property/invariant checks otherwise). Aim for meaningful coverage of branches, not line-count padding.
- Record a baseline: test results, coverage, lint/type error counts, cyclomatic complexity hot spots, import time, and timing/memory for the OCR path on a fixed synthetic page set. Save as docs/baseline.md. Tag baseline.
- STOP (phase gate). Report, then wait for me to say proceed to Phase 5.

## Phase 5: Refinement loop (Tier A only)
Two stages, with a model-switch pause in the middle:
- Stage 5a (bulk cleanup): run iterations until one iteration finds no new Critical/High findings, or you complete 4 iterations, whichever comes first. Then STOP (phase gate), report ledger status, and wait for me to say proceed to Stage 5b.
- Stage 5b (independent verification): I'll have switched to a stronger model. Start by re-reading the ledger and code from scratch, with no assumption that 5a's fixes are right. Continue iterations until the stopping rules below are met (the iteration cap counts 5a and 5b together). Then STOP (phase gate) and wait for me to say proceed to Phase 6.

Scope: only Tier A code. Tier B/C code is report-only here: log observations in the ledger, don't change it (except obvious crashes that block Tier A tests).

Ledger: docs/refinement_ledger.md, a table with id | iteration | file:line | category | severity (Critical/High/Medium/Low) | finding | fix commit | status.

Each iteration, in this order:
1. Automated sweep (install what's missing): linter (ruff), type checker (mypy or pyright), dead code (vulture), unused/missing deps (deptry), security (bandit, plus a secrets scan), complexity (radon), duplication check, pytest --cov. Treat each tool's output as leads to verify, not truth.
2. Manual read-through of every Tier A module through these lenses:
   - Bugs: off-by-one, None/empty handling, wrong encodings (open files with explicit utf-8), path handling, mutable defaults, swallowed exceptions, race conditions, resource leaks (file handles, image buffers, subprocess/tesseract calls without timeouts), Windows-vs-Linux path differences, locale issues.
   - Incomplete code: TODO/FIXME/pass/stubs/unreachable branches, half-wired features, functions defined but never called, config keys read but never defined (and vice versa).
   - Redundancy: duplicated logic, near-identical functions, unused parameters, over-abstraction, repeated I/O, repeated model loads.
   - Robustness: input validation at boundaries, clear error messages, retries/timeouts for external calls, graceful degradation when OCR confidence is low, logging that helps instead of noise.
   - Performance: profile first (cProfile/py-spy, tracemalloc), then optimize only measured hot spots: caching, lazy loading, batching, vectorization, parallel OCR across pages with a sane worker cap, avoiding repeated image decode/encode.
   - Maintainability: naming, docstrings on public functions, type hints on public APIs, dependency pinning, a reproducible setup (requirements.txt/lockfile, Makefile or scripts).
3. Rank findings by severity and fix Critical -> High -> Medium first. For each bug: write a failing test first, then fix, then confirm the test passes.
4. Behavior-preserving rule: a refactor or optimization is accepted only if the characterization tests still pass. An optimization is accepted only if it's measurably better against the baseline (rule of thumb: >=10% on the metric, or a clear simplification at no cost). Otherwise revert it.
5. Commit each fix separately (fix:, perf:, refactor:, chore:), update the ledger and PROGRESS.md, and re-run the full suite.

Stopping rules (be strict, this is what prevents infinite polishing):
- Stop when two consecutive full iterations produce zero new Critical/High/Medium findings, the tests, linter, and type checker are all green, and no Tier A module has unexamined code. Low-severity style nits do not count toward continuing.
- Hard cap: 8 iterations. If you hit the cap with Critical/High items still open, stop and tell me exactly what remains and why.
- If a finding turns out to need Maharashtra data or a design decision from me, move it to docs/03_pending_data_work.md and stop working on it.
- Don't expand scope: no new features, no changing public interfaces, no swapping frameworks.

Also try to break things on purpose each iteration: corrupt/blank/rotated/huge images, empty and 1-character text, mixed Marathi-English-digits strings, missing tessdata, unwritable output dir, and very long inputs. Add each discovered failure as a regression test.

## Phase 6: Final report and handoff
- docs/04_final_report.md: what was built, deviations from the reference (should be only the config hoist plus the Marathi/OCR upgrades), ledger summary (found/fixed/deferred), before/after baseline metrics, and remaining risks.
- docs/03_pending_data_work.md: an ordered checklist for plugging in the real Maharashtra sources (which TODO(data) entries to fill, which adapters to run, which Tier C components to validate/train, and which VERIFY facts need official sourcing).
- Final git tag v1-refined. Do not push. Give me a short summary of the outcome and the first three things I should do next.
