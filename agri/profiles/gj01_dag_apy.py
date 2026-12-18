"""GJ01: Directorate of Agriculture (DAG) area/production/yield workbooks.

Reads the layout used by every DAG APY workbook instead of fixed cells:
  * a header row with agricultural years ('2021-22', ...) and a metric row
    (AREA / PROD. / YIELD) underneath define the value columns,
  * the units line ('Area: "00" ha, Prod: "00" MT, Yield: Kg/ha') sets units,
  * SUMMARY sheet: crop rows under section headings (KHARIF CEREALS, ...),
  * Final sheet: one block per crop with one row per district.
AVERAGE columns are derived statistics and are skipped. Cotton production is
reported in bales of 170 kg; that unit is ambiguous at this scale, so those
cells are rejected (logged) instead of being mislabelled as tonnes.
"""
from __future__ import annotations

import io
import re

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from ..core.observation import Observation
from ..core.text import clean

NAME = "gj01_dag_apy_workbook"
SOURCE_ID = "GJ01"
AGENT = "tabular_agent"
MEDIA_TYPES = {"xlsx"}

YEAR = re.compile(r"^(\d{4})-(\d{2})$")
METRICS = {"area": "area", "prod": "production", "prod.": "production", "production": "production",
           "yield": "yield"}
SEASON_WORDS = ("kharif", "rabi", "summer")


def matches(document: dict) -> bool:
    if document["media_type"] != "xlsx":
        return False
    try:
        book = load_workbook(io.BytesIO(document["raw"]), read_only=True, data_only=True)
    except Exception:
        return False
    try:
        for sheet in book.worksheets[:4]:
            head = " ".join(clean(v) for row in sheet.iter_rows(max_row=4, max_col=14, values_only=True)
                            for v in row if v is not None).lower()
            if "area" in head and "production" in head and "yield" in head and "gujarat" in head:
                return True
    finally:
        book.close()
    return False


def _units(text: str) -> dict:
    """'Area: "00" ha, Prod: "00" MT, Yield: Kg/ha' -> {'area': '100 ha', ...}."""
    text = clean(text).lower().replace("“", '"').replace("”", '"')
    units = {}
    area = re.search(r"area\s*:\s*(\"00\"|'00)?\s*(ha|hectare)", text)
    prod = re.search(r"prod\w*\s*:\s*(\"00\"|'00)?\s*(mt|tonnes?|t)\b", text)
    yld = re.search(r"yield\s*:\s*(kg\s*/\s*ha)", text)
    if area:
        units["area"] = "100 ha" if area[1] else "ha"
    if prod:
        units["production"] = "100 t" if prod[1] else "t"
    if yld:
        units["yield"] = "kg/ha"
    return units


def _season_and_crop(label: str, section_season: str | None) -> tuple[str, str | None]:
    crop = clean(label).rstrip("*").strip()
    first = crop.split(" ")[0].lower()
    if first in SEASON_WORDS and len(crop.split(" ")) > 1:
        return crop.split(" ", 1)[1].strip().title() if crop.isupper() else crop.split(" ", 1)[1].strip(), first.title()
    return (crop.title() if crop.isupper() else crop), section_season


def _row_text(row) -> str:
    return " | ".join("" if v is None else str(v) for v in row).strip(" |")


def extract(document: dict) -> tuple[list[dict], list[Observation], list[dict]]:
    """Return (source_units, observations, rejected)."""
    book = load_workbook(io.BytesIO(document["raw"]), read_only=True, data_only=True)
    units, observations, rejected = [], [], []
    try:
        for sheet in book.worksheets:
            rows = [tuple(r) for r in sheet.iter_rows(max_col=20, values_only=True)]
            title = " ".join(clean(v) for r in rows[:3] for v in r if isinstance(v, str)).lower()
            if "area" not in title or "yield" not in title:
                continue  # not an APY statement sheet (e.g. sugar factory sheets)
            _extract_sheet(sheet.title, rows, units, observations, rejected)
    finally:
        book.close()
    if not observations:
        raise ValueError("Workbook matched the DAG APY profile but no values were found")
    return units, observations, rejected


