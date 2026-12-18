"""End-to-end ingestion on synthetic inputs: routing, spatial linking, persistence, duplicates, failures."""
import csv
import json
import sqlite3

import pytest

from agri import config
from agri.orchestrator.supervisor import ingest
from agri.storage import db


def test_all_inputs_complete(built_db):
    for key, result in built_db["results"].items():
        assert result["status"] == "complete", (key, result.get("error"))
        assert result["inserted"] > 0, key


def test_routing_by_type(built_db):
    agents = {key: r["agent"] for key, r in built_db["results"].items()}
    assert agents == {"weather": "web_api_agent", "xlsx": "tabular_agent", "csv": "tabular_agent",
                      "english_pdf": "document_agent"}


def test_trajectory_shows_handoffs(built_db):
    trajectory = built_db["results"]["weather"]["trajectory"]
    for step in ("route:identify_source", "tool:fetch", "route:web_api_agent", "handoff:web_api_agent",
                 "tool:profile:open_meteo_daily", "handoff:spatial_agent", "tool:resolve_locations",
                 "validate:validate_observations", "persist:store", "route:complete"):
        assert step in trajectory


def test_marathi_headers_digits_and_old_names_link_to_districts(built_db):
    conn = db.connect(built_db["db"], read_only=True)
    codes = {r[0]: r[1] for r in conn.execute(
        "SELECT o.location_raw, l.lgd_code FROM observations o JOIN locations l USING(location_id) "
        "WHERE o.variable='net_area_sown'")}
    assert codes["कल्पित अल्फा"] == 9001 and codes["Old Alpha"] == 9001 and codes["Synthetic Beta"] == 9002
    row = conn.execute("SELECT value, period_start FROM observations WHERE location_raw='कल्पित अल्फा'").fetchone()
    assert tuple(row) == (125.0, "2021-07-01")


def test_outside_state_and_invented_numbers_are_rejected(built_db):
    assert any("Synthetic State reference" in r["reason"] for r in built_db["results"]["xlsx"]["rejections"])
    assert any("does not appear" in r["reason"] for r in built_db["results"]["english_pdf"]["rejections"])


def test_state_row_and_bbox_come_from_the_profile(built_db):
    conn = db.connect(built_db["db"])
    assert conn.execute("SELECT name, name_mr FROM locations WHERE location_id='XS'").fetchone()[0] == "Synthetic State"
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO locations(location_id,name,level,latitude,longitude) VALUES ('z','z','town',21,72)")
    conn.rollback()
    conn.close()


def test_mandatory_fields_and_no_duplicates(built_db):
    conn = db.connect(built_db["db"], read_only=True)
    empty = conn.execute("""SELECT COUNT(*) FROM observations WHERE trim(source_id)='' OR trim(agent)=''
                            OR trim(run_id)='' OR trim(locator)='' OR trim(crop)='' OR trim(location_raw)=''
                            OR trim(period_raw)='' OR trim(unit)=''""").fetchone()[0]
    assert empty == 0


def test_reingest_inserts_nothing(built_db):
    again = ingest(str(built_db["inputs"]["weather"]), source_id="SY01", db_path=built_db["db"],
                   logs_dir=built_db["logs"], use_llm=False, context={"location": "Synthetic Alpha"})
    assert again["status"] == "complete" and again["inserted"] == 0 and again["duplicates"] == 9


def test_weather_location_from_grid_point_without_url(tmp_path, inputs):
    result = ingest(str(inputs["weather"]), source_id="SY01", db_path=tmp_path / "w.sqlite",
                    logs_dir=tmp_path / "logs", use_llm=False)
    assert result["status"] == "complete" and result["inserted"] > 0
    conn = sqlite3.connect(tmp_path / "w.sqlite")
    assert {r[0] for r in conn.execute("SELECT DISTINCT location_raw FROM observations")} == {"Synthetic Alpha"}


def test_missing_file_fails_and_is_logged(tmp_path):
    result = ingest(str(tmp_path / "does_not_exist.pdf"), db_path=tmp_path / "t.sqlite", logs_dir=tmp_path / "logs")
    assert result["status"] == "failed" and "FileNotFoundError" in result["error"]
    rows = list(csv.DictReader((tmp_path / "logs" / "automation_log.csv").open(encoding="utf-8")))
    assert rows[-1]["status"] == "failed" and rows[-1]["error"]


def test_malformed_pdf_without_llm_fails_cleanly(tmp_path):
    bad = tmp_path / "synthetic_broken.pdf"
    bad.write_bytes(b"%PDF-1.4\nthis is not a real pdf")
    result = ingest(str(bad), db_path=tmp_path / "t.sqlite", logs_dir=tmp_path / "logs", use_llm=False)
    assert result["status"] == "failed" and result["inserted"] == 0


def test_manual_intervention_recorded(tmp_path, inputs):
    ingest(str(inputs["weather"]), source_id="SY01", db_path=tmp_path / "t.sqlite", logs_dir=tmp_path / "logs",
           use_llm=False, manual_note="changed input path")
    row = list(csv.DictReader((tmp_path / "logs" / "automation_log.csv").open(encoding="utf-8")))[-1]
    assert row["manual_intervention"] == "yes" and row["manual_note"] == "changed input path"


def test_query_tools_are_read_only_and_provenance_works(built_db):
    from agri.agents.query_agent import build_tools, search_provenance, system_prompt
    from agri.tools.location_resolver.core import LocationResolver
    conn = db.connect(built_db["db"], read_only=True)
    tools = {t.name: t for t in build_tools(built_db["db"], conn)}
    assert "Only a single SELECT" in tools["run_sql"].invoke({"sql": "DELETE FROM observations"})
    assert "Only a single SELECT" in tools["run_sql"].invoke({"sql": "SELECT 1; DROP TABLE runs"})
    assert json.loads(tools["run_sql"].invoke({"sql": "SELECT COUNT(*) AS n FROM facts"}))["rows"][0][0] > 0
    assert "Unknown obs_id" in tools["trace_provenance"].invoke({"obs_id": 12345})
    found = search_provenance(built_db["db"], LocationResolver(conn), "net_area_sown", "Synthetic Beta", "2023-24")
    assert found[0]["value_raw"] == "80"
    assert "Synthetic State" in system_prompt() and "Gujarat" not in system_prompt()


def test_marathi_answer_numbers_are_grounded():
    from agri.agents.query_agent import ungrounded_numbers
    evidence = ['{"rows": [["2023-24", 125000.0]]}']
    assert ungrounded_numbers("क्षेत्र १२५००० हेक्टर आहे", evidence) == []
    assert ungrounded_numbers("क्षेत्र ९९९९९९ हेक्टर आहे", evidence) == ["999,999"]


def test_status_lists_unfilled_values_and_weather_bbox():
    from agri.tools.open_meteo.core import request_url
    assert config.profile_gaps() == ["source_roles.daily_rainfall"]
    with pytest.raises(ValueError, match="outside Synthetic State"):
        request_url(21.0, 72.0, "2024-07-01", "2024-07-02")
    assert "latitude=10.5" in request_url(10.5, 50.5, "2024-07-01", "2024-07-02")
