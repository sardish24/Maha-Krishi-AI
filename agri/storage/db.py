"""SQLite storage: schema creation, reference seeding, runs/steps and observations."""
from __future__ import annotations

import csv
import hashlib
import json
import logging
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from .. import config
from ..core.observation import Observation
from ..core.text import MISSING, compact

SCHEMA = config.ROOT / "db" / "schema.sql"
_log = logging.getLogger(__name__)


def bounding_box() -> tuple[float, float, float, float]:
    """(lat_min, lat_max, lon_min, lon_max) from the state profile; the whole globe while unverified."""
    bbox = config.state_profile()["state"].get("bbox")
    if not bbox:
        return -90.0, 90.0, -180.0, 180.0
    return bbox["lat_min"], bbox["lat_max"], bbox["lon_min"], bbox["lon_max"]


def schema_sql() -> str:
    script = SCHEMA.read_text(encoding="utf-8")
    for token, value in zip(("@LAT_MIN@", "@LAT_MAX@", "@LON_MIN@", "@LON_MAX@"), bounding_box(), strict=True):
        script = script.replace(token, repr(float(value)))
    return script


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def haversine_km(lat1, lon1, lat2, lon2):
    """Great-circle distance; registered as SQL function haversine_km()."""
    if None in (lat1, lon1, lat2, lon2):
        return None
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0088 * 2 * math.asin(math.sqrt(a))


