"""Tool test for docs/challenge.md: pypdf vs PyMuPDF on our own agricultural PDFs.

For district tables (GJ10 table 8, GJ09 IMD report) we measure, per tool:
  * district names recovered intact on one line (of the 33 LGD districts),
  * numeric tokens extracted, and run time.
Run: python scripts/compare_pdf_tools.py  -> eval/results/pdf_tool_comparison.csv
"""
from __future__ import annotations

import csv
import io
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pymupdf  # noqa: E402
from pypdf import PdfReader  # noqa: E402

from agri.core.text import compact, number_tokens  # noqa: E402
from agri.tools.pdf_extractor.core import page_rows, row_text  # noqa: E402

TESTS = [("GJ10 table 8 (district micro irrigation)", "data/raw/GJ10/district_profile_gujarat_2019.pdf", [44, 45]),
         ("GJ10 table 6 (land use, split over 2 pages)", "data/raw/GJ10/district_profile_gujarat_2019.pdf", [38, 39, 40, 41]),
         ("GJ09 IMD district rainfall", "data/raw/GJ09/imd_daily_rainfall_2026-10-22.pdf", [1, 2])]


def districts() -> list[str]:
    data = json.loads((ROOT / "data/reference/lgd_gujarat_districts.json").read_text(encoding="utf-8"))
    names = {d["districtNameEnglish"] for d in data} | {"Arvalli", "Aravalli", "Banaskantha", "Panchmahal",
                                                        "Mahesana", "Mehsana", "Kutch", "Dangs", "Chhota Udepur"}
    return sorted(names)


def lines_for(tool: str, raw: bytes, pages: list[int]) -> list[str]:
    if tool == "pypdf (layout mode)":
        reader = PdfReader(io.BytesIO(raw))
        return [l for p in pages for l in (reader.pages[p - 1].extract_text(extraction_mode="layout") or "").splitlines()]
    if tool == "pypdf (plain)":
        reader = PdfReader(io.BytesIO(raw))
        return [l for p in pages for l in (reader.pages[p - 1].extract_text() or "").splitlines()]
    if tool == "PyMuPDF (plain text)":
        with pymupdf.open(stream=raw, filetype="pdf") as doc:
            return [l for p in pages for l in doc[p - 1].get_text().splitlines()]
    return [row_text(r) for p in pages for r in page_rows(raw, p)]   # PyMuPDF word positions -> rows


def main():
    names = districts()
    rows = []
    for label, path, pages in TESTS:
        raw = (ROOT / path).read_bytes()
        for tool in ("pypdf (plain)", "pypdf (layout mode)", "PyMuPDF (plain text)", "PyMuPDF words -> rows (ours)"):
            started = time.perf_counter()
            lines = lines_for(tool, raw, pages)
            seconds = time.perf_counter() - started
            keys = [" " + " ".join(compact(w) for w in line.split()) + " " for line in lines]
            found = {n for n in names if any(f" {compact(n)} " in k or f" {' '.join(compact(w) for w in n.split())} " in k for k in keys)}
            numbers_with_name = sum(1 for line in lines if any(compact(n) in compact(line) for n in names)
                                    and len(number_tokens(line)) >= 2)
            rows.append({"test": label, "tool": tool, "district_names_intact": len(found),
                         "lines_with_name_and_values": numbers_with_name,
                         "numeric_tokens": sum(len(number_tokens(l)) for l in lines), "seconds": round(seconds, 3)})
            print(f"{label[:40]:40} {tool:30} names={len(found):2} name+values lines={numbers_with_name:2} "
                  f"{seconds:.2f}s")
    out = ROOT / "eval" / "results" / "pdf_tool_comparison.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"-> {out}")


if __name__ == "__main__":
    main()
