"""Command-line interface (python run.py <command>). See docs/USER_MANUAL.md."""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import yaml

from . import config
from .storage import db


def _print(data, as_json: bool):
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))


def _summary_line(r: dict) -> str:
    line = (f"{r['status'].upper():8} {r.get('source_id') or '-':5} {r.get('agent') or '-':14} "
            f"proposed={r['proposed']} inserted={r['inserted']} duplicates={r['duplicates']} "
            f"rejected={r['rejected']} llm_calls={r.get('llm_calls', 0)} {r['elapsed_seconds']}s")
    return line + (f"\n         error: {r['error']}" if r.get("error") else "")


# ------------------------------------------------------------------ commands
def cmd_ingest(args):
    from .orchestrator.supervisor import ingest
    results = []
    for target in args.targets:
        r = ingest(target, source_id=args.source_id, db_path=args.db, use_llm=not args.no_llm, router=args.router,
                   extractor_backend=args.extractor, adapter=False if args.no_adapter else None,
                   manual_note=args.note or "", max_llm_units=args.max_units)
        results.append(r)
        print(f"{Path(str(target)).name[:60]:60} {_summary_line(r)}")
        print(f"         trace: {r['trace_file']}")
        if args.verbose:
            for item in r["rejections"][:10]:
                print(f"         rejected {item['locator']}: {item['reason']}")
    _print(results, args.json)
    return 0 if all(r["status"] == "complete" for r in results) else 1


def cmd_weather(args):
    from .orchestrator.supervisor import ingest
    from .tools.open_meteo.core import fetch
    conn = db.connect(args.db)
    db.init_db(conn)
    if args.location.lower() == "all":
        rows = conn.execute("SELECT name, latitude, longitude FROM locations WHERE level='district' "
                            "AND latitude IS NOT NULL ORDER BY name").fetchall()
    else:
        from .tools.location_resolver.core import LocationResolver
        found = LocationResolver(conn).resolve(args.location)
        if not found["location_id"]:
            print(f"Unknown location: {args.location}")
            return 1
        rows = conn.execute("SELECT name, latitude, longitude FROM locations WHERE location_id=?",
                            (found["location_id"],)).fetchall()
    conn.close()
    failures = 0
    for row in rows:
        try:
            saved = fetch(dict(row), args.start, args.end)
        except Exception as exc:
            print(f"{row['name']:20} FETCH FAILED {type(exc).__name__}: {exc}")
            failures += 1
            continue
        r = ingest(saved["local_path"], source_id="GJ13", db_path=args.db, use_llm=False,
                   context={"location": row["name"]})
        print(f"{row['name']:20} {_summary_line(r)}")
        failures += r["status"] != "complete"
    return 1 if failures else 0


def cmd_imd(args):
    from .orchestrator.supervisor import ingest
    from .tools.fetcher.core import acquire
    url = config.sources()["GJ09"]["data_url"]
    saved = acquire(url, "GJ09", filename=f"imd_daily_rainfall_{datetime.now():%Y-%m-%d}.pdf")
    r = ingest(saved["local_path"], source_id="GJ09", db_path=args.db, use_llm=False)
    print(_summary_line(r))
    return 0 if r["status"] == "complete" else 1


def cmd_build(args):
    """Rebuild the database from every corpus file listed in data/manifest.csv (offline)."""
    from .orchestrator.supervisor import ingest
    from .tools.fetcher.core import read_manifest
    target = Path(args.db) if args.db else config.path("database")
    if target.exists():
        if not args.force:
            print(f"{target} exists. Use --force to rebuild it (a backup is made first).")
            return 1
        backup = _backup(target)
        print(f"Backup: {backup}")
        target.unlink()
    rows = [r for r in read_manifest() if r["role"] == "corpus"]
    order = {"GJ14": 0, "GJ01": 1, "GJ10": 2, "GJ09": 3, "GJ13": 4, "GJ06": 5, "GJ07": 6}
    rows.sort(key=lambda r: (order.get(r["source_id"], 9), r["local_path"]))
    failed = skipped = 0
    for row in rows:
        r = ingest(row["local_path"], source_id=row["source_id"], db_path=target, use_llm=not args.no_llm,
                   extractor_backend=args.extractor, max_llm_units=args.max_units)
        needs_llm = args.no_llm and "LLM extraction is disabled" in (r.get("error") or "")
        if needs_llm:
            skipped += 1
            print(f"{Path(row['local_path']).name[:48]:48} SKIPPED  needs the LLM extractor (run without --no-llm)")
            continue
        print(f"{Path(row['local_path']).name[:48]:48} {_summary_line(r)}")
        failed += r["status"] != "complete"
    print(f"Built {target}: {len(rows)} inputs, {failed} failed, {skipped} skipped (need the LLM)")
    return 1 if failed else 0


