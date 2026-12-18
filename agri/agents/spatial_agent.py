"""Spatial agent: links every observation to the location reference (LGD + GJ14).

Rules (fixed code):
  * exact alias / alias without 'district' / close spelling -> location_id,
  * unresolved text that names Gujarat or one of its regions -> state 'GJ'
    (the region is kept as a qualifier),
  * unresolved text outside Gujarat (e.g. Daman, Diu) -> rejected,
  * 'missing' stays missing (no location_id).
"""
from __future__ import annotations

from collections import Counter

from ..core.text import MISSING, compact
from ..tools.location_resolver.core import LocationResolver

REGIONS = ["saurashtra", "kutch", "kachchh", "northgujarat", "southgujarat", "centralgujarat",
           "middlegujarat", "gujarat"]


class SpatialAgent:
    name = "spatial_agent"

    def __init__(self, ctx):
        self.ctx = ctx
        self.resolver = LocationResolver(ctx.conn)

    def run(self, observations: list) -> tuple[list, list]:
        kept, rejected, matches = [], [], Counter()
        cache: dict[str, dict] = {}
        for obs in observations:
            raw = obs.location_raw
            if compact(raw) in ("", compact(MISSING)):
                matches["missing"] += 1
                kept.append(obs)
                continue
            if raw not in cache:
                result = self.resolver.resolve(raw)
                if result["location_id"] is None:
                    key = compact(raw)
                    region = next((r for r in REGIONS if r in key), None)
                    if region:
                        result = {"location_id": "GJ", "match": f"region:{region}"}
                cache[raw] = result
            result = cache[raw]
            matches[result["match"].split(":")[0]] += 1
            if result["location_id"] is None:
                rejected.append({"locator": obs.locator, "reason": f"Location not in the Gujarat reference: {raw}"})
                continue
            obs.location_id = result["location_id"]
            if result["match"].startswith("region:") and compact(raw) != "gujarat":
                obs.qualifiers["region_text"] = raw
            kept.append(obs)
        unresolved = sorted({k for k, v in cache.items() if v["location_id"] is None})
        self.ctx.trace.step(self.name, "tool", "resolve_locations",
                            arguments={"distinct_names": len(cache)},
                            result={"match_types": dict(matches), "unresolved": unresolved[:20]})
        return kept, rejected
