"""Training and held-out examples for the extraction adapter (shared by training and evaluation).

An example = one source unit (page chunk / JSON day / table row) as the live
extractor sees it, plus the expected observations. Built with the same
chunking and prompt as agri/agents/document_agent.py, so train = deploy format.
TODO(data): returns no examples until Maharashtra documents, gold labels and training/split.yaml exist.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

from agri import config
from agri.agents.document_agent import chunk_units, document_context
from agri.core.text import compact
from agri.profiles import open_meteo_daily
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
    cfg = SPLIT["indicator_sheets"]
    if not GOLD.is_file() or not cfg["source_id"]:
        return []
    heldout = set(cfg["heldout"])
    examples = []
    for sheet in json.loads(GOLD.read_text(encoding="utf-8")):
        path = ROOT / sheet["file"]
        slug = path.stem.replace(cfg["file_prefix"], "")
        if (slug in heldout) != (split == "heldout"):
            continue
        pages = read_pages(path.read_bytes(), ocr="never")
        context = document_context(pages, path.name)
        for unit in chunk_units(pages):
            text = compact(unit["text"])
            items = [{k: v for k, v in item.items() if k != "page"} for item in sheet["items"]
                     if item["page"] == unit["page"] and compact(item["quote"]) in text]
            examples.append({"id": f"{slug}:{unit['locator']}", "source_id": cfg["source_id"], "file": sheet["file"],
                             "sha256": sheet["sha256"], "locator": unit["locator"], "text": unit["text"],
                             "context": context, "items": items, "group": "indicator_sheet"})
    return examples


def weather_examples(split: str) -> list[dict]:
    source_id = config.state_profile()["source_roles"]["weather_api"]
    cfg = SPLIT["open_meteo"]
    year = cfg["heldout_year"] if split == "heldout" else cfg["train_year"]
    if not source_id or not year:
        return []
    heldout = set(SPLIT["indicator_sheets"]["heldout"])
    per_file = cfg["heldout_days_per_file"] if split == "heldout" else cfg["train_days_per_file"]
    examples = []
    for path in sorted((config.path("raw_data") / source_id).glob(f"open_meteo_*_{year}-06-01_{year}-09-30.json")):
        district = path.stem.replace("open_meteo_", "").split(f"_{year}-06-01")[0]
        if (district in heldout) != (split == "heldout"):
            continue
        raw = path.read_bytes()
        name = district.replace("_", " ").title()
        units, observations, _ = open_meteo_daily.extract(
            {"raw": raw, "media_type": "json", "uri": "", "source_id": source_id}, name)
        # Spread the sampled days over the season (rainy and dry days).
        picks = [units[i] for i in range(15, len(units), max(1, len(units) // per_file))][:per_file]
        for unit in picks:
            items = [_item(o) for o in observations if o.unit_locator == unit["locator"]]
            examples.append({"id": f"{path.stem}:{unit['locator']}", "source_id": source_id,
                             "file": path.relative_to(ROOT).as_posix(), "sha256": sha(path),
                             "locator": unit["locator"], "text": unit["text"],
                             "context": f"file: {path.name} | Open-Meteo ERA5 daily weather for {name} district",
                             "items": items, "group": "weather_json"})
    return examples


def build(split: str) -> list[dict]:
    return indicator_examples(split) + weather_examples(split)
