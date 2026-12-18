"""Regression tests from the Phase 5 refinement loop (docs/refinement_ledger.md). All inputs are synthetic."""
import json
import shutil
import sqlite3

import pytest


def test_cell_locator_is_column_then_row_and_traces_back(built_db):
    from agri.storage import db
    from eval.run_eval import trace_back
    conn = db.connect(built_db["db"], read_only=True)
    row = conn.execute("""SELECT o.*, d.local_path FROM observations o JOIN documents d USING(document_id)
                          WHERE o.locator LIKE 'xlsx:%' ORDER BY obs_id LIMIT 1""").fetchone()
    conn.close()
    assert row["locator"] == "xlsx:Synthetic!C2" and trace_back(row)


def test_csv_values_trace_back(built_db):
    from agri.storage import db
    from eval.run_eval import trace_back
    conn = db.connect(built_db["db"], read_only=True)
    rows = conn.execute("""SELECT o.*, d.local_path FROM observations o JOIN documents d USING(document_id)
                           WHERE o.locator LIKE 'csv:%'""").fetchall()
    conn.close()
    assert rows and all(trace_back(r) for r in rows)
    wrong = dict(rows[0], value_raw="999999")
    assert not trace_back(wrong)


def test_unreadable_scan_fails_with_the_ocr_reason(tmp_path, inputs, monkeypatch):
    from agri.orchestrator.supervisor import ingest
    from agri.tools.pdf_extractor import ocr

    def missing(*args):
        raise ocr.OcrError("Tesseract is not installed")
    monkeypatch.setattr(ocr, "require_languages", missing)
    result = ingest(str(inputs["marathi_png"]), db_path=tmp_path / "d.sqlite", logs_dir=tmp_path / "l")
    assert result["status"] == "failed" and "Tesseract is not installed" in result["error"]


def test_unreadable_because_every_page_is_below_the_confidence_floor(tmp_path, inputs, monkeypatch):
    from agri.orchestrator.supervisor import ingest
    from agri.tools.pdf_extractor import core
    monkeypatch.setattr(core, "_ocr_image", lambda *args: ("क्षेत्र १२५ हेक्टर", 5.0))
    result = ingest(str(inputs["marathi_png"]), db_path=tmp_path / "d.sqlite", logs_dir=tmp_path / "l")
    assert result["status"] == "failed" and "confidence" in result["error"]


def test_runaway_sql_is_interrupted(built_db, monkeypatch):

    from agri.agents import query_agent
    from agri.storage import db
    monkeypatch.setattr(query_agent, "SQL_TIMEOUT_SECONDS", 0.5, raising=False)
    conn = db.connect(built_db["db"], read_only=True)
    tools = {t.name: t for t in query_agent.build_tools(built_db["db"], conn)}
    sql = "with recursive c(x) as (select 1 union all select x+1 from c where x < 30000000) select count(*) from c"
    out = tools["run_sql"].invoke({"sql": sql})
    conn.close()
    assert out.startswith("SQL error") and "interrupted" in out


def test_query_connections_are_closed(built_db, tmp_path):
    from agri.agents import query_agent
    path = tmp_path / "c.sqlite"
    shutil.copy(built_db["db"], path)
    with query_agent._read_only(path) as conn:
        conn.execute("SELECT 1")
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")


def test_cli_releases_the_database(built_db, tmp_path, capsys, monkeypatch):
    from agri import cli
    from agri.storage import db
    path = tmp_path / "s.sqlite"
    shutil.copy(built_db["db"], path)
    opened, real = [], db.connect
    monkeypatch.setattr(db, "connect", lambda *a, **k: opened.append(real(*a, **k)) or opened[-1])
    assert cli.main(["--db", str(path), "status"]) == 0 and cli.main(["--db", str(path), "sources"]) == 0
    assert opened
    for conn in opened:
        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")


def test_ask_on_a_missing_database_reports_it_and_creates_nothing(tmp_path):
    from agri.agents import query_agent
    path = tmp_path / "missing.sqlite"
    result = query_agent.ask("q", db_path=path, logs_dir=tmp_path / "l")
    assert result["status"] == "failed" and "not found" in result["error"] and not path.exists()


