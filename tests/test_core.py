"""Units, periods, number parsing and the validation/grounding rules."""
import pytest

from agri.core.observation import Observation, ValidationError, validate
from agri.core.periods import parse_period
from agri.core.text import compact, parse_number
from agri.core.units import UnitError, normalise_unit, to_canonical


@pytest.mark.parametrize("raw,start,end,granularity", [
    ("2020-21 Kharif", "2020-07-01", "2020-10-31", "season"),
    ("2023-24 Rabi", "2023-11-01", "2024-03-31", "season"),
    ("2018-19", "2018-07-01", "2019-06-30", "agricultural_year"),
    ("2024-07-01", "2024-07-01", "2024-07-01", "day"),
    ("2024-07", "2024-07-01", "2024-07-31", "month"),
    ("2019", "2019-01-01", "2019-12-31", "year"),
    ("2005-04-01/2019-03-31", "2005-04-01", "2019-03-31", "range"),
])
def test_periods(raw, start, end, granularity):
    period = parse_period(raw)
    assert (period.start, period.end, period.granularity) == (start, end, granularity)


def test_fiscal_year_and_missing():
    assert parse_period("2018-19", "fiscal").start == "2018-04-01"
    assert parse_period("missing").start is None
    with pytest.raises(ValueError):
        parse_period("sometime in 2019")


def test_units_convert_and_refuse_wrong_dimension():
    assert to_canonical(6736.0, '"00" ha', "area") == (673600.0, "ha")
    assert to_canonical(3.2, "t/ha", "yield") == (3200.0, "kg/ha")
    assert normalise_unit("'00 Ha.") == "100 ha"
    with pytest.raises(UnitError):
        to_canonical(10, "kg", "area")


def test_numbers_indian_grouping_and_gujarati_digits():
    assert parse_number("1,23,456.5") == 123456.5
    assert parse_number("૧૨૩") == 123.0
    assert parse_number("--") is None
    with pytest.raises(ValueError):
        parse_number("12 kg")
    assert compact("Ahm edabad") == compact("AHMEDABAD")


def _obs(**kw):
    base = dict(source_id="GJ06", variable="kernel_yield", value_raw="1183", unit_raw="kg/ha",
                locator="page:3", quote="kernel yield of 1183 kg/ha", crop="Groundnut")
    base.update(kw)
    return Observation(**base)


def test_validation_accepts_grounded_value():
    obs = validate(_obs(), "the kernel yield of 1183 kg/ha was recorded")
    assert obs.value == 1183.0 and obs.unit == "kg/ha"


@pytest.mark.parametrize("kw,unit_text,message", [
    ({"value_raw": "1200"}, None, "does not appear"),                        # number not in quote
    ({}, "a page that says something else", "Quote does not appear"),       # quote not on the page
    ({"variable": "kernel_yield", "unit_raw": "%"}, None, "incompatible"),  # wrong unit dimension
    ({"variable": "not_a_variable"}, None, "Unknown variable"),
    ({"value_raw": "99999", "quote": "kernel yield 99999 kg/ha"}, None, "plausible range"),
])
def test_validation_rejects(kw, unit_text, message):
    with pytest.raises(ValidationError, match=message):
        validate(_obs(**kw), unit_text)