def _extract_sheet(sheet_name, rows, units, observations, rejected):
    unit_map, columns, section_season, block_crop = {}, None, None, None
    district_mode = False
    for index, row in enumerate(rows, 1):
        cells = [clean(v) if isinstance(v, str) else v for v in row]
        texts = [c for c in cells if isinstance(c, str) and c]
        joined = " ".join(texts)
        if re.search(r"area\s*:", joined, re.I):
            unit_map = _units(joined) or unit_map
        years = {i: c for i, c in enumerate(cells) if isinstance(c, str) and YEAR.match(c)}
        if len(years) >= 2:
            # Header row: years; next row: metrics. Build column -> (year, variable).
            metric_row = [clean(v).lower() if isinstance(v, str) else "" for v in rows[index]] if index < len(rows) else []
            columns, current_year = {}, None
            for i in range(len(cells)):
                if i in years:
                    current_year = years[i]
                elif isinstance(cells[i], str) and cells[i]:
                    current_year = None  # e.g. 'AVERAGE'
                metric = METRICS.get(metric_row[i].strip()) if i < len(metric_row) else None
                if current_year and metric:
                    columns[i] = (current_year, metric)
            district_mode = any(isinstance(c, str) and c.lower() == "district" for c in cells)
            if district_mode:
                # The crop of a district block is named in the row(s) just above the header.
                for back in range(index - 2, max(index - 4, -1), -1):
                    label = [clean(v) for v in rows[back] if isinstance(v, str) and clean(v) and "area" not in clean(v).lower()]
                    if label:
                        block_crop = label[0]
                        break
            continue
        if not columns or not unit_map:
            continue
        numbers = {i: v for i, v in enumerate(row) if i in columns and isinstance(v, (int, float)) and not isinstance(v, bool)}
        if not numbers:
            if texts and not district_mode and len(texts) == 1 and texts[0].isupper():
                low = texts[0].lower()
                section_season = next((w.title() for w in SEASON_WORDS if w in low), None)
            continue
        if district_mode:
            label = next((c for c in cells[:3] if isinstance(c, str) and c), None)
            if not label or block_crop is None:
                continue
            if label.replace(" ", "").lower() in {"gujaratstate", "gujarat", "total", "statetotal"}:
                continue  # state row of a district block repeats the SUMMARY sheet (the state-level source)
            crop, season = _season_and_crop(block_crop, None)
            location = label
        else:
            label = cells[0] if isinstance(cells[0], str) else None
            if not label:
                continue
            crop, season = _season_and_crop(label, section_season)
            location = "Gujarat"
        locator_row = f"xlsx:{sheet_name}!row:{index}"
        text = _row_text(row)
        if district_mode:
            text = f"{block_crop} | {text}"
        units.append({"locator": locator_row, "text": text, "method": "openpyxl"})
        for i, value in numbers.items():
            year, variable = columns[i]
            address = f"{get_column_letter(i + 1)}{index}"
            if variable not in unit_map:
                continue
            if variable == "production" and "cotton" in crop.lower():
                rejected.append({"locator": f"xlsx:{sheet_name}!{address}", "reason":
                                 "Cotton production is reported in bales of 170 kg; unit scale ambiguous"})
                continue
            observations.append(Observation(
                source_id=SOURCE_ID, variable=variable, value_raw=str(value), unit_raw=unit_map[variable],
                locator=f"xlsx:{sheet_name}!{address}", unit_locator=locator_row, quote=text, crop=crop, location_raw=location,
                period_raw=f"{year} {season}" if season else year, method=f"profile:{NAME}",
                qualifiers={"sheet": sheet_name, "cell": address,
                            "aggregate": crop.lower().startswith("total"),
                            "statistic": "district" if district_mode else "state"}))
