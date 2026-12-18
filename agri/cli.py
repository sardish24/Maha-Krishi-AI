"""Command-line interface (python run.py <command>). See docs/USER_MANUAL.md."""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import sqlite3
import sys
import zlib
from contextlib import closing
from datetime import datetime
from pathlib import Path

import yaml

from . import config
from .i18n import t
from .storage import db


def _print(data, as_json: bool):
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))


def _summary_line(r: dict) -> str:
    line = (f"{r['status'].upper():8} {r.get('source_id') or '-':5} {r.get('agent') or '-':14} "
            f"proposed={r['proposed']} inserted={r['inserted']} duplicates={r['duplicates']} "
            f"rejected={r['rejected']} llm_calls={r.get('llm_calls', 0)} {r['elapsed_seconds']}s")
    return line + ("\n" + t("error_line", error=r["error"]) if r.get("error") else "")


def _missing_database(args) -> bool:
    """Print a message for read commands run before anything was ingested."""
    path = Path(args.db) if args.db else config.path("database")
    if path.is_file():
        return False
    print(t("db_missing", path=path))
    return True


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
        print(t("trace_line", path=r["trace_file"]))
        if args.verbose:
            for item in r["rejections"][:10]:
                print(t("rejected_line", **item))
    _print(results, args.json)
    return 0 if all(r["status"] == "complete" for r in results) else 1


def _role(role: str) -> str | None:
    """Source id assigned to a role in the state profile; prints what is missing if unassigned."""
    source_id = config.state_profile()["source_roles"][role]
    if not source_id:
        print(t("role_unset", role=role))
    return source_id


def cmd_weather(args):
    from .orchestrator.supervisor import ingest
    from .tools.open_meteo.core import fetch
    source_id = _role("weather_api")
    if not source_id:
        return 1
    conn = db.connect(args.db)
    db.init_db(conn)
    if args.location.lower() == "all":
        rows = conn.execute("SELECT name, latitude, longitude FROM locations WHERE level='district' "
                            "AND latitude IS NOT NULL ORDER BY name").fetchall()
    else:
        from .tools.location_resolver.core import LocationResolver
        found = LocationResolver(conn).resolve(args.location)
        if not found["location_id"]:
            print(t("unknown_location", location=args.location))
            conn.close()
            return 1
        rows = conn.execute("SELECT name, latitude, longitude FROM locations WHERE location_id=?",
                            (found["location_id"],)).fetchall()
    conn.close()
    rows = [r for r in rows if r["latitude"] is not None]
    if not rows:
        print(t("no_coordinates", location=args.location))
        return 1
    failures = 0
    for row in rows:
        try:
            saved = fetch(dict(row), args.start, args.end)
        except Exception as exc:
            print(t("fetch_failed", name=row["name"], kind=type(exc).__name__, error=exc))
            failures += 1
            continue
        r = ingest(saved["local_path"], source_id=source_id, db_path=args.db, use_llm=False,
                   context={"location": row["name"]})
        print(f"{row['name']:20} {_summary_line(r)}")
        failures += r["status"] != "complete"
    return 1 if failures else 0


def cmd_imd(args):
    from .orchestrator.supervisor import ingest
    from .tools.fetcher.core import acquire
    source_id = _role("daily_rainfall")
    if not source_id:
        return 1
    url = config.sources().get(source_id, {}).get("data_url")
    if not url:
        print(t("no_data_url", source=source_id))
        return 1
    saved = acquire(url, source_id, filename=f"imd_daily_rainfall_{datetime.now():%Y-%m-%d}.pdf")
    r = ingest(saved["local_path"], source_id=source_id, db_path=args.db, use_llm=False)
    print(_summary_line(r))
    return 0 if r["status"] == "complete" else 1


def cmd_build(args):
    """Rebuild the database from every corpus file listed in data/manifest.csv (offline)."""
    from .orchestrator.supervisor import ingest
    from .tools.fetcher.core import read_manifest
    target = Path(args.db) if args.db else config.path("database")
    rows = [r for r in read_manifest() if r["role"] == "corpus"]
    if not rows:
        print(t("nothing_to_build"))
        return 1
    if target.exists():
        if not args.force:
            print(t("db_exists_rebuild", path=target))
            return 1
        backup = _backup(target)
        print(t("backup", path=backup))
        target.unlink()
    order = {sid: i for i, sid in enumerate(config.state_profile()["source_roles"]["build_order"])}
    rows.sort(key=lambda r: (order.get(r["source_id"], len(order)), r["local_path"]))
    failed = skipped = 0
    for row in rows:
        r = ingest(str(config.ROOT / row["local_path"]), source_id=row["source_id"], db_path=target, use_llm=not args.no_llm,
                   extractor_backend=args.extractor, max_llm_units=args.max_units)
        needs_llm = args.no_llm and "LLM extraction is disabled" in (r.get("error") or "")
        if needs_llm:
            skipped += 1
            print(t("build_skipped", name=Path(row["local_path"]).name[:48]))
            continue
        print(f"{Path(row['local_path']).name[:48]:48} {_summary_line(r)}")
        failed += r["status"] != "complete"
    print(t("build_done", path=target, inputs=len(rows), failed=failed, skipped=skipped))
    return 1 if failed else 0


