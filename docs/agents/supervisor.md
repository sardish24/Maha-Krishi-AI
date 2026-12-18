# Supervisor (orchestrator)

**Code:** `agri/orchestrator/supervisor.py`, trace: `agri/orchestrator/trace.py`

**Responsibility:** runs the workflow for one input and records every step.

```
start -> identify source -> fetch -> route -> hand-off to an extraction agent
      -> hand-off to spatial agent -> validate -> store -> complete | failed
```

| Step | Decided by | How |
|---|---|---|
| Identify source | rule (or user `--source-id`) | URL / corpus folder match against `configs/sources.yaml`; profile fingerprint; otherwise `EXT` |
| Fetch | rule | `agri/tools/fetcher` (rate limit, user agent, size cap, SHA-256, manifest) |
| Route to agent | rule by default; **model** with `--router llm` | rules: matching profile, else media type. Model: Qwen2.5-7B calls one hand-off tool; if it fails the rule decides and the failure is logged |
| Validate | rule | `agri/core/observation.validate` (grounding, units, ranges, periods) |
| Store | rule | `agri/storage/db.py`; duplicates blocked by `fact_key` |

**Outputs:** run summary (status, counts, trajectory), `runs` and `steps` rows, `logs/<run_id>.jsonl`, and one
row per input in `logs/automation_log.csv` (manual interventions recorded with `--note`).

**Fault handling:** any exception ends the run as `failed` with the error logged; nothing partial is stored.
Tested by `eval/run_eval.py`: missing file, corrupt PDF, unsupported file type, unknown source id, LLM service down.

**Why this pattern:** our sources differ by format rather than topic, so a supervisor with format specialists
(hand-off pattern) fits. Alternatives: a single ReAct agent calling every tool, as in the TA demo, is simpler,
but the model would also choose parsers and storage, which makes results less reproducible; a fixed linear
pipeline is reproducible but cannot use a model for unknown layouts. The hybrid keeps deterministic steps where
exactness matters and uses the model where layouts vary.
