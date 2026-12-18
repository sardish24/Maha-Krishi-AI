"""OCR wrapper, preprocessing and PDF reading, with a fake Tesseract (no binary needed)."""
import io
import types

import numpy as np
import pymupdf
import pytest
from PIL import Image

from agri import config
from agri.tools.pdf_extractor import core, ocr, preprocess
from tests.fixtures.make_synthetic import ENGLISH_LINES, text_pdf

DATA = {"text": ["area", "12"], "conf": ["80", "60"], "block_num": [1, 1], "par_num": [1, 1], "line_num": [1, 2]}


class TesseractError(Exception):
    pass


class NotFound(Exception):
    pass


def fake(**overrides):
    module = types.SimpleNamespace(
        pytesseract=types.SimpleNamespace(tesseract_cmd="tesseract"), TesseractError=TesseractError,
        TesseractNotFoundError=NotFound, Output=types.SimpleNamespace(DICT="dict"), calls=[],
        get_languages=lambda config="": ["mar", "eng", "osd"],
        image_to_data=lambda image, **kw: (module.calls.append(kw), DATA)[1],
        image_to_osd=lambda image, **kw: {"rotate": 90, "orientation_conf": 5})
    for key, value in overrides.items():
        setattr(module, key, value)
    return module


@pytest.fixture
def tess(monkeypatch):
    def install(**overrides):
        module = fake(**overrides)
        monkeypatch.setattr(ocr, "_pytesseract", lambda: module)
        ocr._languages.cache_clear()
        return module
    yield install
    ocr._languages.cache_clear()


def raiser(exc):
    def run(*args, **kwargs):
        raise exc
    return run


def test_tessdata_dir_and_config_string(monkeypatch):
    monkeypatch.setenv("TESSDATA_PREFIX", "C:/x y/tessdata")
    assert ocr.tessdata_dir() == "C:/x y/tessdata"
    assert ocr._config(6) == "--tessdata-dir 'C:/x y/tessdata' --psm 6"
    monkeypatch.setitem(config.settings()["ocr"], "tessdata_dir", "D:/t")
    assert ocr._config() == "--tessdata-dir D:/t"


def test_tesseract_cmd_comes_from_environment(monkeypatch):
    import pytesseract
    monkeypatch.setattr(pytesseract.pytesseract, "tesseract_cmd", "tesseract")
    monkeypatch.setenv("TESSERACT_CMD", "C:/nowhere/tesseract.exe")
    assert ocr._pytesseract().pytesseract.tesseract_cmd == "C:/nowhere/tesseract.exe"


def test_recognize_passes_language_psm_and_timeout(tess):
    module = tess()
    assert ocr.recognize("img", "mar+eng", 6) == ("area\n12", 73.3)
    assert module.calls[0]["lang"] == "mar+eng" and module.calls[0]["timeout"] == 120 and "--psm 6" in module.calls[0]["config"]


@pytest.mark.parametrize("error,message", [(TesseractError("boom"), "Tesseract failed"), (RuntimeError("slow"), "timed out")])
def test_recognize_errors(tess, error, message):
    tess(image_to_data=raiser(error))
    with pytest.raises(ocr.OcrError, match=message):
        ocr.recognize("img", "eng")


def test_missing_binary_message(tess):
    tess(get_languages=raiser(NotFound()))
    with pytest.raises(ocr.OcrError, match="not installed"):
        ocr.available_languages()


def test_rotation(tess):
    tess()
    assert ocr.rotation("img") == 90
    tess(image_to_osd=lambda image, **kw: {"rotate": 180, "orientation_conf": 1})
    assert ocr.rotation("img") == 0
    tess(image_to_osd=raiser(TesseractError("few characters")))
    assert ocr.rotation("img") == 0
    tess(get_languages=lambda config="": ["eng"])
    assert ocr.rotation("img") == 0


def test_empty_recognition_has_no_confidence():
    assert ocr._text_and_confidence({"text": [" "], "conf": [-1]}) == ("", None)


def test_ocr_image_rotates_and_repairs_danda_except_in_tables(tess, monkeypatch):
    tess()
    sizes = []
    monkeypatch.setattr(ocr, "recognize", lambda image, languages, psm=None: (sizes.append(image.size), ("आहे |", 90.0))[1])
    page = np.full((100, 200), 255, np.uint8)
    assert core._ocr_image(page, "mar", 3, 300)[0] == "आहे।"
    assert core._ocr_image(page, "mar", 6, 300)[0] == "आहे |"
    assert sizes[0] == (100, 200)          # OSD said 90 degrees


@pytest.mark.parametrize("second,expected", [(95.0, "हिंदी"), (10.0, "है और में का की के को से")])
def test_hindi_fallback_keeps_the_more_confident_result(tess, monkeypatch, second, expected):
    tess(get_languages=lambda config="": ["mar", "eng", "hin"])
    monkeypatch.setitem(config.settings()["ocr"], "hindi_fallback", True)
    answers = {"mar": ("है और में का की के को से", 50.0), "hin+eng": ("हिंदी", second)}
    monkeypatch.setattr(ocr, "recognize", lambda image, languages, psm=None: answers[languages])
    assert core._ocr_image(np.full((10, 10), 255, np.uint8), "mar", 3, 300)[0] == expected


