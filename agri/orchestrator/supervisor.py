"""Supervisor: the multi-agent ingestion workflow for one input.

  start -> identify source -> fetch (tool) -> route (rule, or model with --router llm)
        -> hand-off to document / tabular / web_api agent -> hand-off to spatial agent
        -> validate (fixed code) -> persist -> complete | failed

Each step is recorded in the trace (DB `steps`, logs/<run_id>.jsonl) with
who decided it (rule / model / user); one automation-log row per input.
"""
from __future__ import annotations

import logging
import time
import uuid
from pathlib import Path
from typing import Any

from .. import config, profiles
from ..agents.base import AgentContext
from ..agents.document_agent import DocumentAgent
from ..agents.spatial_agent import SpatialAgent
from ..agents.tabular_agent import TabularAgent
from ..agents.web_api_agent import WebApiAgent
from ..core.observation import ValidationError, validate
from ..storage import db
from ..tools.fetcher.core import acquire, is_url
from .trace import Trace, write_automation_row

AGENTS = {"document_agent": DocumentAgent, "tabular_agent": TabularAgent, "web_api_agent": WebApiAgent}
MEDIA_ROUTES = {"json": "web_api_agent", "xlsx": "tabular_agent", "csv": "tabular_agent",
                "pdf": "document_agent", "html": "document_agent", "image": "document_agent"}
UNKNOWN_SOURCE = "EXT"
_log = logging.getLogger(__name__)


def identify_source(target: str, source_id: str | None) -> tuple[str | None, str]:
    """Return (source_id or None, how). Rules only; never guesses from content here."""
    registry = config.sources()
    if source_id:
        if source_id not in registry:
            raise ValueError(f"Unknown source id {source_id!r}; see configs/sources.yaml")
        return source_id, "user"
    if is_url(target):
        for sid, entry in registry.items():
            for url in (entry.get("data_url"), entry.get("url")):
                if url and target.split("?")[0].rstrip("/") == url.split("?")[0].strip().rstrip("/"):
                    return sid, "url_match"
        weather = config.state_profile()["source_roles"]["weather_api"]
        if "open-meteo.com" in target and weather:
            return weather, "url_host"
        return None, "unknown_url"
    path = Path(target).resolve()
    raw_dir = config.path("raw_data").resolve()
    if raw_dir in path.parents and path.parent.name in registry:
        return path.parent.name, "corpus_folder"
    return None, "unknown_file"


def route_rule(document: dict, source_id: str) -> tuple[str, str]:
    found = profiles.matching(document)
    if found:
        return found[0].AGENT, f"profile {found[0].NAME} matches"
    agent = MEDIA_ROUTES.get(document["media_type"])
    if agent is None:
        raise ValueError(f"No agent handles media type '{document['media_type']}'")
    return agent, f"media type {document['media_type']}"


def route_model(document: dict, source_id: str, trace: Trace) -> tuple[str, str]:
    """LLM picks the agent through tool calling (hand-off tools)."""
    from langchain_core.tools import tool

    from ..llm.client import chat_model

    def handoff_to_document_agent(reason: str) -> str:
        return "document_agent"

    local_language = config.state_profile()["prompts"]["local_language_name"]
    handoff_to_document_agent.__doc__ = (f"PDF reports, scanned pages and images, {local_language} documents "
                                         "and HTML pages with text or tables.")
    document_tool = tool(handoff_to_document_agent)

    @tool
    def handoff_to_tabular_agent(reason: str) -> str:
        """Excel workbooks and CSV files with rows and columns of statistics."""
        return "tabular_agent"

    @tool
    def handoff_to_web_api_agent(reason: str) -> str:
        """JSON API responses (e.g. weather APIs) and IMD daily rainfall reports."""
        return "web_api_agent"

    tools = {t.name: t for t in (document_tool, handoff_to_tabular_agent, handoff_to_web_api_agent)}
    preview = document["raw"][:600].decode("utf-8", "replace") if document["media_type"] in ("json", "csv", "html") else ""
    message = (f"Choose the agent for this input.\nSource: {config.sources().get(source_id, {}).get('name', source_id)}\n"
               f"File: {document['local_path']}\nDetected media type: {document['media_type']}\nPreview: {preview[:400]}")
    model = chat_model().bind_tools(list(tools.values()))
    started = time.perf_counter()
    response = model.invoke([("system", "You route agricultural source files to exactly one specialist agent. "
                              "Call exactly one hand-off tool."), ("user", message)])
    calls = response.tool_calls or []
    choice = tools[calls[0]["name"]].invoke(calls[0]["args"]) if calls and calls[0]["name"] in tools else None
    trace.step("supervisor", "llm", "route_with_model", decided_by="model",
               arguments={"media_type": document["media_type"]},
               result={"tool_calls": [c["name"] for c in calls], "choice": choice},
               duration_ms=int((time.perf_counter() - started) * 1000))
    if choice is None:
        raise ValueError("Model did not call a hand-off tool")
    return choice, (calls[0]["args"] or {}).get("reason", "model choice")


