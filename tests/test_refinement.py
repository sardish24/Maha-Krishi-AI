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
