"""Shared agent machinery: context, result type and the profile-first strategy."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from .. import config, profiles
from ..orchestrator.trace import Trace


@dataclass
class AgentContext:
    conn: sqlite3.Connection
    trace: Trace
    source_id: str
    use_llm: bool = True               # allow the LLM extraction fallback
    extractor_backend: str | None = None
    adapter: bool | None = None
    max_llm_units: int = 12

    @property
    def source_name(self) -> str:
        return config.sources().get(self.source_id, {}).get("name", self.source_id)


@dataclass
class AgentResult:
    units: list = field(default_factory=list)          # source units kept for trace-back
    observations: list = field(default_factory=list)   # proposed observations (validated later)
    rejected: list = field(default_factory=list)       # {'locator','reason'}
    method: str = ""


class ExtractionAgent:
    """Profile first (exact, verified layouts); otherwise the agent's fallback strategy."""

    name = "agent"

    def __init__(self, ctx: AgentContext):
        self.ctx = ctx

    def run(self, document: dict) -> AgentResult:
        with self.ctx.trace.timed(self.name, "tool", "match_profiles",
                                  arguments={"media_type": document["media_type"]}) as step:
            found = profiles.matching(document, agent=self.name)
            step["result"] = {"profiles": [p.NAME for p in found]}
        if found:
            profile = found[0]
            with self.ctx.trace.timed(self.name, "tool", f"profile:{profile.NAME}",
                                      arguments={"document": document["sha256"][:12]}) as step:
                units, observations, rejected = self.run_profile(profile, document)
                step["result"] = {"proposed": len(observations), "rejected": len(rejected), "units": len(units)}
            return AgentResult(units, observations, rejected, f"profile:{profile.NAME}")
        return self.fallback(document)

    def run_profile(self, profile, document):
        return profile.extract(document)

    def fallback(self, document: dict) -> AgentResult:
        raise ValueError(f"{self.name}: no profile matches this document and no fallback is available")
