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

from ... import config
from ...core.indic import fix_danda, normalize, text_layer_quality
from ...core.language import detect


def _clean(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text or "")
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def _ocr_settings() -> dict:
    return config.settings()["ocr"]


def _default_languages(languages: str | None) -> str:
    return languages or config.state_profile()["language"]["ocr_languages"]


def _ocr_image(image, languages: str, psm: int | None, source_dpi: float | None) -> tuple[str, float | None]:
    """Preprocess, fix orientation, recognise; optionally retry Hindi pages with the Hindi pack."""
    from PIL import Image

    from . import ocr, preprocess

    settings = _ocr_settings()
    psm = psm if psm is not None else settings["psm"]["prose"]
    prepared = Image.fromarray(preprocess.preprocess(image, settings["preprocess"], source_dpi))
    ocr.require_languages(languages)                     # fail early with a clear message
    turn = ocr.rotation(prepared)
    if turn:
        prepared = prepared.rotate(-turn, expand=True, fillcolor=255)
    text, confidence = ocr.recognize(prepared, languages, psm)
    fallback = config.state_profile()["language"].get("ocr_fallback_languages")
    if (settings["hindi_fallback"] and fallback and detect(text)["lang"] == "hi"
            and set(fallback.split("+")) <= ocr.available_languages()):
        other, other_confidence = ocr.recognize(prepared, fallback, psm)
        if (other_confidence or 0) > (confidence or 0):
            text, confidence = other, other_confidence
    if psm != settings["psm"]["table"]:                  # in tables '|' is a column rule, not a danda
        text = fix_danda(text)
    return _clean(normalize(text)), confidence


MAX_RENDER_PIXELS = 89_000_000     # about A1 at 300 dpi; Pillow warns above this size


def _render(doc, page_number: int):
    """Render one PDF page -> (PIL image, dpi used): the configured DPI, lower for oversized pages."""
    from PIL import Image

    page = doc[page_number - 1]
    dpi = _ocr_settings()["dpi"]
    pixels = page.rect.width * page.rect.height * (dpi / 72) ** 2
    if pixels > MAX_RENDER_PIXELS:
        dpi = max(1, int(dpi * (MAX_RENDER_PIXELS / pixels) ** 0.5))
    pix = page.get_pixmap(dpi=dpi)
    return Image.open(io.BytesIO(pix.tobytes("png"))), dpi


def read_pages(pdf_bytes: bytes, *, pages: set[int] | None = None, ocr: str = "auto",
               languages: str | None = None, psm: int | None = None, expected_lang: str | None = None) -> list[dict]:
    """Return [{'page', 'locator', 'text', 'method', 'warnings', 'confidence', 'language'}] per physical page.

    ocr='auto' runs OCR when the text layer is empty or looks garbled (legacy fonts).
    """
    if not pdf_bytes.startswith(b"%PDF-"):
        raise ValueError("Input is not a PDF (missing %PDF- signature)")
    import pymupdf
    from pypdf import PdfReader

    languages = _default_languages(languages)
    min_quality = _ocr_settings()["text_layer_min_quality"]
    reader = PdfReader(io.BytesIO(pdf_bytes))
    if reader.is_encrypted and not reader.decrypt(""):
        raise ValueError("Password-protected PDF is not supported")
    result = []
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        for number, page in enumerate(reader.pages, 1):
            if pages is not None and number not in pages:
                continue
            warnings, text, method, confidence = [], "", "pypdf", None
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
            garbled = len(text) >= 20 and text_layer_quality(text, expected_lang) < min_quality
            if garbled:
                warnings.append("text layer looks garbled")
            if ocr == "always" or (ocr == "auto" and (len(text) < 20 or garbled)):
                try:
                    image, dpi = _render(doc, number)
                    text, confidence = _ocr_image(image, languages, psm, dpi)
                    method = "tesseract"
                except Exception as exc:
                    warnings.append(f"OCR unavailable: {exc}")
            result.append(_page(number, text, method, warnings, confidence))
    return result


def _page(number: int, text: str, method: str, warnings: list, confidence: float | None) -> dict:
    return {"page": number, "locator": f"page:{number}", "text": text, "method": method if text else "unreadable",
            "warnings": warnings, "confidence": confidence, "language": detect(text)["lang"]}


def read_image(image_bytes: bytes, *, languages: str | None = None, psm: int | None = None) -> list[dict]:
    """OCR a PNG/JPEG/TIFF scan; every frame of a multi-page TIFF is one page."""
    from PIL import Image, ImageOps, ImageSequence, UnidentifiedImageError

    languages = _default_languages(languages)
    result = []
    try:
        with Image.open(io.BytesIO(image_bytes)) as image:
            for number, frame in enumerate(ImageSequence.Iterator(image), 1):
                warnings, text, confidence = [], "", None
                dpi = frame.info.get("dpi")
                try:
                    upright = ImageOps.exif_transpose(frame.copy())
                    text, confidence = _ocr_image(upright, languages, psm, float(dpi[0]) if dpi else None)
                except Exception as exc:
                    warnings.append(f"OCR unavailable: {exc}")
                result.append(_page(number, text, "tesseract", warnings, confidence))
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError) as exc:
        raise ValueError(f"Unreadable image: {exc}") from exc
    return result


def ocr_page(pdf_bytes: bytes, page_number: int, languages: str | None = None) -> str:
    """Render one page and OCR it (needs Tesseract + language data)."""
    import pymupdf

    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        image, _ = _render(doc, page_number)
        return _ocr_image(image, _default_languages(languages), None, _ocr_settings()["dpi"])[0]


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
