"""Shared fixtures. Tests use the real corpus files but never the network or an LLM."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from agri import config
from agri.orchestrator.supervisor import ingest

ROOT = config.ROOT
RAW = ROOT / "data" / "raw"
CORPUS = {
    "GJ01": RAW / "GJ01" / "dag_apy_summary_2020-21_to_2022-23.xlsx",
    "GJ06": RAW / "GJ06" / "jau_varieties_2004-05_to_2016-17.pdf",
    "GJ07": RAW / "GJ07" / "nau_varieties.html",
    "GJ09": RAW / "GJ09" / "imd_daily_rainfall_2026-10-22.pdf",
    "GJ10": RAW / "GJ10" / "district_profile_gujarat_2019.pdf",
}


def weather_file() -> Path:
    files = sorted((RAW / "GJ13").glob("open_meteo_rajkot_2024-06-01_2024-09-30.json"))
    if not files:
        pytest.skip("GJ13 corpus file not present")
    return files[0]


@pytest.fixture(scope="session", autouse=True)
def sandbox(tmp_path_factory):
    """Redirect downloads, manifest, logs and backups away from the real project files."""
    folder = tmp_path_factory.mktemp("sandbox")
    os.environ["AGRI_SANDBOX"] = str(folder)
    yield folder
    os.environ.pop("AGRI_SANDBOX", None)


@pytest.fixture(scope="session")
def built_db(tmp_path_factory):
    """A database built from every corpus profile (offline, no LLM)."""
    folder = tmp_path_factory.mktemp("built")
    db_path, logs = folder / "test.sqlite", folder / "logs"
    results = {sid: ingest(str(path), source_id=sid, db_path=db_path, logs_dir=logs, use_llm=False)
               for sid, path in CORPUS.items()}
    results["GJ13"] = ingest(str(weather_file()), source_id="GJ13", db_path=db_path, logs_dir=logs, use_llm=False)
    return {"db": db_path, "logs": logs, "results": results}
