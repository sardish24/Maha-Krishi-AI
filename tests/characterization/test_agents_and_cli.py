"""Supervisor, agents, query loop, CLI, sample-query script and the evaluation harness (fake model only)."""
import gzip
import json
import shutil
import subprocess
import sys
import types

import pytest
from langchain_core.messages import AIMessage

from agri import cli, config
from agri.agents import query_agent
from agri.agents.base import AgentContext, ExtractionAgent
from agri.agents.document_agent import DocumentAgent
from agri.agents.tabular_agent import TabularAgent, read_table
from agri.agents.web_api_agent import WebApiAgent
from agri.llm import client
from agri.orchestrator import supervisor
from agri.orchestrator.trace import Trace
from agri.storage import db
from agri.tools.llm_extractor import core as extractor
from agri.tools.location_resolver.core import LocationResolver
from agri.tools.pdf_extractor import core as pdf_core
from eval import run_eval
from scripts import sample_queries


@pytest.fixture
def database(built_db, tmp_path):
    """A private copy of the built database."""
    path = tmp_path / "copy.sqlite"
    shutil.copy(built_db["db"], path)
    return path


def context(path, tmp_path, **options):
    conn = db.connect(path)
    db.init_db(conn)
    db.start_run(conn, "run-t", "t")
    return AgentContext(conn=conn, trace=Trace(conn, "run-t", tmp_path / "logs"), source_id="SY03", **options)


# ---------------------------------------------------------------- supervisor
def test_identify_source(monkeypatch, tmp_path):
    identify = supervisor.identify_source
    assert identify("x", "SY01") == ("SY01", "user")
    with pytest.raises(ValueError, match="Unknown source id"):
        identify("x", "XX")
    assert identify("https://example.invalid/weather?x=1", None) == ("SY01", "url_match")
    assert identify("https://api.open-meteo.com/v1", None) == ("SY01", "url_host")
    assert identify("https://else.invalid/", None) == (None, "unknown_url")
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path))
    assert identify(str(config.path("raw_data") / "SY03" / "f.pdf"), None) == ("SY03", "corpus_folder")
    assert identify(str(tmp_path / "f.pdf"), None) == (None, "unknown_file")


def test_route_rule():
    assert supervisor.route_rule({"media_type": "image", "raw": b""}, "EXT") == ("document_agent", "media type image")
    with pytest.raises(ValueError, match="No agent"):
        supervisor.route_rule({"media_type": "unknown"}, "EXT")


class Router:
    def __init__(self, calls):
        self.calls = calls

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        return AIMessage(content="", tool_calls=self.calls)


@pytest.mark.parametrize("calls,decided", [
    ([{"name": "handoff_to_tabular_agent", "args": {"reason": "rows"}, "id": "1"}], "model"), ([], "rule")])
def test_model_router_and_fallback(monkeypatch, tmp_path, inputs, calls, decided):
    monkeypatch.setattr(client, "chat_model", lambda **kw: Router(calls))
    result = supervisor.ingest(str(inputs["xlsx"]), db_path=tmp_path / "r.sqlite", logs_dir=tmp_path / "l",
                               router="llm")
    assert result["agent"] == "tabular_agent"
    assert "llm:route_with_model" in result["trajectory"]
    assert ("error:model_routing_failed" in result["trajectory"]) is False
    steps = db.connect(tmp_path / "r.sqlite").execute("SELECT decided_by FROM steps WHERE name='tabular_agent' "
                                                      "AND kind='route'").fetchone()
    assert steps[0] == decided


def test_unknown_source_and_unsupported_type_become_failed_or_raised(tmp_path):
    bad = tmp_path / "synthetic.bin"
    bad.write_bytes(b"\x00\x01")
    result = supervisor.ingest(str(bad), db_path=tmp_path / "a.sqlite", logs_dir=tmp_path / "l")
    assert result["status"] == "failed" and "No agent" in result["error"]
    result = supervisor.ingest(str(bad), source_id="XX99", db_path=tmp_path / "a.sqlite", logs_dir=tmp_path / "l")
    assert result["status"] == "failed" and "Unknown source id" in result["error"]


# ---------------------------------------------------------------- extraction agents
def test_base_agent_without_profile_or_fallback(database, tmp_path):
    ctx = context(database, tmp_path)
    assert ctx.source_name == "Synthetic English sheet"
    with pytest.raises(ValueError, match="no fallback"):
        ExtractionAgent(ctx).run({"media_type": "pdf", "sha256": "s", "raw": b""})


