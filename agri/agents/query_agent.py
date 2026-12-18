"""Query agent: answers questions about the database with LLM tool calling.

The model decides which tools to call (schema lookup, location lookup,
nearby districts, read-only SQL, provenance trace) and writes the answer;
fixed code enforces read-only SQL, row limits and the step budget.
Every tool call is traced like an ingestion run.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool

from .. import config
from ..llm.client import chat_model
from ..orchestrator.trace import Trace
from ..storage import db
from ..tools.location_resolver.core import LocationResolver, nearby_districts

SYSTEM = """You answer questions about Gujarat agriculture using a SQLite database. Always use the tools; never invent numbers.
Main view `facts` (one row per observation): obs_id, source_id, source_name, crop, variety, location (district/state/town name),
location_level ('state','district','town'), lgd_code, region (Saurashtra, Kutch, North/Central/South Gujarat), latitude, longitude,
period_raw, period_start, period_end (ISO dates), season (Kharif/Rabi/Summer or NULL), granularity, variable, value, unit,
locator, page, quote, source_uri.
Conventions:
- value is in the canonical unit in `unit` (area ha, production t, yield kg/ha, rainfall mm, temperature °C).
- Crop statistics by district: source_id='GJ01', location_level='district'. State totals: location_level='state'.
- Daily weather (ERA5 reanalysis, model-derived): source_id='GJ13', granularity='day'. IMD observed rainfall: source_id='GJ09'.
- District land use, rainfall 2018/2019, micro irrigation, cold storage, markets: source_id='GJ10'. micro_irrigation_area
  has 2018-19 rows and cumulative 2005-2019 rows (granularity='range').
- Crop varieties: source_id='GJ06' (JAU report) and 'GJ07' (NAU), variables pod_yield / kernel_yield / yield, column variety.
- Always filter variable before SUM or AVG; a weather location has many variables per day.
- Filter time with period_start/period_end, e.g. period_start >= '2024-07-01' AND period_end <= '2024-07-31'.
- Crop names are as in the source; check them with list_values before filtering. GJ01 totals over seasons and
  irrigation types are named 'Total <crop>' (e.g. 'Total Wheat', 'Total Cotton (Lint)', 'Total Groundnut'); seasonal
  rows use the plain name with season (crop='Groundnut', season='Kharif').
- GJ01 period_raw is '2023-24' for a whole agricultural year and '2023-24 Kharif' / '2023-24 Rabi' / '2023-24 Summer'
  for one season; filter GJ01 with period_raw.
- region is NULL for state rows: for totals by region use location_level='district' and GROUP BY region.
- Monthly totals of daily values: GROUP BY substr(period_start, 1, 7).
- Distance in km: haversine_km(lat1, lon1, lat2, lon2) is available in SQL.
- For provenance questions ('which source/page') call find_source_of_value and report source id, page or cell
  locator, the quote and the URL. Never invent an obs_id.
Example queries (patterns, adapt names and years):
- District values of one seasonal crop: SELECT location, value FROM facts WHERE source_id='GJ01' AND location_level='district'
  AND crop='Bajra' AND period_raw='2022-23 Kharif' AND variable='area'
- State total of a crop by year: SELECT period_raw, value FROM facts WHERE source_id='GJ01' AND location_level='state'
  AND crop='Total Rice' AND variable='production' AND period_raw IN ('2019-20','2022-23')
- Change between two years: SELECT a.location, b.value - a.value AS change FROM facts a JOIN facts b ON a.location_id=b.location_id
  WHERE a.source_id='GJ01' AND b.source_id='GJ01' AND a.location_level='district' AND a.crop='Total Bajra' AND b.crop='Total Bajra'
  AND a.variable='production' AND b.variable='production' AND a.period_raw='2018-19' AND b.period_raw='2021-22' ORDER BY change DESC
- Districts near a place: call districts_near, then filter facts with location IN (the names it returned).
- Ratio of two variables: join facts m and n on location_id with m.variable='...' and n.variable='...'.
- Highest variety value: SELECT variety, value, page, quote FROM facts WHERE source_id='GJ06' AND variable='kernel_yield'
  ORDER BY value DESC LIMIT 3