def cmd_ask(args):
    from .agents.query_agent import ask
    r = ask(args.question, db_path=args.db)
    if args.json:
        _print(r, True)
    else:
        print(r["answer"] if r["status"] == "complete" else f"FAILED: {r.get('error')}")
        for sql in r["sql"]:
            print(f"\nSQL: {sql}")
        print(f"\ntrace: {r['trace_file']}  ({r['elapsed_seconds']}s)")
    return 0 if r["status"] == "complete" else 1


def load_sample_queries() -> list[dict]:
    with (config.ROOT / "db" / "sample_queries.yaml").open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)["queries"]


def cmd_query(args):
    """Run the fixed SQL of the 10 sample queries (no LLM needed)."""
    queries = load_sample_queries()
    if args.id and args.id.lower() != "all":
        queries = [q for q in queries if q["id"].lower() == args.id.lower()]
    conn = db.connect(args.db, read_only=True)
    for q in queries:
        rows = [dict(r) for r in conn.execute(q["sql"])]
        print(f"\n[{q['id']}] ({q['type']}) {q['question']}")
        for row in rows[: args.limit]:
            print("   ", json.dumps(row, ensure_ascii=False, default=str))
        if len(rows) > args.limit:
            print(f"    ... {len(rows)} rows")
    return 0


def cmd_trace(args):
    from .agents.query_agent import provenance
    info = provenance(args.db or config.path("database"), args.obs_id)
    for key, value in info.items():
        print(f"{key:14} {value}")
    return 0 if "error" not in info else 1


def cmd_sources(args):
    conn = db.connect(args.db)
    db.init_db(conn)
    rows = conn.execute("""SELECT s.source_id, s.name, s.url, s.modality, s.agent, s.status, s.language,
                           s.license_status, COUNT(o.obs_id) AS observations
                           FROM sources s LEFT JOIN observations o USING(source_id)
                           GROUP BY s.source_id ORDER BY s.source_id""").fetchall()
    for r in rows:
        print(f"{r['source_id']:5} {r['status']:10} {r['agent']:14} {r['observations']:>7}  {r['license_status']:12} {r['name'][:60]}")
    if args.export:
        inventory = {s["id"] for s in config.inventory_sources()}
        path = config.ROOT / "docs" / "source_agent_map.csv"
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["source_id", "source_name", "source_url", "phase1_modality", "agent", "status",
                             "language", "license_status", "observations", "notes"])
            notes = {s["id"]: s.get("notes", "") for s in config.inventory_sources()}
            for r in rows:
                if r["source_id"] in inventory:
                    writer.writerow([r["source_id"], r["name"], r["url"], r["modality"], r["agent"], r["status"],
                                     r["language"], r["license_status"], r["observations"], notes[r["source_id"]]])
        print(f"Exported {path}")
    return 0


def cmd_status(args):
    conn = db.connect(args.db, read_only=True)
    print("observations by source:")
    for r in conn.execute("SELECT source_id, agent, COUNT(*) n, MIN(period_start) first, MAX(period_end) last "
                          "FROM observations GROUP BY 1,2 ORDER BY 1"):
        print(f"  {r['source_id']:5} {r['agent']:14} {r['n']:>7}  {r['first']} .. {r['last']}")
    print("runs:", dict(conn.execute("SELECT COUNT(*) total, SUM(status='complete') complete, "
                                     "SUM(status='failed') failed FROM runs WHERE input NOT LIKE 'ask:%'").fetchone()))
    return 0


def _backup(path: Path) -> Path:
    folder = config.path("backups")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{path.stem}_{datetime.now():%Y%m%d_%H%M%S}.sqlite"
    source, copy = sqlite3.connect(path), sqlite3.connect(target)
    try:
        source.backup(copy)
    finally:  # close explicitly: Windows cannot delete or replace a file that is still open
        source.close()
        copy.close()
    return target


def cmd_backup(args):
    print(f"Backup written: {_backup(Path(args.db) if args.db else config.path('database'))}")
    return 0


def cmd_export(args):
    """Write the compressed SQL dump (db/dump/agriculture.sql.gz) and verify it restores."""
    source = Path(args.db) if args.db else config.path("database")
    conn = sqlite3.connect(source)
    dump = "\n".join(conn.iterdump()) + "\n"
    count = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
    conn.close()
    target = config.ROOT / "db" / "dump" / "agriculture.sql.gz"
    target.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(target, "wt", encoding="utf-8", compresslevel=9) as handle:
        handle.write(dump)
    restored = sqlite3.connect(":memory:")
    restored.executescript(gzip.decompress(target.read_bytes()).decode("utf-8"))
    assert restored.execute("SELECT COUNT(*) FROM observations").fetchone()[0] == count
    assert restored.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    print(f"Exported {count} observations to {target} ({target.stat().st_size / 1e6:.1f} MB), restore verified")
    return 0


