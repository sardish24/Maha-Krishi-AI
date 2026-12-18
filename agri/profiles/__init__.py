"""Deterministic source profiles: fast, exact parsers for layouts we have verified.

Each profile module exposes NAME, SOURCE_ID, AGENT, MEDIA_TYPES,
matches(document) -> bool and extract(document) -> (units, observations, rejected).
Agents try matching profiles first; documents no profile matches go to the
LLM extraction tool.
"""
from . import (gj01_dag_apy, gj06_jau_varieties, gj08_icrisat_crop_map, gj07_nau_varieties, gj09_imd_rainfall,
               gj10_district_profile, gj13_open_meteo)

PROFILES = [gj01_dag_apy, gj06_jau_varieties, gj08_icrisat_crop_map, gj07_nau_varieties, gj09_imd_rainfall,
            gj10_district_profile, gj13_open_meteo]


def matching(document: dict, agent: str | None = None) -> list:
    """Profiles whose fingerprint matches this document (optionally for one agent)."""
    return [profile for profile in PROFILES
            if document["media_type"] in profile.MEDIA_TYPES
            and (agent is None or profile.AGENT == agent)
            and profile.matches(document)]
