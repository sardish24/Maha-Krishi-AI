"""Generic reader for district tables in statistical PDFs, driven by configs/table_specs.yaml.

  * pages are found by table title, rows rebuilt from PyMuPDF word positions,
  * the printed column-numbering row ('1 2 3 4 5 6' or '7 8 9 10 11 1') says which
    column each number belongs to; tables without such a row list their value
    columns in printed order (`columns_in_order`),
  * layout A rows: 'SN District v3 v4 ...'; continuation pages (layout B):
    'v7 v8 ... SN' - joined to the district through the serial number.
No profile uses it yet: TODO(data) add table_specs entries for a Maharashtra statistical PDF.
"""
from __future__ import annotations

import re

import yaml

from .. import config
from ..core.observation import Observation
from ..core.text import MISSING_TOKENS, clean, compact
from ..tools.pdf_extractor.core import page_rows, read_pages, row_text

VALUE = re.compile(r"^-?\d[\d,]*(?:\.\d+)?$")


def specs(source_id: str) -> dict:
    with config.reference_path("table_specs").open(encoding="utf-8") as handle:
        return (yaml.safe_load(handle) or {})[source_id]


def matches(document: dict, source_id: str) -> bool:
    if document["media_type"] != "pdf":
        return False
    spec = specs(source_id)
    try:
        first = read_pages(document["raw"], pages=set(spec.get("fingerprint_pages", [1, 2, 3])), ocr="never")
    except Exception:
        return False
    return any(compact(spec["fingerprint"]) in compact(p["text"]) for p in first)


def _is_value(token: str) -> bool:
    return bool(VALUE.match(token)) or token.casefold() in MISSING_TOKENS - {""}


def _numbering(tokens: list[str]) -> list[int] | None:
    if len(tokens) < 3 or not all(t.isdecimal() for t in tokens):    # isdigit() accepts '²', which int() rejects
        return None
    numbers = [int(t) for t in tokens]
    body = numbers[:-1] if numbers[-1] == 1 and numbers[0] != 1 else numbers
    if all(b - a == 1 for a, b in zip(body, body[1:], strict=False)) and body[0] <= 12:
        return numbers
    return None


def _column_spec(table: dict, column: int) -> dict | None:
    spec = table["columns"].get(column)
    if spec is None:
        return None
    spec = {"variable": spec} if isinstance(spec, str) else dict(spec)
    spec.setdefault("unit", table.get("unit"))
    spec.setdefault("period", table.get("period"))
    spec.setdefault("measure", table.get("measure"))
    spec.setdefault("period_kind", table.get("period_kind", "agricultural"))
    return spec


def extract(document: dict, source_id: str, profile_name: str):
    raw = document["raw"]
    spec_all = specs(source_id)
    offset = spec_all.get("printed_page_offset", 0)
    pages = read_pages(raw, ocr="never")
    units, observations, rejected = [], [], []
    for table in spec_all["tables"]:
        # Candidate pages mention the title anywhere; confirm with the first rows (title + number).
        candidates = [p["page"] for p in pages if compact(table["title"]) in compact(p["text"])]
        table_pages, page_cache = [], {}
        for page in candidates:
            rows = page_rows(raw, page)
            head = " ".join(row_text(r) for r in rows[:4])
            if table.get("title_anywhere") or (compact(table["title"]) in compact(head)
                                               and re.search(rf"(^|\s){table['number']}\s*\.", head)):
                table_pages.append(page)
                page_cache[page] = rows
        names: dict[int, str] = {}
        for page in table_pages:
            rows = page_cache[page]
            texts = [row_text(r) for r in rows]
            units.append({"locator": f"page:{page}", "text": "\n".join(texts), "method": "pymupdf-rows"})
            preset = table.get("columns_in_order")
            numbering: list | None = [None, None, *preset] if preset else None   # SN and district come first
            columns: list[int]
            values: list[str]
            serial: int | None
            name: str | None
            for text in texts:
                tokens = text.split()
                if numbering is None:
                    numbering = _numbering(tokens)
                    continue
                if len(tokens) < 2:
                    continue  # printed page numbers
                layout_b = numbering[0] is not None and numbering[0] != 1
                if layout_b:
                    columns = numbering[:-1]
                    if not tokens or not all(_is_value(t) for t in tokens):
                        continue
                    if len(tokens) == len(columns):          # total row: values only, no serial number
                        serial, values, name = None, tokens, "TOTAL"
                    else:
                        if not tokens[-1].isdecimal():
                            continue
                        serial, values, name = int(tokens[-1]), tokens[:-1], names.get(int(tokens[-1]))
                    if name is None:
                        rejected.append({"locator": f"page:{page}/table:{table['number']}/sn:{serial}",
                                         "reason": "Continuation row without a matching district row"})
                        continue
                else:
                    split = next((i for i, t in enumerate(tokens) if i > 0 and _is_value(t)
                                  and all(_is_value(x) for x in tokens[i:])), None)
                    if split is None:
                        continue
                    lead, values = tokens[:split], tokens[split:]
                    serial = int(lead[0]) if lead[0].isdecimal() else None
                    name = clean(" ".join(lead[1:] if serial is not None else lead))
                    if not name or not any(ch.isalpha() for ch in name):   # any script, not only Latin
                        continue
                    if serial is not None:
                        names[serial] = name
                    columns = numbering[2:]
                if [str(c) for c in columns] == values or compact(name) in {"snodistrict", "srnodistrict", "district"}:
                    continue  # header row that repeats the column numbers
                if len(values) != len(columns):
                    rejected.append({"locator": f"page:{page}/table:{table['number']}/row:{text[:40]}",
                                     "reason": f"{len(values)} values for {len(columns)} numbered columns"})
                    continue
                state = config.state_profile()["state"]
                is_total = compact(name) in {"total", "state", "statetotal",
                                             *map(compact, state["state_total_names"])}
                location = state["name"] if is_total else name
                for column, value in zip(columns, values, strict=False):
                    spec = _column_spec(table, column)
                    if spec is None:
                        continue
                    observations.append(Observation(
                        source_id=source_id, variable=spec["variable"], value_raw=value, unit_raw=spec["unit"],
                        locator=f"page:{page}/table:{table['number']}/sn:{serial if serial is not None else 'total'}/column:{column}",
                        unit_locator=f"page:{page}", quote=text, location_raw=location, period_raw=str(spec["period"]),
                        period_kind=spec["period_kind"], page=page, method=f"profile:{profile_name}", crop=spec.get("crop", "missing"),
                        qualifiers={"table": table["number"], "table_title": table["title"], "column": column,
                                    "measure": spec.get("measure") or "", "printed_page": page - offset,
                                    "state_total_row": is_total}))
    if not observations:
        raise ValueError(f"{source_id} district tables matched but no table rows were parsed")
    return units, observations, rejected
