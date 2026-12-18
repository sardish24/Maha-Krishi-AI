"""Tabular agent: Excel workbooks and CSV files.

Strategy: verified profile (e.g. DAG APY workbooks) if one matches; otherwise
  1. read the sheet into rows (fixed code),
  2. the LLM maps columns to variables/units and picks the location, crop and
     period columns from the header and a few sample rows (model decision),
  3. fixed code applies that mapping to every row; each value keeps its cell
     address and row text, and is validated like any other observation.
"""
from __future__ import annotations

import csv
import io
import json
import re

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from .. import config
from ..core.observation import Observation
from ..core.text import clean
from ..llm import client
from .base import AgentResult, ExtractionAgent

MAPPING_PROMPT = """You map the columns of an agricultural table from {state_label} to a fixed schema.
Headers may be in English or {local_language}.
Allowed variables: {variables}
Return JSON only:
{{"header_row": <row number of the column names>,
  "location_column": <column letter or null>, "crop_column": <column letter or null>,
  "period_column": <column letter or null>, "period": <period written in the title, e.g. "2023-24", or null>,
  "values": [{{"column": <letter>, "variable": <allowed variable>, "unit": <unit as written, e.g. ha, '00 ha, t, kg/ha, mm>, "period": <period for this column if the header states one, else null>}}]}}
Only map columns whose meaning is clear from the header. Units must come from the table text; use null if not stated."""


def read_table(document: dict) -> tuple[str, list[list]]:
    """Return (sheet name, rows) for the first sheet that has data."""
    if document["media_type"] == "csv":
        raw = document["raw"]
        encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"    # Excel "Unicode text"
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError as exc:    # guessing a legacy code page could silently corrupt Marathi text
            raise ValueError("CSV is not UTF-8 or UTF-16; save it as 'CSV UTF-8' and ingest it again") from exc
        records = list(csv.reader(io.StringIO(text)))
        if not any(cell.strip() for row in records for cell in row):
            raise ValueError("CSV file has no data")
        return "csv", records
    book = load_workbook(io.BytesIO(document["raw"]), read_only=True, data_only=True)
    try:
        for sheet in book.worksheets:
            rows = [list(r) for r in sheet.iter_rows(max_col=30, values_only=True)]
            if sum(1 for r in rows if any(v is not None for v in r)) > 3:
                return sheet.title, rows
    finally:
        book.close()
    raise ValueError("Workbook has no sheet with data")


def parse_mapping(content: str) -> dict:
    """The column mapping object from a model reply; raises ValueError with a readable reason."""
    match = re.search(r"\{.*\}", content or "", re.S)
    try:
        mapping = json.loads(match.group(0)) if match else None
    except json.JSONDecodeError:
        mapping = None
    if not isinstance(mapping, dict):
        raise ValueError("Column mapping model did not return a JSON object")
    values = mapping.get("values", [])
    if not isinstance(values, list) or not all(
            isinstance(v, dict) and isinstance(v.get("variable"), str | None) for v in values):
        raise ValueError("Column mapping 'values' is not a list of column descriptions")
    header = str(mapping.get("header_row") or 1).strip()
    if not header.isdecimal():
        raise ValueError(f"Column mapping header_row is not a row number: {header}")
    return mapping


def _letter_index(letter) -> int | None:
    if not letter or not isinstance(letter, str) or not re.fullmatch(r"[A-Za-z]{1,2}", letter.strip()):
        return None
    index = 0
    for char in letter.strip().upper():
        index = index * 26 + ord(char) - 64
    return index - 1


def _preview(rows: list[list], limit: int = 14) -> str:
    lines = []
    for number, row in enumerate(rows[:limit], 1):
        cells = [f"{get_column_letter(i + 1)}={clean(v)}" for i, v in enumerate(row) if v not in (None, "")]
        if cells:
            lines.append(f"row {number}: " + " | ".join(cells))
    return "\n".join(lines)


class TabularAgent(ExtractionAgent):
    name = "tabular_agent"

    def fallback(self, document: dict) -> AgentResult:
        with self.ctx.trace.timed(self.name, "tool", "read_table") as step:
            sheet, rows = read_table(document)
            step["result"] = {"sheet": sheet, "rows": len(rows)}
        if not self.ctx.use_llm:
            raise ValueError("No verified profile matches this table and LLM column mapping is disabled (--no-llm)")
        wording = config.state_profile()["prompts"]
        prompt = MAPPING_PROMPT.format(variables=", ".join(sorted(config.variables())),
                                       state_label=wording["state_label"],
                                       local_language=wording["local_language_name"])
        with self.ctx.trace.timed(self.name, "llm", "map_columns", decided_by="model",
                                  arguments={"sheet": sheet}) as step:
            response = client.chat_model(json_mode=True).invoke([("system", prompt), ("user", _preview(rows))])
            mapping = parse_mapping(response.content)
            step["result"] = {"mapping": mapping, "model": client.model_name()}
        return self.apply_mapping(document, sheet, rows, mapping)

    def apply_mapping(self, document, sheet, rows, mapping) -> AgentResult:
        header = int(mapping.get("header_row") or 1)
        location_col = _letter_index(mapping.get("location_column"))
        crop_col = _letter_index(mapping.get("crop_column"))
        period_col = _letter_index(mapping.get("period_column"))
        values = [(v, i) for v in mapping.get("values", [])
                  if (i := _letter_index(v.get("column"))) is not None
                  and v.get("variable") in config.variables() and v.get("unit")]
        if not values:
            raise ValueError("Column mapping produced no usable value columns")
        units, observations = [], []
        rejected: list[dict] = []
        for number, row in enumerate(rows[header:], header + 1):
            cells = list(row)

            def cell(index, cells=cells):
                return cells[index] if index is not None and index < len(cells) else None

            if not any(isinstance(cell(i), (int, float)) or (isinstance(cell(i), str) and re.search(r"\d", cell(i)))
                       for _, i in values):
                continue
            text = " | ".join("" if v is None else str(v) for v in cells).strip(" |")
            locator_row = f"{'csv' if sheet == 'csv' else 'xlsx:' + sheet}!row:{number}"
            units.append({"locator": locator_row, "text": text, "method": document["media_type"]})
            for spec, index in values:
                value = cell(index)
                if value is None or (isinstance(value, str) and not value.strip()):
                    continue
                period = spec.get("period") or (clean(cell(period_col)) if period_col is not None else None) \
                    or mapping.get("period") or "missing"
                observations.append(Observation(
                    source_id=self.ctx.source_id, variable=spec["variable"], value_raw=str(value),
                    unit_raw=str(spec["unit"]), locator=f"xlsx:{sheet}!{get_column_letter(index + 1)}{number}"
                    if sheet != "csv" else f"csv:row:{number}/column:{get_column_letter(index + 1)}",
                    unit_locator=locator_row, quote=text,
                    crop=clean(cell(crop_col)) if crop_col is not None else "missing",
                    location_raw=clean(cell(location_col)) if location_col is not None else "missing",
                    period_raw=str(period), method=f"llm-mapping:{client.model_name()}",
                    qualifiers={"sheet": sheet, "column_mapping": "llm"}))
        return AgentResult(units, observations, rejected, f"llm-mapping:{client.model_name()}")