@pytest.mark.parametrize("argv", [["status"], ["trace", "1"], ["query"]])
def test_cli_missing_database_is_a_message(argv, tmp_path, capsys, monkeypatch):
    from agri import cli
    monkeypatch.setattr(cli, "load_sample_queries", lambda: [{"id": "Q", "type": "t", "question": "?", "sql": "SELECT 1"}])
    assert cli.main(["--db", str(tmp_path / "missing_database.sqlite"), *argv]) == 1
    assert "missing_database.sqlite" in capsys.readouterr().out
    assert not list(tmp_path.glob("*.sqlite"))


def test_unwritable_log_folder_is_a_failed_result(tmp_path, inputs):
    from agri.orchestrator.supervisor import ingest
    blocker = tmp_path / "file"
    blocker.write_text("x")
    result = ingest(str(inputs["weather"]), source_id="SY01", db_path=tmp_path / "d.sqlite", logs_dir=blocker / "logs")
    assert result["status"] == "failed" and result["error"] and result["inserted"] == 0


def test_locked_automation_log_keeps_the_stored_result(tmp_path, inputs, monkeypatch):
    from agri.orchestrator import supervisor

    def locked(*args, **kwargs):
        raise PermissionError("file is open in another program")
    monkeypatch.setattr(supervisor, "write_automation_row", locked)
    result = supervisor.ingest(str(inputs["weather"]), source_id="SY01", db_path=tmp_path / "d.sqlite",
                               logs_dir=tmp_path / "l", context={"location": "Synthetic Alpha"})
    assert result["status"] == "complete" and result["inserted"] > 0 and "another program" in result["log_error"]


@pytest.mark.parametrize("content", ["no json here", "{broken", '{"values": ["x", 3]}'])
def test_bad_column_mapping_is_a_clear_error(content):
    from agri.agents.tabular_agent import parse_mapping
    with pytest.raises(ValueError, match="mapping"):
        parse_mapping(content)


def test_csv_encoding_utf16_is_read_and_others_are_named():
    from agri.agents.tabular_agent import read_table
    _, rows = read_table({"media_type": "csv", "raw": "जिल्हा,क्षेत्र\nअ,१\n".encode("utf-16")})
    assert rows[0] == ["जिल्हा", "क्षेत्र"]
    with pytest.raises(ValueError, match="UTF-8"):
        read_table({"media_type": "csv", "raw": "é,1".encode("latin-1")})


def test_unknown_id_fault_is_scored_as_handled(tmp_path):
    from eval.run_eval import fault_injection
    results = {r["fault"]: r for r in fault_injection(tmp_path)}
    assert results["unknown source id"]["handled"] and "Unknown source id" in results["unknown source id"]["error_logged"]


def test_danda_repair_keeps_roman_numeral_and_letter_labels():
    from agri.core.indic import fix_danda
    assert fix_danda("तक्ता I") == "तक्ता I" and fix_danda("वर्ग l आणि") == "वर्ग l आणि"
    assert fix_danda("वाढले आहे| पुढे") == "वाढले आहे। पुढे" and fix_danda("आहे |") == "आहे।" and fix_danda("आहेI") == "आहे।"


def test_unit_inside_a_word_after_a_vowel_sign_does_not_count():
    from agri.core.observation import _unit_written
    assert not _unit_written("टन", "कीटनाशक १२५")
    assert _unit_written("टन", "१२५ टन") and _unit_written("टन", "उत्पादन।टन") and _unit_written("टन", "१२ टनांचे")


def test_acronym_with_marathi_suffix_is_good_text():
    from agri.core.indic import text_layer_quality
    assert text_layer_quality("DNAचे GISवर (NDVIच्या) विश्लेषण केले", "mr") == 1.0
    assert text_layer_quality("हेüटर Zेŕ महाराęŐातील", "mr") < 0.75


def test_byte_order_mark_in_json_html_and_env(tmp_path, monkeypatch):
    from agri import config
    from agri.tools.fetcher.core import media_type_of
    bom = b"\xef\xbb\xbf"
    assert media_type_of("a.json", bom + b'{"a":1}') == "json" and media_type_of("a.htm", bom + b"<html>") == "html"
    monkeypatch.delenv("AGRI_T_BOM", raising=False)
    env = tmp_path / ".env"
    env.write_bytes(bom + b"AGRI_T_BOM=1\n")
    config._load_dotenv(env)
    import os
    assert os.environ.pop("AGRI_T_BOM", None) == "1"


def test_aes_pdf_with_empty_password_is_read():
    import pymupdf

    from agri.tools.pdf_extractor.core import read_pages
    doc = pymupdf.open()
    doc.new_page().insert_text((50, 60), "Net area sown was 125 ha in 2023-24")
    raw = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="", owner_pw="o")
    assert "125 ha" in read_pages(raw, ocr="never")[0]["text"]


