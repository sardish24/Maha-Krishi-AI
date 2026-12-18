"""Reference labels for the DES district indicator sheets (2024-25), built WITHOUT any LLM.

Each line of these PDFs reads '<no> <indicator> <unit> <year> <value>'. A strict
regular expression plus a fixed indicator -> variable table produces the
expected observations. Lines whose unit is not printed on the same line (e.g.
cotton, whose unit "'000 bales (170 kg)" is printed elsewhere in Gujarati
digits) are deliberately excluded. Output: eval/gold/district_indicators.json,
used as LoRA training targets (training districts) and as the answer key
(held-out districts). Team members check a sample against the PDFs
(eval/gold/review_checklist.csv).
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agri import config  # noqa: E402
from agri.core.text import clean, compact  # noqa: E402
from agri.tools.pdf_extractor.core import read_pages  # noqa: E402

INDICATORS = {
    "averageannualrainfall": ("rainfall", "missing"),
    "areaunderforests": ("forest_area", "missing"),
    "grosssownarea": ("gross_cropped_area", "missing"),
    "netsownarea": ("net_area_sown", "missing"),
    "consumptionofchemicalfertilizer": ("fertilizer_consumption", "missing"),
    "productionoffoodgrains": ("production", "Foodgrains"),
    "productionofpulses": ("production", "Pulses"),
    "productionofoilseed": ("production", "Oilseeds"),
    "productionoffruits": ("production", "Fruits"),
    "productionofvegetables": ("production", "Vegetables"),
    "productionofspices": ("production", "Spices"),
    "totalmilkproduction": ("milk_production", "missing"),
    "grossirrigatedarea": ("gross_irrigated_area", "missing"),
    "netirrigatedarea": ("net_irrigated_area", "missing"),
    "areairrigatedundermicroirrigation": ("micro_irrigation_area", "missing"),
    "areairrigatedbycanals": ("canal_irrigated_area", "missing"),
    "areairrigatedbywellstubewells": ("well_irrigated_area", "missing"),
    "areairrigatedbyothersources": ("other_source_irrigated_area", "missing"),
    "noofdams": ("dam_count", "missing"),
    "grossstoragecapacityofdam": ("dam_storage_capacity", "missing"),
    "totallivestockasperlatestlivestockcensus": ("livestock_count", "missing"),
    "noofmainyard": ("main_market_yards", "missing"),
}
UNITS = r"(No\.|'00 Ha\.|Ha\.|MT\.|'00 MT\.|'000 MT\.|MM\.|MCM|%)"
LINE = re.compile(rf"^\s*(\d+)\s+(.+?)\s+{UNITS}\s+(\d{{4}}(?:-\d{{2}})?)\s+(\d[\d,]*(?:\.\d+)?)\s*$")

DISTRICT_NAMES = {"aanand": "Anand", "thedangs": "Dang"}


def labels_for(path: Path) -> dict:
    raw = path.read_bytes()
    pages = read_pages(raw, ocr="never")
    # District from the file name given by the publisher's listing (some sheets omit it in the text).
    slug = path.stem.replace("district_indicators_2024-25_", "")
    district = DISTRICT_NAMES.get(compact(slug), slug.replace("_", " ").title())
    items = []
    for page in pages:
        for line in page["text"].splitlines():
            match = LINE.match(line)
            if not match:
                continue
            key = compact(match[2])
            if key not in INDICATORS:
                continue
            variable, crop = INDICATORS[key]
            items.append({"crop": crop, "variety": "missing", "location": district, "period": match[4],
                          "variable": variable, "value": match[5], "unit": match[3], "quote": clean(line),
                          "page": page["page"]})
    return {"file": path.relative_to(config.ROOT).as_posix(), "sha256": hashlib.sha256(raw).hexdigest(),
            "district": district, "items": items}


def main():
    files = sorted((config.ROOT / "data" / "raw" / "GJ10").glob("district_indicators_2024-25_*.pdf"))
    out = [labels_for(f) for f in files]
    target = config.ROOT / "eval" / "gold" / "district_indicators.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    counts = [len(d["items"]) for d in out]
    print(f"{len(out)} sheets, {sum(counts)} labelled values (min {min(counts)}, max {max(counts)} per sheet) -> {target}")


if __name__ == "__main__":
    main()
