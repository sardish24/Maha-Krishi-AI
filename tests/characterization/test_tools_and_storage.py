"""Config, storage, trace, fetcher, scrapers, resolver, weather, LLM glue and profiles (no network, no model)."""
import copy
import csv
import json
import sqlite3
import sys
import types

import pymupdf
import pytest
import requests

from agri import config, i18n, profiles
from agri.core import observation
from agri.llm import client, prompts
from agri.orchestrator.trace import Trace, write_automation_row
from agri.profiles import district_tables, open_meteo_daily
from agri.storage import db
from agri.tools.dynamic_scraper import core as dynamic
from agri.tools.fetcher import core as fetcher
from agri.tools.llm_extractor import core as extractor
from agri.tools.location_resolver import core as resolver
from agri.tools.open_meteo import core as weather
from agri.tools.smart_scraper import core as smart
from agri.tools.static_scraper import core as static


# ---------------------------------------------------------------- config
def test_settings_environment_overrides(monkeypatch):
    for name, value in {"OLLAMA_BASE_URL": "http://h:1", "OLLAMA_MODEL": "m", "EXTRACTOR_BACKEND": "hf",
                        "ADAPTER_PATH": "a", "HF_TOKEN": "t"}.items():
        monkeypatch.setenv(name, value)
    config.settings.cache_clear()
    try:
        data = config.settings()
        assert (data["llm"]["base_url"], data["llm"]["model"]) == ("http://h:1", "m")
        assert data["extractor"]["backend"] == "hf" and data["extractor"]["adapter_path"] == "a"
        assert data["secrets"] == {"data_gov_in_api_key": "", "hf_token": "t"}
    finally:
        monkeypatch.undo()
        config.settings.cache_clear()


def test_dotenv_reader(tmp_path, monkeypatch):
    monkeypatch.setenv("AGRI_T_SET", "real")
    monkeypatch.delenv("AGRI_T_NEW", raising=False)
    env = tmp_path / ".env"
    env.write_text('# c\nAGRI_T_SET=file\nAGRI_T_NEW = "q=1"\nbroken\n', encoding="utf-8")
    config._load_dotenv(env)
    config._load_dotenv(tmp_path / "absent")
    import os
    assert os.environ["AGRI_T_SET"] == "real" and os.environ.pop("AGRI_T_NEW") == "q=1"


def test_sandboxed_paths(monkeypatch, tmp_path):
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path))
    assert tmp_path in config.path("logs").parents
    assert config.ROOT in config.path("database").parents
    monkeypatch.delenv("AGRI_SANDBOX")
    assert config.ROOT in config.path("logs").parents


@pytest.mark.parametrize("change,message", [
    (lambda p: None, None),
    (lambda p: p.pop("seasons"), "section 'seasons' is missing"),
    (lambda p: p["state"].pop("aliases"), "lacks"),
    (lambda p: p["state"].update(bbox={"lat_min": 2, "lat_max": 1, "lon_min": 0, "lon_max": 1}), "below the maximums"),
    (lambda p: p["state"].update(bbox={"lat_min": 2}), "needs lat_min"),
    (lambda p: p["state"].update(bbox=None), None),
])
def test_profile_validation(change, message):
    profile = copy.deepcopy(config.state_profile())
    change(profile)
    if message is None:
        config._check_profile(profile, "p")
    else:
        with pytest.raises(config.ProfileError, match=message):
            config._check_profile(profile, "p")
    with pytest.raises(config.ProfileError, match="mapping"):
        config._check_profile([], "p")


