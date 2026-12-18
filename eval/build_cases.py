"""Build the held-out evaluation cases (eval/cases/*.json) and the human review checklist.

None of these input files was used to develop the profiles or to train the
adapter (training/split.yaml; overlap checked by SHA-256). References are
read directly from the source (cell address, JSON pointer, PDF line) and
listed in eval/cases/review_checklist.csv so a team member can tick each one
against the original document. Run: python eval/build_cases.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import openpyxl  # noqa: E402

from agri.core.text import clean, compact  # noqa: E402
from agri.profiles import gj09_imd_rainfall  # noqa: E402
from training.examples import build  # noqa: E402

CASES = ROOT / "eval" / "cases"
RAW = ROOT / "data" / "raw"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


# ----------------------------------------------------------------- tabular (GJ01 2024-25 workbook)
TABULAR = [  # (block crop label in sheet 'Final', district) -> 2024-25 area, production, yield
    ("RICE IRRIGATED", "Ahmedabad"), ("KHARIF GROUNDNUT", "Rajkot"), ("KHARIF GROUNDNUT", "Junagadh"),
    ("WHEAT IRRIGATED", "Banaskantha"), ("CASTOR", "Banaskantha"), ("POTATO", "Banaskantha"),
    ("CUMIN", "Kachchh"), ("KHARIF BAJRA", "Banaskantha"), ("KHARIF MAIZE", "Dahod"), ("KHARIF TUR", "Bharuch"),
]


def tabular_cases() -> list[dict]:
    path = RAW / "GJ01" / "dag_apy_2024-25.xlsx"
    rows = list(openpyxl.load_workbook(path, data_only=True, read_only=True)["Final"].iter_rows(values_only=True))
    cases = []
    for number, (block, district) in enumerate(TABULAR, 1):
        start = next(i for i, r in enumerate(rows) if any(isinstance(v, str) and clean(v).upper() == block for v in r[:3]))
        header = start + 1
        year_col = next(i for i, v in enumerate(rows[header]) if isinstance(v, str) and clean(v) == "2024-25")
        row_index = next(i for i in range(header + 2, header + 45)
                         if isinstance(rows[i][1], str) and compact(rows[i][1]) == compact(district))
        values = rows[row_index][year_col:year_col + 3]
        crop = clean(block).title()
        season = next((s for s in ("Kharif", "Rabi", "Summer") if crop.startswith(s)), None)
        crop_name = crop.split(" ", 1)[1] if season else crop
        period = f"2024-25 {season}" if season else "2024-25"
        refs = [{"crop": crop_name, "variety": "missing", "location": district, "period": period, "variable": var,
                 "value": str(val), "unit": unit, "check": f"sheet Final, row {row_index + 1}, column {col}"}
                for var, unit, val, col in zip(("area", "production", "yield"), ("100 ha", "100 t", "kg/ha"), values,
                                               [openpyxl.utils.get_column_letter(year_col + k + 1) for k in range(3)])]
        cases.append({"case_id": f"TAB{number:02d}", "agent": "tabular_agent", "source_group": "spreadsheet",
                      "source_id": "GJ01", "input": rel(path), "sha256": sha(path),
                      "scope": {"location": district, "crop": crop_name, "period": period},
                      "references": refs})
    return cases


# ----------------------------------------------------------------- web/API (IMD report of 24 Nov 2026, Open-Meteo 2023)
IMD_DISTRICTS = ["AHMEDABAD", "SURAT", "RAJKOT", "KUTCH", "BANASKANTHA", "VALSAD", "JUNAGADH", "DAHOD",
                 "NARMADA", "GIR SOMNATH"]


# IMD reports used while developing the parser are never held-out cases.
IMD_DEVELOPMENT = {"imd_daily_rainfall_2026-10-22.pdf", "imd_daily_rainfall_2026-11-24.pdf"}


def imd_cases() -> list[dict]:
    fresh = [p for p in sorted((RAW / "GJ09").glob("imd_daily_rainfall_*.pdf")) if p.name not in IMD_DEVELOPMENT]
    if not fresh:
        print("No fresh IMD report yet (run: python run.py imd) - IMD cases skipped")
        return []
    path = fresh[-1]
    start, end, entities = gj09_imd_rainfall.parse_entities(path.read_bytes())
    period = start if start == end else f"{start}/{end}"
    by_name = {e["name"]: e for e in entities}
    cases = []
    for number, name in enumerate(IMD_DISTRICTS, 1):
        entity = by_name[name]
        refs = [{"crop": "missing", "variety": "missing", "location": name, "period": period, "variable": var,
                 "value": value, "unit": unit, "check": f"page {min(entity['pages'])}, row '{entity['code']} {name}'"}
                for var, value, unit in zip(("rainfall", "rainfall_normal", "rainfall_departure"), entity["values"],
                                            ("mm", "mm", "%"))]
        cases.append({"case_id": f"IMD{number:02d}", "agent": "web_api_agent", "source_group": "web_report",
                      "source_id": "GJ09", "input": rel(path), "sha256": sha(path),
                      "scope": {"location": name}, "references": refs})
    return cases


def weather_cases() -> list[dict]:
    cases = []
    for number, example in enumerate([e for e in build("heldout") if e["group"] == "weather_json"][:13], 1):
        path = ROOT / example["file"]
        day = example["text"].split()[0].split("=")[1]
        refs = [{**{k: v for k, v in item.items() if k != "quote"}, "check": f"{example['file']} JSON daily index for {day}"}
                for item in example["items"]]
        cases.append({"case_id": f"WX{number:02d}", "agent": "web_api_agent", "source_group": "api_json",
                      "source_id": "GJ13", "input": example["file"], "sha256": sha(path),
                      "scope": {"period_prefix": day}, "references": refs})
    return cases


# ----------------------------------------------------------------- document (held-out DES district sheets)
def document_cases() -> list[dict]:
    gold = {g["file"]: g for g in json.loads((ROOT / "eval/gold/district_indicators.json").read_text(encoding="utf-8"))}
    files = sorted({e["file"] for e in build("heldout") if e["group"] == "indicator_sheet"})
    cases = []
    for number, file in enumerate(files, 1):
        sheet = gold[file]
        refs = [{**{k: v for k, v in item.items() if k not in ("quote", "page")},
                 "check": f"page {item['page']}: {item['quote']}"} for item in sheet["items"]]
        cases.append({"case_id": f"DOC{number:02d}", "agent": "document_agent", "source_group": "pdf_report",
                      "source_id": "GJ10", "input": file, "sha256": sheet["sha256"], "scope": {},
                      "references": refs})
    return cases


# ----------------------------------------------------------------- spatial (names as written in sources -> LGD code)
SPATIAL = [("Panchamahal", 454), ("Chhotaudepur", 668), ("The Dang", 444), ("DEVBHOOMI DWARKA", 674),
           ("Arvalli", 672), ("Kutch", 449), ("Mahesana", 451), ("અમદાવાદ", 438), ("Banas Kantha", 441),
           ("Navasari", 453), ("Ahwa", 444), ("Bhuj", 449), ("Gir-Somnath", 675), ("Baroda", 461),
           ("GUJARAT STATE", None)]


def spatial_cases() -> list[dict]:
    lgd = {d["districtCode"]: d["districtNameEnglish"]
           for d in json.loads((ROOT / "data/reference/lgd_gujarat_districts.json").read_text(encoding="utf-8"))}
    return [{"case_id": f"SPA{n:02d}", "agent": "spatial_agent", "source_group": "location_reference",
             "input": name, "references": [{"lgd_code": code, "level": "state" if code is None else "district",
                                            "check": "LGD district list" + (f": {code} {lgd[code]}" if code else ": state")}]}
            for n, (name, code) in enumerate(SPATIAL, 1)]


def main():
    CASES.mkdir(parents=True, exist_ok=True)
    groups = {"tabular": tabular_cases(), "web_api": imd_cases() + weather_cases(), "document": document_cases(),
              "spatial": spatial_cases()}
    checklist = []
    for name, cases in groups.items():
        (CASES / f"{name}_cases.json").write_text(json.dumps(cases, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        for case in cases:
            for ref in case["references"]:
                checklist.append({"case_id": case["case_id"], "input": case["input"],
                                  "field": ref.get("variable", "lgd_code"),
                                  "expected": ref.get("value", ref.get("lgd_code")), "unit": ref.get("unit", ""),
                                  "where_to_check": ref["check"], "correct (yes/no)": "", "checked_by": ""})
        print(f"{name:8} {len(cases):3} cases, {sum(len(c['references']) for c in cases):4} reference fields")
    with (CASES / "review_checklist.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(checklist[0]))
        writer.writeheader()
        writer.writerows(checklist)
    print(f"review checklist: {len(checklist)} rows -> eval/cases/review_checklist.csv")


if __name__ == "__main__":
    main()
