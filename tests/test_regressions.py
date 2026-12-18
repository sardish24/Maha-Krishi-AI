"""Regression tests for problems the reference project found, re-expressed with synthetic inputs.

Corpus-dependent reference tests (real weather replay, IMD parser, district-table profile, sample
queries) need Maharashtra data: TODO(data), see docs/decisions.md.
"""
import pytest

from agri.core.observation import Observation, ValidationError, validate
from agri.storage import db
from eval.scoring import match


def test_unidentified_facts_never_merged_across_files():
    """Two documents with missing location must not be collapsed into one by the duplicate check."""
    first = validate(Observation("SY03", "yield", "10", "kg/ha", "a", "yield 10 kg/ha"), None)
    second = validate(Observation("SY03", "yield", "10", "kg/ha", "a", "yield 10 kg/ha"), None)
    assert db.fact_key(first, "doc-1") != db.fact_key(second, "doc-2")
    assert db.fact_key(first, "doc-1") == db.fact_key(second, "doc-1")


def test_field_match_rule():
    resolve = lambda name: {"alpha": "D9001"}.get((name or "").lower(), name)  # noqa: E731
    ref = {"crop": "missing", "variety": "missing", "location": "Alpha", "period": "2024-25",
           "variable": "net_area_sown", "value": "5187.43", "unit": "'00 Ha."}
    assert match([ref], [dict(ref, value="518743", unit="ha")], resolve)["tp"] == 1   # same value, converted unit
    assert match([ref], [dict(ref, unit="ha")], resolve)["tp"] == 0                   # right number, wrong unit
    assert match([ref], [dict(ref, value="5200")], resolve)["tp"] == 1                # within 1 % for decimals
    assert match([ref], [dict(ref, period="2023-24")], resolve)["tp"] == 0
    assert match([ref], [ref, ref], resolve) == {"tp": 1, "fp": 1, "fn": 0, "pairs": [(0, 0)]}  # one-to-one


def test_model_proposals_need_written_units_and_known_crops():
    """Guessed units and free text stored as a crop (found on the reference's Gujarati article)."""
    document = "2012-13 1541 2944 ... तांदळाचे उत्पादन 1238.2 टन"
    guessed_unit = Observation("SY04", "production", "1541", "t", "x", "2012-13 1541 2944")
    with pytest.raises(ValidationError, match="not written"):
        validate(guessed_unit, None, document)
    proverb = Observation("SY04", "production", "1238.2", "टन", "x", "उत्पादन 1238.2 टन", crop="शेत तसे पीक")
    with pytest.raises(ValidationError, match="crop vocabulary"):
        validate(proverb, None, document)
    rice = validate(Observation("SY04", "production", "1238.2", "टन", "x", "उत्पादन 1238.2 टन", crop="Rice"),
                    None, document)
    assert (rice.crop, rice.value, rice.unit) == ("Rice", 1238.2, "t")
    # parser output (no document_text) is not affected
    assert validate(Observation("SY03", "area", "5", "ha", "x", "Total Kharif Cereals 5",
                                crop="Total Kharif Cereals"), None)


def test_value_unit_split():
    from agri.tools.llm_extractor.core import split_value_unit
    assert split_value_unit({"value": "62.30 lakh metric tons", "unit": ""}) == {"value": "62.30", "unit": "lakh metric tons"}
    assert split_value_unit({"value": "12.5", "unit": "t"}) == {"value": "12.5", "unit": "t"}
    assert split_value_unit({"value": "1,780 mm", "unit": "mm"})["value"] == "1,780"


def test_answer_numbers_must_come_from_tool_results():
    """A number in the answer must be in a tool result (rounded, in lakh, or a difference/percentage)."""
    from agri.agents.query_agent import ungrounded_numbers

    evidence = ['{"rows": [["2020-21", 4378847.0], ["2023-24", 3903107.2]]}']
    good = "Wheat fell from 4,378,847 t to 3,903,107 t (43.79 to 39.03 lakh t), down 475,740 t or 10.9% (SY03, 2020-21 to 2023-24)."
    assert ungrounded_numbers(good, evidence) == []
    assert ungrounded_numbers("Alpha: 12,000 t", evidence) == ["12,000"]
    assert ungrounded_numbers("Synthetic North 113,898.53 t", ["[1138985.305167]"]) == ["113,898.53"]