def test_export_stays_inside_the_sandbox(built_db, tmp_path, capsys, monkeypatch):
    from agri import cli, config
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path))
    real = config.ROOT / "db" / "dump" / "agriculture.sql.gz"
    before = real.stat().st_mtime_ns if real.exists() else None
    assert cli.main(["--db", str(built_db["db"]), "export"]) == 0
    assert (tmp_path / "db" / "dump" / "agriculture.sql.gz").is_file()
    assert (real.stat().st_mtime_ns if real.exists() else None) == before


def test_build_resolves_manifest_paths_against_the_project(tmp_path, monkeypatch, capsys):
    from agri import cli, config
    from agri.orchestrator import supervisor
    from agri.tools.fetcher import core
    seen = []
    row = {"role": "corpus", "source_id": "SY01", "local_path": "data/raw/SY01/x.json"}
    monkeypatch.setattr(core, "read_manifest", lambda: [row])
    monkeypatch.setattr(supervisor, "ingest", lambda target, **kw: seen.append(target) or {
        "status": "complete", "proposed": 0, "inserted": 0, "duplicates": 0, "rejected": 0, "elapsed_seconds": 0})
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--db", str(tmp_path / "b.sqlite"), "build"]) == 0
    assert seen == [str(config.ROOT / "data/raw/SY01/x.json")]


@pytest.mark.parametrize("dpi", [72, 96])
def test_screen_dpi_metadata_does_not_upscale_large_text(dpi):
    import numpy as np

    from agri.tools.pdf_extractor.preprocess import scale_factor
    page = np.full((1500, 2000), 255, np.uint8)        # like a phone photo: large text, meaningless 72 dpi tag
    for left in range(100, 1800, 120):
        page[300:360, left:left + 40] = 0
    assert scale_factor(page, dpi) == 1.0 and scale_factor(page, 150) == 2.0


def test_grounding_is_fast_for_many_ungrounded_numbers():
    import time

    from agri.agents.query_agent import ungrounded_numbers
    answer = " ".join(str(10**6 + i * 7919) for i in range(60))
    evidence = [" ".join(str(i * 13 + 200) for i in range(400))]
    started = time.perf_counter()
    assert len(ungrounded_numbers(answer, evidence)) == 60
    assert time.perf_counter() - started < 3


@pytest.mark.parametrize("locator", ["xlsx:Synthetic!2C", "csv:row:x", "page:", "xlsx:Nope!A1", "json:/daily/zz/0"])
def test_malformed_locator_is_not_traceable(built_db, locator):
    from agri.storage import db
    from eval.run_eval import trace_back
    conn = db.connect(built_db["db"], read_only=True)
    source = {"xlsx": "EXT", "csv": "EXT", "page": "SY03", "json": "SY01"}[locator.split(":")[0]]
    suffix = {"xlsx": "%xlsx", "csv": "%csv", "page": "%pdf", "json": "%json"}[locator.split(":")[0]]
    row = conn.execute("""SELECT o.*, d.local_path FROM observations o JOIN documents d USING(document_id)
                          WHERE o.source_id=? AND d.local_path LIKE ?""", (source, suffix)).fetchone()
    conn.close()
    assert trace_back(dict(row, locator=locator)) is False


def test_export_closes_every_connection(built_db, tmp_path, capsys, monkeypatch):
    from agri import cli
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path))
    opened, real = [], sqlite3.connect
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **k: opened.append(real(*a, **k)) or opened[-1])
    assert cli.main(["--db", str(built_db["db"]), "export"]) == 0 and opened
    for conn in opened:
        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")


@pytest.mark.parametrize("content", [None, b"CREATE TABLE broken (", b"CREATE TABLE unrelated (a);"])
def test_restore_keeps_the_database_when_the_dump_is_bad(built_db, tmp_path, capsys, monkeypatch, content):
    from agri import cli
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path))
    target, dump = tmp_path / "live.sqlite", tmp_path / "bad.sql"
    shutil.copy(built_db["db"], target)
    before = target.read_bytes()
    if content is not None:
        dump.write_bytes(content)
    assert cli.main(["--db", str(target), "restore", "--force", "--dump", str(dump)]) == 1
    assert target.read_bytes() == before and sorted(p.name for p in tmp_path.glob("live*")) == ["live.sqlite"]
    assert "not restored" in capsys.readouterr().out


