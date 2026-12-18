"""GJ09: IMD Meteorological Centre Ahmedabad 'Specified Period Rainfall' PDF.

Table columns: CODE, NAME, ACTUAL(mm), NORMAL(mm), DEP(%), for states,
subdivisions and districts. In the PDF the values of a district are often
printed on the line *below* its name, and some names wrap onto two lines.
Rule (checked against every row of the 22-10-2026 report):
  a values line belongs to the most recent entity that has no values yet,
  unless the line starts with its own code (then the values are inline).
Blank cells (e.g. ACTUAL not reported, seen in the 23-11-2026 report) are
assigned by column position and stored as explicit 'missing' values.
Only names that resolve to Gujarat (state or district) become observations.
"""
from __future__ import annotations

import io
import re
import statistics
from datetime import datetime

from ..core.observation import Observation
from ..core.text import clean, compact
from ..tools.pdf_extractor.core import page_rows, row_text

NAME = "gj09_imd_specified_period_rainfall"
SOURCE_ID = "GJ09"
AGENT = "web_api_agent"
MEDIA_TYPES = {"pdf"}

HEADINGS = {"states", "metsubdivisions", "subdivisionrainfall", "districts"}
SUBDIVISIONS = {"gujaratregion", "saurashtrakutch", "saurashtraandkutch"}
VALUE_X = 330          # value columns start right of this x-coordinate
NUMBER = re.compile(r"^-?\d+(?:\.\d+)?$|^--$")


def _first_page_text(raw: bytes) -> str:
    import pymupdf
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        return clean(doc[0].get_text())


def matches(document: dict) -> bool:
    if document["media_type"] != "pdf":
        return False
    try:
        text = _first_page_text(document["raw"])
    except Exception:
        return False
    return "INDIA METEOROLOGICAL DEPARTMENT" in text and "Specified Period Rainfall" in text and "ACTUAL(mm)" in text


def parse_entities(raw: bytes) -> tuple[str, str, list[dict]]:
    import pymupdf
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        page_count = doc.page_count
    header = _first_page_text(raw)
    dates = re.search(r"Specified Period Rainfall for (\d{2}-\d{2}-\d{4}) to (\d{2}-\d{2}-\d{4})", header)
    if not dates:
        raise ValueError("IMD report period not found")
    start, end = (datetime.strptime(d, "%d-%m-%Y").date().isoformat() for d in dates.groups())

    entities, current = [], None
    for page in range(1, page_count + 1):
        started = False
        for row in page_rows(raw, page):
            text = row_text(row)
            if "CODE" in text and "ACTUAL(mm)" in text:
                started = True
                continue
            if not started and page == 1:
                continue
            left = [w for w in row if w.x0 < VALUE_X]
            values = [(w.x0, w.text) for w in row if w.x0 >= VALUE_X and NUMBER.match(w.text)]
            left_text = clean(" ".join(w.text for w in left))
            if compact(left_text) in HEADINGS:
                continue
            code = left[0].text if left and left[0].text.isdigit() and left[0].x0 < 110 else None
            name = clean(" ".join(w.text for w in left[1:] if code) if code else left_text)
            # Values without their own code belong to the latest entity still waiting for values.
            if values and not code:
                pending = next((e for e in reversed(entities) if not e["values"]), None)
                if pending is not None:
                    pending["values"], pending["value_line"] = values, text
                    pending["pages"].add(page)
            if code or name:
                previous = entities[-1] if entities else None
                if (previous and code and not previous["code"] and not previous["values"]):
                    previous["code"] = code                      # wrapped name: code on the next line
                    previous["name"] = clean(f"{previous['name']} {name}")
                    previous["pages"].add(page)
                elif name or code:
                    entities.append({"code": code, "name": name, "values": [], "pages": {page},
                                     "value_line": ""})
                current = entities[-1]
                if values and code:
                    current["values"], current["value_line"] = values, text
    # Blank cells (station not reported) leave fewer than 3 numbers on a row. Assign each number to
    # its column by x-position, learned from the complete rows of the same report.
    complete = [e["values"] for e in entities if len(e["values"]) == 3]
    if not complete:
        raise ValueError("IMD report has no complete rainfall row to learn the column positions from")
    centres = [statistics.median(v[i][0] for v in complete) for i in range(3)]
    result = []
    for entity in entities:
        if not entity["values"] or not entity["name"]:
            continue
        cells = ["--", "--", "--"]
        for x, text in entity["values"]:
            cells[min(range(3), key=lambda i: abs(centres[i] - x))] = text
        result.append({**entity, "values": cells})
    return start, end, result


def extract(document: dict):
    start, end, entities = parse_entities(document["raw"])
    period = start if start == end else f"{start}/{end}"
    units, observations, rejected = [], [], []
    for entity in entities:
        actual, normal, departure = entity["values"]
        page = min(entity["pages"])
        locator = f"page:{page}/table:rainfall/code:{entity['code'] or 'none'}"
        if compact(entity["name"]) in SUBDIVISIONS:
            rejected.append({"locator": locator, "reason": f"IMD subdivision aggregate, not a district or the state: {entity['name']}"})
            continue
        quote = f"{entity['code'] or ''} {entity['name']} {actual} {normal} {departure}".strip()
        units.append({"locator": locator, "text": quote, "method": "pymupdf-rows"})
        for variable, raw_value, unit in (("rainfall", actual, "mm"), ("rainfall_normal", normal, "mm"),
                                          ("rainfall_departure", departure, "%")):
            observations.append(Observation(
                source_id=SOURCE_ID, variable=variable, value_raw="missing" if raw_value == "--" else raw_value,
                unit_raw=unit, locator=f"{locator}/column:{variable}", unit_locator=locator, quote=quote, location_raw=entity["name"],
                period_raw=period, page=page, method=f"profile:{NAME}",
                qualifiers={"imd_code": entity["code"], "measure": "IMD specified-period rainfall",
                            "report_period": [start, end]}))
    if not observations:
        raise ValueError("IMD report matched but no rainfall rows were parsed")
    return units, observations, rejected