def test_manifest_entry_defaults_and_errors():
    entry = config._manifest_entry({"id": "X1"}, "m")
    assert {k: entry[k] for k in ("name", "url", "modality", "language", "agent", "status", "license_status",
                                  "license_note")} == {
        "name": "TODO(data)", "url": "TODO(data)", "modality": "pdf", "language": "English",
        "agent": "document_agent", "status": "pending", "license_status": "gov_unstated", "license_note": "TODO(data)"}
    for bad, message in [({}, "no id"), ({"id": "a", "format": "doc"}, "format"),
                         ({"id": "a", "approved": True}, "approved"), ({"id": "a", "status": "x"}, "status")]:
        with pytest.raises(config.ProfileError, match=message):
            config._manifest_entry(bad, "m")
    assert config._manifest_entry({"id": "a", "approved": True, "robots_checked": "yes", "license": "open-x"}, "m")


def test_duplicate_manifest_ids(monkeypatch, tmp_path):
    path = tmp_path / "synthetic_dupes.yaml"
    path.write_text("sources:\n  - {id: A}\n  - {id: A}\n", encoding="utf-8")
    monkeypatch.setattr(config, "reference_path", lambda key: path)
    config._inventory.cache_clear()
    try:
        with pytest.raises(config.ProfileError, match="duplicate"):
            config._inventory()
    finally:
        monkeypatch.undo()
        config._inventory.cache_clear()


def test_registries():
    assert set(config.sources()) >= {"SY01", "SY04", "EXT", "LGD"}
    assert [s["id"] for s in config.inventory_sources()] == ["SY01", "SY02", "SY03", "SY04"]
    assert sorted(config.districts()) == [9001, 9002] and "rainfall" in config.variables()
    assert observation.crop_synonyms()["rice"] == "Rice"


def test_i18n_fallbacks(monkeypatch):
    monkeypatch.setenv("AGRI_UI_LANG", " MR ")
    assert i18n.language() == "mr" and i18n.t("no_queries") != i18n.catalog("en")["no_queries"]
    monkeypatch.setenv("AGRI_UI_LANG", "zz")
    assert i18n.t("no_queries") == i18n.catalog("en")["no_queries"]
    monkeypatch.setenv("AGRI_UI_LANG", "")
    assert i18n.language() == "en"
    with pytest.raises(KeyError):
        i18n.t("no_such_key")
    assert set(i18n.catalog("mr")) <= set(i18n.catalog("en"))


# ---------------------------------------------------------------- storage and trace
def test_database_seed(tmp_path):
    conn = db.connect(tmp_path / "d" / "s.sqlite")
    db.init_db(conn)
    db.init_db(conn)                                   # idempotent
    rows = {r["location_id"]: dict(r) for r in conn.execute("SELECT * FROM locations")}
    assert sorted(rows) == ["D9001", "D9002", "T0001", "T0002", "T0003", "XS"]
    assert (rows["D9001"]["latitude"], rows["T0003"]["parent_id"]) == (10.5, "D9001")
    assert db.missing_marker() == "missing" and len(db.utc_now()) == 25
    with pytest.raises(sqlite3.OperationalError):
        db.connect(tmp_path / "d" / "s.sqlite", read_only=True).execute("DELETE FROM locations")
    with pytest.raises(sqlite3.OperationalError):
        db.connect(tmp_path / "absent.sqlite", read_only=True)


@pytest.mark.parametrize("problem", ["unlisted_district", "unknown_town_district"])
def test_seed_rejects_inconsistent_reference_files(tmp_path, monkeypatch, problem):
    if problem == "unlisted_district":
        monkeypatch.setattr(config, "districts", lambda: {9001: config._load(config.reference_path("districts"))[9001]})
        expected = "missing from the district list"
    else:
        towns = tmp_path / "synthetic_towns.csv"
        towns.write_text("Location Name,Parent District,Classification Type,Latitude,Longitude\nV,Nowhere,Town,11,51\n",
                         encoding="utf-8")
        original = config.reference_path
        monkeypatch.setattr(config, "reference_path", lambda key: towns if key == "coordinates" else original(key))
        expected = "unknown district"
    with pytest.raises(ValueError, match=expected):
        db.init_db(db.connect(tmp_path / "x.sqlite"))


