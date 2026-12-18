"""Open-Meteo historical weather API (ERA5 reanalysis) for a location in the state.

ERA5 values are model-derived reanalysis on a ~25 km grid, not station
measurements; every observation is labelled with that origin.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

import requests

from ... import config
from ...storage.db import bounding_box
from ..fetcher.core import acquire


def request_url(latitude: float, longitude: float, start: str, end: str) -> str:
    settings = config.settings()["open_meteo"]
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if last < first:
        raise ValueError("end date is before start date")
    if (last - first).days + 1 > settings["max_days_per_request"]:
        raise ValueError(f"At most {settings['max_days_per_request']} days per request")
    if first < date(1940, 1, 1) or last > datetime.now(timezone.utc).date() - timedelta(days=6):
        raise ValueError("Archive covers 1940 up to about 6 days ago")
    lat_min, lat_max, lon_min, lon_max = bounding_box()
    if not (lat_min <= latitude <= lat_max and lon_min <= longitude <= lon_max):
        raise ValueError(f"Coordinates are outside {config.state_profile()['state']['name']}")
    params = {"latitude": latitude, "longitude": longitude, "start_date": start, "end_date": end,
              "daily": ",".join(settings["daily_variables"]), "models": settings["model"],
              "timezone": settings["timezone"], "temperature_unit": "celsius",
              "wind_speed_unit": "kmh", "precipitation_unit": "mm"}
    return str(requests.Request("GET", settings["endpoint"], params=params).prepare().url)


def fetch(location: dict, start: str, end: str) -> dict:
    """Download daily weather for a location row ({'name','latitude','longitude'})."""
    url = request_url(location["latitude"], location["longitude"], start, end)
    slug = re.sub(r"[^a-z0-9]+", "_", location["name"].lower()).strip("_")
    source_id = config.state_profile()["source_roles"]["weather_api"]
    if not source_id:
        raise ValueError("TODO(data): set source_roles.weather_api in the state profile to a manifest source id")
    return acquire(url, source_id, filename=f"open_meteo_{slug}_{start}_{end}.json")
