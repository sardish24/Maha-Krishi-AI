"""Generate the binary/text test inputs (all SYNTHETIC: invented places and numbers).

Used by tests/conftest.py into a temporary folder; `python tests/fixtures/make_synthetic.py <folder>`
writes the same files for manual inspection. Never write them under data/.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pymupdf
from openpyxl import Workbook

ENGLISH_LINES = ["Synthetic district sheet", "Net area sown in Synthetic Alpha in 2023-24 was 125 ha",
                 "Rainfall in Synthetic Beta in 2023-24 was 640 mm"]
MARATHI_LINES = ["कल्पित जिल्हा पत्रक", "कल्पित अल्फा जिल्ह्यातील पिकाखालील क्षेत्र १२५ हेक्टर आहे",
                 "कल्पित बीटा जिल्ह्यातील पावसाचे प्रमाण ६४० मि.मी. आहे"]


def text_pdf(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=300)
    html = "".join(f'<p style="font-size:18px">{line}</p>' for line in lines)
    page.insert_htmlbox(pymupdf.Rect(30, 30, 570, 270), html)
    return doc.tobytes()


def page_png(lines: list[str], dpi: int = 300) -> bytes:
    """A 'scan': the page rendered to an image (HarfBuzz shaping via PyMuPDF)."""
    with pymupdf.open(stream=text_pdf(lines), filetype="pdf") as doc:
        return doc[0].get_pixmap(dpi=dpi).tobytes("png")


def scanned_pdf(lines: list[str]) -> bytes:
    """Image-only PDF: no text layer at all."""
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=300)
    page.insert_image(page.rect, stream=page_png(lines))
    return doc.tobytes()


def weather_json(lat: float, lon: float, days: int = 3) -> str:
    times = [f"2024-07-{d:02d}" for d in range(1, days + 1)]
    names = ["precipitation_sum", "temperature_2m_max", "temperature_2m_min"]
    return json.dumps({"latitude": lat, "longitude": lon,
                       "daily_units": {"precipitation_sum": "mm", "temperature_2m_max": "°C",
                                       "temperature_2m_min": "°C"},
                       "daily": {"time": times, **{n: [10.0 + i + k for k in range(days)]
                                                   for i, n in enumerate(names)}}})


def workbook(path: Path) -> None:
    book = Workbook()
    sheet = book.active
    sheet.title = "Synthetic"
    for row in [["District", "Year", "Area (ha)"], ["Synthetic Alpha", "2023-24", 125],
                ["Old Alpha", "2022-23", 120], ["Synthetic Beta", "2023-24", 80],
                ["Elsewhere", "2023-24", 5]]:
        sheet.append(row)
    book.save(path)


def build(folder: Path) -> dict[str, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    files = {
        "weather": ("synthetic_weather_alpha.json", weather_json(10.5, 50.5).encode("utf-8")),
        "csv": ("synthetic_area.csv",
                "जिल्हा,वर्ष,क्षेत्र (हेक्टर)\nकल्पित अल्फा,२०२१-२२,१२५\nSynthetic Beta,2021-22,80\n".encode("utf-8-sig")),
        "english_pdf": ("synthetic_english.pdf", text_pdf(ENGLISH_LINES)),
        "marathi_scan_pdf": ("synthetic_marathi_scan.pdf", scanned_pdf(MARATHI_LINES)),
        "marathi_png": ("synthetic_marathi_page.png", page_png(MARATHI_LINES)),
    }
    out = {}
    for key, (name, data) in files.items():
        out[key] = folder / name
        out[key].write_bytes(data)
    out["xlsx"] = folder / "synthetic_area.xlsx"
    workbook(out["xlsx"])
    return out


if __name__ == "__main__":
    for path in build(Path(sys.argv[1])).values():
        print(path)