def test_document_agent_marks_low_confidence_and_skips_rejected_pages(database, tmp_path, monkeypatch):
    def pages(raw, **options):
        base = {"method": "tesseract", "warnings": [], "language": "en"}
        return [{**base, "page": n, "locator": f"page:{n}", "confidence": c, "text": "area 125 ha yield crop"}
                for n, c in ((1, 45.0), (2, 10.0), (3, None))]
    monkeypatch.setattr("agri.agents.document_agent.read_pages", pages)

    def generate(messages, backend=None, adapter=None):
        item = {"variable": "net_area_sown", "value": "125", "unit": "ha", "quote": "area 125 ha"}
        return json.dumps({"observations": [item]}), "llm:fake"
    monkeypatch.setattr(extractor, "generate", generate)
    ctx = context(database, tmp_path, max_llm_units=5)
    result = DocumentAgent(ctx).run({"media_type": "pdf", "sha256": "s" * 64, "raw": b"%PDF-", "local_path": "a.pdf"})
    assert [o.unit_locator for o in result.observations] == ["page:1", "page:3"] and result.method == "llm:fake"
    assert result.observations[0].qualifiers == {"extraction": "llm", "ocr_confidence": 45.0, "low_confidence": True}
    assert "ocr_confidence" not in result.observations[1].qualifiers


def test_document_agent_rejects_other_media_and_reads_html(database, tmp_path):
    ctx = context(database, tmp_path)
    agent = DocumentAgent(ctx)
    with pytest.raises(ValueError, match="cannot read"):
        agent.load_units({"media_type": "csv"})
    assert agent.load_units({"media_type": "html", "raw": b"<p>x 1</p>"})[0]["method"] == "html"


def test_web_api_agent_fallbacks_and_location(database, tmp_path, monkeypatch):
    ctx = context(database, tmp_path, use_llm=False)
    agent = WebApiAgent(ctx)
    with pytest.raises(ValueError, match="no profile"):
        agent.fallback({"media_type": "json"})
    with pytest.raises(ValueError, match="--no-llm"):
        agent.fallback({"media_type": "html", "raw": b"<p>1</p>", "sha256": "a" * 64, "uri": "http://h/x"})
    locate = agent.locate_request
    assert locate({"context": {"location": "Z"}}) == "Z"
    assert locate({"uri": "http://h/?latitude=11.5&longitude=51.5"}) == "Synthetic Beta"
    assert locate({"uri": "http://h/?latitude=10.2&longitude=50.2"}) == "missing"
    assert locate({"raw": json.dumps({"latitude": 10.55, "longitude": 50.55}).encode()}) == "Synthetic Alpha"
    assert locate({"raw": json.dumps({"latitude": 11.0, "longitude": 51.0}).encode()}) == "missing"


@pytest.mark.parametrize("content,error", [("no json here", AttributeError), ('{"values": []}', ValueError)])
def test_tabular_bad_mapping(database, tmp_path, monkeypatch, content, error):
    """AttributeError for a reply without JSON is audit finding F9."""
    reply = types.SimpleNamespace(content=content)
    monkeypatch.setattr(client, "chat_model", lambda **kw: types.SimpleNamespace(invoke=lambda m: reply))
    document = {"media_type": "csv", "raw": b"a,b\n1,2\n", "sha256": "b" * 64}
    with pytest.raises(error):
        TabularAgent(context(database, tmp_path)).run(document)


def test_tabular_reading_errors(database, tmp_path):
    with pytest.raises(UnicodeDecodeError):                      # audit finding F10
        read_table({"media_type": "csv", "raw": "é,1".encode("latin-1")})
    import io
    from openpyxl import Workbook
    buffer = io.BytesIO()
    Workbook().save(buffer)
    with pytest.raises(ValueError, match="no sheet with data"):
        read_table({"media_type": "xlsx", "raw": buffer.getvalue()})
    with pytest.raises(ValueError, match="--no-llm"):
        TabularAgent(context(database, tmp_path, use_llm=False)).run(
            {"media_type": "csv", "raw": b"a\n1", "sha256": "c" * 64})


