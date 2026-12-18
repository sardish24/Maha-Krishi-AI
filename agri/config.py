"""Central configuration: settings.yaml + .env + source/variable/district registries.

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
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _yaml(name: str):
    with (CONFIG_DIR / name).open(encoding="utf-8") as handle:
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


SANDBOXED = {"raw_data", "manifest", "logs", "backups"}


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


@lru_cache(maxsize=1)
def sources() -> dict[str, dict]:
    data = _yaml("sources.yaml")
    return {entry["id"]: entry for entry in data["inventory"] + data["reference"]}


def inventory_sources() -> list[dict]:
    return _yaml("sources.yaml")["inventory"]


@lru_cache(maxsize=1)
def variables() -> dict[str, dict]:
    return _yaml("variables.yaml")


@lru_cache(maxsize=1)
def districts() -> dict[int, dict]:
    return {int(code): meta for code, meta in _yaml("districts.yaml").items()}