def test_bounding_box_defaults_to_the_globe(monkeypatch):
    assert db.bounding_box() == (10.0, 12.0, 50.0, 52.0)
    monkeypatch.setitem(config.state_profile()["state"], "bbox", None)
    assert db.bounding_box() == (-90.0, 90.0, -180.0, 180.0) and "@LAT_MIN@" not in db.schema_sql()


def test_resolver(built_db):
    conn = db.connect(built_db["db"], read_only=True)
    names = resolver.LocationResolver(conn)
    assert names.resolve("Old Alpha")["location_id"] == "D9001"
    assert names.resolve("Synthetic Beta district")["match"] == "alias_stripped"
    assert names.resolve("Synthetc Beta") == {"location_id": "D9002", "match": "fuzzy:syntheticbeta"}
    assert names.resolve("Nowhere")["match"] == "unresolved" and names.resolve("NA")["match"] == "missing"
    assert resolver.resolve(conn, "Synthetic Village")["location_id"].startswith("T")
    town = resolver.resolve(conn, "Synthetic Village")["location_id"]
    assert resolver.district_of(conn, town) == resolver.district_of(conn, "D9001") == "D9001"
    assert resolver.district_of(conn, "XS") is None and resolver.district_of(conn, "zz") is None
    assert resolver.describe(conn, "zz") is None
    assert [d["location_id"] for d in resolver.nearby_districts(conn, "D9001", 500)] == ["D9002"]
    assert resolver.nearby_districts(conn, "D9001", 10) == [] and resolver.nearby_districts(conn, "XS", 500) == []


def test_trace_records_steps_and_failures(tmp_path):
    conn = db.connect(tmp_path / "t.sqlite")
    db.init_db(conn)
    db.start_run(conn, "r1", "in", "note")
    trace = Trace(conn, "r1", tmp_path / "logs")
    with trace.timed("a", "tool", "ok") as step:
        step["result"] = {"n": 1}
    with pytest.raises(KeyError), trace.timed("a", "llm", "bad"):
        raise KeyError("x")
    assert (trace.tool_calls, trace.llm_calls, trace.trajectory()) == (1, 1, ["tool:ok"])
    lines = [json.loads(x) for x in trace.file.read_text(encoding="utf-8").splitlines()]
    assert [x["status"] for x in lines] == ["ok", "failed"] and lines[1]["result"]["error"] == "KeyError: 'x'"
    db.finish_run(conn, "r1", status="complete")
    row = conn.execute("SELECT * FROM runs").fetchone()
    assert row["manual_intervention"] == 1 and row["finished_at"]
    write_automation_row({"run_id": "r1", "extra": 1}, tmp_path / "logs")
    write_automation_row({"run_id": "r2"}, tmp_path / "logs")
    with (tmp_path / "logs" / "automation_log.csv").open(encoding="utf-8") as handle:
        assert [r["run_id"] for r in csv.DictReader(handle)] == ["r1", "r2"]


# ---------------------------------------------------------------- fetcher and scrapers
class Response:
    def __init__(self, status=200, content=b"", text="", payload=None):
        self.status_code, self.content, self.text, self.payload = status, content, text, payload
        self.ok = status < 400

    def raise_for_status(self):
        if not self.ok:
            raise requests.HTTPError(str(self.status_code))

    def json(self):
        if self.payload is None:
            raise ValueError("no json")
        return self.payload


@pytest.fixture
def http(monkeypatch):
    calls = []

    def install(response):
        monkeypatch.setattr(requests, "get", lambda url, **kw: (calls.append((url, kw)), response)[1])
        return calls
    monkeypatch.setitem(config.settings()["http"], "min_seconds_between_requests", 0)
    fetcher._last_request.clear()
    return install


