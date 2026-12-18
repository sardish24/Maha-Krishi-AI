"""Regression tests from the Phase 5 refinement loop (docs/refinement_ledger.md). All inputs are synthetic."""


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
