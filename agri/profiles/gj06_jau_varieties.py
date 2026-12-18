"""GJ06: JAU 'varieties released over 13 years' report (2004-05 to 2016-17).

Deterministic fast path for the groundnut rows of the variety table: the
left column holds 'SN Crop: Variety (recommended area)', the right column a
description with explicit 'pod/kernel/oil yield ... kg/ha' statements.
Comparator yields and release years are not observations. Rows this
profile does not cover are left to the document agent's LLM extractor.
"""
from __future__ import annotations

import io
import re

from pypdf import PdfReader

from ..core.observation import Observation
from ..core.text import clean

NAME = "gj06_jau_variety_table"
SOURCE_ID = "GJ06"
AGENT = "document_agent"
MEDIA_TYPES = {"pdf"}

ROW_START = re.compile(r"(?m)(?=^\s*\d+\s+[A-Z][A-Za-z ]+:)")
YIELD = re.compile(r"\b(pod|kernel|oil)\s+yield\s*(?:was\s+|of\s+)?\(?\s*(\d+(?:\.\d+)?)\s+kg/ha\b", re.I)


def _first_page_text(raw: bytes) -> str:
    return clean(PdfReader(io.BytesIO(raw)).pages[0].extract_text() or "").lower()


def matches(document: dict) -> bool:
    if document["media_type"] != "pdf":
        return False
    try:
        first = _first_page_text(document["raw"])
    except Exception:
        return False
    return "junagadh agricultural university" in first and "2004-05 to 2016-2017" in first


def extract(document: dict):
    reader = PdfReader(io.BytesIO(document["raw"]))
    units, observations, rejected = [], [], []
    for page_number, page in enumerate(reader.pages, 1):
        layout = page.extract_text(extraction_mode="layout") or ""
        for chunk in ROW_START.split(layout):
            start = re.match(r"\s*(\d+)\s+Groundnut:\s{2,}(?=\S)", chunk)
            if not start:
                continue
            lines = chunk.splitlines()
            column = re.match(r"\s*\d+\s+Groundnut:\s{2,}", lines[0]).end()
            left = clean(" ".join(line[:column].strip() for line in lines))
            description = clean(" ".join(line[column:].strip() for line in lines))
            identity = re.fullmatch(r"\d+\s+Groundnut:\s+([^()]+)\s+\((.+)\)", left)
            if not identity:
                continue
            variety, area = clean(identity[1]), clean(identity[2])
            serial = int(start[1])
            locator_row = f"page:{page_number}/table:varieties/sn:{serial}"
            unit_text = f"{left} || {description}"
            units.append({"locator": locator_row, "text": unit_text, "method": "pypdf-layout"})
            if "gujarat" not in area.lower():
                rejected.append({"locator": locator_row, "reason": f"Recommended area outside Gujarat: {area}"})
                continue
            release = re.search(r"Year of release:\s*(\d{4}-\d{2})", description)
            for match in YIELD.finditer(description):
                variable = f"{match[1].lower()}_yield"
                observations.append(Observation(
                    source_id=SOURCE_ID, variable=variable, value_raw=match[2], unit_raw="kg/ha",
                    locator=f"{locator_row}/field:{variable}", unit_locator=locator_row, quote=match[0], crop="Groundnut",
                    variety=variety, location_raw=area, period_raw="missing", page=page_number,
                    method=f"profile:{NAME}",
                    qualifiers={"table_row": serial, "release_year": release[1] if release else "missing",
                                "period_note": "Observation year not stated; release year is not the observation year"}))
    if not observations:
        raise ValueError("JAU report matched, but no groundnut yield statements were found")
    return units, observations, rejected