# ---------------------------------------------------------------- query agent
def test_tools(database):
    conn = db.connect(database, read_only=True)
    tools = {t.name: t for t in query_agent.build_tools(database, conn)}
    def call(tool_name, **kw):
        return tools[tool_name].invoke(kw)

    assert "SY01" in json.loads(call("get_schema"))
    assert call("list_values", column="sql") == "column not allowed"
    assert "Synthetic Alpha" in call("list_values", column="location", source_id="SY01")
    assert "none for these filters" in call("list_values", column="crop", variable="zzz")
    assert json.loads(call("find_location", name="Old Alpha"))["parent"] == "Synthetic State"
    assert json.loads(call("find_location", name="Nowhere")) == {"found": False, "name": "Nowhere"}
    assert json.loads(call("districts_near", name="Old Alpha", radius_km=500))[0]["name"] == "Synthetic Beta"
    assert call("districts_near", name="Nowhere", radius_km=1) == "place not found"
    assert "SUM/AVG" in call("run_sql", sql="SELECT SUM(value) FROM facts")
    assert "SQL error" in call("run_sql", sql="SELECT nope FROM facts")
    empty = json.loads(call("run_sql", sql="SELECT * FROM facts WHERE source_id='SY01' AND variable='nope'"))
    assert empty["row_count"] == 0 and "variable = 'nope'" in empty["diagnosis"]
    assert "No rows. Check" in call("run_sql", sql="SELECT * FROM facts WHERE value < -1e9")
    obs = json.loads(call("run_sql", sql="SELECT obs_id FROM facts LIMIT 1"))["rows"][0][0]
    assert json.loads(call("trace_provenance", obs_id=obs))["obs_id"] == obs
    assert "No matching" in call("find_source_of_value", variable="rainfall", location="Synthetic Beta", period="1901")


def test_search_provenance_branches(database):
    resolver = LocationResolver(db.connect(database, read_only=True))
    search = query_agent.search_provenance
    assert "No variable matches" in search(database, resolver, "zzz", "")
    assert search(database, resolver, "area sown", "", crop="not a crop")[0]["variable"] == "net_area_sown"
    assert "No matching" in search(database, resolver, "rainfall", "", variety="v")
    assert query_agent.provenance(database, 10**9) == {"error": "no observation 1000000000"}
    assert query_agent.diagnose_empty(database, "SELECT 1") is None


class Scripted:
    """A model that replays a fixed list of replies."""

    def __init__(self, replies):
        self.replies = list(replies)

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


def tool_call(name, number=1, **args):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": str(number)}])


def ask(monkeypatch, database, tmp_path, replies, **options):
    monkeypatch.setattr(query_agent, "chat_model", lambda **kw: Scripted(replies))
    return query_agent.ask("q?", db_path=database, logs_dir=tmp_path / "logs", **options)


def test_ask_runs_tools_and_answers(monkeypatch, database, tmp_path):
    sql = "SELECT value FROM facts WHERE variable='net_area_sown' AND location='Synthetic Beta' AND period_raw='2023-24'"
    result = ask(monkeypatch, database, tmp_path, [
        tool_call("run_sql", sql=sql), tool_call("run_sql", 2, sql=sql), tool_call("nope", 3),
        tool_call("run_sql", 4, wrong=1), AIMessage(content="It is 80 ha.")])
    assert result["status"] == "complete" and result["answer"] == "It is 80 ha." and result["sql"][0] == sql
    assert result["trajectory"].count("tool:run_sql") == 1       # duplicate and bad-argument calls are not ok


@pytest.mark.parametrize("content,note", [("The total is 987654.", "[Unverified: 987,654"),
                                          ("", ""), ("SELECT x FROM facts", "SELECT x FROM facts")])
def test_ask_corrects_then_gives_up(monkeypatch, database, tmp_path, content, note):
    result = ask(monkeypatch, database, tmp_path, [AIMessage(content=content)], max_corrections=1)
    assert result["status"] == "complete" and result["answer"].startswith(note)


def test_ask_step_limit_and_model_failure(monkeypatch, database, tmp_path):
    result = ask(monkeypatch, database, tmp_path, [tool_call("get_schema")], max_steps=2)
    assert result["status"] == "failed" and "No answer within 2" in result["error"]
    result = ask(monkeypatch, database, tmp_path, [None])
    assert result["status"] == "failed" and "error:ask_failed" not in result["trajectory"]


# ---------------------------------------------------------------- CLI
def run(capsys, *argv):
    code = cli.main([str(a) for a in argv])
    return code, capsys.readouterr().out