If a query fails or returns no rows, correct it and run it again; never answer with numbers you did not receive.
Answer in 1-4 sentences with the numbers, units, period and the source ids used."""

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
SCALES = (1, 1e2, 1e3, 1e5, 1e6, 1e7)     # as printed, hundreds, thousand, lakh, million, crore


def _numbers(text: str) -> list[tuple[float, int]]:
    """Numbers in a text as (value, decimals printed)."""
    found = []
    for token in NUMBER.findall(text or ""):
        token = token.replace(",", "").rstrip(".")
        try:
            found.append((float(token), len(token.split(".")[1]) if "." in token else 0))
        except ValueError:
            continue
    return found


def ungrounded_numbers(answer: str, evidence: list[str]) -> list[str]:
    """Numbers in the answer that cannot be traced to a tool result.

    A number is accepted if it equals (after the rounding it is printed with, or in lakh/thousand/... units)
    a number in a tool result or the question, or the difference / percentage change of two such numbers.
    Small integers (counts, ranks, days) and years are not checked."""
    values = sorted({v for text in evidence for v, _ in _numbers(text)})
    pairs = values[:400]
    missing = []
    for value, decimals in _numbers(answer):
        if decimals == 0 and (value <= 100 or 1900 <= value <= 2100):
            continue
        tol = 0.5 * 10 ** -decimals + 1e-9

        def close(x):
            return any(abs(value * scale - x) <= tol * scale for scale in SCALES)

        if any(close(x) for x in values):
            continue
        if any(close(b - a) or (a and close(100 * (b - a) / a)) or (b and close(100 * (b - a) / b)) or (b and close(100 * a / b))
               for i, a in enumerate(pairs) for b in pairs[i + 1:]):
            continue
        missing.append(f"{value:,.{decimals}f}")
    return missing


FILTER_COLUMNS = ("source_id", "location_level", "crop", "season", "variable", "period_raw", "granularity",
                  "location", "variety", "region", "unit")
CONDITION = re.compile(r"(?i)\b(?:(\w+)\.)?(" + "|".join(FILTER_COLUMNS) + r")\s*(=|like)\s*'([^']*)'")


def diagnose_empty(db_path, sql: str) -> str | None:
    """Explain an empty result: add the query's `column = 'value'` filters one at a time (per table alias) and report
    the first one that leaves no rows, with the values that do exist under the other filters."""
    groups: dict[str, list[tuple[str, str, str]]] = {}
    for alias, column, op, value in CONDITION.findall(sql):
        groups.setdefault(alias.lower(), []).append((column.lower(), "LIKE" if op.lower() == "like" else "=", value))
    order = {c: i for i, c in enumerate(FILTER_COLUMNS)}

    def where(conds):
        return " AND ".join(f"{c} {op} ?" for c, op, _ in conds) or "1=1"

    with _read_only(db_path) as conn:
        for conditions in groups.values():
            kept: list[tuple[str, str, str]] = []
            for cond in sorted(set(conditions), key=lambda c: order[c[0]]):
                if conn.execute(f"SELECT 1 FROM facts WHERE {where(kept + [cond])} LIMIT 1",
                                [v for *_, v in kept + [cond]]).fetchone():
                    kept.append(cond)
                    continue
                column, op, value = cond
                existing = [r[0] for r in conn.execute(
                    f"SELECT {column} FROM facts WHERE {where(kept)} GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT 15",
                    [v for *_, v in kept])]
                context = ", ".join(f"{c} {o} '{v}'" for c, o, v in kept) or "no other filter"
                return (f"No rows because of {column} {op} '{value}': with {context} the existing {column} values "
                        f"are {existing}. Use one of these and run the query again.")
    return None


def _read_only(conn_path) -> sqlite3.Connection:
    return db.connect(conn_path, read_only=True)


def build_tools(db_path, resolver_conn):
    resolver = LocationResolver(resolver_conn)

    @tool
    def get_schema() -> str:
        """Describe each source in `facts`: its variables (with units), location levels, granularities and
        example period_raw values."""
        with _read_only(db_path) as conn:
            sources = {}
            for r in conn.execute("SELECT s.source_id, s.name, COUNT(o.obs_id) n FROM sources s "
                                  "JOIN observations o USING(source_id) GROUP BY 1"):
                sid = r["source_id"]

                def one(sql):
                    return [x[0] for x in conn.execute(sql, (sid,))]
                sources[sid] = {
                    "name": r["name"], "rows": r["n"],
                    "variables": [f"{v} ({u})" for v, u in conn.execute(
                        "SELECT DISTINCT variable, unit FROM observations WHERE source_id=? ORDER BY 1", (sid,))],
                    "location_levels": one("SELECT DISTINCT location_level FROM facts WHERE source_id=?"),
                    "granularity": one("SELECT DISTINCT granularity FROM facts WHERE source_id=?"),
                    "period_raw_examples": one("SELECT DISTINCT period_raw FROM facts WHERE source_id=? LIMIT 6")}
        return json.dumps(sources, ensure_ascii=False)

    @tool
    def list_values(column: str, source_id: str = "", crop: str = "", variable: str = "") -> str:
        """Distinct values of one column of `facts` (crop, variable, location, season, period_raw, variety, region),
        optionally only where source_id / crop / variable equal the given values."""
        if column not in {"crop", "variable", "location", "season", "period_raw", "variety", "region"}:
            return "column not allowed"
        filters = [(n, v) for n, v in (("source_id", source_id), ("crop", crop), ("variable", variable)) if v]
        where = (" WHERE " + " AND ".join(f"{n}=?" for n, _ in filters)) if filters else ""
        sql = f"SELECT {column} v FROM facts{where} GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT 120"
        with _read_only(db_path) as conn:
            values = [r["v"] for r in conn.execute(sql, [v for _, v in filters])]
        return json.dumps({"column": column, "values": values or "none for these filters"}, ensure_ascii=False)

    @tool
    def find_location(name: str) -> str:
        """Resolve a place name (any spelling, Gujarati, town) to its location row (district, LGD code, region, coordinates)."""
        found = resolver.resolve(name)
        if not found["location_id"]:
            return json.dumps({"found": False, "name": name})
        row = resolver_conn.execute("SELECT * FROM locations WHERE location_id=?", (found["location_id"],)).fetchone()
        parent = resolver_conn.execute("SELECT name FROM locations WHERE location_id=?", (row["parent_id"],)).fetchone()
        return json.dumps({**dict(row), "parent": parent["name"] if parent else None, "match": found["match"]},
                          ensure_ascii=False)

    @tool
    def districts_near(name: str, radius_km: float) -> str:
        """Districts whose headquarters are within radius_km of a place."""
        found = resolver.resolve(name)
        if not found["location_id"]:
            return "place not found"
        return json.dumps(nearby_districts(resolver_conn, found["location_id"], radius_km), ensure_ascii=False)

    seen_ids: set[int] = set()

    @tool
    def run_sql(sql: str) -> str:
        """Run ONE read-only SELECT query on the database (view `facts`, tables observations, locations, sources). Max 200 rows."""
        statement = sql.strip().rstrip(";")
        if not re.match(r"(?is)^\s*(select|with)\b", statement) or ";" in statement:
            return "Only a single SELECT/WITH statement is allowed."
        if re.search(r"(?i)\b(sum|avg)\s*\(", statement) and not re.search(r"(?i)\bvariable\b", statement):
            return ("SQL error: SUM/AVG over facts without a filter on variable mixes different quantities "
                    "(e.g. rainfall and temperature); add variable = '...' and run it again.")
        try:
            with _read_only(db_path) as conn:
                cursor = conn.execute(statement)
                rows = cursor.fetchmany(200)
                columns = [d[0] for d in cursor.description]
        except sqlite3.Error as exc:
            return (f"SQL error: {exc}. Only the view `facts` and the tables observations, locations, sources exist; "
                    "correct the query and run it again.")
        if "obs_id" in columns:
            index = columns.index("obs_id")
            seen_ids.update(r[index] for r in rows if isinstance(r[index], int))
        if not rows:
            return json.dumps({"columns": columns, "rows": [], "row_count": 0,
                               "diagnosis": diagnose_empty(db_path, statement) or
                               "No rows. Check crop, location and period_raw spellings with list_values and run a "
                               "corrected query."}, ensure_ascii=False)
        return json.dumps({"columns": columns, "rows": [list(r) for r in rows], "row_count": len(rows)},
                          ensure_ascii=False, default=str)

    @tool
    def find_source_of_value(variable: str, location: str, period: str = "", crop: str = "", variety: str = "") -> str:
        """Provenance search: find stored values by description and return where each came from
        (source, document URL, page or cell locator, exact quote). Use for 'which source/page' questions about one
        described value. For 'highest/lowest/top' questions use run_sql with ORDER BY value and select page, quote.
        variable: a database variable such as production, area, yield, pod_yield, kernel_yield, rainfall,
        net_area_sown, micro_irrigation_area, cold_storage_capacity, market_committees (see get_schema)."""
        return json.dumps(search_provenance(db_path, resolver, variable, location, period, crop, variety),
                          ensure_ascii=False, default=str)

    @tool
    def trace_provenance(obs_id: int) -> str:
        """Provenance of one obs_id that appeared in an earlier run_sql result (source, URL, page/cell, quote)."""
        if obs_id not in seen_ids:
            return "Unknown obs_id: only ids returned by run_sql can be traced. Use find_source_of_value instead."
        return json.dumps(provenance(db_path, obs_id), ensure_ascii=False, default=str)

    return [get_schema, list_values, find_location, districts_near, run_sql, find_source_of_value,
            trace_provenance]


def _best_variables(words: set[str]) -> list[str]:
    """Variables whose name shares the most words with the request (e.g. 'micro irrigation area')."""
    scored = []
    for name in config.variables():
        parts = set(name.split("_"))
        score = len(parts & words)
        if score:
            scored.append((score, -len(parts), name))
    if not scored:
        return []
    best = max(scored)[:2]
    return [n for s, l, n in scored if (s, l) == best]


def search_provenance(db_path, resolver, variable, location, period="", crop="", variety="") -> list | str:
    words = set(re.findall(r"[a-z0-9]+", f"{variable} {crop}".lower().replace("_", " ")))
    names = [variable] if variable in config.variables() else _best_variables(words)
    if not names:
        return "No variable matches; call get_schema to see variable names."
    found = resolver.resolve(location) if location else {"location_id": None}
    sql = f"SELECT obs_id FROM facts WHERE variable IN ({','.join('?' * len(names))})"
    params = list(names)
    if found["location_id"]:
        sql += " AND location_id = ?"
        params.append(found["location_id"])
    if period:
        sql += " AND period_raw LIKE ?"
        params.append(f"%{period.strip()}%")
    if variety:
        sql += " AND variety LIKE ?"
        params.append(f"%{variety.strip()}%")
    with _read_only(db_path) as conn:
        crops = {r[0].lower() for r in conn.execute("SELECT DISTINCT crop FROM observations")}
        if crop and crop.lower() in crops:   # ignore 'crop' text that is really part of the variable
            sql += " AND lower(crop) = ?"
            params.append(crop.lower())
        ids = [r[0] for r in conn.execute(sql + " ORDER BY obs_id LIMIT 5", params)]
    if not ids:
        return "No matching stored value. Try list_values to check spellings."
    return [provenance(db_path, i) for i in ids]


def provenance(db_path, obs_id: int) -> dict:
    with _read_only(db_path) as conn:
        row = conn.execute(
            """SELECT o.obs_id, o.source_id, s.name source_name, o.crop, o.variety, o.location_raw, o.period_raw,
                      o.variable, o.value_raw, o.unit_raw, o.value, o.unit, o.locator, o.page, o.quote, o.method,
                      d.uri, d.local_path, d.document_id sha256, d.retrieved_at, o.run_id
               FROM observations o JOIN sources s USING(source_id) JOIN documents d ON d.document_id=o.document_id
               WHERE o.obs_id=?""", (obs_id,)).fetchone()
    return dict(row) if row else {"error": f"no observation {obs_id}"}


def ask(question: str, *, db_path=None, logs_dir=None, max_steps: int = 12, max_corrections: int = 3) -> dict:
    db_path = db_path or config.path("database")
    started = time.perf_counter()
    conn = db.connect(db_path)
    run_id = str(uuid.uuid4())
    db.start_run(conn, run_id, f"ask: {question}")
    trace = Trace(conn, run_id, logs_dir)
    result = {"run_id": run_id, "question": question, "answer": None, "sql": [], "status": "failed",
              "trace_file": str(trace.file)}
    try:
        tools = {t.name: t for t in build_tools(db_path, conn)}
        model = chat_model(num_ctx=config.settings()["llm"].get("query_num_ctx")).bind_tools(list(tools.values()))
        messages = [SystemMessage(SYSTEM), HumanMessage(question)]
        trace.step("query_agent", "route", "start", decided_by="user", arguments={"question": question})
        evidence = [question]
        corrections = 0
        last_sql_empty = False
        done_calls = set()
        for _ in range(max_steps):
            t0 = time.perf_counter()
            response = model.invoke(messages)
            calls = response.tool_calls or []
            trace.step("query_agent", "llm", "plan", decided_by="model",
                       result={"tool_calls": [c["name"] for c in calls], "text": (response.content or "")[:300]},
                       duration_ms=int((time.perf_counter() - t0) * 1000))
            messages.append(response)
            if not calls:
                answer = response.content.strip()
                missing = ungrounded_numbers(answer, evidence)
                sql_in_answer = bool(re.search(r"(?is)\bselect\b.+\bfrom\s+facts\b", answer))
                problem = bool(missing or last_sql_empty or not answer or sql_in_answer)
                trace.step("query_agent", "validate", "check_answer_numbers", decided_by="rule",
                           result={"ungrounded": missing, "last_query_empty": last_sql_empty, "empty": not answer},
                           status="failed" if problem else "ok")
                if sql_in_answer:
                    feedback = ("Your answer contains SQL instead of results. Run the query with the run_sql tool, "
                                "then answer with the numbers it returns.")
                elif missing:
                    feedback = (f"Check failed: the numbers {', '.join(missing)} in your answer do not appear in any "
                                "query result (counts and names from list_values are not data). Use only numbers "
                                "returned by run_sql or find_source_of_value. If a query failed or returned no rows, "
                                "correct it and run it again.")
                elif last_sql_empty:
                    feedback = ("Your last query returned no rows, which usually means a wrong crop, period_raw or "
                                "variable name rather than missing data. Check the names with list_values or "
                                "get_schema, run a corrected query, then answer.")
                else:
                    feedback = "Your answer was empty. Call the tools you need, then answer the question."
                if problem and corrections < max_corrections:
                    corrections += 1
                    messages.append(HumanMessage(feedback))
                    continue
                if missing:
                    result["unverified_numbers"] = missing
                    answer = f"[Unverified: {', '.join(missing)} not found in the query results] {answer}"
                result["answer"] = answer
                break
            for call in calls:
                name = call["name"]
                t0 = time.perf_counter()
                key = f"{name}:{json.dumps(call['args'], sort_keys=True, default=str)}"
                if name not in tools:
                    output, status = f"Unknown tool {name}", "failed"
                elif key in done_calls:
                    output, status = ("You already made exactly this call; its result is above. "
                                      "Use it or make a different call."), "failed"
                else:
                    done_calls.add(key)
                    try:
                        output = tools[name].invoke(call["args"])
                        status = "failed" if output.startswith(("SQL error", "Only a single")) else "ok"
                    except Exception as exc:   # wrong arguments from the model: report to it instead of failing
                        output, status = f"Tool error: {type(exc).__name__}: {str(exc)[:300]}", "failed"
                if name == "run_sql":
                    result["sql"].append(call["args"].get("sql"))
                    last_sql_empty = '"row_count": 0' in output
                trace.step("query_agent", "tool", name, decided_by="model", arguments=call["args"],
                           result={"output": output[:1500]}, status=status,
                           duration_ms=int((time.perf_counter() - t0) * 1000))
                if name != "list_values":   # names and counts, not data
                    evidence.append(output[:6000])
                messages.append(ToolMessage(content=output[:6000], tool_call_id=call["id"]))
        if result["answer"] is None:
            raise RuntimeError(f"No answer within {max_steps} model steps")
        result["status"] = "complete"
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
        trace.step("query_agent", "error", "ask_failed", result={"error": result["error"]}, status="failed")
    finally:
        result["elapsed_seconds"] = round(time.perf_counter() - started, 2)
        result["trajectory"] = trace.trajectory()
        db.finish_run(conn, run_id, status=result["status"], agent="query_agent", error=result.get("error"),
                      tool_calls=trace.tool_calls, llm_calls=trace.llm_calls)
        conn.close()
    return result