def cmd_ask(args):
    from .agents.query_agent import ask
    r = ask(args.question, db_path=args.db)
    if args.json:
        _print(r, True)
    else:
        print(r["answer"] if r["status"] == "complete" else t("failed", error=r.get("error")))
        for sql in r["sql"]:
            print(f"\nSQL: {sql}")
        print(t("ask_trace", path=r["trace_file"], seconds=r["elapsed_seconds"]))
    return 0 if r["status"] == "complete" else 1


def load_sample_queries() -> list[dict]:
    with (config.ROOT / "db" / "sample_queries.yaml").open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)["queries"] or []


def cmd_query(args):
    """Run the fixed SQL of the sample queries (no LLM needed)."""
    queries = load_sample_queries()
    if not queries:
        print(t("no_queries"))
        return 0
    if args.id and args.id.lower() != "all":
        queries = [q for q in queries if q["id"].lower() == args.id.lower()]
    if _missing_database(args):
        return 1
    conn = db.connect(args.db, read_only=True)
    for q in queries:
        rows = [dict(r) for r in conn.execute(q["sql"])]
        print(f"\n[{q['id']}] ({q['type']}) {q['question']}")
        for row in rows[: args.limit]:
            print("   ", json.dumps(row, ensure_ascii=False, default=str))
        if len(rows) > args.limit:
            print(t("more_rows", count=len(rows)))
    conn.close()
    return 0


def cmd_trace(args):
    if _missing_database(args):
        return 1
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
    conn.close()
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
        print(t("exported", path=path))
    waiting = [s["id"] for s in config.inventory_sources() if not s.get("approved")]
    if waiting:
        print(t("sources_pending", ids=", ".join(waiting)))
    return 0


def cmd_status(args):
    if _missing_database(args):
        return 1
    with closing(db.connect(args.db, read_only=True)) as conn:
        _print_status(conn)
    _print_setup()
    return 0


def _print_status(conn) -> None:
    print(t("status_observations"))
    for r in conn.execute("SELECT source_id, agent, COUNT(*) n, MIN(period_start) first, MAX(period_end) last "
                          "FROM observations GROUP BY 1,2 ORDER BY 1"):
        print(f"  {r['source_id']:5} {r['agent']:14} {r['n']:>7}  {r['first']} .. {r['last']}")
    print(t("status_runs", runs=dict(conn.execute(
        "SELECT COUNT(*) total, SUM(status='complete') complete, "
        "SUM(status='failed') failed FROM runs WHERE input NOT LIKE 'ask:%'").fetchone())))


def _print_setup() -> None:
    """OCR installation and unfilled state-profile values, so gaps are never silent."""
    from .tools.pdf_extractor import ocr
    languages = config.state_profile()["language"]["ocr_languages"]
    try:
        ocr.require_languages(languages)
        state = t("status_ocr_ok")
    except Exception as exc:
        state = str(exc)
    print(t("status_ocr", languages=languages, tessdata=ocr.tessdata_dir() or "default", state=state))
    gaps = config.profile_gaps()
    if gaps:
        print(t("status_gaps", keys=", ".join(gaps)))


def _backup(path: Path) -> Path:
    folder = config.path("backups")
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"{path.stem}_{datetime.now():%Y%m%d_%H%M%S}"
    target, number = folder / f"{stem}.sqlite", 1
    while target.exists():
        number += 1
        target = folder / f"{stem}_{number}.sqlite"
    source, copy = sqlite3.connect(path), sqlite3.connect(target)
    try:
        source.backup(copy)
    finally:  # close explicitly: Windows cannot delete or replace a file that is still open
        source.close()
        copy.close()
    return target


def cmd_backup(args):
    if _missing_database(args):
        return 1
    print(t("backup_written", path=_backup(Path(args.db) if args.db else config.path("database"))))
    return 0


def _dump_path() -> Path:
    path = config.path("dump")
    return path.with_name(path.name + ".gz")


def cmd_export(args):
    """Write the compressed SQL dump (db/dump/agriculture.sql.gz) and verify it restores."""
    if _missing_database(args):
        return 1
    source = Path(args.db) if args.db else config.path("database")
    conn = sqlite3.connect(source)
    dump = "\n".join(conn.iterdump()) + "\n"
    count = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
    conn.close()
    target = _dump_path()
    staged = target.with_name(target.name + ".writing")    # the previous dump is replaced only after verification
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(staged, "wt", encoding="utf-8", compresslevel=9) as handle:
            handle.write(dump)
        with closing(sqlite3.connect(":memory:")) as restored:
            restored.executescript(gzip.decompress(staged.read_bytes()).decode("utf-8"))
            copied = restored.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
            check = restored.execute("PRAGMA integrity_check").fetchone()[0]
        if copied != count or check != "ok":
            raise sqlite3.DatabaseError(f"dump does not restore: {copied} of {count} observations, integrity {check}")
        staged.replace(target)
    except (OSError, sqlite3.Error) as exc:
        print(t("export_failed", path=target, error=f"{type(exc).__name__}: {exc}"))
        return 1
    finally:
        if staged.is_file():
            staged.unlink()
    print(t("export_done", count=count, path=target, size=target.stat().st_size / 1e6))
    return 0


