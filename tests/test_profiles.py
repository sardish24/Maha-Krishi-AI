"""Source profiles on the real corpus files: counts and values checked against the documents."""
import json

from agri.profiles import (gj01_dag_apy, gj06_jau_varieties, gj07_nau_varieties, gj09_imd_rainfall,
                           gj10_district_profile, gj13_open_meteo)
from agri.tools.fetcher.core import media_type_of
from tests.conftest import CORPUS, weather_file


def _doc(path):
    raw = path.read_bytes()
    return {"raw": raw, "media_type": media_type_of(path.name, raw), "uri": ""}


def _find(observations, **kw):
    return [o for o in observations if all(getattr(o, k) == v for k, v in kw.items())]


def test_gj01_reads_state_and_district_blocks():
    doc = _doc(CORPUS["GJ01"])
    assert gj01_dag_apy.matches(doc)
    _, obs, rejected = gj01_dag_apy.extract(doc)
    assert len(obs) == 21420  # 630 state (SUMMARY) + 20790 district (Final) values
    # SUMMARY!B7: Irrigated Rice, 2020-21, area in '00 ha (cell value 6735.96)
    rice = _find(obs, locator="xlsx:SUMMARY!B7")[0]
    assert (rice.crop, rice.location_raw, rice.period_raw, rice.unit_raw) == ("Irrigated Rice", "Gujarat", "2020-21 Kharif", "100 ha")
    assert abs(float(rice.value_raw) - 6735.96) < 0.01
    # district block: Mehsana, irrigated rice area 2020-21
    assert any(o.location_raw == "Mehsana" and o.crop == "Rice Irrigated" for o in obs)
    assert all("bales" in r["reason"] for r in rejected)


def test_gj06_groundnut_yields():
    _, obs, rejected = gj06_jau_varieties.extract(_doc(CORPUS["GJ06"]))
    assert len(obs) == 15
    kernel = _find(obs, variety="GJG-9", variable="kernel_yield")[0]
    assert kernel.value_raw == "1183" and kernel.page == 3
    assert len(rejected) == 2  # national-zone recommendations, not Gujarat


def test_gj07_curated_entries():
    _, obs, _ = gj07_nau_varieties.extract(_doc(CORPUS["GJ07"]))
    assert {o.crop for o in obs} == {"Okra", "Niger", "Little millet", "Finger millet"}


def test_gj09_assigns_values_to_the_right_district():
    _, obs, rejected = gj09_imd_rainfall.extract(_doc(CORPUS["GJ09"]))
    normal = {o.location_raw: o.value_raw for o in obs if o.variable == "rainfall_normal"}
    assert normal["SURAT"] == "1.7" and normal["DAMAN"] == "2.3" and normal["MEHSANA"] == "0.1"
    assert normal["NARMADA"] == "0.8" and normal["DADARA & NAGAR HAVELI"] == "0"
    assert any("subdivision" in r["reason"] for r in rejected)
    assert {o.period_raw for o in obs} == {"2026-10-22"}


def test_gj10_tables_and_state_totals():
    _, obs, _ = gj10_district_profile.extract(_doc(CORPUS["GJ10"]))
    total = _find(obs, location_raw="Gujarat", variable="micro_irrigation_area", period_raw="2018-19")[0]
    assert total.value_raw == "142201"
    ahmedabad = _find(obs, location_raw="Ahmedabad", variable="net_area_sown")[0]
    assert ahmedabad.value_raw == "4623" and ahmedabad.unit_raw == "100 ha" and ahmedabad.page == 39
    assert len({o.location_raw for o in obs if o.variable == "rainfall"}) >= 33


def test_gj13_open_meteo_daily_values():
    path = weather_file()
    doc = _doc(path)
    payload = json.loads(doc["raw"])
    _, obs, _ = gj13_open_meteo.extract(doc, location_name="Rajkot")
    assert len(obs) == len(payload["daily"]["time"]) * 6
    first = _find(obs, variable="rainfall", period_raw=payload["daily"]["time"][0])[0]
    assert first.value_raw == str(payload["daily"]["precipitation_sum"][0])