def png(frames=1, **options):
    buffer = io.BytesIO()
    images = [Image.new("L", (60, 40), 255) for _ in range(frames)]
    images[0].save(buffer, save_all=frames > 1, append_images=images[1:], **options)
    return buffer.getvalue()


def test_read_image_pages_dpi_and_failures(monkeypatch):
    seen = []
    monkeypatch.setattr(core, "_ocr_image", lambda image, langs, psm, dpi: (seen.append((langs, dpi)), ("text", 70.0))[1])
    pages = core.read_image(png(3, format="TIFF", dpi=(150, 150)))
    assert [p["locator"] for p in pages] == ["page:1", "page:2", "page:3"] and seen[0] == ("mar+eng", 150.0)
    monkeypatch.setattr(core, "_ocr_image", raiser(RuntimeError("no engine")))
    page = core.read_image(png(format="PNG"))[0]
    assert page["method"] == "unreadable" and page["warnings"] == ["OCR unavailable: no engine"]


def test_read_pages_modes_and_page_selection(monkeypatch):
    raw = text_pdf(ENGLISH_LINES)
    monkeypatch.setattr(core, "_ocr_image", lambda *a: ("from ocr", 50.0))
    assert core.read_pages(raw)[0]["method"] == "pypdf"
    assert core.read_pages(raw, ocr="always")[0]["method"] == "tesseract"
    assert core.read_pages(raw, pages={2}) == []
    blank = pymupdf.open()
    blank.new_page()
    empty = blank.tobytes()
    assert core.read_pages(empty, ocr="never")[0]["method"] == "unreadable"
    assert core.read_pages(empty)[0]["text"] == "from ocr"
    assert core.ocr_page(empty, 1) == "from ocr"


def encrypted(method, user_password) -> bytes:
    doc = pymupdf.open()
    doc.new_page()
    return doc.tobytes(encryption=method, user_pw=user_password, owner_pw="owner")


def test_read_pages_rejects_non_pdf_and_passwords():
    with pytest.raises(ValueError, match="not a PDF"):
        core.read_pages(b"hello")
    with pytest.raises(ValueError, match="Password"):
        core.read_pages(encrypted(pymupdf.PDF_ENCRYPT_RC4_128, "secret"))


def test_aes_encrypted_pdf_fails_without_cryptography():
    """Known: ledger candidate. `cryptography` is not a dependency, so even an empty user password fails."""
    pytest.importorskip("pypdf")
    try:
        import cryptography  # noqa: F401
        pytest.skip("cryptography installed")
    except ImportError:
        pass
    from pypdf.errors import DependencyError
    with pytest.raises(DependencyError):
        core.read_pages(encrypted(pymupdf.PDF_ENCRYPT_AES_256, ""))


def test_page_rows_groups_words_top_to_bottom():
    doc = pymupdf.open()
    page = doc.new_page()
    for x, y, word in [(200, 100, "b"), (100, 101, "a"), (100, 130, "c")]:
        page.insert_text((x, y), word)
    rows = core.page_rows(doc.tobytes(), 1)
    assert [core.row_text(r) for r in rows] == ["a b", "c"] and rows[0][0].yc == pytest.approx(97, abs=5)
    assert core.page_rows(pymupdf_blank(), 1) == []


def pymupdf_blank() -> bytes:
    doc = pymupdf.open()
    doc.new_page()
    return doc.tobytes()


def test_to_gray_inputs():
    clear = Image.new("RGBA", (2, 2), (0, 0, 0, 0))
    assert preprocess.to_gray(clear).tolist() == [[255, 255], [255, 255]]
    assert preprocess.to_gray(np.zeros((2, 2, 3), np.uint8)).shape == (2, 2)
    assert preprocess.to_gray(np.ones((2, 2), np.float64)).dtype == np.uint8


def test_scale_factor_limits():
    big = np.zeros((8000, 8000), np.uint8)
    assert preprocess.scale_factor(big, 300) == pytest.approx((40_000_000 / 64_000_000) ** 0.5)
    assert preprocess.scale_factor(np.full((100, 100), 255, np.uint8)) == 1.0      # no components to measure
    small_text = np.full((300, 300), 255, np.uint8)
    for left in range(10, 250, 40):
        small_text[20:30, left:left + 8] = 0
    assert preprocess.scale_factor(small_text) == pytest.approx(3.0)


def test_binarisers_and_closing():
    page = np.tile(np.linspace(100, 250, 100).astype(np.uint8), (60, 1))
    page[20:23, 10:90] = 20
    for out in (preprocess.sauvola(page), preprocess.otsu(page)):
        assert set(np.unique(out)) <= {0, 255}
    broken = np.full((10, 20), 255, np.uint8)
    broken[5, 2:9], broken[5, 10:18] = 0, 0
    closed = preprocess.close_horizontal(broken)
    assert closed[5, 9] == 0 and np.all(closed[broken == 0] == 0)
    assert preprocess.preprocess(page, "none") is not None
    with pytest.raises(ValueError, match="denoise"):
        preprocess.denoise(page, "x")
    assert preprocess.estimate_skew(np.full((50, 50), 255, np.uint8)) == 0.0