def _load_dump(source: Path, into: Path) -> int:
    """Create `into` from a SQL dump and return its observation count; raises if the dump is unusable."""
    script = gzip.decompress(source.read_bytes()).decode("utf-8") if source.suffix == ".gz" else source.read_text("utf-8")
    into.parent.mkdir(parents=True, exist_ok=True)
    into.unlink(missing_ok=True)
    with closing(sqlite3.connect(into)) as conn:
        conn.executescript(script)
        conn.commit()
        count = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
        check = conn.execute("PRAGMA integrity_check").fetchone()[0]
    if check != "ok":
        raise sqlite3.DatabaseError(f"integrity check failed: {check}")
    return count


def cmd_restore(args):
    target = Path(args.db) if args.db else config.path("database")
    if target.exists() and not args.force:
        print(t("db_exists_replace", path=target))
        return 1
    source = Path(args.dump) if args.dump else _dump_path()
    staged = target.with_name(target.name + ".restoring")    # load and verify here; replace the target only at the end
    try:
        count = _load_dump(source, staged)
        if target.exists():
            print(t("backup", path=_backup(target)))
        staged.replace(target)
    except (OSError, EOFError, UnicodeDecodeError, sqlite3.Error, zlib.error) as exc:
        print(t("restore_failed", path=target, error=f"{type(exc).__name__}: {exc}"))
        return 1
    finally:
        staged.unlink(missing_ok=True)
    print(t("restored", count=count, path=target, ok="ok"))
    return 0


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
            print(t("restricted_ok", path=row["local_path"]))
        else:
            print(t("restricted_warning", path=row["local_path"]))
            problems += 1
    print(t("restricted_none") if not problems else t("restricted_count", count=problems))
    return 1 if problems else 0


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="run.py", description=config.state_profile()["identity"]["package_description"])
    parser.add_argument("--db", help=t("help_db"))
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ingest", help=t("help_ingest"))
    p.add_argument("targets", nargs="+", help=t("help_targets"))
    p.add_argument("--source-id", help=t("help_source_id"))
    p.add_argument("--no-llm", action="store_true", help=t("help_no_llm"))
    p.add_argument("--router", choices=["rule", "llm"], default="rule", help=t("help_router"))
    p.add_argument("--extractor", choices=["ollama", "hf"], help=t("help_extractor"))
    p.add_argument("--no-adapter", action="store_true", help=t("help_no_adapter"))
    p.add_argument("--max-units", type=int, default=12, help=t("help_max_units"))
    p.add_argument("--note", help=t("help_note"))
    p.add_argument("--json", action="store_true")
    p.add_argument("-v", "--verbose", action="store_true")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("weather", help=t("help_weather"))
    p.add_argument("--location", required=True, help=t("help_location"))
    p.add_argument("--start", required=True)
    p.add_argument("--end", required=True)
    p.set_defaults(func=cmd_weather)

    p = sub.add_parser("imd", help=t("help_imd"))
    p.set_defaults(func=cmd_imd)

    p = sub.add_parser("build", help=t("help_build"))
    p.add_argument("--force", action="store_true")
    p.add_argument("--no-llm", action="store_true", help=t("help_build_no_llm"))
    p.add_argument("--extractor", choices=["ollama", "hf"], help=t("help_extractor"))
    p.add_argument("--max-units", type=int, default=12)
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("ask", help=t("help_ask"))
    p.add_argument("question")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_ask)

    p = sub.add_parser("query", help=t("help_query"))
    p.add_argument("id", nargs="?", default="all")
    p.add_argument("--limit", type=int, default=10)
    p.set_defaults(func=cmd_query)

    p = sub.add_parser("trace", help=t("help_trace"))
    p.add_argument("obs_id", type=int)
    p.set_defaults(func=cmd_trace)

    p = sub.add_parser("sources", help=t("help_sources"))
    p.add_argument("--export", action="store_true")
    p.set_defaults(func=cmd_sources)

    sub.add_parser("status", help=t("help_status")).set_defaults(func=cmd_status)
    sub.add_parser("backup", help=t("help_backup")).set_defaults(func=cmd_backup)
    sub.add_parser("export", help=t("help_export")).set_defaults(func=cmd_export)
    p = sub.add_parser("restore", help=t("help_restore"))
    p.add_argument("--dump")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_restore)
    sub.add_parser("check-licenses", help=t("help_licenses")).set_defaults(func=cmd_check_licenses)

    args = parser.parse_args(argv)
    return args.func(args)
