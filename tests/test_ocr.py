"""OCR wrapper. Tests that need the Tesseract binary and `mar` data are skipped with the reason."""
import difflib

import pytest

from agri import config
from agri.core.text import compact
from agri.tools.pdf_extractor import core, ocr
from tests.fixtures.make_synthetic import MARATHI_LINES


def _unavailable() -> str | None:
    try:
        ocr.require_languages("mar+eng")
    except Exception as exc:
        return str(exc)
    return None


needs_tesseract = pytest.mark.skipif(_unavailable() is not None, reason=f"OCR: {_unavailable()}")


def test_missing_binary_or_pack_gives_a_clear_message(monkeypatch):
    monkeypatch.setattr(ocr, "available_languages", lambda: frozenset({"eng"}))
    with pytest.raises(ocr.OcrError, match="'mar' not found"):
        ocr.require_languages("mar+eng")


def test_confidence_is_weighted_and_lines_are_rebuilt():
    data = {"text": ["क्षेत्र", "", "x"], "conf": ["90", "-1", "10"], "block_num": [1, 1, 2],
            "par_num": [1, 1, 1], "line_num": [1, 1, 1]}
    text, confidence = ocr._text_and_confidence(data)
    assert text == "क्षेत्र\n\nx" and 70 < confidence < 90


def test_unreadable_page_reports_why(inputs, monkeypatch):
    def fail(*args, **kwargs):
        raise ocr.OcrError("Tesseract is not installed")
    monkeypatch.setattr(ocr, "require_languages", fail)
    page = core.read_pages(inputs["marathi_scan_pdf"].read_bytes())[0]
    assert page["method"] == "unreadable" and "Tesseract is not installed" in page["warnings"][-1]


def test_garbled_text_layer_is_sent_to_ocr(inputs, monkeypatch):
    monkeypatch.setattr(core, "_ocr_image", lambda *args: (MARATHI_LINES[1], 88.0))
    page = core.read_pages(core_text_pdf(), expected_lang="mr")[0]
    assert page["method"] == "tesseract" and page["confidence"] == 88.0 and page["language"] == "mr"


def core_text_pdf() -> bytes:
    from tests.fixtures.make_synthetic import text_pdf
    return text_pdf(MARATHI_LINES)


def test_bad_image_is_a_clean_error():
    with pytest.raises(ValueError, match="Unreadable image"):
        core.read_image(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)


@needs_tesseract
@pytest.mark.parametrize("key", ["marathi_scan_pdf", "marathi_png"])
def test_reads_synthetic_marathi(inputs, key):
    raw = inputs[key].read_bytes()
    page = (core.read_pages(raw) if key.endswith("pdf") else core.read_image(raw))[0]
    assert page["method"] == "tesseract" and page["confidence"] > config.settings()["ocr"]["min_confidence"]
    ratio = difflib.SequenceMatcher(None, compact(" ".join(MARATHI_LINES)), compact(page["text"])).ratio()
    assert ratio > 0.8, page["text"]