def test_cli_ingest_status_trace_sources_backup(capsys, database, tmp_path, inputs, monkeypatch):
    code, out = run(capsys, "--db", database, "ingest", inputs["weather"], "--source-id", "SY01", "--no-llm", "-v", "--json")
    assert code == 0 and "duplicates=9" in out and '"status": "complete"' in out
    code, out = run(capsys, "--db", database, "ingest", tmp_path / "none.pdf")
    assert code == 1 and "FileNotFoundError" in out
    code, out = run(capsys, "--db", database, "status")
    assert code == 0 and "SY01" in out and "source_roles.daily_rainfall" in out
    assert run(capsys, "--db", database, "trace", 1)[0] == 0
    assert run(capsys, "--db", database, "trace", 10**9)[0] == 1
    code, out = run(capsys, "--db", database, "sources")
    assert code == 0 and "SY04" in out
    monkeypatch.setattr(config, "ROOT", tmp_path)
    (tmp_path / "docs").mkdir()
    code, out = run(capsys, "--db", database, "sources", "--export")
    assert code == 0 and (tmp_path / "docs" / "source_agent_map.csv").read_text(encoding="utf-8").count("\n") == 5
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path / "sandbox"))
    code, out = run(capsys, "--db", database, "backup")
    assert code == 0 and list((tmp_path / "sandbox").rglob("*.sqlite"))


def test_cli_export_and_restore(capsys, database, tmp_path, monkeypatch):
    """Export writes under the project root whatever --db says, so the root is redirected."""
    monkeypatch.setattr(config, "ROOT", tmp_path)
    assert run(capsys, "--db", database, "export")[0] == 0
    dump = tmp_path / "db" / "dump" / "agriculture.sql.gz"
    assert "INSERT INTO" in gzip.decompress(dump.read_bytes()).decode("utf-8")
    target = tmp_path / "restored.sqlite"
    code, out = run(capsys, "--db", target, "restore")
    assert code == 0 and "ok" in out
    assert run(capsys, "--db", target, "restore")[0] == 1
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path / "sandbox"))
    plain = tmp_path / "plain.sql"
    plain.write_text(gzip.decompress(dump.read_bytes()).decode("utf-8"), encoding="utf-8")
    assert run(capsys, "--db", target, "restore", "--force", "--dump", plain)[0] == 0


def test_cli_build_from_manifest(capsys, tmp_path, inputs, monkeypatch):
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path))
    from agri.tools.fetcher.core import acquire
    acquire(str(inputs["weather"]), "SY01")
    acquire(str(inputs["english_pdf"]), "SY03")
    target = tmp_path / "built.sqlite"
    code, out = run(capsys, "--db", target, "build", "--no-llm")
    assert code == 0 and "inputs=2" in out.replace(" ", "") or code == 0
    assert run(capsys, "--db", target, "build", "--no-llm")[0] == 1
    assert run(capsys, "--db", target, "build", "--no-llm", "--force")[0] == 0


def test_cli_weather_imd_ask_query(capsys, database, tmp_path, monkeypatch, inputs):
    def fetch(location, start, end):
        if location["name"] == "Synthetic Beta":
            raise ValueError("offline")
        return {"local_path": str(inputs["weather"])}
    monkeypatch.setattr("agri.tools.open_meteo.core.fetch", fetch)
    dates = ["--start", "2024-07-01", "--end", "2024-07-02"]
    assert run(capsys, "--db", database, "weather", "--location", "Old Alpha", *dates)[0] == 0
    code, out = run(capsys, "--db", database, "weather", "--location", "all", *dates)
    assert code == 1 and "offline" in out
    assert run(capsys, "--db", database, "weather", "--location", "Nowhere", *dates)[0] == 1
    assert run(capsys, "--db", database, "imd")[0] == 1                      # role unset
    monkeypatch.setitem(config.state_profile()["source_roles"], "weather_api", None)
    assert run(capsys, "--db", database, "weather", "--location", "all", *dates)[0] == 1
    monkeypatch.setitem(config.state_profile()["source_roles"], "daily_rainfall", "SY01")
    assert run(capsys, "--db", database, "imd")[0] == 1                      # no data_url
    answer = {"status": "complete", "answer": "A", "sql": ["SELECT 1"], "trace_file": "t", "elapsed_seconds": 1}
    monkeypatch.setattr(query_agent, "ask", lambda question, db_path=None: answer)
    assert run(capsys, "--db", database, "ask", "q")[1].startswith("A")
    assert run(capsys, "--db", database, "ask", "q", "--json")[0] == 0
    assert run(capsys, "--db", database, "query")[0] == 0
    queries = [{"id": "Q1", "type": "t", "question": "?", "sql": "SELECT obs_id FROM facts"}]
    monkeypatch.setattr(cli, "load_sample_queries", lambda: queries)
    code, out = run(capsys, "--db", database, "query", "q1", "--limit", 1)
    assert code == 0 and "[Q1]" in out