def ingest(target: str, *, source_id: str | None = None, db_path=None, logs_dir=None, use_llm: bool = True,
           router: str = "rule", extractor_backend: str | None = None, adapter: bool | None = None,
           manual_note: str = "", context: dict | None = None, max_llm_units: int = 12) -> dict:
    started, started_at = time.perf_counter(), db.utc_now()
    conn = db.connect(db_path)
    db.init_db(conn)
    run_id = str(uuid.uuid4())
    db.start_run(conn, run_id, str(target), manual_note)
    summary: dict[str, Any] = {"run_id": run_id, "input": str(target), "status": "failed", "source_id": None, "agent": None,
               "method": None, "proposed": 0, "inserted": 0, "duplicates": 0, "rejected": 0,
               "rejections": [], "trace_file": ""}
    try:
        trace = Trace(conn, run_id, logs_dir)
    except OSError as exc:      # the log folder cannot be created: nothing can be traced, so nothing is ingested
        summary.update(error=f"{type(exc).__name__}: {exc}", elapsed_seconds=round(time.perf_counter() - started, 2),
                       tool_calls=0, llm_calls=0, trajectory=[])
        db.finish_run(conn, run_id, status="failed", error=summary["error"])
        conn.close()
        return summary
    summary["trace_file"] = str(trace.file)
    try:
        trace.step("supervisor", "route", "start", decided_by="user",
                   arguments={"input": str(target), "router": router, "use_llm": use_llm,
                              "manual_note": manual_note or None})
        sid, how = identify_source(str(target), source_id)
        trace.step("supervisor", "route", "identify_source", decided_by="user" if how == "user" else "rule",
                   result={"source_id": sid, "how": how})

        with trace.timed("supervisor", "tool", "fetch", arguments={"target": str(target)}) as step:
            fetched = acquire(str(target), sid or UNKNOWN_SOURCE)
            step["result"] = {k: fetched[k] for k in ("sha256", "media_type", "local_path")} | {"bytes": len(fetched["raw"])}
        document = {**fetched, "context": context or {}}

        if sid is None:
            found = profiles.matching(document)
            sid = found[0].SOURCE_ID if found else UNKNOWN_SOURCE
            trace.step("supervisor", "route", "identify_source_by_fingerprint", result={"source_id": sid})
        summary["source_id"] = document["source_id"] = sid

        if router == "llm" and use_llm:
            try:
                agent_name, reason = route_model(document, sid, trace)
                decided = "model"
            except Exception as exc:  # model unavailable or invalid answer: fall back to rules, logged
                agent_name, reason = route_rule(document, sid)
                decided = "rule"
                trace.step("supervisor", "error", "model_routing_failed", result={"error": str(exc)}, status="failed")
        else:
            agent_name, reason = route_rule(document, sid)
            decided = "rule"
        trace.step("supervisor", "route", agent_name, decided_by=decided, result={"reason": reason})
        summary["agent"] = agent_name

        ctx = AgentContext(conn=conn, trace=trace, source_id=sid, use_llm=use_llm,
                           extractor_backend=extractor_backend, adapter=adapter, max_llm_units=max_llm_units)
        trace.step("supervisor", "handoff", agent_name, arguments={"document": document["sha256"][:12]})
        result = AGENTS[agent_name](ctx).run(document)
        summary["method"] = result.method
        summary["proposed"] = len(result.observations)
        rejections = list(result.rejected)

        trace.step(agent_name, "handoff", "spatial_agent", arguments={"observations": len(result.observations)})
        located, spatial_rejects = SpatialAgent(ctx).run(result.observations)
        rejections += spatial_rejects

        unit_text = {u["locator"]: u["text"] for u in result.units}
        # Model proposals must also use units written in the document and crops from the vocabulary.
        document_text = "\n".join(u["text"] for u in result.units)
        if document["media_type"] in ("json", "html", "csv"):
            document_text += "\n" + document["raw"].decode("utf-8", "replace")
        accepted = []
        with trace.timed("supervisor", "validate", "validate_observations",
                         arguments={"rules": "required fields, vocabulary, unit compatibility, plausible range, "
                                             "period syntax, grounding (value in quote, quote in source unit); model proposals: "
                                             "unit written in the document, crop in the vocabulary"}) as step:
            for obs in located:
                try:
                    strict = document_text if obs.method.startswith("llm:") else None
                    accepted.append(validate(obs, unit_text.get(obs.unit_locator), strict))
                except ValidationError as exc:
                    rejections.append({"locator": obs.locator, "reason": str(exc)})
            step["result"] = {"accepted": len(accepted), "rejected": len(rejections)}

        with trace.timed("supervisor", "persist", "store", arguments={"db": str(db_path or config.path("database"))}) as step:
            db.save_document(conn, {"sha256": document["sha256"], "source_id": sid, "uri": document["uri"],
                                    "local_path": document["local_path"], "media_type": document["media_type"],
                                    "retrieved_at": document.get("retrieved_at"), "units": result.units})
            inserted, duplicates = db.insert_observations(conn, accepted, run_id=run_id,
                                                          document_id=document["sha256"], agent=agent_name)
            step["result"] = {"inserted": inserted, "duplicates_skipped": duplicates}
        summary.update(status="complete", inserted=inserted, duplicates=duplicates, rejected=len(rejections),
                       rejections=rejections[:25])
        trace.step("supervisor", "route", "complete", result={"inserted": inserted, "rejected": len(rejections)})
    except Exception as exc:
        summary["error"] = f"{type(exc).__name__}: {exc}"
        trace.step("supervisor", "error", "run_failed", result={"error": summary["error"]}, status="failed")
    finally:
        summary["elapsed_seconds"] = round(time.perf_counter() - started, 2)
        summary["tool_calls"], summary["llm_calls"] = trace.tool_calls, trace.llm_calls
        summary["trajectory"] = trace.trajectory()
        db.finish_run(conn, run_id, status=summary["status"], source_id=summary["source_id"],
                      agent=summary["agent"], error=summary.get("error"), records_extracted=summary["proposed"],
                      records_inserted=summary["inserted"], records_rejected=summary["rejected"],
                      tool_calls=trace.tool_calls, llm_calls=trace.llm_calls)
        conn.close()
        try:
            write_automation_row({**summary, "started_at": started_at, "records_extracted": summary["proposed"],
                                  "records_inserted": summary["inserted"], "records_rejected": summary["rejected"],
                                  "manual_intervention": "yes" if manual_note else "no", "manual_note": manual_note,
                                  "error": summary.get("error", ""), "trace_file": trace.file.name}, logs_dir)
        except OSError as exc:    # e.g. the CSV is open in Excel; the run itself is already stored
            summary["log_error"] = f"{type(exc).__name__}: {exc}"
            _log.warning("Automation log not written: %s", summary["log_error"])
    return summary
