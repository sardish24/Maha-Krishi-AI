"""Phase 3 evaluation: all protocol metrics (M1-M18) on the held-out cases.

  python eval/run_eval.py                 # full run (document cases call the LLM extractor)
  python eval/run_eval.py --skip-llm      # tabular, web/API, spatial and database metrics only
  python eval/run_eval.py --queries       # also ask the 10 sample questions to the query agent
  python eval/run_eval.py --queries-only  # only the 10 questions (updates their rows in the outputs)

Every held-out input is ingested once into an ISOLATED temporary database
(the production database is only read). Outputs:
  eval/phase3_metrics.csv          standard metrics table (metric_id,scope,numerator,denominator,value,...)
  eval/results/case_scores.csv     per-case TP/FP/FN
  eval/results/errors.csv          every unmatched field with its error category
  eval/results/summary.json        everything above plus trajectories and fault-injection results
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import shutil
import sqlite3
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402
from openpyxl.cell import Cell  # noqa: E402
from openpyxl.utils import column_index_from_string  # noqa: E402

from agri import config  # noqa: E402
from agri.agents.tabular_agent import read_table  # noqa: E402
from agri.core.text import compact, normalise_number_token, number_tokens  # noqa: E402
from agri.orchestrator.supervisor import ingest  # noqa: E402
from agri.storage import db  # noqa: E402
from agri.tools.location_resolver.core import LocationResolver, district_of  # noqa: E402
from eval.scoring import canonical_value, match, prf  # noqa: E402

CASES = ROOT / "eval" / "cases"
RESULTS = ROOT / "eval" / "results"
HEADERS = ["metric_id", "scope", "numerator", "denominator", "value", "n_cases", "evaluator_or_script", "notes"]
SCRIPT = "eval/run_eval.py"

# Reference trajectories (ordered subset match): the steps a correct run must contain, in order.
REFERENCE_TRAJECTORY = {
    "tabular_agent": ["route:identify_source", "tool:fetch", "route:tabular_agent", "handoff:tabular_agent",
                      "tool:match_profiles", "PROFILE", "handoff:spatial_agent",
                      "tool:resolve_locations", "validate:validate_observations", "persist:store", "route:complete"],
    "web_api_agent": ["route:identify_source", "tool:fetch", "route:web_api_agent", "handoff:web_api_agent",
                      "tool:match_profiles", "PROFILE", "handoff:spatial_agent", "tool:resolve_locations",
                      "validate:validate_observations", "persist:store", "route:complete"],
    "document_agent": ["route:identify_source", "tool:fetch", "route:document_agent", "handoff:document_agent",
                       "tool:match_profiles", "tool:read_pdf_pages", "tool:select_units", "llm:llm_extract",
                       "handoff:spatial_agent", "tool:resolve_locations", "validate:validate_observations",
                       "persist:store", "route:complete"],
}


def expected_tool(case: dict) -> str:
    """The extraction step a correct run uses. TODO(data): each case states it as `expected_tool`."""
    if case.get("expected_tool"):
        return case["expected_tool"]
    if case["source_id"] == config.state_profile()["source_roles"]["weather_api"]:
        return "tool:profile:open_meteo_daily"
    return "llm:llm_extract"


def load_cases() -> list[dict]:
    cases = []
    for name in ("document", "tabular", "web_api", "spatial"):
        path = CASES / f"{name}_cases.json"
        if path.exists():
            cases += json.loads(path.read_text(encoding="utf-8"))
    return cases


def ordered_subset(reference: list[str], actual: list[str]) -> bool:
    position = 0
    for step in actual:
        if position < len(reference) and step == reference[position]:
            position += 1
    return position == len(reference)


def predictions_for(conn, document_id: str, scope: dict) -> list[dict]:
    rows = conn.execute("""SELECT o.*, l.name AS location_name FROM observations o
                           LEFT JOIN locations l USING(location_id) WHERE o.document_id = ?""", (document_id,)).fetchall()
    items = []
    for r in rows:
        if scope.get("location") and compact(r["location_raw"]) != compact(scope["location"]) \
                and compact(r["location_name"] or "") != compact(scope["location"]):
            continue
        if scope.get("crop") and compact(r["crop"]) != compact(scope["crop"]):
            continue
        if scope.get("period_prefix") and not r["period_raw"].startswith(scope["period_prefix"]):
            continue
        if scope.get("period") and r["period_raw"] != scope["period"]:
            continue
        items.append({"crop": r["crop"], "variety": r["variety"], "location": r["location_name"] or r["location_raw"],
                      "period": r["period_raw"], "variable": r["variable"], "value": r["value_raw"],
                      "unit": r["unit_raw"], "obs_id": r["obs_id"]})
    return items


def error_category(item: dict, others: list[dict], resolve) -> str:
    """Why a reference (or prediction) was not matched."""
    same = [o for o in others if o["variable"] == item["variable"] and resolve(o.get("location")) == resolve(item.get("location"))]
    if not same:
        same_var = [o for o in others if o["variable"] == item["variable"]]
        return "wrong or unresolved location" if same_var else "not extracted / extra value"
    o = same[0]
    if compact(o.get("crop")) != compact(item.get("crop")):
        return "wrong crop"
    if canonical_value(o) == "invalid" or canonical_value(item) == "invalid":
        return "unit not recognised"
    if compact(o.get("period")) != compact(item.get("period")):
        return "wrong period"
    if compact(o.get("unit")) != compact(item.get("unit")):
        return "wrong unit"
    return "wrong value"


# ------------------------------------------------------------------ provenance (M4 / M17)
def trace_back(row: sqlite3.Row) -> bool:
    """Re-open the ORIGINAL file and check the stored value is really at the stored locator."""
    try:
        return _value_at_locator(row)
    except (AttributeError, KeyError, IndexError, ValueError, TypeError):   # locator does not point into the file
        return False


def _match(pattern: str, locator: str) -> re.Match[str]:
    found = re.match(pattern, locator)
    if found is None:
        raise ValueError(f"Malformed locator: {locator}")
    return found


def _value_at_locator(row: sqlite3.Row) -> bool:
    path = ROOT / row["local_path"]
    if not path.exists():
        return False
    raw = path.read_bytes()
    import hashlib
    if hashlib.sha256(raw).hexdigest() != row["document_id"]:
        return False
    if row["value_raw"] == "missing":
        return True
    token = normalise_number_token(row["value_raw"])
    locator = row["locator"]
    if locator.startswith("xlsx:"):
        import io

        import openpyxl
        sheet, cell = _match(r"xlsx:(.+)!([A-Z]+\d+)$", locator).groups()
        book = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
        value = cast(Cell, book[sheet][cell]).value
        return value is not None and normalise_number_token(str(value)) == token
    if locator.startswith("csv:"):
        number, column = _match(r"csv:row:(\d+)/column:([A-Z]+)$", locator).groups()
        _, rows = read_table({"media_type": "csv", "raw": raw})
        cells, index = rows[int(number) - 1], column_index_from_string(column) - 1
        return index < len(cells) and normalise_number_token(cells[index]) == token
    if locator.startswith("json:"):
        pointer = locator[len("json:"):].strip("/").split("/")
        node = json.loads(raw)
        for part in pointer:
            node = node[int(part)] if part.isdigit() else node[part]
        return normalise_number_token(str(node)) == token
    if locator.startswith("page:"):
        import pymupdf
        page = int(_match(r"page:(\d+)", locator)[1])
        with pymupdf.open(stream=raw, filetype="pdf") as doc:
            text = doc[page - 1].get_text() + "\n" + (doc[page].get_text() if page < doc.page_count else "")
        return token in number_tokens(text)
    if locator.startswith("html:"):
        from bs4 import BeautifulSoup
        return token in number_tokens(BeautifulSoup(raw, "html.parser").get_text(" "))
    return False


def provenance_sample(db_path, per_source: int, seed: int = 7) -> dict:
    conn = db.connect(db_path, read_only=True)
    rng = random.Random(seed)
    checked, ok, failures = 0, 0, []
    for (source,) in conn.execute("SELECT DISTINCT source_id FROM observations ORDER BY 1").fetchall():
        ids = [r[0] for r in conn.execute("SELECT obs_id FROM observations WHERE source_id=?", (source,))]
        for obs_id in rng.sample(ids, min(per_source, len(ids))):
            row = conn.execute("""SELECT o.*, d.local_path FROM observations o JOIN documents d
                                  ON d.document_id=o.document_id WHERE obs_id=?""", (obs_id,)).fetchone()
            checked += 1
            if trace_back(row):
                ok += 1
            else:
                failures.append({"obs_id": obs_id, "source": source, "locator": row["locator"]})
    conn.close()
    return {"checked": checked, "ok": ok, "failures": failures}


# ------------------------------------------------------------------ fault injection (M11)
def fault_injection(work: Path) -> list[dict]:
    tests = []
    db_path, logs = work / "faults.sqlite", work / "fault_logs"
    corrupt = work / "corrupt.pdf"
    corrupt.write_bytes(b"%PDF-1.4\n%%garbage that is not a PDF body")
    unsupported = work / "data.bin"
    unsupported.write_bytes(b"\x00\x01\x02\x03" * 16)
    table = work / "synthetic_table.csv"
    table.write_text("District,Area (ha)\nSynthetic,10\n", encoding="utf-8")
    scenarios: list[tuple[str, str, dict[str, Any]]] = [("missing file", str(work / "no_such_file.pdf"), {}),
                 ("corrupt PDF", str(corrupt), {"use_llm": False}),
                 ("unsupported file type", str(unsupported), {}),
                 ("unknown source id", str(table), {"source_id": "XX99"})]
    for name, target, kwargs in scenarios:
        result = ingest(target, db_path=db_path, logs_dir=logs, **kwargs)
        handled, error = result["status"] == "failed" and bool(result.get("error")), result.get("error")
        tests.append({"fault": name, "handled": handled, "error_logged": error})
    # LLM service down: point Ollama at a closed port and feed a table that needs LLM column mapping.
    old = os.environ.get("OLLAMA_BASE_URL")
    os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:9"
    config.settings.cache_clear()
    try:
        result = ingest(str(table), db_path=db_path, logs_dir=logs)
        tests.append({"fault": "LLM service unavailable", "handled": result["status"] == "failed"
                      and "Ollama" in (result.get("error") or ""), "error_logged": result.get("error")})
    finally:
        if old is None:
            os.environ.pop("OLLAMA_BASE_URL", None)
        else:
            os.environ["OLLAMA_BASE_URL"] = old
        config.settings.cache_clear()
    conn = sqlite3.connect(db_path)
    stored = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
    conn.close()
    for test in tests:
        test["observations_written"] = stored
    return tests


# ------------------------------------------------------------------ query agent accuracy
def answer_states(required: str, answer: str) -> bool:
    """A required name must appear as text; a required number must appear with the same value after rounding
    to the precision it is given with (3,903,106.9 states 3903107; 389.0 does not state 3903107)."""
    if not re.fullmatch(r"[\d.,]+", required):
        return required.lower() in answer.lower()
    target = float(required.replace(",", ""))
    decimals = len(required.split(".")[1]) if "." in required else 0
    for token in re.findall(r"\d[\d,]*(?:\.\d+)?", answer):
        try:
            if round(float(token.replace(",", "")), decimals) == round(target, decimals):
                return True
        except ValueError:
            continue
    return False


def query_accuracy(db_path) -> dict:
    from agri.agents.query_agent import ask
    queries = yaml.safe_load((ROOT / "db" / "sample_queries.yaml").read_text(encoding="utf-8"))["queries"]
    results = []
    for q in queries:
        answer = ask(q["question"], db_path=db_path)
        must = [str(x) for x in q.get("answer_must_contain", [])]
        found = [m for m in must if answer_states(m, answer.get("answer") or "")]
        results.append({"id": q["id"], "type": q["type"], "status": answer["status"], "correct": bool(must) and len(found) == len(must),
                        "required": must, "found": found, "seconds": answer["elapsed_seconds"],
                        "tool_calls": len([s for s in answer["trajectory"] if s.startswith("tool:")]),
                        "answer": answer.get("answer"), "trace": answer["trace_file"]})
        print(f"  {q['id']} {'OK ' if results[-1]['correct'] else 'BAD'} {answer['elapsed_seconds']}s")
    return {"n": len(results), "correct": sum(r["correct"] for r in results), "results": results}


def update_queries_only():
    production = config.ROOT / config.settings()["paths"]["database"]
    queries = query_accuracy(production)
    metrics_file, summary_file = ROOT / "eval" / "phase3_metrics.csv", RESULTS / "summary.json"
    rows = [r for r in csv.DictReader(metrics_file.open(encoding="utf-8")) if r["metric_id"] != "Q"]
    metric(rows, "Q", "query_agent", queries["correct"], queries["n"], queries["n"],
           "sample questions answered correctly (all required numbers present); see summary.json")
    with metrics_file.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADERS)
        writer.writeheader()
        writer.writerows(rows)
    summary = json.loads(summary_file.read_text(encoding="utf-8"))
    summary["queries"] = queries
    summary_file.write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"queries: {queries['correct']}/{queries['n']}")


# ------------------------------------------------------------------ main
def metric(rows, mid, scope, num, den, n, notes=""):
    value = (num / den) if den else None
    rows.append({"metric_id": mid, "scope": scope, "numerator": num, "denominator": den,
                 "value": round(value, 4) if value is not None else "", "n_cases": n,
                 "evaluator_or_script": SCRIPT, "notes": notes})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-llm", action="store_true", help="skip document cases (they need the LLM)")
    parser.add_argument("--queries", action="store_true", help="also evaluate the query agent (needs Ollama)")
    parser.add_argument("--queries-only", action="store_true",
                        help="re-run only the 10 questions and update their rows in phase3_metrics.csv and summary.json")
    args = parser.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    if args.queries_only:
        return update_queries_only()
    work = Path(tempfile.mkdtemp(prefix="agri-eval-"))
    os.environ["AGRI_SANDBOX"] = str(work / "sandbox")   # never touch the real corpus/manifest/logs
    eval_db, traces = work / "eval.sqlite", RESULTS / "traces"
    shutil.rmtree(traces, ignore_errors=True)
    production = config.ROOT / config.settings()["paths"]["database"]

    cases = [c for c in load_cases() if not (args.skip_llm and c["agent"] == "document_agent")]
    if not cases:
        print("TODO(data): no evaluation cases in eval/cases (they need real Maharashtra data).")
        return None
    state = config.state_profile()["state"]
    runs = {}
    for case in cases:
        if case["agent"] == "spatial_agent" or case["input"] in runs:
            continue
        print(f"ingest {case['input']}")
        runs[case["input"]] = ingest(str(ROOT / case["input"]), source_id=case["source_id"], db_path=eval_db,
                                     logs_dir=traces)
    conn = db.connect(eval_db)
    db.init_db(conn)
    resolver = LocationResolver(conn)
    resolve = lambda name: resolver.resolve(name or "missing")["location_id"]  # noqa: E731

    case_rows, errors, per_agent, per_group = [], [], defaultdict(Counter), defaultdict(Counter)
    trajectory_rows = []
    for case in cases:
        if case["agent"] == "spatial_agent":
            got = resolver.resolve(case["input"])["location_id"]
            got = district_of(conn, got) or got if got and got != state["location_id"] else got   # a town counts as its district
            row = conn.execute("SELECT lgd_code, level FROM locations WHERE location_id=?", (got,)).fetchone() if got else None
            expected = case["references"][0]
            ok = row is not None and row["lgd_code"] == (expected["lgd_code"] or state.get("lgd_state_code")) and (
                row["level"] == expected["level"] or expected["level"] == "district")
            tp, fp, fn = int(ok), int(not ok and row is not None), int(not ok)
            if not ok:
                errors.append({"case_id": case["case_id"], "kind": "reference", "category": "wrong or unresolved location",
                               "field": case["input"], "expected": expected["lgd_code"], "got": dict(row) if row else None})
        else:
            run = runs[case["input"]]
            preds = predictions_for(conn, case["sha256"], case["scope"])
            scored = match(case["references"], preds, resolve)
            tp, fp, fn = scored["tp"], scored["fp"], scored["fn"]
            matched_refs = {r for r, _ in scored["pairs"]}
            matched_preds = {p for _, p in scored["pairs"]}
            for i, ref in enumerate(case["references"]):
                if i not in matched_refs:
                    errors.append({"case_id": case["case_id"], "kind": "missed reference (FN)",
                                   "category": error_category(ref, preds, resolve), "field": ref["variable"],
                                   "expected": ref["value"], "got": None})
            for i, pred in enumerate(preds):
                if i not in matched_preds:
                    errors.append({"case_id": case["case_id"], "kind": "wrong prediction (FP)",
                                   "category": error_category(pred, case["references"], resolve),
                                   "field": pred["variable"], "expected": None, "got": pred["value"]})
            reference = [s if s != "PROFILE" else expected_tool(case) for s in REFERENCE_TRAJECTORY[case["agent"]]]
            actual = run["trajectory"]
            trajectory_rows.append({
                "case_id": case["case_id"], "agent": case["agent"], "status": run["status"],
                "tool_selected_ok": f"route:{case['agent']}" in actual and expected_tool(case) in actual,
                "tool_input_ok": run["source_id"] == case["source_id"] and "tool:fetch" in actual,
                "trajectory_match": ordered_subset(reference, actual),
                "calls": run["tool_calls"] + run["llm_calls"],
                "reference_calls": sum(1 for s in reference if s.startswith(("tool:", "llm:"))),
                "llm_calls": run["llm_calls"], "inserted": run["inserted"], "rejected": run["rejected"]})
        per_agent[case["agent"]].update(tp=tp, fp=fp, fn=fn, cases=1)
        per_group[case["source_group"]].update(tp=tp, fp=fp, fn=fn, cases=1)
        case_rows.append({"case_id": case["case_id"], "agent": case["agent"], "source_group": case["source_group"],
                          "input": case["input"], "tp": tp, "fp": fp, "fn": fn, **prf(tp, fp, fn)})
        print(f"  {case['case_id']:6} tp={tp:3} fp={fp:3} fn={fn:3}")

    metrics = []
    inventory = config.inventory_sources()
    metric(metrics, "M1", "end_to_end", sum(1 for s in inventory if s.get("agent")), len(inventory), len(inventory),
           "inventory sources mapped to an agent (configs/sources.yaml)")
    metric(metrics, "M2", "end_to_end", sum(1 for s in inventory if s["status"] in ("done", "partial")), len(inventory),
           len(inventory), "sources with an agent marked done or partial; pending and superseded stay in the denominator")
    f1s = []
    for agent, c in sorted(per_agent.items()):
        score = prf(c["tp"], c["fp"], c["fn"])
        f1s.append(score["f1"] or 0)
        metric(metrics, "M3", agent, c["tp"], c["tp"] + (c["fp"] + c["fn"]) / 2, c["cases"],
               f"field-level F1; P={score['precision']:.3f} R={score['recall']:.3f}; tp={c['tp']} fp={c['fp']} fn={c['fn']}")
    for group, c in sorted(per_group.items()):
        score = prf(c["tp"], c["fp"], c["fn"])
        metric(metrics, "M3", f"group:{group}", c["tp"], c["tp"] + (c["fp"] + c["fn"]) / 2, c["cases"],
               f"field-level F1 per source group; tp={c['tp']} fp={c['fp']} fn={c['fn']}")
    metrics.append({"metric_id": "M3", "scope": "macro_average", "numerator": "", "denominator": "",
                    "value": round(sum(f1s) / len(f1s), 4), "n_cases": len(cases), "evaluator_or_script": SCRIPT,
                    "notes": "unweighted mean of per-agent F1 (scored figure)"})

    prov = provenance_sample(production, per_source=10)
    metric(metrics, "M4", "end_to_end", prov["ok"], prov["checked"], prov["checked"],
           "random stored records re-opened at their page/cell/JSON locator in the original file (10 per source)")
    metrics.append({"metric_id": "M5", "scope": "surprise", "numerator": "", "denominator": "", "value": "",
                    "n_cases": 0, "evaluator_or_script": "instructor answer key",
                    "notes": "measured live on the instructor's 3 unseen items"})
    n_traj = len(trajectory_rows)
    metric(metrics, "M6", "end_to_end", sum(t["tool_selected_ok"] for t in trajectory_rows), n_traj, n_traj,
           "correct agent and extraction tool chosen vs reference trajectory")
    metric(metrics, "M7", "end_to_end", sum(t["tool_input_ok"] for t in trajectory_rows), n_traj, n_traj,
           "fetch called on the case file and the correct source identified")
    metric(metrics, "M8", "end_to_end", sum(t["trajectory_match"] for t in trajectory_rows), n_traj, n_traj,
           "match mode: ordered subset (all reference steps present, in order)")
    stored = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
    complete = conn.execute("""SELECT COUNT(*) FROM observations WHERE trim(source_id)!='' AND trim(agent)!=''
        AND trim(run_id)!='' AND trim(locator)!='' AND trim(crop)!='' AND trim(location_raw)!=''
        AND trim(period_raw)!='' AND trim(unit)!=''""").fetchone()[0]
    metric(metrics, "M9", "end_to_end", sum(t["status"] == "complete" and t["inserted"] > 0 for t in trajectory_rows),
           n_traj, n_traj, f"runs completing with schema-valid records; {complete}/{stored} stored rows have all required fields")
    grounded = 0
    for row in conn.execute("""SELECT o.value_raw, o.quote, u.text FROM observations o
                               LEFT JOIN source_units u ON u.document_id=o.document_id AND u.locator = (
                               SELECT locator FROM source_units WHERE document_id=o.document_id AND
                               instr(o.locator, locator)=1 ORDER BY length(locator) DESC LIMIT 1)"""):
        value_ok = row["value_raw"] == "missing" or normalise_number_token(row["value_raw"]) in number_tokens(row["quote"])
        quote_ok = row["text"] is None or compact(row["quote"]) in compact(row["text"])
        grounded += value_ok and quote_ok
    metric(metrics, "M10", "end_to_end", grounded, stored, n_traj,
           "stored fields re-checked: value in quote and quote in the stored source unit (no LLM judge used)")
    faults = fault_injection(work)
    metric(metrics, "M11", "end_to_end", sum(t["status"] == "complete" for t in trajectory_rows), n_traj, n_traj,
           f"multi-agent runs reaching 'complete'; fault injection handled {sum(f['handled'] for f in faults)}/{len(faults)}")
    log_rows = list(csv.DictReader((traces / "automation_log.csv").open(encoding="utf-8")))
    metric(metrics, "M12", "end_to_end", sum(r["status"] == "complete" and r["manual_intervention"] == "no" for r in log_rows),
           len(log_rows), len(log_rows), "held-out inputs completed with no manual intervention (automation log)")
    calls = sum(t["calls"] for t in trajectory_rows)
    reference_calls = sum(t["reference_calls"] for t in trajectory_rows)
    metric(metrics, "M13", "end_to_end", max(calls - reference_calls, 0), calls, n_traj,
           "(tool+LLM calls - reference calls) / calls; lower is better; LLM calls per page are counted as needed calls")
    prod = db.connect(production, read_only=True)
    total = prod.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
    m14 = prod.execute("""SELECT COUNT(*) FROM observations WHERE trim(source_id)!='' AND trim(agent)!='' AND trim(run_id)!=''
        AND trim(locator)!='' AND trim(crop)!='' AND trim(location_raw)!='' AND trim(period_raw)!='' AND trim(unit)!=''""").fetchone()[0]
    metric(metrics, "M14", "end_to_end", m14, total, total, "production DB; explicit 'missing' counts as filled")
    m15 = prod.execute("""SELECT COUNT(*) FROM observations o JOIN variables v USING(variable)
        WHERE o.unit = v.unit AND (o.value IS NULL OR o.value BETWEEN v.min_value AND v.max_value)
        AND (o.period_start IS NULL OR date(o.period_start) IS NOT NULL)
        AND (o.location_raw = 'missing' OR o.location_id IS NOT NULL)""").fetchone()[0]
    metric(metrics, "M15", "end_to_end", m15, total, total,
           "rules: canonical unit of the variable, value in plausible range, parsable date, location linked to LGD/coordinate-list reference")
    m16 = prod.execute("""SELECT COALESCE(SUM(n),0) FROM (SELECT COUNT(*) n FROM observations
        GROUP BY source_id, locator, crop, location_raw, period_raw, variable HAVING COUNT(*)>1)""").fetchone()[0]
    metric(metrics, "M16", "end_to_end", m16, total, total, "rows sharing the natural key (lower is better)")
    sample = provenance_sample(production, per_source=1, seed=17)
    metric(metrics, "M17", "rehearsal", sample["ok"], sample["checked"], sample["checked"],
           "automatic trace-back rehearsal, one random row per source; live score is the evaluator's 3 rows")
    adapter_file = ROOT / "eval" / "adapter_comparison.csv"
    if adapter_file.exists():
        rows = {r["mode"]: r for r in csv.DictReader(adapter_file.open(encoding="utf-8")) if r["scope"] == "all"}
        gain = float(rows["adapter"]["f1"]) - float(rows["base"]["f1"])
        metrics.append({"metric_id": "M18", "scope": "adapter", "numerator": "", "denominator": "", "value": round(gain, 4),
                        "n_cases": rows["adapter"]["n_examples"], "evaluator_or_script": "eval/adapter_eval.py",
                        "notes": f"F1 adapter {float(rows['adapter']['f1']):.3f} - base {float(rows['base']['f1']):.3f}; "
                                 f"train/held-out file overlap by SHA-256 = {rows['adapter']['train_heldout_file_overlap']}"})

    queries = query_accuracy(production) if args.queries else None
    if queries:
        metric(metrics, "Q", "query_agent", queries["correct"], queries["n"], queries["n"],
               "sample questions answered correctly (all required numbers present); see summary.json")

    with (ROOT / "eval" / "phase3_metrics.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADERS)
        writer.writeheader()
        writer.writerows(metrics)
    conn.close()
    prod.close()
    for name, rows in (("case_scores.csv", case_rows), ("errors.csv", errors), ("trajectories.csv", trajectory_rows)):
        if rows:
            with (RESULTS / name).open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
    summary = {"cases": len(cases), "inputs": len(runs), "error_categories": Counter(e["category"] for e in errors),
               "provenance": prov, "fault_injection": faults, "queries": queries,
               "runs": {k: {x: v[x] for x in ("status", "source_id", "agent", "method", "proposed", "inserted",
                                              "rejected", "tool_calls", "llm_calls", "elapsed_seconds")}
                        for k, v in runs.items()}}
    (RESULTS / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for m in metrics:
        print(f"{m['metric_id']:4} {m['scope']:24} {m['value']!s:8} ({m['numerator']}/{m['denominator']}, n={m['n_cases']})")
    print("error categories:", dict(summary["error_categories"]))


if __name__ == "__main__":
    main()