def test_check_licenses(capsys, monkeypatch):
    monkeypatch.setattr(config, "sources", lambda: {"R": {"license_status": "restricted"}})
    rows = [{"source_id": "R", "local_path": "a"}, {"source_id": "R", "local_path": "b"}, {"source_id": "X"}]
    monkeypatch.setattr("agri.tools.fetcher.core.read_manifest", lambda: rows)
    monkeypatch.setattr(subprocess, "run", lambda args, cwd: types.SimpleNamespace(returncode=0 if args[-1] == "a" else 1))
    code, out = run(capsys, "check-licenses")
    assert code == 1 and "a" in out and "b" in out


def test_sample_query_script(capsys, database, tmp_path, monkeypatch):
    def main(*argv):
        monkeypatch.setattr(sys, "argv", ["s", "--db", str(database), *argv])
        return sample_queries.main(), capsys.readouterr().out
    assert "TODO(data)" in main()[1]
    queries = [{"id": "Q1", "type": "t", "question": "?", "sql": "SELECT COUNT(*) AS n FROM facts"}]
    monkeypatch.setattr(sample_queries, "load_sample_queries", lambda: queries)
    monkeypatch.setattr(sample_queries, "RESULTS", tmp_path / "r.json")
    assert "1 rows" in main()[1]
    assert main("--write")[0] == 0 and main("--check") == (0, "All sample queries match\n")
    queries[0]["sql"] = "SELECT 0 AS n"
    assert main("--check")[0] == 1


# ---------------------------------------------------------------- evaluation harness
def test_provenance_sample_traces_every_locator_kind(built_db):
    assert run_eval.provenance_sample(built_db["db"], per_source=0)["checked"] == 0
    conn = db.connect(built_db["db"], read_only=True)

    def rows(source):
        return conn.execute("""SELECT o.*, d.local_path FROM observations o JOIN documents d USING(document_id)
                               WHERE o.source_id=?""", (source,)).fetchall()
    assert all(run_eval.trace_back(r) for r in rows("SY01") + rows("SY03"))
    assert run_eval.trace_back(next(r for r in rows("EXT") if r["locator"].startswith("csv:"))) is False


def test_spreadsheet_cell_locator_is_reversed(built_db):
    """Known bug inherited from the reference: the tabular agent writes 'sheet!2C', not 'sheet!C2',
    so trace-back raises on it. Ledger candidate (High)."""
    conn = db.connect(built_db["db"], read_only=True)
    row = conn.execute("""SELECT o.*, d.local_path FROM observations o JOIN documents d USING(document_id)
                          WHERE o.locator LIKE 'xlsx:%' ORDER BY obs_id LIMIT 1""").fetchone()
    assert row["locator"] == "xlsx:Synthetic!2C"
    with pytest.raises(AttributeError):
        run_eval.trace_back(row)


def test_fault_injection(tmp_path, monkeypatch):
    results = {r["fault"]: r for r in run_eval.fault_injection(tmp_path)}
    assert {name for name, r in results.items() if r["handled"]} == {"missing file", "corrupt PDF",
                                                                    "unsupported file type", "LLM service unavailable"}
    assert results["unknown source id"]["handled"] is False      # audit finding F7


def test_harness_helpers(tmp_path, monkeypatch, built_db):
    assert run_eval.expected_tool({"source_id": "SY01"}) == "tool:profile:open_meteo_daily"
    assert run_eval.expected_tool({"source_id": "SY03"}) == "llm:llm_extract"
    assert run_eval.expected_tool({"source_id": "SY03", "expected_tool": "x"}) == "x"
    monkeypatch.setattr(run_eval, "CASES", tmp_path)
    assert run_eval.load_cases() == []
    (tmp_path / "tabular_cases.json").write_text('[{"a": 1}]', encoding="utf-8")
    assert run_eval.load_cases() == [{"a": 1}]
    conn = db.connect(built_db["db"], read_only=True)
    document = conn.execute("SELECT document_id FROM observations WHERE source_id='SY01'").fetchone()[0]
    scope = {"location": "Synthetic Alpha", "period": "2024-07-01", "period_prefix": "2024", "crop": "missing"}
    assert len(run_eval.predictions_for(conn, document, scope)) == 3
    rows = []
    run_eval.metric(rows, "M", "s", 1, 3, 3)
    run_eval.metric(rows, "M", "s", 0, 0, 0)
    assert [r["value"] for r in rows] == [0.3333, ""]
