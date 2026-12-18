"""Devanagari normalisation, language ID, text-layer quality, units/seasons and image preprocessing."""
import numpy as np
import pytest

from agri.core import language
from agri.core.indic import fix_danda, normalize, text_layer_quality
from agri.core.periods import parse_period
from agri.core.text import clean, parse_number
from agri.core.units import to_canonical
from agri.tools.fetcher.core import media_type_of
from agri.tools.pdf_extractor import preprocess


def test_zero_width_characters():
    assert normalize("क्\u200dष") == "क्\u200dष"          # joiner inside Devanagari is kept
    assert normalize("र\u200cय") == "र\u200cय"
    assert normalize("a\u200db\u200b\ufeff") == "ab"


def test_normalisation_is_idempotent_and_never_drops_devanagari():
    text = "महाराष्ट्रातील शेतकऱ्यांसाठी ऊस व ज्वारी। ळ क़ ँ"
    once = normalize(text)
    assert normalize(once) == once
    assert [c for c in once if "\u0900" <= c <= "\u097f"] == [c for c in once if c in text and "\u0900" <= c <= "\u097f"]
    assert clean(once).replace(" ", "") == once.replace(" ", "")


def test_digits_switch():
    assert normalize("१२५", digits="ascii") == "125"
    assert normalize("125", digits="devanagari") == "१२५"
    assert parse_number("१,२३,४५६.५") == 123456.5
    with pytest.raises(ValueError):
        normalize("1", digits="roman")


def test_danda_repair():
    assert fix_danda("वाढले आहे| पुढे") == "वाढले आहे। पुढे"
    assert fix_danda("समाप्त।।") == "समाप्त॥"
    assert fix_danda("area | 5") == "area | 5"


@pytest.mark.parametrize("text,lang", [
    ("महाराष्ट्रातील शेतकऱ्यांसाठी पावसाचे प्रमाण वाढले आहे", "mr"),
    ("जिल्ह्यातील कापूस पिकाखालील क्षेत्र", "mr"),
    ("इस वर्ष गेहूं का उत्पादन बहुत अच्छा रहा है", "hi"),
    ("The area under rice increased this year", "en"),
    ("Rice उत्पादन आणि क्षेत्र in the district वाढले आहे", "mixed"),
    ("टन", "unknown"),
])
def test_language_identification(text, lang):
    assert language.detect(text)["lang"] == lang


def test_text_layer_quality():
    assert text_layer_quality("महाराष्ट्रातील पिकाखालील क्षेत्र १२५ हेक्टर आहे", "mr") == 1.0
    assert text_layer_quality("Net area sown was 125 ha (PM-किसान)", "en") == 1.0
    assert text_layer_quality("महाराęŐातील प ə काखालील Zेŕ १२५ हेüटर आहे", "mr") < 0.75   # broken font map
    assert text_layer_quality("egkjk\"Vªkrhy {ks= gsDVj vkgs \ufffd", "mr") < 0.75            # legacy font
    assert text_layer_quality("", "mr") == 0.0


def test_marathi_units_and_seasons():
    assert to_canonical(2, "हेक्टर", "net_area_sown") == (2.0, "ha")
    assert parse_period("2023-24 खरीप").start == "2023-07-01"
    assert parse_period("2023-24 रब्बी").end == "2024-03-31"


def test_image_media_types():
    assert media_type_of("a.png", b"\x89PNG\r\n\x1a\n....") == "image"
    assert media_type_of("a.jpg", b"\xff\xd8\xff\xe0") == "image"
    assert media_type_of("a.tif", b"II*\x00....") == "image"


def _lines(angle=0.0):
    """Synthetic page: thick horizontal 'headline bars' with short stems, optionally rotated."""
    page = np.full((400, 600), 255, np.uint8)
    for top in range(60, 340, 60):
        page[top:top + 4, 80:520] = 0
        for left in range(90, 510, 40):
            page[top:top + 22, left:left + 4] = 0
    return page if angle == 0 else preprocess._rotate(page, angle, 255)


@pytest.mark.parametrize("angle", [-5.0, 3.0])
def test_deskew_recovers_the_angle(angle):
    assert preprocess.estimate_skew(_lines(angle)) == pytest.approx(-angle, abs=0.5)


@pytest.mark.parametrize("preset", ["light", "scan"])
def test_headline_bar_survives_preprocessing(preset):
    out = preprocess.preprocess(_lines(), preset, source_dpi=300)
    assert set(np.unique(out)) <= {0, 255}
    longest = max(np.count_nonzero(row == 0) for row in out)
    assert longest >= 430


def test_preprocessing_handles_blank_and_tiny_images():
    assert preprocess.preprocess(np.full((50, 50), 255, np.uint8)).shape == (50, 50)
    assert preprocess.preprocess(np.zeros((1, 1), np.uint8)).shape == (1, 1)
    with pytest.raises(ValueError):
        preprocess.preprocess(_lines(), "nonsense")


def test_scale_factor_is_capped():
    page = _lines()
    assert preprocess.scale_factor(page, 150) == 2.0
    assert preprocess.scale_factor(page, 72) == preprocess.MAX_UPSCALE
    assert preprocess.scale_factor(page, 300) == 1.0
