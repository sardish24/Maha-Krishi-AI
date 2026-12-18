"""Regression tests for problems found during development and held-out evaluation."""
import json
import sqlite3

import pytest

from agri.orchestrator.supervisor import ingest
from agri.profiles import gj09_imd_rainfall
from agri.storage import db
from eval.scoring import match
from tests.conftest import RAW


def test_weather_location_from_grid_point_without_url(tmp_path):
    """A replayed Open-Meteo file (no request URL) must still get its district, not 'missing'."""
    files = sorted((RAW / "GJ13").glob("open_meteo_*_2023-06-01_2023-09-30.json"))[:2]
    if len(files) < 2:
        pytest.skip("weather corpus not present")
    results = [ingest(str(f), source_id="GJ13", db_path=tmp_path / "w.sqlite", logs_dir=tmp_path / "logs",
                      use_llm=False) for f in files]
    assert all(r["status"] == "complete" and r["inserted"] > 0 for r in results)
    conn = sqlite3.connect(tmp_path / "w.sqlite")
    names = {r[0] for r in conn.execute("SELECT DISTINCT location_raw FROM observations")}
    assert "missing" not in names and len(names) == 2


def test_unidentified_facts_never_merged_across_files(tmp_path):
    """Two documents with missing location must not be collapsed into one by the duplicate check."""
    from agri.core.observation import Observation, validate
    first = validate(Observation("GJ07", "yield", "10", "kg/ha", "a", "yield 10 kg/ha"), None)
    second = validate(Observation("GJ07", "yield", "10", "kg/ha", "a", "yield 10 kg/ha"), None)
    assert db.fact_key(first, "doc-1") != db.fact_key(second, "doc-2")
    assert db.fact_key(first, "doc-1") == db.fact_key(second, "doc-1")


def test_imd_blank_cells_become_missing_not_dropped():
    path = RAW / "GJ09" / "imd_daily_rainfall_2026-11-24.pdf"
    if not path.exists():
        pytest.skip("report not present")
    _, _, entities = gj09_imd_rainfall.parse_entities(path.read_bytes())
    values = {e["name"]: e["values"] for e in entities}
    assert values["DAHOD"] == ["--", "0.8", "--"]           # ACTUAL and DEP blank in the report
    assert values["CHHOTA UDEPUR"] == ["--", "0.8", "--"]
    assert values["SURAT"] == ["0", "0.5", "-100"]


def test_field_match_rule():
    resolve = lambda name: {"rajkot": "D457"}.get((name or "").lower(), name)  # noqa: E731
    ref = {"crop": "missing", "variety": "missing", "location": "Rajkot", "period": "2024-25",
           "variable": "net_area_sown", "value": "5187.43", "unit": "'00 Ha."}
    assert match([ref], [dict(ref, value="518743", unit="ha")], resolve)["tp"] == 1   # same value, converted unit
    assert match([ref], [dict(ref, unit="ha")], resolve)["tp"] == 0                   # right number, wrong unit
    assert match([ref], [dict(ref, value="5200")], resolve)["tp"] == 1                # within 1 % for decimals
    assert match([ref], [dict(ref, period="2023-24")], resolve)["tp"] == 0
    assert match([ref], [ref, ref], resolve) == {"tp": 1, "fp": 1, "fn": 0, "pairs": [(0, 0)]}  # one-to-one


def test_query_tool_is_read_only(built_db):
    from agri.agents.query_agent import build_tools
    tools = {t.name: t for t in build_tools(built_db["db"], db.connect(built_db["db"], read_only=True))}
    assert "Only a single SELECT" in tools["run_sql"].invoke({"sql": "DELETE FROM observations"})
    assert "Only a single SELECT" in tools["run_sql"].invoke({"sql": "SELECT 1; DROP TABLE runs"})
    out = json.loads(tools["run_sql"].invoke({"sql": "SELECT COUNT(*) AS n FROM facts"}))
    assert out["rows"][0][0] > 0
    assert "Unknown obs_id" in tools["trace_provenance"].invoke({"obs_id": 12345})   # ids must come from run_sql