def test_backups_in_the_same_second_are_kept(built_db, tmp_path, monkeypatch):
    from agri import cli
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path))
    names = {cli._backup(built_db["db"]).name for _ in range(3)}
    assert len(names) == 3


@pytest.mark.parametrize("command", ["backup", "export"])
def test_commands_refuse_a_missing_database(command, tmp_path, capsys, monkeypatch):
    from agri import cli
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path))
    assert cli.main(["--db", str(tmp_path / "typo.sqlite"), command]) == 1
    assert not list(tmp_path.rglob("*.sqlite")) and not list(tmp_path.rglob("*.gz"))


def test_forced_build_with_nothing_to_rebuild_from_keeps_the_database(built_db, tmp_path, capsys, monkeypatch):
    from agri import cli
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path))
    target = tmp_path / "live.sqlite"
    shutil.copy(built_db["db"], target)
    before = target.read_bytes()
    assert cli.main(["--db", str(target), "build", "--force"]) == 1
    assert target.read_bytes() == before and "manifest" in capsys.readouterr().out


@pytest.mark.parametrize("raw", ["कल्पित अल्फा जिल्हा", "कल्पित अल्फा जिल्ह्यातील", "जि. कल्पित अल्फा", "कल्पित अल्फा तालुका"])
def test_marathi_place_words_are_ignored_when_resolving(built_db, raw):
    from agri.storage import db
    from agri.tools.location_resolver.core import LocationResolver
    conn = db.connect(built_db["db"], read_only=True)
    found = LocationResolver(conn).resolve(raw)
    conn.close()
    assert found == {"location_id": "D9001", "match": "alias_stripped"}


def test_weather_with_no_coordinates_says_so(tmp_path, capsys, monkeypatch):
    from agri import cli, config
    original = config.reference_path
    monkeypatch.setattr(config, "reference_path", lambda key: tmp_path / "absent" if key == "coordinates" else original(key))
    code = cli.main(["--db", str(tmp_path / "w.sqlite"), "weather", "--location", "all",
                     "--start", "2024-07-01", "--end", "2024-07-02"])
    assert code == 1 and "coordinates" in capsys.readouterr().out


@pytest.mark.parametrize("mapping", [{"header_row": "row two"}, {"header_row": -1}])
def test_unusable_table_header_row(mapping):
    from agri.agents.tabular_agent import parse_mapping
    with pytest.raises(ValueError, match="header_row"):
        parse_mapping(json.dumps(mapping))


def test_unusable_table_variable_type():
    from agri.agents.tabular_agent import parse_mapping
    with pytest.raises(ValueError, match="values"):
        parse_mapping(json.dumps({"values": [{"column": "B", "variable": ["area"]}]}))


@pytest.mark.parametrize("raw", [b"", b"\n\n", b",,,\n,,\n"])
def test_unusable_table_empty_csv(raw):
    from agri.agents.tabular_agent import read_table
    with pytest.raises(ValueError, match="no data"):
        read_table({"media_type": "csv", "raw": raw})


def test_weather_response_with_a_short_array_is_a_clear_error():
    from agri.profiles import open_meteo_daily
    raw = b'{"latitude": 1, "daily_units": {}, "daily": {"time": ["2024-07-01", "2024-07-02"], "precipitation_sum": [1]}}'
    with pytest.raises(ValueError, match="precipitation_sum"):
        open_meteo_daily.extract({"raw": raw, "source_id": "EXT"})


def test_weather_response_without_coordinates_has_a_missing_location(built_db):
    from types import SimpleNamespace

    from agri.agents.web_api_agent import WebApiAgent
    from agri.storage import db
    conn = db.connect(built_db["db"], read_only=True)
    ctx = SimpleNamespace(conn=conn, trace=SimpleNamespace(step=lambda *a, **k: None))
    agent = WebApiAgent.__new__(WebApiAgent)
    agent.ctx = ctx
    name = agent.locate_request({"uri": "", "raw": b'{"latitude": null, "longitude": null}'})
    conn.close()
    assert name == "missing"


def test_huge_pdf_page_is_rendered_at_a_lower_resolution(monkeypatch):
    import pymupdf

    from agri.tools.pdf_extractor import core
    monkeypatch.setattr(core, "MAX_RENDER_PIXELS", 1_000_000, raising=False)
    doc = pymupdf.open()
    doc.new_page(width=2000, height=1000)
    image, dpi = core._render(doc, 1)
    doc.close()
    assert image.width * image.height <= 1_010_000 and dpi < 300