def cmd_restore(args):
    target = Path(args.db) if args.db else config.path("database")
    if target.exists() and not args.force:
        print(f"{target} exists. Use --force to replace it (a backup is made first).")
        return 1
    if target.exists():
        print(f"Backup: {_backup(target)}")
        target.unlink()
    source = Path(args.dump) if args.dump else config.ROOT / "db" / "dump" / "agriculture.sql.gz"
    script = gzip.decompress(source.read_bytes()).decode("utf-8") if source.suffix == ".gz" else source.read_text("utf-8")
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target)
    conn.executescript(script)
    count = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
    ok = conn.execute("PRAGMA integrity_check").fetchone()[0]
    conn.close()
    print(f"Restored {count} observations into {target} (integrity: {ok})")
    return 0 if ok == "ok" else 1


def cmd_check_licenses(args):
    """List each source's licence status and flag files that must not be redistributed."""
    from .tools.fetcher.core import read_manifest
    problems = 0
    for entry in config.inventory_sources():
        print(f"{entry['id']:5} {entry['license_status']:13} {entry.get('license_note', '')}")
    import subprocess
    for row in read_manifest():
        meta = config.sources().get(row["source_id"], {})
        if meta.get("license_status") != "restricted":
            continue
        ignored = subprocess.run(["git", "check-ignore", "-q", row["local_path"]], cwd=config.ROOT).returncode == 0
        if ignored:
            print(f"OK: {row['local_path']} (restricted) is kept locally and ignored by Git")
        else:
            print(f"WARNING: {row['local_path']} is from a restricted source but is not ignored by Git")
            problems += 1
    print("OK: no restricted files in the corpus" if not problems else f"{problems} restricted file(s)")
    return 1 if problems else 0


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="run.py", description="Gujarat agriculture multi-agent information system")
    parser.add_argument("--db", help="SQLite database path (default from configs/settings.yaml)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ingest", help="Process files or URLs through the multi-agent pipeline")
    p.add_argument("targets", nargs="+", help="Local file(s) or URL(s)")
    p.add_argument("--source-id", help="Inventory source id (e.g. GJ10); detected automatically if omitted")
    p.add_argument("--no-llm", action="store_true", help="Profiles only; never call the LLM")
    p.add_argument("--router", choices=["rule", "llm"], default="rule", help="Who picks the agent")
    p.add_argument("--extractor", choices=["ollama", "hf"], help="LLM extraction backend")
    p.add_argument("--no-adapter", action="store_true", help="With --extractor hf: use the base model only")
    p.add_argument("--max-units", type=int, default=12, help="Max pages/blocks sent to the LLM per document")
    p.add_argument("--note", help="Record a manual intervention for this run")
    p.add_argument("--json", action="store_true")
    p.add_argument("-v", "--verbose", action="store_true")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("weather", help="Download and ingest Open-Meteo daily weather (GJ13)")
    p.add_argument("--location", required=True, help="District/town name or 'all' (all district HQs)")
    p.add_argument("--start", required=True)
    p.add_argument("--end", required=True)
    p.set_defaults(func=cmd_weather)

    p = sub.add_parser("imd", help="Download and ingest today's IMD daily district rainfall report (GJ09)")
    p.set_defaults(func=cmd_imd)

    p = sub.add_parser("build", help="Rebuild the database from all corpus files in data/manifest.csv")
    p.add_argument("--force", action="store_true")
    p.add_argument("--no-llm", action="store_true", help="skip documents that need the LLM extractor")
    p.add_argument("--extractor", choices=["ollama", "hf"], help="LLM extraction backend")
    p.add_argument("--max-units", type=int, default=12)
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("ask", help="Ask a question in plain English (query agent, needs Ollama)")
    p.add_argument("question")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_ask)

    p = sub.add_parser("query", help="Run the 10 sample queries (fixed SQL, no LLM)")
    p.add_argument("id", nargs="?", default="all")
    p.add_argument("--limit", type=int, default=10)
    p.set_defaults(func=cmd_query)

    p = sub.add_parser("trace", help="Show where one stored value came from")
    p.add_argument("obs_id", type=int)
    p.set_defaults(func=cmd_trace)

    p = sub.add_parser("sources", help="List sources; --export writes docs/source_agent_map.csv")
    p.add_argument("--export", action="store_true")
    p.set_defaults(func=cmd_sources)

    sub.add_parser("status", help="Database summary").set_defaults(func=cmd_status)
    sub.add_parser("backup", help="Copy the database to backups/").set_defaults(func=cmd_backup)
    sub.add_parser("export", help="Write and verify db/dump/agriculture.sql.gz").set_defaults(func=cmd_export)
    p = sub.add_parser("restore", help="Create the database from the SQL dump")
    p.add_argument("--dump")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_restore)
    sub.add_parser("check-licenses", help="Licence status of every source").set_defaults(func=cmd_check_licenses)

    args = parser.parse_args(argv)
    return args.func(args)
