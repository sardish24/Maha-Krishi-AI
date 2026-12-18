"""Exhaustive Gujarat-coupling scan of the reference repo (read-only).

Usage: python coupling_scan.py <repo> <out_tsv>
Scans every git-tracked text file, line by line, case-insensitive, and tags each hit with
a pattern id and a category. Writes file, line, pattern, category, matched text, line excerpt.
"""
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

repo, out = Path(sys.argv[1]), Path(sys.argv[2])
files = subprocess.run(["git", "ls-files"], cwd=repo, capture_output=True, text=True, encoding="utf-8").stdout.splitlines()

districts_yaml = yaml.safe_load((repo / "configs/districts.yaml").read_text(encoding="utf-8"))
district_names = set()
for meta in districts_yaml.values():
    district_names.add(meta["name"])
    district_names.update(meta.get("aliases", []))
lgd = json.loads((repo / "data/reference/lgd_gujarat_districts.json").read_text(encoding="utf-8"))
district_names.update(d["districtNameEnglish"] for d in lgd)
# IMD / file-name spellings seen in data paths
district_names.update(["Aanand", "Mahesana", "Panchmahals", "Chhota Udepur", "Kutch", "Dangs", "The Dangs"])

towns = [r["Location Name"] for r in csv.DictReader((repo / "input/Gujarat_Location_Coordinates.csv").open(encoding="utf-8-sig"))]
town_names = {t for t in towns if t and t not in district_names and len(t) > 3}

crops = yaml.safe_load((repo / "configs/crops.yaml").read_text(encoding="utf-8"))
crop_names = set()
for canonical, others in crops.items():
    for name in [canonical, *others]:
        if re.search(r"[A-Za-z]", name) and len(name) > 2:
            crop_names.add(name)


def words(names):
    names = sorted(names, key=len, reverse=True)
    return re.compile(r"(?<![A-Za-z])(" + "|".join(re.escape(n) for n in names) + r")(?![A-Za-z])", re.I)


PATTERNS = [
    ("gujarat", re.compile(r"gujarat(?:i)?", re.I), "geography/language"),
    ("guj_code", re.compile(r"(?<![a-z])guj(?![a-z])", re.I), "language (Tesseract code)"),
    ("gu_code", re.compile(r"(?<![a-z])gu(?![a-z])|name_gu|_gu\b|\bgu:", re.I), "language (ISO code)"),
    ("GJ_id", re.compile(r"(?<![A-Za-z])gj(?:\d{1,2})?(?![A-Za-z])", re.I), "data source id / state code"),
    ("gujarati_script", re.compile(r"[\u0A80-\u0AFF]+"), "language (Gujarati script)"),
    ("devanagari_script", re.compile(r"[\u0900-\u097F]+"), "language (Devanagari script)"),
    ("district", words(district_names), "geography (district)"),
    ("zone_region", re.compile(r"saurashtra|kutch|kachchh|(?:north|south|central|middle)\s*gujarat|gujarat\s*region", re.I),
     "geography (agro-climatic region / IMD subdivision)"),
    ("town", words(town_names), "geography (town)"),
    ("institution", re.compile(r"\bJAU\b|\bNAU\b|junagadh agricultural|navsari agricultural|\bDAG\b|gujecostat|"
                               r"dag\.gujarat|Directorate of Agriculture|Directorate of Economics|\bDES\b|ICRISAT|"
                               r"mausam\.imd\.gov\.in/ahmedabad|Meteorological Centre Ahmedabad", re.I),
     "data source (state institution)"),
    ("crop", words(crop_names), "agri-domain (crop)"),
    ("latlon_bounds", re.compile(r"20\s*<=\s*latitude\s*<=\s*25|68\s*<=\s*longitude\s*<=\s*75|BETWEEN 20 AND 25|"
                                 r"BETWEEN 68 AND 75", re.I), "geography (lat/long bounds)"),
    ("state_code", re.compile(r"stateCode=24|\"GJ\",\s*\"Gujarat\",\s*\"state\",\s*None,\s*24|lgd_gujarat"), "geography (LGD state code)"),
    ("boundary", re.compile(r"boundaries/gujarat|gujarat\.json|topojson", re.I), "geography (shapefile/boundary)"),
    ("url", re.compile(r"https?://[^\s\"'<>|)]+"), "data source (URL)"),
    ("india_units", re.compile(r"\blakh\b|\bcrore\b|₹|\bRs\.?\b|\bINR\b|quintal|'00 ha|\"00\"", re.I),
     "agri-domain (Indian units/currency)"),
    ("season", re.compile(r"\bkharif\b|\brabi\b|\bzaid\b", re.I), "agri-domain (season)"),
    ("timezone", re.compile(r"Asia/Kolkata"), "geography (time zone)"),
    ("team_course", re.compile(r"Team ?9|TEAM9|CS F407|BITS Pilani", re.I), "UI text / credits"),
]

TEXT_EXT = {".py", ".yaml", ".yml", ".md", ".txt", ".csv", ".json", ".jsonl", ".sql", ".ini", ".ps1", ".html",
            ".example", ".gitignore", ".gitattributes", ""}
rows, skipped = [], []
for rel in files:
    path = repo / rel
    if path.suffix.lower() not in TEXT_EXT and path.name not in (".env.example", ".gitignore", ".gitattributes"):
        skipped.append(rel)
        continue
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        skipped.append(rel)
        continue
    for number, line in enumerate(text.splitlines(), 1):
        for pid, pattern, category in PATTERNS:
            for match in pattern.finditer(line):
                rows.append([rel, number, pid, category, match.group(0)[:80], line.strip()[:200]])

with out.open("w", encoding="utf-8", newline="") as handle:
    writer = csv.writer(handle, delimiter="\t")
    writer.writerow(["file", "line", "pattern", "category", "match", "excerpt"])
    writer.writerows(rows)
print(f"{len(rows)} hits in {len({r[0] for r in rows})} files; skipped binary/other: {len(skipped)}")
print("skipped:", sorted({Path(s).suffix for s in skipped}))