def test_provenance_search_by_description(built_db):
    from agri.agents.query_agent import search_provenance
    from agri.tools.location_resolver.core import LocationResolver
    resolver = LocationResolver(db.connect(built_db["db"], read_only=True))
    found = search_provenance(built_db["db"], resolver, "micro irrigation area", "Banaskantha", "2018-19")
    assert found[0]["value_raw"] == "22607" and found[0]["locator"].startswith("page:44")


def test_sample_queries_run(built_db):
    from agri.cli import load_sample_queries
    conn = db.connect(built_db["db"], read_only=True)
    queries = load_sample_queries()
    assert len(queries) == 10
    assert sum(q["type"] == "spatial" for q in queries) >= 2 and sum(q["type"] == "temporal" for q in queries) >= 2
    assert sum(q["type"] == "provenance" for q in queries) >= 1
    for query in queries:
        conn.execute(query["sql"]).fetchall()   # every query is valid SQL on the schema


def test_model_proposals_need_written_units_and_known_crops():
    """Found on the Gujarati article (GJ12): guessed units and a proverb stored as a crop."""
    from agri.core.observation import Observation, ValidationError, validate
    document = "2012-13 1541 2944 ... ચોખાનુું ઉત્પાદન 1238.2 હાજર ટન (Source : Handbook of Statistic)"
    guessed_unit = Observation("GJ12", "production", "1541", "t", "x", "2012-13 1541 2944")
    with pytest.raises(ValidationError, match="not written"):
        validate(guessed_unit, None, document)
    proverb = Observation("GJ12", "production", "1238.2", "હાજર ટન", "x", "ઉત્પાદન 1238.2 હાજર ટન",
                          crop="ખેતરે ખેતરે જુદી ખેતી")
    with pytest.raises(ValidationError, match="crop vocabulary"):
        validate(proverb, None, document)
    rice = validate(Observation("GJ12", "production", "1238.2", "હાજર ટન", "x", "ઉત્પાદન 1238.2 હાજર ટન",
                                crop="ચોખા"), None, document)
    assert (rice.crop, rice.value, rice.unit) == ("Rice", 1238200.0, "t")
    # profiles (no document_text) are not affected
    assert validate(Observation("GJ01", "area", "5", "ha", "x", "Total Kharif Cereals 5", crop="Total Kharif Cereals"), None)


def test_value_unit_split():
    from agri.tools.llm_extractor.core import split_value_unit
    assert split_value_unit({"value": "62.30 lakh metric tons", "unit": ""}) == {"value": "62.30", "unit": "lakh metric tons"}
    assert split_value_unit({"value": "12.5", "unit": "t"}) == {"value": "12.5", "unit": "t"}
    assert split_value_unit({"value": "1,780 mm", "unit": "mm"})["value"] == "1,780"


def test_answer_numbers_must_come_from_tool_results():
    """Query agent: a number in the answer must be in a tool result (rounded, in lakh, or a difference/percentage)."""
    from agri.agents.query_agent import ungrounded_numbers

    evidence = ['{"rows": [["2020-21", 4378847.0], ["2023-24", 3903107.2]]}']
    good = "Wheat fell from 4,378,847 t to 3,903,107 t (43.79 to 39.03 lakh t), down 475,740 t or 10.9% (GJ01, 2020-21 to 2023-24)."
    assert ungrounded_numbers(good, evidence) == []
    assert ungrounded_numbers("Morbi: 12,000 t", evidence) == ["12,000"]
    assert ungrounded_numbers("North Gujarat 113,898.53 t", ["[1138985.305167]"]) == ["113,898.53"]


def test_district_table_rows_name_their_profile(built_db):
    """method must name the parser (profile:gj10_district_tables), not the district of the row."""
    import sqlite3
    conn = sqlite3.connect(built_db["db"])
    methods = {m for (m,) in conn.execute("SELECT DISTINCT method FROM observations WHERE source_id='GJ10'")}
    assert methods == {"profile:gj10_district_tables"}
