"""Resolve a place name from any source to a location_id (state, LGD district or listed town).

Order: exact alias -> alias after removing words like 'district' -> close
spelling match (difflib ratio >= 0.88, for OCR/typing variants). Every
result reports how it was matched so the trace shows the decision.
"""
from __future__ import annotations

import difflib
import re
import sqlite3

from ... import config
from ...core.text import clean, compact, is_missing

_NOISE = re.compile(r"\b(district|dist\.?|jilla|taluka|state|city|\(p\)|\(ut\))\b", re.I)


def _strip_noise(text: str) -> str:
    """Drop words like 'district': English above, local-language whole words from the state profile.
    (\\b does not work after Devanagari vowel signs, so local words are matched between spaces.)"""
    local = set(config.state_profile()["language"].get("location_noise_words", []))
    return " ".join(word for word in _NOISE.sub(" ", text).split() if word not in local)


class LocationResolver:
    """Loads the alias table once per run, then resolves names in memory."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.aliases = {row["alias_key"]: row["location_id"]
                        for row in conn.execute("SELECT alias_key, location_id FROM location_aliases")}

    def resolve(self, raw: str) -> dict:
        """Return {'location_id', 'match'}; location_id is None when unresolved."""
        if is_missing(raw):
            return {"location_id": None, "match": "missing"}
        key = compact(raw)
        if key in self.aliases:
            return {"location_id": self.aliases[key], "match": "alias"}
        stripped = compact(_strip_noise(clean(raw)))
        if stripped and stripped in self.aliases:
            return {"location_id": self.aliases[stripped], "match": "alias_stripped"}
        candidates = difflib.get_close_matches(stripped or key, list(self.aliases), n=1, cutoff=0.88)
        if candidates:
            return {"location_id": self.aliases[candidates[0]], "match": f"fuzzy:{candidates[0]}"}
        return {"location_id": None, "match": "unresolved"}


def resolve(conn: sqlite3.Connection, raw: str) -> dict:
    return LocationResolver(conn).resolve(raw)


def describe(conn: sqlite3.Connection, location_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM locations WHERE location_id=?", (location_id,)).fetchone()
    return dict(row) if row else None


def district_of(conn: sqlite3.Connection, location_id: str) -> str | None:
    """District that contains a location (a town's parent), or the district itself."""
    row = describe(conn, location_id)
    if row is None:
        return None
    if row["level"] == "town":
        return row["parent_id"]
    return location_id if row["level"] == "district" else None


def nearby_districts(conn: sqlite3.Connection, location_id: str, radius_km: float) -> list[dict]:
    """Districts whose headquarters lie within radius_km of the given location."""
    origin = describe(conn, location_id)
    if not origin or origin["latitude"] is None:
        return []
    rows = conn.execute(
        """SELECT location_id, name, round(haversine_km(?,?,latitude,longitude),1) AS km FROM locations
           WHERE level='district' AND latitude IS NOT NULL AND location_id != ? AND
           haversine_km(?,?,latitude,longitude) <= ? ORDER BY km""",
        (origin["latitude"], origin["longitude"], location_id, origin["latitude"], origin["longitude"], radius_km))
    return [dict(r) for r in rows]