def connect(db_path: str | Path | None = None, *, read_only: bool = False) -> sqlite3.Connection:
    path = Path(db_path) if db_path else config.path("database")
    if read_only:
        # Percent-encode: in a URI, '#' starts a fragment and '%' an escape, which would open another file.
        conn = sqlite3.connect(f"file:{quote(path.resolve().as_posix(), safe='/:')}?mode=ro", uri=True)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.create_function("haversine_km", 4, haversine_km, deterministic=True)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Create tables (idempotent) and refresh reference data from configs/."""
    conn.executescript(schema_sql())
    with conn:
        _seed_sources(conn)
        _seed_variables(conn)
        _seed_locations(conn)


def _seed_sources(conn):
    for entry in config.sources().values():
        conn.execute(
            """INSERT INTO sources VALUES (:id,:name,:url,:modality,:agent,:status,:language,:license_status,:license_note)
               ON CONFLICT(source_id) DO UPDATE SET name=excluded.name, url=excluded.url, modality=excluded.modality,
               agent=excluded.agent, status=excluded.status, language=excluded.language,
               license_status=excluded.license_status, license_note=excluded.license_note""",
            {"modality": None, "language": None, "status": "reference", **entry})


def _seed_variables(conn):
    for name, meta in config.variables().items():
        conn.execute("""INSERT INTO variables VALUES (?,?,?,?,?,?) ON CONFLICT(variable) DO UPDATE SET
                        dimension=excluded.dimension, unit=excluded.unit, min_value=excluded.min_value,
                        max_value=excluded.max_value, description=excluded.description""",
                     (name, meta["dimension"], meta["unit"], meta["min"], meta["max"], meta.get("description")))


def _seed_locations(conn):
    """State row, districts (LGD list + configs/districts.yaml) and towns, all from the state profile.

    Reference files that are not supplied yet are skipped (the state row is always seeded).
    """
    profile = config.state_profile()
    state = profile["state"]
    state_id = state["location_id"]
    upsert = """INSERT INTO locations VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(location_id) DO UPDATE SET
                name=excluded.name, level=excluded.level, parent_id=excluded.parent_id, lgd_code=excluded.lgd_code,
                name_mr=excluded.name_mr, region=excluded.region, imd_subdivision=excluded.imd_subdivision,
                latitude=excluded.latitude, longitude=excluded.longitude"""
    alias_sql = "INSERT OR IGNORE INTO location_aliases VALUES (?,?,?)"

    conn.execute(upsert, (state_id, state["name"], "state", None, state.get("lgd_state_code"),
                          state.get("name_local"), None, None, None, None))
    for alias in state["aliases"]:
        conn.execute(alias_sql, (compact(alias), alias, state_id))

    lgd_path = config.reference_path("lgd_districts")
    if not lgd_path.is_file():
        _log.warning("District reference %s not supplied yet: only the state location is seeded", lgd_path)
        return
    lgd = json.loads(lgd_path.read_text(encoding="utf-8-sig"))
    curated = config.districts()

    # Coordinate list: district headquarters give each district a point location.
    columns = profile["reference_files"]["coordinates_columns"]
    towns_path = config.reference_path("coordinates")
    towns = []
    if towns_path.is_file():
        with towns_path.open(encoding="utf-8-sig", newline="") as handle:
            towns = list(csv.DictReader(handle))
    district_ids = {}
    for item in lgd:
        code = int(item["districtCode"])
        meta = curated.get(code)
        if meta is None:
            raise ValueError(f"LGD district {code} missing from the district list (configs/districts.yaml)")
        location_id = f"D{code}"
        names = {meta["name"], item["districtNameEnglish"], *meta.get("aliases", [])}
        for name in names:
            district_ids[compact(name)] = location_id
        keys = {compact(n) for n in names}
        in_district = [t for t in towns if compact(t[columns["district"]]) in keys]
        # Headquarters row; if none is marked, fall back to the town with the district's name.
        hq = ([t for t in in_district if columns["hq_marker"] in t[columns["kind"]]]
              or [t for t in in_district if compact(t[columns["name"]]) in keys])
        lat = float(hq[0][columns["lat"]]) if hq else None
        lon = float(hq[0][columns["lon"]]) if hq else None
        conn.execute(upsert, (location_id, meta["name"], "district", state_id, code, meta.get("mr"),
                              meta.get("region"), meta.get("imd_subdivision"), lat, lon))
        for name in names | {meta.get("mr") or ""} | {(item.get("districtNameLocal") or "").strip()}:
            if name:
                conn.execute(alias_sql, (compact(name), name, location_id))

    for number, town in enumerate(towns, 1):
        name = town[columns["name"]]
        parent = district_ids.get(compact(town[columns["district"]]))
        if parent is None:
            raise ValueError(f"Town {name} has unknown district {town[columns['district']]}")
        location_id = f"T{number:04d}"
        conn.execute(upsert, (location_id, name, "town", parent, None, None, None, None,
                              float(town[columns["lat"]]), float(town[columns["lon"]])))
        # District names win over same-named towns.
        conn.execute(alias_sql, (compact(name), name, location_id))


# ---------------------------------------------------------------- documents
def save_document(conn, document: dict) -> None:
    with conn:
        conn.execute("INSERT OR IGNORE INTO documents VALUES (?,?,?,?,?,?,?)",
                     (document["sha256"], document["source_id"], document["uri"], document["local_path"],
                      document["media_type"], document.get("retrieved_at"), len(document["units"])))
        conn.executemany("INSERT OR IGNORE INTO source_units VALUES (?,?,?,?)",
                         [(document["sha256"], u["locator"], u["text"], u.get("method", document["media_type"]))
                          for u in document["units"]])


# ---------------------------------------------------------------- runs and steps
def start_run(conn, run_id: str, input_ref: str, manual_note: str = "") -> None:
    with conn:
        conn.execute("""INSERT INTO runs (run_id, started_at, input, status, manual_intervention, manual_note)
                        VALUES (?,?,?,?,?,?)""", (run_id, utc_now(), input_ref, "running",
                                                  1 if manual_note else 0, manual_note or None))


def finish_run(conn, run_id: str, **fields) -> None:
    fields["finished_at"] = utc_now()
    columns = ", ".join(f"{key}=?" for key in fields)
    with conn:
        conn.execute(f"UPDATE runs SET {columns} WHERE run_id=?", (*fields.values(), run_id))


def log_step(conn, run_id: str, seq: int, step: dict) -> None:
    with conn:
        conn.execute("INSERT INTO steps VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (run_id, seq, step["agent"], step["kind"], step["name"], step["decided_by"],
                      json.dumps(step.get("arguments", {}), ensure_ascii=False, default=str),
                      json.dumps(step.get("result", {}), ensure_ascii=False, default=str),
                      step.get("status", "ok"), step.get("duration_ms")))


# ---------------------------------------------------------------- observations
def fact_key(obs: Observation, document_id: str = "") -> str:
    """Natural key of a fact, independent of file hash and locator, so the same
    fact read from two downloads (or two workbook editions) is stored once.
    A fact whose location or period is missing is not fully identified, so it is
    only merged with facts from the same document (never across files)."""
    period = obs.period
    unidentified = compact(obs.location_raw) in ("", "missing") or compact(obs.period_raw) in ("", "missing")
    parts = [document_id if unidentified else "", obs.source_id, obs.variable, compact(obs.crop), compact(obs.variety),
             obs.location_id or compact(obs.location_raw),
             period.start if period and period.start else compact(obs.period_raw),
             period.end if period and period.end else "",
             obs.qualifiers.get("measure", ""), obs.qualifiers.get("statistic", "")]
    return hashlib.sha1(json.dumps(parts, ensure_ascii=False).encode("utf-8")).hexdigest()


def insert_observations(conn, observations: list[Observation], *, run_id: str, document_id: str,
                        agent: str) -> tuple[int, int]:
    """Insert validated observations. Returns (inserted, duplicates_skipped)."""
    inserted = 0
    created = utc_now()
    with conn:
        for obs in observations:
            row = obs.to_row()
            cursor = conn.execute(
                """INSERT INTO observations (fact_key, source_id, document_id, run_id, agent, method, crop, variety,
                   location_raw, location_id, period_raw, period_start, period_end, season, granularity, variable,
                   value_raw, unit_raw, value, unit, locator, page, quote, qualifiers, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(fact_key) DO NOTHING""",
                (fact_key(obs, document_id), obs.source_id, document_id, run_id, agent, obs.method, row["crop"], row["variety"],
                 row["location_raw"], obs.location_id, row["period_raw"], row["period_start"], row["period_end"],
                 row["season"], row["granularity"], obs.variable, str(obs.value_raw), str(obs.unit_raw),
                 obs.value, obs.unit, obs.locator, obs.page, obs.quote, row["qualifiers"], created))
            inserted += cursor.rowcount
    return inserted, len(observations) - inserted


def missing_marker() -> str:
    return MISSING