def test_http_get_policy(http, monkeypatch):
    calls = http(Response(content=b"ok"))
    assert fetcher.http_get("http://h.test/a", headers={"X": "1"}).content == b"ok"
    assert calls[0][1]["headers"] == {"User-Agent": "synthetic-tests/1.0", "X": "1"}
    slept = []
    monkeypatch.setitem(config.settings()["http"], "min_seconds_between_requests", 30)
    monkeypatch.setattr(fetcher.time, "sleep", slept.append)
    fetcher.http_get("http://h.test/b")
    assert 0 < slept[0] <= 30
    for status, error in [(429, PermissionError), (500, requests.HTTPError)]:
        http(Response(status=status))
        with pytest.raises(error):
            fetcher.http_get(f"http://other{status}.test/")
    monkeypatch.setitem(config.settings()["http"], "max_download_mb", 0)
    http(Response(content=b"x"))
    with pytest.raises(ValueError, match="exceeds"):
        fetcher.http_get("http://big.test/")


def test_acquire_stores_once_and_keeps_changed_files(tmp_path, monkeypatch, http):
    monkeypatch.setenv("AGRI_SANDBOX", str(tmp_path))
    source = tmp_path / "synthetic_in.csv"
    source.write_text("a,b\n1,2\n", encoding="utf-8")
    first = fetcher.acquire(str(source), "SY03")
    assert first["media_type"] == "csv" and first["retrieved_at"] is None
    fetcher.acquire(str(source), "SY03")
    assert len(fetcher.read_manifest()) == 1
    source.write_text("a,b\n3,4\n", encoding="utf-8")
    second = fetcher.acquire(str(source), "SY03")
    assert second["local_path"] != first["local_path"] and len(fetcher.read_manifest()) == 2
    again = fetcher.acquire(second["local_path"], "SY03")          # already inside the corpus
    assert again["local_path"] == second["local_path"] and len(fetcher.read_manifest()) == 2
    http(Response(content=b'{"a":1}'))
    remote = fetcher.acquire("http://h.test/x/data.json", "SY01")
    assert remote["media_type"] == "json" and remote["retrieved_at"] and remote["uri"].startswith("http")
    with pytest.raises(FileNotFoundError):
        fetcher.acquire(str(tmp_path / "none"), "SY03")


def test_static_and_smart_scrapers(http, monkeypatch):
    http(Response(text="<nav>n</nav><main><p>crop   text</p></main>"))
    assert static.static_scraper("http://h.test/") == "crop text"
    http(Response(text="<p>a</p>\n\n<p>b</p>"))
    assert static.static_scraper("http://h.test/") == "a\nb"
    assert static._clean_text("") == dynamic._clean_text("") == ""
    monkeypatch.setattr(smart, "playwright_scraper", lambda url, timeout=60: "rendered")
    monkeypatch.setattr(smart, "static_scraper", lambda url, timeout=60: "short")
    assert smart.scrape_with_fallback("u") == "rendered"
    monkeypatch.setattr(smart, "static_scraper", lambda url, timeout=60: "crop " * 300)
    assert smart.scrape_with_fallback("u").startswith("crop")


def test_dynamic_scraper_with_and_without_playwright(monkeypatch):
    class Page:
        goto = wait_for_timeout = lambda self, *a, **k: None
        evaluate = lambda self, script: "a   b\n\n\n c "

    class Browser:
        new_page = lambda self: Page()
        close = lambda self: None

    class Session:
        chromium = types.SimpleNamespace(launch=lambda headless: Browser())
        __enter__ = lambda self: self
        __exit__ = lambda self, *a: False

    package = types.ModuleType("playwright")
    module = types.ModuleType("playwright.sync_api")
    module.sync_playwright = Session
    monkeypatch.setitem(sys.modules, "playwright", package)
    monkeypatch.setitem(sys.modules, "playwright.sync_api", module)
    assert dynamic.playwright_scraper("u") == "a b\n\n c"
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
    with pytest.raises(ImportError, match="Playwright is required"):
        dynamic.playwright_scraper("u")


