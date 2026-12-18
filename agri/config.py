"""Central configuration: settings.yaml + .env + source/variable/district registries
and the state profile.

Every other module reads configuration from here, so there are no hidden
paths, URLs or model names inside agents and tools (same idea as the TA
template's config.py).
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "configs"


def _load_dotenv(path: Path) -> None:
    """Minimal .env reader (KEY=VALUE lines); real environment variables win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _yaml(name: str):
    with (CONFIG_DIR / name).open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def _load(path: Path):
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


@lru_cache(maxsize=1)
def settings() -> dict:
    _load_dotenv(ROOT / ".env")
    data = _yaml("settings.yaml")
    env = os.environ
    data["llm"]["base_url"] = env.get("OLLAMA_BASE_URL", data["llm"]["base_url"])
    data["llm"]["model"] = env.get("OLLAMA_MODEL", data["llm"]["model"])
    data["extractor"]["backend"] = env.get("EXTRACTOR_BACKEND", data["extractor"]["backend"])
    data["extractor"]["adapter_path"] = env.get("ADAPTER_PATH", data["extractor"]["adapter_path"])
    data["secrets"] = {
        "data_gov_in_api_key": env.get("DATA_GOV_IN_API_KEY", ""),
        "hf_token": env.get("HF_TOKEN", ""),
    }
    return data


SANDBOXED = {"raw_data", "manifest", "logs", "backups", "dump"}


def path(key: str) -> Path:
    """Absolute path for a key under `paths:` in settings.yaml.

    If AGRI_SANDBOX is set (the test suite does this), files that runs would
    write - downloads, manifest, logs, backups - go under that folder instead,
    so tests never modify the real corpus.
    """
    value = Path(settings()["paths"][key])
    sandbox = os.environ.get("AGRI_SANDBOX")
    if sandbox and key in SANDBOXED and not value.is_absolute():
        return Path(sandbox) / value
    return value if value.is_absolute() else ROOT / value


_PROFILE_SECTIONS = {
    "state": ("location_id", "name", "local_language", "aliases"),
    "reference_files": ("districts", "crops", "table_specs", "sources_manifest", "lgd_districts",
                        "coordinates", "boundaries", "coordinates_columns"),
    "regions": (),
    "source_roles": ("weather_api", "daily_rainfall", "coordinates", "build_order"),
    "seasons": ("kharif", "rabi", "summer", "agricultural_year_start", "aliases"),
    "language": ("ocr_languages", "keywords", "unit_aliases"),
    "prompts": ("state_label", "local_language_name"),
    "identity": ("package_description", "user_agent"),
}


class ProfileError(ValueError):
    """The state profile or the source manifest is malformed."""


def _check_profile(data, path: Path) -> None:
    if not isinstance(data, dict):
        raise ProfileError(f"{path}: state profile must be a mapping")
    for section, keys in _PROFILE_SECTIONS.items():
        block = data.get(section)
        if not isinstance(block, dict):
            raise ProfileError(f"{path}: section '{section}' is missing")
        absent = [k for k in keys if k not in block]
        if absent:
            raise ProfileError(f"{path}: section '{section}' lacks {absent}")
    bbox = data["state"].get("bbox")
    if bbox is not None:
        try:
            ordered = bbox["lat_min"] < bbox["lat_max"] and bbox["lon_min"] < bbox["lon_max"]
        except (KeyError, TypeError) as exc:
            raise ProfileError(f"{path}: state.bbox needs lat_min, lat_max, lon_min, lon_max") from exc
        if not ordered:
            raise ProfileError(f"{path}: state.bbox minimums must be below the maximums")


@lru_cache(maxsize=1)
def state_profile() -> dict:
    """Every state-specific value that is not in another config file."""
    location = settings()["state_profile"]       # settings() also loads .env
    path = Path(os.environ.get("AGRI_STATE_PROFILE") or location)
    path = path if path.is_absolute() else ROOT / path
    data = _load(path)
    _check_profile(data, path)
    return data


def profile_gaps() -> list[str]:
    """Dotted keys of the state profile that are still unfilled (null or TODO(data))."""
    gaps = []

    def walk(value, prefix):
        if isinstance(value, dict):
            for key, item in value.items():
                walk(item, f"{prefix}.{key}" if prefix else str(key))
        elif value is None or value == "TODO(data)":
            gaps.append(prefix)

    walk(state_profile(), "")
    return gaps


def reference_path(key: str) -> Path:
    """Absolute path of a file named under `reference_files:` in the state profile."""
    value = Path(state_profile()["reference_files"][key])
    return value if value.is_absolute() else ROOT / value


_FORMATS = {"pdf", "scan", "image", "csv", "xlsx", "html", "json"}
_LICENCES = {"open", "gov_unstated", "restricted", "team_created"}
_STATUSES = {"done", "partial", "pending", "superseded", "TODO(data)"}
_LANGUAGES = {"en": "English", "mr": "Marathi", "mixed": "Mixed"}


def _manifest_entry(raw: dict, path: Path) -> dict:
    """Validate one manifest entry and give it the shape the rest of the code (and the DB) expects."""
    sid = raw.get("id")
    if not sid:
        raise ProfileError(f"{path}: a source entry has no id")

    def choice(key, allowed, default):
        value = raw.get(key, default)
        if value not in allowed:
            raise ProfileError(f"{path}: {sid}.{key}={value!r} is not one of {sorted(allowed)}")
        return value

    licence = raw.get("license") or "TODO(data)"
    if raw.get("approved") and (not raw.get("robots_checked") or licence == "TODO(data)"):
        raise ProfileError(f"{path}: {sid} is approved but robots_checked/license are not filled")
    adapter = raw.get("ingest_adapter") or {}
    status = choice("status", _STATUSES, "TODO(data)")
    return {**raw, "id": sid, "name": raw.get("name") or "TODO(data)", "url": raw.get("url") or "TODO(data)",
            "modality": choice("format", _FORMATS, "pdf"),
            "language": _LANGUAGES[choice("language", set(_LANGUAGES), "en")],
            "agent": adapter.get("agent") or "document_agent",
            "status": "pending" if status == "TODO(data)" else status,
            "license_status": choice("license_status", _LICENCES, "gov_unstated"),
            "license_note": licence, "notes": raw.get("notes", "")}


@lru_cache(maxsize=1)
def _inventory() -> tuple[dict, ...]:
    path = reference_path("sources_manifest")
    entries = [_manifest_entry(raw, path) for raw in (_load(path) or {}).get("sources") or []]
    ids = [e["id"] for e in entries]
    if len(ids) != len(set(ids)):
        raise ProfileError(f"{path}: duplicate source ids")
    return tuple(entries)


@lru_cache(maxsize=1)
def sources() -> dict[str, dict]:
    return {entry["id"]: entry for entry in [*_inventory(), *_yaml("sources.yaml")["reference"]]}


def inventory_sources() -> list[dict]:
    return list(_inventory())


@lru_cache(maxsize=1)
def variables() -> dict[str, dict]:
    return _yaml("variables.yaml")


@lru_cache(maxsize=1)
def districts() -> dict[int, dict]:
    return {int(code): meta for code, meta in (_load(reference_path("districts")) or {}).items()}