@pytest.mark.parametrize("url", ["http://h.invalid/a/%2E%2E", "http://h.invalid/%2E", "http://h.invalid/a/..%2F"])
def test_safe_download_name(url):
    from agri.tools.fetcher.core import _safe_name
    assert _safe_name(url).strip("._")


def test_ask_with_an_unwritable_log_folder_is_a_failed_result(built_db, tmp_path):
    from agri.agents.query_agent import ask
    target, blocker = tmp_path / "live.sqlite", tmp_path / "not_a_folder"
    shutil.copy(built_db["db"], target)
    blocker.write_text("x")
    result = ask("synthetic question", db_path=target, logs_dir=blocker / "logs")
    assert result["status"] == "failed" and "Error" in result["error"]
    conn = sqlite3.connect(target)
    assert conn.execute("SELECT COUNT(*) FROM runs WHERE status='running'").fetchone()[0] == 0
    conn.close()


def test_failed_export_keeps_the_previous_dump(built_db, tmp_path, capsys, monkeypatch):
    from agri import cli
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path))
    assert cli.main(["--db", str(built_db["db"]), "export"]) == 0
    dump = cli._dump_path()
    before = dump.read_bytes()

    def disk_full(path, *args, **kwargs):
        dump.__class__(path).write_bytes(b"partial")
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(cli.gzip, "open", disk_full)
    assert cli.main(["--db", str(built_db["db"]), "export"]) == 1
    assert dump.read_bytes() == before and list(dump.parent.iterdir()) == [dump]
    assert "not exported" in capsys.readouterr().out


@pytest.mark.parametrize("folder", ["data #2", "a%20b", "50% done"])
def test_read_only_database_in_an_unusual_folder(tmp_path, folder):
    from agri.storage import db
    path = tmp_path / folder / "x.sqlite"
    path.parent.mkdir()
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE marker (a)")
    conn.close()
    conn = db.connect(path, read_only=True)
    assert conn.execute("SELECT COUNT(*) FROM marker").fetchone()[0] == 0
    conn.close()


def test_long_digit_run_in_a_quote_is_handled():
    from agri.core.observation import Observation, validate
    from agri.core.text import number_tokens
    garbage = "9" * 400
    assert "12" in number_tokens(f"{garbage} 12")
    obs = Observation(source_id="SY01", variable="area", value_raw="12", unit_raw="ha", locator="page:1",
                      quote=f"{garbage} area 12 ha", period_raw="2023-24")
    assert validate(obs, None).value == 12


def test_manifest_with_a_byte_order_mark_is_read(tmp_path, monkeypatch):
    from agri import config
    from agri.tools.fetcher.core import MANIFEST_FIELDS, read_manifest
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path))
    manifest = config.path("manifest")
    manifest.parent.mkdir(parents=True, exist_ok=True)
    row = "SY01,data/raw/SY01/x.csv,,,abc,1,csv,,,corpus"
    manifest.write_bytes(b"\xef\xbb\xbf" + (",".join(MANIFEST_FIELDS) + "\r\n" + row + "\r\n").encode())
    assert read_manifest()[0]["source_id"] == "SY01"


def test_export_verification_failure_is_reported(built_db, tmp_path, capsys, monkeypatch):
    from agri import cli
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path))
    monkeypatch.setattr(cli.gzip, "decompress", lambda data: b"CREATE TABLE observations (a);")
    assert cli.main(["--db", str(built_db["db"]), "export"]) == 1
    assert not cli._dump_path().exists() and "not exported" in capsys.readouterr().out


def test_sauvola_matches_the_float64_formula():
    import cv2
    import numpy as np

    from agri.tools.pdf_extractor.preprocess import sauvola

    def reference(gray, window, k):
        values = gray.astype(np.float64)
        mean = cv2.boxFilter(values, -1, (window, window), borderType=cv2.BORDER_REPLICATE)
        squares = cv2.boxFilter(values * values, -1, (window, window), borderType=cv2.BORDER_REPLICATE)
        std = np.sqrt(np.clip(squares - mean * mean, 0, None))
        return np.where(values > mean * (1 + k * (std / 128 - 1)), 255, 0).astype(np.uint8)

    rng = np.random.default_rng(1)
    text = np.full((400, 300), 230, np.uint8)
    text[30:370:40, 20:280:3] = 25
    images = [rng.integers(0, 256, (300, 200), dtype=np.uint8), np.tile(np.linspace(0, 255, 201).astype(np.uint8), (90, 1)),
              np.full((50, 50), 200, np.uint8), np.clip(text + rng.integers(0, 20, text.shape), 0, 255).astype(np.uint8),
              rng.random((60, 60)) * 255]
    for gray in images:
        for window, k in ((41, 0.2), (3, 0.5), (15, 0.1)):
            assert np.array_equal(sauvola(gray, window, k), reference(gray, window, k))


