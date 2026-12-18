"""End-to-end ingestion: routing, spatial linking, persistence, duplicates, failures and logs."""
import csv
import sqlite3

from agri.orchestrator.supervisor import ingest
from agri.storage import db
from tests.conftest import CORPUS


def test_all_corpus_profiles_complete(built_db):
    for sid, result in built_db["results"].items():
        assert result["status"] == "complete", (sid, result.get("error"))
        assert result["inserted"] > 0
        assert result["llm_calls"] == 0


def test_routing_by_source_type(built_db):
    agents = {sid: r["agent"] for sid, r in built_db["results"].items()}
    assert agents == {"GJ01": "tabular_agent", "GJ06": "document_agent", "GJ07": "document_agent",
                      "GJ09": "web_api_agent", "GJ10": "document_agent", "GJ13": "web_api_agent"}


def test_trajectory_shows_handoffs(built_db):
    trajectory = built_db["results"]["GJ10"]["trajectory"]
    for step in ("route:identify_source", "tool:fetch", "route:document_agent", "handoff:document_agent",
                 "tool:profile:gj10_district_tables", "handoff:spatial_agent", "tool:resolve_locations",
                 "validate:validate_observations", "persist:store", "route:complete"):
        assert step in trajectory


def test_locations_linked_to_lgd_codes(built_db):
    conn = db.connect(built_db["db"], read_only=True)
    # 'Arvalli' (GJ10) and 'ARAVALLI' (GJ09) are the same LGD district 672.
    codes = {r[0] for r in conn.execute("SELECT DISTINCT l.lgd_code FROM observations o JOIN locations l "
                                        "USING(location_id) WHERE o.location_raw IN ('Arvalli','ARAVALLI','Aravalli')")}
    assert codes == {672}
    unlinked = conn.execute("SELECT COUNT(*) FROM observations WHERE location_raw!='missing' AND location_id IS NULL").fetchone()[0]
    assert unlinked == 0


def test_mandatory_fields_and_no_duplicates(built_db):
    conn = db.connect(built_db["db"], read_only=True)
    empty = conn.execute("""SELECT COUNT(*) FROM observations WHERE trim(source_id)='' OR trim(agent)=''
                            OR trim(run_id)='' OR trim(locator)='' OR trim(crop)='' OR trim(location_raw)=''
                            OR trim(period_raw)='' OR trim(unit)=''""").fetchone()[0]
    duplicates = conn.execute("""SELECT COUNT(*) FROM (SELECT 1 FROM observations GROUP BY source_id, locator, crop,
                                 location_raw, period_raw, variable HAVING COUNT(*) > 1)""").fetchone()[0]
    assert empty == 0 and duplicates == 0


def test_reingest_inserts_nothing(built_db):
    again = ingest(str(CORPUS["GJ06"]), source_id="GJ06", db_path=built_db["db"], logs_dir=built_db["logs"], use_llm=False)
    assert again["status"] == "complete" and again["inserted"] == 0 and again["duplicates"] == 15


def test_missing_file_fails_and_is_logged(tmp_path):
    result = ingest(str(tmp_path / "does_not_exist.pdf"), db_path=tmp_path / "t.sqlite", logs_dir=tmp_path / "logs")
    assert result["status"] == "failed" and "FileNotFoundError" in result["error"]
    rows = list(csv.DictReader((tmp_path / "logs" / "automation_log.csv").open(encoding="utf-8")))
    assert rows[-1]["status"] == "failed" and rows[-1]["error"]
    conn = sqlite3.connect(tmp_path / "t.sqlite")
    assert conn.execute("SELECT status FROM runs").fetchone()[0] == "failed"


def test_malformed_pdf_without_llm_fails_cleanly(tmp_path):
    bad = tmp_path / "broken.pdf"
    bad.write_bytes(b"%PDF-1.4\nthis is not a real pdf")
    result = ingest(str(bad), db_path=tmp_path / "t.sqlite", logs_dir=tmp_path / "logs", use_llm=False)
    assert result["status"] == "failed" and result["inserted"] == 0


def test_manual_intervention_recorded(tmp_path):
    ingest(str(CORPUS["GJ07"]), source_id="GJ07", db_path=tmp_path / "t.sqlite", logs_dir=tmp_path / "logs",
           use_llm=False, manual_note="changed input path")
    row = list(csv.DictReader((tmp_path / "logs" / "automation_log.csv").open(encoding="utf-8")))[-1]
    assert row["manual_intervention"] == "yes" and row["manual_note"] == "changed input path"
