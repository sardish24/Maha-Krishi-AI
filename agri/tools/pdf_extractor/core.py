"""PDF reading: per-page text with a pypdf -> PyMuPDF -> Tesseract OCR fallback,
plus word-position rows for table parsing.

Adapted from the TA reference project (tools/pdf_extractor/core.py): same
fallback chain, extended to keep every physical page separately (for
page-level provenance) and to expose word coordinates.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass


def _clean(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text or "")
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def read_pages(pdf_bytes: bytes, *, pages: set[int] | None = None, ocr: str = "auto",
               languages: str = "guj+eng") -> list[dict]:
    """Return [{'page', 'locator', 'text', 'method', 'warnings'}] for each physical page."""
    if not pdf_bytes.startswith(b"%PDF-"):
        raise ValueError("Input is not a PDF (missing %PDF- signature)")
    import pymupdf
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_bytes))
    if reader.is_encrypted and not reader.decrypt(""):
        raise ValueError("Password-protected PDF is not supported")
    result = []
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        for number, page in enumerate(reader.pages, 1):
            if pages is not None and number not in pages:
                continue
            warnings, text, method = [], "", "pypdf"
            if ocr != "always":
                try:
                    text = _clean(page.extract_text() or "")
                except Exception as exc:  # malformed content streams happen in government PDFs
                    warnings.append(f"pypdf failed: {exc}")
                if len(text) < 20:
                    try:
                        text, method = _clean(doc[number - 1].get_text()), "pymupdf"
                    except Exception as exc:
                        warnings.append(f"pymupdf failed: {exc}")
            if ocr == "always" or (ocr == "auto" and len(text) < 20):
                try:
                    text, method = ocr_page(pdf_bytes, number, languages), "tesseract"
                except Exception as exc:
                    warnings.append(f"OCR unavailable: {exc}")
            result.append({"page": number, "locator": f"page:{number}", "text": text,
                           "method": method if text else "unreadable", "warnings": warnings})
    return result


def ocr_page(pdf_bytes: bytes, page_number: int, languages: str = "guj+eng") -> str:
    """Render one page at 300 dpi and OCR it (needs Tesseract + language data)."""
    import pymupdf
    import pytesseract
    from PIL import Image

    available = set(pytesseract.get_languages(config=""))
    missing = set(languages.split("+")) - available
    if missing:
        raise RuntimeError(f"Missing Tesseract language data: {sorted(missing)}")
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        pix = doc[page_number - 1].get_pixmap(dpi=300)
    with Image.open(io.BytesIO(pix.tobytes("png"))) as image:
        return _clean(pytesseract.image_to_string(image, lang=languages))


@dataclass
class Word:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str

    @property
    def yc(self) -> float:
        return (self.y0 + self.y1) / 2


def page_rows(pdf_bytes: bytes, page_number: int, tolerance: float = 3.0) -> list[list[Word]]:
    """Group the words of a page into visual rows (top to bottom, left to right)."""
    import pymupdf

    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        words = [Word(*w[:5]) for w in doc[page_number - 1].get_text("words")]
    words.sort(key=lambda w: (w.yc, w.x0))
    rows, current, anchor = [], [], None
    for word in words:
        if anchor is not None and abs(word.yc - anchor) > tolerance:
            rows.append(sorted(current, key=lambda w: w.x0))
            current, anchor = [], None
        current.append(word)
        anchor = word.yc if anchor is None else anchor
    if current:
        rows.append(sorted(current, key=lambda w: w.x0))
    return rows


def row_text(row: list[Word]) -> str:
    return " ".join(word.text for word in row)
