"""Run trace: every routing decision, tool call, LLM call and hand-off.

Steps go to the `steps` table and to logs/<run_id>.jsonl; each finished
run adds one row to logs/automation_log.csv (inputs attempted, manual
interventions, outcome) as required by the protocol.
"""
from __future__ import annotations

import csv
import json
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .. import config
from ..storage import db

AUTOMATION_FIELDS = ["run_id", "started_at", "input", "source_id", "agent", "status", "records_extracted",
                     "records_inserted", "records_rejected", "tool_calls", "llm_calls", "elapsed_seconds",
                     "manual_intervention", "manual_note", "error", "trace_file"]


class Trace:
    def __init__(self, conn, run_id: str, logs_dir: Path | None = None):
        self.conn, self.run_id = conn, run_id
        self.logs_dir = Path(logs_dir) if logs_dir else config.path("logs")
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.file = self.logs_dir / f"{run_id}.jsonl"
        self.seq = self.tool_calls = self.llm_calls = 0
        self.steps: list[dict] = []

    def step(self, agent: str, kind: str, name: str, *, decided_by: str = "rule", arguments=None,
             result=None, status: str = "ok", duration_ms: int | None = None) -> dict:
        self.seq += 1
        if kind == "tool":
            self.tool_calls += 1
        if kind == "llm":
            self.llm_calls += 1
        entry = {"seq": self.seq, "agent": agent, "kind": kind, "name": name, "decided_by": decided_by,
                 "arguments": arguments or {}, "result": result or {}, "status": status,
                 "duration_ms": duration_ms, "at": db.utc_now()}
        self.steps.append(entry)
        db.log_step(self.conn, self.run_id, self.seq, entry)
        with self.file.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"run_id": self.run_id, **entry}, ensure_ascii=False, default=str) + "\n")
        return entry

    @contextmanager
    def timed(self, agent: str, kind: str, name: str, *, decided_by: str = "rule", arguments=None):
        """Context manager: records duration, result (set holder['result']) and failures."""
        holder: dict[str, Any] = {"result": {}}
        started = time.perf_counter()
        try:
            yield holder
        except Exception as exc:
            self.step(agent, kind, name, decided_by=decided_by, arguments=arguments,
                      result={"error": f"{type(exc).__name__}: {exc}"}, status="failed",
                      duration_ms=int((time.perf_counter() - started) * 1000))
            raise
        self.step(agent, kind, name, decided_by=decided_by, arguments=arguments, result=holder["result"],
                  duration_ms=int((time.perf_counter() - started) * 1000))

    def trajectory(self) -> list[str]:
        """Compact trajectory used by the evaluator, e.g. ['route:tabular_agent', 'tool:fetch', ...]."""
        return [f"{s['kind']}:{s['name']}" for s in self.steps if s["status"] == "ok"]


def write_automation_row(row: dict, logs_dir: Path | None = None) -> None:
    path = (Path(logs_dir) if logs_dir else config.path("logs")) / "automation_log.csv"
    new = not path.exists() or path.stat().st_size == 0
    with path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=AUTOMATION_FIELDS)
        if new:
            writer.writeheader()
        writer.writerow({key: row.get(key, "") for key in AUTOMATION_FIELDS})