# ---------------------------------------------------------------- weather
def test_weather_request_validation(monkeypatch):
    url = weather.request_url(11, 51, "2024-07-01", "2024-07-02")
    assert "latitude=11" in url and "start_date=2024-07-01" in url and "precipitation_unit=mm" in url
    for start, end, message in [("2024-07-02", "2024-07-01", "before start"), ("1939-01-01", "1939-01-02", "1940"),
                                ("2000-01-01", "2024-01-01", "At most")]:
        with pytest.raises(ValueError, match=message):
            weather.request_url(11, 51, start, end)


def test_weather_fetch(monkeypatch):
    seen = {}
    monkeypatch.setattr(weather, "acquire", lambda url, sid, filename: seen.update(sid=sid, name=filename) or seen)
    location = {"name": "Synthetic Alpha", "latitude": 11, "longitude": 51}
    assert weather.fetch(location, "2024-07-01", "2024-07-02") == {
        "sid": "SY01", "name": "open_meteo_synthetic_alpha_2024-07-01_2024-07-02.json"}
    monkeypatch.setitem(config.state_profile()["source_roles"], "weather_api", None)
    with pytest.raises(ValueError, match="TODO"):
        weather.fetch(location, "2024-07-01", "2024-07-02")
    assert open_meteo_daily.SOURCE_ID == "EXT"
    with pytest.raises(AttributeError):
        open_meteo_daily.NOPE


def test_open_meteo_profile_edges():
    def document(payload):
        return {"media_type": "json", "raw": json.dumps(payload).encode(), "source_id": "SY01"}
    good = {"latitude": 1, "daily": {"time": ["2024-07-01"], "precipitation_sum": [None]}, "daily_units": {}}
    assert open_meteo_daily.matches(document(good)) and not open_meteo_daily.matches(document([1]))
    assert not open_meteo_daily.matches({"media_type": "json", "raw": b"{"})
    assert open_meteo_daily.extract(document(good))[1][0].value_raw == "missing"
    with pytest.raises(ValueError, match="quota"):
        open_meteo_daily.extract(document({"error": True, "reason": "quota"}))
    with pytest.raises(ValueError, match="no daily data"):
        open_meteo_daily.extract(document({"daily": {}, "daily_units": {}}))
    assert open_meteo_daily.requested_coordinates("http://h/?latitude=1.5&longitude=2") == (1.5, 2.0)
    assert open_meteo_daily.requested_coordinates(None) is None
    assert profiles.matching(document(good), agent="tabular_agent") == []


# ---------------------------------------------------------------- LLM glue
def test_ollama_availability_and_chat_model(http, monkeypatch):
    model = client.model_name()
    for response, expected in [(Response(payload={"models": [{"name": model}]}), True),
                               (Response(payload={"models": []}), False), (Response(), False),
                               (Response(status=500, payload={}), False)]:
        http(response)
        assert client.ollama_available() is expected
    with pytest.raises(client.LLMUnavailable):
        client.chat_model()
    monkeypatch.setattr(client, "ollama_available", lambda: True)
    chat = client.chat_model(json_mode=True, num_ctx=99)
    assert (chat.model, chat.num_ctx, chat.format) == (model, 99, "json")


def test_extractor_backends(monkeypatch):
    reply = types.SimpleNamespace(content="{}")
    monkeypatch.setattr(client, "chat_model", lambda **kw: types.SimpleNamespace(invoke=lambda messages: reply))
    assert extractor.generate([{"role": "user", "content": "x"}], backend="ollama") == ("{}", f"llm:{client.model_name()}")
    with pytest.raises(ValueError, match="Unknown extractor backend"):
        extractor.generate([], backend="zz")
    monkeypatch.setitem(sys.modules, "torch", types.ModuleType("torch"))
    monkeypatch.setattr(extractor, "adapter_location", lambda: "")
    with pytest.raises(ValueError, match="No LoRA adapter"):
        extractor.generate([], backend="hf", adapter=True)


