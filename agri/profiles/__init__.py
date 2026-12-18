"""Deterministic source profiles: fast, exact parsers for layouts we have verified.

Each profile module exposes NAME, SOURCE_ID, AGENT, MEDIA_TYPES,
matches(document) -> bool and extract(document) -> (units, observations, rejected).
Agents try matching profiles first; documents no profile matches go to the
LLM extraction tool.
"""
from . import open_meteo_daily

# TODO(data): add profiles for the Maharashtra sources here (docs/02_migration_map.md §3.5).
PROFILES = [open_meteo_daily]


def matching(document: dict, agent: str | None = None) -> list:
    """Profiles whose fingerprint matches this document (optionally for one agent)."""
    return [profile for profile in PROFILES
            if document["media_type"] in profile.MEDIA_TYPES
            and (agent is None or profile.AGENT == agent)
            and profile.matches(document)]
