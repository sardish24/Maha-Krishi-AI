"""Run the sample queries (db/sample_queries.yaml) and write or check their expected results.

  python scripts/sample_queries.py --write   # regenerate db/sample_query_results.json
  python scripts/sample_queries.py --check   # compare current database with the saved results
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agri import config  # noqa: E402
from agri.cli import load_sample_queries  # noqa: E402
from agri.storage import db  # noqa: E402

RESULTS = config.ROOT / "db" / "sample_query_results.json"


def run_all(db_path=None) -> dict:
    conn = db.connect(db_path, read_only=True)
    out = {}
    for query in load_sample_queries():
        rows = [dict(r) for r in conn.execute(query["sql"])]
        out[query["id"]] = {"type": query["type"], "question": query["question"], "rows": rows}
    conn.close()
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not load_sample_queries():
        print("TODO(data): db/sample_queries.yaml has no queries yet.")
        return 0
    results = run_all(args.db)
    if args.write:
        RESULTS.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {RESULTS}")
    if args.check:
        expected = json.loads(RESULTS.read_text(encoding="utf-8"))
        bad = [qid for qid in expected if expected[qid]["rows"] != json.loads(json.dumps(results[qid]["rows"]))]
        print("All sample queries match" if not bad else f"Mismatch: {bad}")
        return 1 if bad else 0
    for qid, item in results.items():
        print(f"{qid} ({item['type']}): {len(item['rows'])} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
