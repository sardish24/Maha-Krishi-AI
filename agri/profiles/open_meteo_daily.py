"""Open-Meteo archive API JSON (daily ERA5 reanalysis).

The response has no place name, so the location is the listed town/district
headquarters at the requested coordinates (parsed from the request URL).
SOURCE_ID is the profile's source_roles.weather_api ('EXT' while unassigned).
"""
from __future__ import annotations

import json
from urllib.parse import parse_qs, urlsplit

from ..config import state_profile
from ..core.observation import Observation

NAME = "open_meteo_daily"
AGENT = "web_api_agent"
MEDIA_TYPES = {"json"}

VARIABLES = {"precipitation_sum": "rainfall", "temperature_2m_max": "temperature_max",
             "temperature_2m_min": "temperature_min", "wind_speed_10m_max": "wind_speed_max",
             "shortwave_radiation_sum": "solar_radiation", "et0_fao_evapotranspiration": "et0"}


def __getattr__(name: str):
    if name == "SOURCE_ID":
        return state_profile()["source_roles"]["weather_api"] or "EXT"
    raise AttributeError(name)


def _payload(document: dict):
    try:
        return json.loads(document["raw"])
    except (ValueError, UnicodeDecodeError):
        return None


def matches(document: dict) -> bool:
    payload = _payload(document) if document["media_type"] == "json" else None
    return isinstance(payload, dict) and "daily" in payload and "daily_units" in payload and "latitude" in payload


def requested_coordinates(uri: str) -> tuple[float, float] | None:
    query = parse_qs(urlsplit(uri or "").query)
    if "latitude" in query and "longitude" in query:
        return float(query["latitude"][0]), float(query["longitude"][0])
    return None


def extract(document: dict, location_name: str | None = None):
    payload = _payload(document)
    if payload.get("error"):
        raise ValueError(f"Open-Meteo error response: {payload.get('reason')}")
    daily, units_map = payload["daily"], payload["daily_units"]
    times = daily.get("time") or []
    if not times:
        raise ValueError("Open-Meteo response has no daily data")
    short = [name for name in VARIABLES if name in daily and len(daily[name] or []) != len(times)]
    if short:
        raise ValueError(f"Open-Meteo response is incomplete: {', '.join(short)} does not have one value per day")
    location = location_name or document.get("context", {}).get("location") or "missing"
    units, observations = [], []
    rejected: list[dict] = []
    source_id = document.get("source_id") or __getattr__("SOURCE_ID")
    for i, day in enumerate(times):
        parts = [f"time={day}"] + [f"{name}={daily[name][i]}" for name in VARIABLES if name in daily]
        text = " ".join(parts)
        locator = f"json:/daily/time/{i}"
        units.append({"locator": locator, "text": text, "method": "json"})
        for name, variable in VARIABLES.items():
            if name not in daily:
                continue
            value = daily[name][i]
            observations.append(Observation(
                source_id=source_id, variable=variable, value_raw="missing" if value is None else str(value),
                unit_raw=units_map.get(name, ""), locator=f"json:/daily/{name}/{i}", unit_locator=locator, quote=text,
                location_raw=location, period_raw=day, method=f"profile:{NAME}",
                qualifiers={"data_origin": "ERA5 reanalysis (model-derived, not station data)",
                            "grid": [payload.get("latitude"), payload.get("longitude")],
                            "api_variable": name, "unit_locator": locator}))
    return units, observations, rejected
