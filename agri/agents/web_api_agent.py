"""Web/API agent: Open-Meteo JSON, daily rainfall reports and web pages.

API responses and recognised report layouts use verified profiles. A plain web page has no
profile: it is handed off to the document agent (logged as a hand-off).
"""
from __future__ import annotations

import json
from urllib.parse import urlsplit

from ..profiles import open_meteo_daily
from .base import AgentResult, ExtractionAgent


class WebApiAgent(ExtractionAgent):
    name = "web_api_agent"

    def run_profile(self, profile, document):
        if profile is open_meteo_daily:
            location = self.locate_request(document)
            return profile.extract(document, location_name=location)
        return profile.extract(document)

    def locate_request(self, document: dict) -> str:
        """The API response has no place name: use the listed/LGD location at the requested coordinates."""
        context = document.get("context", {})
        if context.get("location"):
            return context["location"]
        coords = open_meteo_daily.requested_coordinates(document.get("uri", ""))
        if coords is not None:   # requested point = a listed/LGD location (within 2 km)
            lat, lon = coords
            row = self.ctx.conn.execute(
                """SELECT name, haversine_km(?,?,latitude,longitude) AS km FROM locations WHERE latitude IS NOT NULL
                   ORDER BY km, CASE level WHEN 'district' THEN 0 ELSE 1 END LIMIT 1""", (lat, lon)).fetchone()
            name = row["name"] if row and row["km"] <= 2 else "missing"
            how, km = "request coordinates", row["km"] if row else None
        else:                    # no request URL: use the ERA5 grid point stored in the response itself
            payload = json.loads(document["raw"])
            lat, lon = payload.get("latitude"), payload.get("longitude")
            rows = self.ctx.conn.execute(
                """SELECT name, haversine_km(?,?,latitude,longitude) AS km FROM locations
                   WHERE level='district' AND latitude IS NOT NULL ORDER BY km LIMIT 2""", (lat, lon)).fetchall() \
                if isinstance(lat, int | float) and isinstance(lon, int | float) else []
            # The grid point is within ~15 km of the request; accept only an unambiguous nearest district.
            unambiguous = len(rows) == 2 and rows[0]["km"] <= 20 and rows[1]["km"] >= 1.5 * rows[0]["km"]
            name = rows[0]["name"] if unambiguous else "missing"
            how, km = "response grid point (nearest district HQ)", rows[0]["km"] if rows else None
        self.ctx.trace.step(self.name, "tool", "locate_weather_point", arguments={"lat": lat, "lon": lon, "method": how},
                            result={"location": name, "km": round(km, 2) if km is not None else None})
        return name

    def fallback(self, document: dict) -> AgentResult:
        if document["media_type"] in ("html", "pdf"):
            from .document_agent import DocumentAgent
            self.ctx.trace.step(self.name, "handoff", "document_agent", arguments={
                "reason": "web document without an API profile", "host": urlsplit(document.get("uri", "")).netloc})
            return DocumentAgent(self.ctx).run(document)
        raise ValueError(f"web_api_agent has no profile for this {document['media_type']} response")
