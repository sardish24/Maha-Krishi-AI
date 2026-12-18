"""Training and held-out examples for the extraction adapter (shared by training and evaluation).

An example = one source unit (page chunk / JSON day / table row) as the live
extractor sees it, plus the expected observations. Built with the same
chunking and prompt as agri/agents/document_agent.py, so train = deploy format.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

from agri import config
from agri.agents.document_agent import chunk_units, document_context
from agri.core.text import compact
from agri.profiles import gj06_jau_varieties, gj07_nau_varieties, gj13_open_meteo
from agri.tools.fetcher.core import media_type_of
from agri.tools.pdf_extractor.core import read_pages

ROOT = config.ROOT
SPLIT = yaml.safe_load((ROOT / "training" / "split.yaml").read_text(encoding="utf-8"))
GOLD = ROOT / "eval" / "gold" / "district_indicators.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _item(obs) -> dict:
    return {"crop": obs.crop, "variety": obs.variety, "location": obs.location_raw, "period": obs.period_raw,
            "variable": obs.variable, "value": obs.value_raw, "unit": obs.unit_raw, "quote": obs.quote}


def indicator_examples(split: str) -> list[dict]:
    heldout = set(SPLIT["indicator_sheets"]["heldout"])
    examples = []
    for sheet in json.loads(GOLD.read_text(encoding="utf-8")):
        path = ROOT / sheet["file"]
        slug = path.stem.replace("district_indicators_2024-25_", "")
        if (slug in heldout) != (split == "heldout"):
            continue
        pages = read_pages(path.read_bytes(), ocr="never")
        context = document_context(pages, path.name)
        for unit in chunk_units(pages):
            text = compact(unit["text"])
            items = [{k: v for k, v in item.items() if k != "page"} for item in sheet["items"]
                     if item["page"] == unit["page"] and compact(item["quote"]) in text]
            examples.append({"id": f"{slug}:{unit['locator']}", "source_id": "GJ10", "file": sheet["file"],
                             "sha256": sheet["sha256"], "locator": unit["locator"], "text": unit["text"],
                             "context": context, "items": items, "group": "indicator_sheet"})
    return examples


def weather_examples(split: str) -> list[dict]:
    heldout = set(SPLIT["indicator_sheets"]["heldout"])
    cfg = SPLIT["open_meteo"]
    year = cfg["heldout_year"] if split == "heldout" else cfg["train_year"]
    per_file = cfg["heldout_days_per_file"] if split == "heldout" else cfg["train_days_per_file"]
    examples = []
    for path in sorted((ROOT / "data" / "raw" / "GJ13").glob(f"open_meteo_*_{year}-06-01_{year}-09-30.json")):
        district = path.stem.replace("open_meteo_", "").split(f"_{year}-06-01")[0]
        key = {"anand": "aanand"}.get(district, district)
        if (key in heldout) != (split == "heldout"):
            continue
        raw = path.read_bytes()
        name = district.replace("_", " ").title()
        units, observations, _ = gj13_open_meteo.extract({"raw": raw, "media_type": "json", "uri": ""}, name)
        # Spread the sampled days over the season (rainy and dry days).
        picks = [units[i] for i in range(15, len(units), max(1, len(units) // per_file))][:per_file]
        for unit in picks:
            items = [_item(o) for o in observations if o.unit_locator == unit["locator"]]
            examples.append({"id": f"{path.stem}:{unit['locator']}", "source_id": "GJ13",
                             "file": path.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(raw).hexdigest(),
                             "locator": unit["locator"], "text": unit["text"],
                             "context": f"file: {path.name} | Open-Meteo ERA5 daily weather for {name} district",
                             "items": items, "group": "weather_json"})
    return examples


def variety_examples(split: str) -> list[dict]:
    sources = SPLIT["variety_text"]["heldout" if split == "heldout" else "train"]
    profiles = {"GJ06": (gj06_jau_varieties, ROOT / "data/raw/GJ06/jau_varieties_2004-05_to_2016-17.pdf"),
                "GJ07": (gj07_nau_varieties, ROOT / "data/raw/GJ07/nau_varieties.html")}
    examples = []
    for sid in sources:
        profile, path = profiles[sid]
        raw = path.read_bytes()
        units, observations, _ = profile.extract({"raw": raw, "media_type": media_type_of(path.name, raw), "uri": ""})
        for unit in units:
            items = [_item(o) for o in observations if o.unit_locator == unit["locator"]]
            if sid == "GJ07" and not items:
                continue  # only the curated NAU entries have verified labels
            examples.append({"id": f"{sid}:{unit['locator']}", "source_id": sid,
                             "file": path.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(raw).hexdigest(),
                             "locator": unit["locator"], "text": unit["text"],
                             "context": f"file: {path.name} | {config.sources()[sid]['name']}",
                             "items": items, "group": "variety_text"})
    return examples


def build(split: str) -> list[dict]:
    return indicator_examples(split) + weather_examples(split) + variety_examples(split)