def test_tessdata_folder_with_a_space_reaches_tesseract(tmp_path, monkeypatch):
    from pathlib import Path

    import numpy as np
    import pytesseract.pytesseract as pt
    from packaging.version import Version

    from agri import config
    from agri.tools.pdf_extractor import ocr

    class Launched(Exception):
        pass

    seen = {}

    def popen(args, **kwargs):
        seen.update(args=list(args), env=dict(kwargs.get("env") or {}))
        raise Launched

    folder = tmp_path / "Program Files" / "tessdata"
    monkeypatch.setitem(config.settings()["ocr"], "tessdata_dir", str(folder))
    monkeypatch.setenv("TESSDATA_PREFIX", "unused")
    monkeypatch.setattr(pt.subprocess, "Popen", popen)
    monkeypatch.setattr(pt, "get_tesseract_version", lambda *a, **k: Version("5.3.0"))
    monkeypatch.setattr(ocr, "available_languages", lambda: frozenset({"eng"}))
    with pytest.raises(Launched):
        ocr.recognize(np.full((20, 20), 255, np.uint8), "eng", 6)
    args = seen["args"]
    effective = args[args.index("--tessdata-dir") + 1] if "--tessdata-dir" in args else seen["env"].get("TESSDATA_PREFIX")
    assert Path(effective) == folder and not any(a.startswith(("'", '"')) for a in args)


@pytest.mark.parametrize("lines", [["1\u00b2 Alpha 10 20", "2 Beta 30 40"], ["1 Alpha 10 20", "2 Beta 30 40", "5 6 2\u00b9"]])
def test_footnote_marker_on_a_serial_number(monkeypatch, lines):
    import pymupdf

    from agri.profiles import district_tables
    doc = pymupdf.open()
    page = doc.new_page()
    for number, line in enumerate(["Synthetic Abstract", "Area table 1 .", "1 2 3 4", *lines]):
        page.insert_text((50, 60 + 25 * number), line)
    spec = {"fingerprint": "Synthetic Abstract", "tables": [
        {"title": "Area table", "number": 1, "unit": "ha", "period": "2023-24", "columns": {3: "net_area_sown"}}]}
    monkeypatch.setattr(district_tables, "specs", lambda source_id: spec)
    _, found, _ = district_tables.extract({"media_type": "pdf", "raw": doc.tobytes()}, "SY03", "p")
    assert ("Beta", "30") in [(o.location_raw, o.value_raw) for o in found]
    assert district_tables._numbering(["1", "2", "3\u00b2"]) is None


def test_unit_check_is_fast_for_many_proposals_on_a_long_document():
    import time

    from agri.core.observation import Observation, validate
    page = "Net area sown 2023-24 was 45,678 ha in the district. जिल्ह्यातील क्षेत्र १२,३४५ हेक्टर.\n" * 30
    document = page * 300
    proposals = [Observation(source_id="SY01", variable="area", value_raw="45,678", unit_raw="ha", locator=f"page:1/llm:{i}",
                             quote="Net area sown 2023-24 was 45,678 ha", period_raw="2023-24", method="llm:x")
                 for i in range(200)]
    started = time.perf_counter()
    for obs in proposals:
        validate(obs, page, document)
    assert time.perf_counter() - started < 5      # was about 27 s: the whole text was normalised per proposal


def test_relative_tessdata_dir_is_resolved_against_the_project(monkeypatch, tmp_path):
    from pathlib import Path

    from agri import config
    from agri.tools.pdf_extractor import ocr
    monkeypatch.chdir(tmp_path)
    monkeypatch.setitem(config.settings()["ocr"], "tessdata_dir", "tessdata_best")
    assert Path(ocr.tessdata_dir()) == config.ROOT / "tessdata_best"
    monkeypatch.setitem(config.settings()["ocr"], "tessdata_dir", "")
    monkeypatch.setenv("TESSDATA_PREFIX", "relative/as/given")
    assert ocr.tessdata_dir() == "relative/as/given"