def test_adapter_location_and_prompt(tmp_path, monkeypatch):
    settings = config.settings()["extractor"]
    monkeypatch.setitem(settings, "adapter_path", str(tmp_path))
    monkeypatch.setitem(settings, "adapter_repo", None)
    assert extractor.adapter_location() == ""
    (tmp_path / "adapter_config.json").write_text("{}")
    assert extractor.adapter_location() == str(tmp_path)
    system, user = prompts.extraction_messages("Src", "page:1", "TEXT", "ctx")
    assert system["role"] == "system" and "Synthetic State" in system["content"] and "TEXT" in user["content"]


def test_extract_unit_maps_fields(monkeypatch):
    raw = json.dumps({"observations": [{"variable": " yield ", "value": "5 kg/ha", "quote": "q"}]})
    monkeypatch.setattr(extractor, "generate", lambda messages, backend, adapter: (raw, "llm:x"))
    found, info = extractor.extract_unit("SY03", "n", {"locator": "page:3", "text": "t" * 10, "page": 3})
    obs = found[0]
    assert (obs.variable, obs.value_raw, obs.unit_raw, obs.locator, obs.location_raw, obs.page) == (
        "yield", "5", "kg/ha", "page:3/llm:1", "missing", 3)
    assert info["proposed"] == 1 and info["chars"] == 10


# ---------------------------------------------------------------- district tables
def table_pdf() -> bytes:
    """Synthetic two-page table: layout A on page 1, its continuation (layout B) on page 2."""
    pages = [["Synthetic Abstract", "Area table 1 .", "1 2 3 4", "1 Alpha 10 20", "2 Beta 30", "TOTAL 40 50"],
             ["Area table 1 .", "5 6 1", "60 70 1", "80 90 7", "100 110"]]
    doc = pymupdf.open()
    for lines in pages:
        page = doc.new_page()
        for number, line in enumerate(lines):
            page.insert_text((50, 60 + 25 * number), line)
    return doc.tobytes()


def test_district_tables(monkeypatch):
    spec = {"fingerprint": "Synthetic Abstract", "tables": [
        {"title": "Area table", "number": 1, "unit": "ha", "period": "2023-24",
         "columns": {3: "net_area_sown", 4: {"variable": "net_area_sown", "measure": "m"}, 5: "net_area_sown"}}]}
    monkeypatch.setattr(district_tables, "specs", lambda source_id: spec)
    document = {"media_type": "pdf", "raw": table_pdf()}
    assert district_tables.matches(document, "SY03")
    assert not district_tables.matches({"media_type": "csv"}, "SY03")
    assert not district_tables.matches({"media_type": "pdf", "raw": b"nope"}, "SY03")
    units, found, rejected = district_tables.extract(document, "SY03", "p")
    assert [u["locator"] for u in units] == ["page:1", "page:2"]
    assert [(o.location_raw, o.value_raw, o.qualifiers["column"]) for o in found] == [
        ("Alpha", "10", 3), ("Alpha", "20", 4), ("Synthetic State", "40", 3), ("Synthetic State", "50", 4),
        ("Alpha", "60", 5), ("Synthetic State", "100", 5)]
    assert [r["reason"] for r in rejected] == ["1 values for 2 numbered columns",
                                               "Continuation row without a matching district row"]
    spec["tables"][0]["title"] = "Absent"
    with pytest.raises(ValueError, match="no table rows"):
        district_tables.extract(document, "SY03", "p")


def test_district_table_helpers(monkeypatch, tmp_path):
    assert district_tables._numbering("7 8 9 1".split()) == [7, 8, 9, 1]
    assert district_tables._numbering("20 21 22".split()) is None and district_tables._numbering(["1", "a", "3"]) is None
    assert district_tables._column_spec({"columns": {}}, 3) is None
    path = tmp_path / "synthetic_specs.yaml"
    path.write_text("SY03: {fingerprint: x}\n", encoding="utf-8")
    monkeypatch.setattr(config, "reference_path", lambda key: path)
    assert district_tables.specs("SY03") == {"fingerprint": "x"}
