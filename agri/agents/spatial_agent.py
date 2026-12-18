"""Spatial agent: links every observation to the location reference (LGD + coordinate list).

Rules (fixed code):
  * exact alias / alias without 'district' / close spelling -> location_id,
  * unresolved text that names the state or one of its regions -> the state row
    (the region is kept as a qualifier),
  * unresolved text outside the state -> rejected,
  * 'missing' stays missing (no location_id).
"""
from __future__ import annotations

from collections import Counter

from ..config import state_profile
from ..core.text import MISSING, compact
from ..tools.location_resolver.core import LocationResolver


class SpatialAgent:
    name = "spatial_agent"

    def __init__(self, ctx):
        self.ctx = ctx
        self.resolver = LocationResolver(ctx.conn)

    def run(self, observations: list) -> tuple[list, list]:
        kept: list = []
        rejected: list[dict] = []
        matches: Counter[str] = Counter()
        profile = state_profile()
        state_id, state_name = profile["state"]["location_id"], profile["state"]["name"]
        regions = [compact(key) for key in profile["regions"]]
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
                    region = next((r for r in regions if r in key), None)
                    if region:
                        result = {"location_id": state_id, "match": f"region:{region}"}
                cache[raw] = result
            result = cache[raw]
            matches[result["match"].split(":")[0]] += 1
            if result["location_id"] is None:
                rejected.append({"locator": obs.locator, "reason": f"Location not in the {state_name} reference: {raw}"})
                continue
            obs.location_id = result["location_id"]
            if result["match"].startswith("region:") and compact(raw) != compact(state_name):
                obs.qualifiers["region_text"] = raw
            kept.append(obs)
        unresolved = sorted({k for k, v in cache.items() if v["location_id"] is None})
        self.ctx.trace.step(self.name, "tool", "resolve_locations",
                            arguments={"distinct_names": len(cache)},
                            result={"match_types": dict(matches), "unresolved": unresolved[:20]})
        return kept, rejected
