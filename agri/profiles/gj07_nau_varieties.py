"""GJ07: Navsari Agricultural University variety table (HTML).

The page is one table: #, Variety Name, Invention Year, Details, ... Yields
appear in free text inside 'Details'. This profile turns every table row
into a source unit (so the LLM extractor can read the free text) and
extracts deterministically only the entries whose crop and region were
verified by the team (CURATED). Other rows are handled by the LLM path.
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from ..core.observation import Observation
from ..core.text import clean

NAME = "gj07_nau_variety_table"
SOURCE_ID = "GJ07"
AGENT = "document_agent"
MEDIA_TYPES = {"html"}
HEADERS = ["#", "Variety Name", "Invention Year", "Details", "Photo", "Office Of Publication", "Description"]

# provider entry id -> (variety, crop, location, yield component) verified against the page
CURATED = {
    51: ("GNO-1: Purna Rakshak", "Okra", "South Gujarat", "fruit"),
    48: ("GNIG-4 (Kasturi)", "Niger", "South Gujarat", "seed"),
    45: ("GV4: Ambika", "Little millet", "Gujarat", "grain"),
    44: ("CFMV2 (Gira)", "Finger millet", "Gujarat", "grain"),
}


def _table(raw: bytes):
    soup = BeautifulSoup(raw, "html.parser")
    tables = [t for t in soup.find_all("table")
              if [clean(th.get_text(" ", strip=True)) for th in t.find_all("th")] == HEADERS]
    return tables[0] if len(tables) == 1 else None


def matches(document: dict) -> bool:
    return document["media_type"] == "html" and _table(document["raw"]) is not None


def rows(raw: bytes) -> list[dict]:
    table = _table(raw)
    out = []
    for number, tr in enumerate(table.find_all("tr"), 1):
        cells = tr.find_all("td", recursive=False)
        if len(cells) != 7:
            continue
        ids = [re.search(r"loadDynamicContentModal\((\d+)\)", a.get("onclick", "")) for a in tr.select("a[onclick]")]
        ids = [int(m[1]) for m in ids if m]
        texts = [clean(c.get_text(" ", strip=True)) for c in cells]
        out.append({"entry_id": ids[0] if ids else None, "row": number, "variety": texts[1],
                    "year": texts[2], "details": texts[3]})
    return out


def extract(document: dict):
    units, observations, rejected = [], [], []
    for row in rows(document["raw"]):
        if not row["details"]:
            continue
        locator = f"html:varieties/row:{row['row']}" + (f"/entry:{row['entry_id']}" if row["entry_id"] else "")
        text = f"Variety: {row['variety']} | Invention year: {row['year']} | Details: {row['details']}"
        units.append({"locator": locator, "text": text, "method": "html"})
        curated = CURATED.get(row["entry_id"])
        if not curated:
            continue
        variety, crop, location, kind = curated
        if row["variety"] != variety or crop.lower() not in row["details"].lower():
            rejected.append({"locator": locator, "reason": "Curated entry changed on the page; not extracted"})
            continue
        pattern = rf"average {kind} yield (?:of this okra variety is |of )?(\d+(?:\.\d+)?)\s+(kg/ha|t/ha|q/ha)\b"
        found = list(re.finditer(pattern, row["details"], re.I))
        if len(found) != 1:
            rejected.append({"locator": locator, "reason": "Expected exactly one explicit average yield"})
            continue
        observations.append(Observation(
            source_id=SOURCE_ID, variable=f"{kind}_yield", value_raw=found[0][1], unit_raw=found[0][2],
            locator=f"{locator}/column:Details", unit_locator=locator, quote=found[0][0], crop=crop, variety=variety,
            location_raw=location, period_raw="missing", method=f"profile:{NAME}",
            qualifiers={"entry_id": row["entry_id"], "invention_year": row["year"] or "missing",
                        "period_note": "Observation year not stated; invention year is not the trial year"}))
    return units, observations, rejected
