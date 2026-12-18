"""Golden outputs of the deterministic Tier A functions, recorded at the Phase 4 baseline.

They lock current behaviour (including audit findings such as F17/F18), not desired behaviour.
After an INTENDED change: UPDATE_GOLDEN=1 pytest tests/characterization/test_golden.py, then review the diff.
"""
import json
import os
from pathlib import Path

import pytest

from agri.agents.document_agent import chunk_units, document_context, html_units, score_unit
from agri.agents.query_agent import _best_variables, _numbers, ungrounded_numbers
from agri.agents.tabular_agent import _letter_index, _preview
from agri.core import indic, language, periods, text, units
from agri.core.observation import _unit_written
from agri.storage.db import haversine_km
from agri.tools.fetcher.core import _safe_name, is_url, media_type_of
from agri.tools.llm_extractor.core import _parse, split_value_unit
from agri.tools.pdf_extractor.core import _clean
from agri.tools.smart_scraper.core import _is_js_app_shell
from eval.run_eval import answer_states, error_category, ordered_subset
from eval.scoring import canonical_value, prf

GOLDEN = Path(__file__).parent / "golden" / "pure.json"

VALUES = [None, "", "  a \n b ", "१२,३४५", "૧૨૩", "a\u200db\u200b", "NA", "n.a.", "-", "--", "nil", "Ahm edabad",
          "पिकाखालील क्षेत्र", "क्\u200dष", "1,23,456.5", "12,345", "-3.2", "1,2", "12 kg", ".5", "5.", "+4", 0, 2.5, True]
PERIODS = ["2020-21", "2011-12", "2018-07", "1999-00", "2099-00", "2018-19 Kharif", "2023-24 rabi", "2023-24 summer",
           "2023-24 zaid", "2023-24 खरीप", "2023/2024", "2019", "2024-02-29", "2023-02-29", "2024-01-01 to 2024-02-01",
           "2024-03-01/2024-02-01", "2019 Kharif", "2018-20", "missing", "", None, "last year", "2018-13", "२०२३-२४"]
UNITS = ["ha", "HA.", "Hectares", "'00 Ha.", "’00 ha", "00 ha", "lakh tonnes", "lakh ha", "'000 MT.", "qtl/ha",
         "kg / ha", "(mm)", "°C", "c", "Km/hr", "MJ/m2", "nos.", "%", "per cent", "mcm", "हेक्टर", "टन", "मि.मी.",
         "bushel", "", None]
TEXTS = ["महाराष्ट्रातील शेतकऱ्यांसाठी पावसाचे प्रमाण वाढले आहे", "इस वर्ष गेहूं का उत्पादन बहुत अच्छा रहा है",
         "The area under rice increased this year", "Rice उत्पादन आणि क्षेत्र in the district वाढले आहे",
         "टन", "", "12345 67890 !!!", "क्षेत्र उत्पादन पावसाचे हेक्टर", "महाराęŐातील Zेŕ हेüटर",
         "egkjk\"Vªkrhy {ks= gsDVj vkgs \ufffd", "वाढले आहे| पुढे I समाप्त।।", "area | 5", "ा क ाे"]
NAMES = ["a.pdf", "a.PNG", "a.csv", "a.xlsx", "a.json", "a.html", "noext"]
BLOBS = [b"%PDF-1.7", b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"MM\x00*", b"PK\x03\x04", b"  {\"a\":1}", b"[1]",
         b"<!DOCTYPE html>", b"x <TABLE> y", b"a,b\n1,2", b""]
URLS = ["http://x.test/a%20b(1).pdf?q=1", "HTTPS://x.test/", "ftp://x.test/a", "C:\\a.pdf", "file.pdf",
        "http://x.test/" + "n" * 200]


def outcome(call, *args, **kwargs):
    """Result of a call, or the exception it raised, as JSON-friendly data."""
    try:
        value = call(*args, **kwargs)
    except Exception as exc:
        return {"raises": type(exc).__name__, "message": str(exc)}
    return value


def _rounded(result: dict) -> dict:
    return {**result, "confidence": round(result["confidence"], 6)}     # lingua varies in the last digits


def current() -> dict:
    long_unit = {"locator": "page:1", "text": "\n".join(f"line {i} " + "x" * 90 for i in range(20)), "page": 1}
    one_line = {"locator": "page:2", "text": "y" * 2000}
    rows = [["District", "क्षेत्र (हेक्टर)"], [None, ""], ["A", 5]]
    item = {"variable": "production", "location": "a", "crop": "Rice", "period": "2023-24", "unit": "t", "value": "5"}
    data = {
        "text": {repr(v): [outcome(text.clean, v), outcome(text.compact, v), outcome(text.is_missing, v),
                           outcome(text.parse_number, v)] for v in VALUES},
        "tokens": [sorted(text.number_tokens(s)) for s in ["1,234.50 and -3.0, २५", "5-10", ""]],
        "token_norm": [text.normalise_number_token(v) for v in ["1,000.0", "007", "abc", 2.50]],
        "periods": {f"{p!r}/{kind}": outcome(lambda p=p, kind=kind: vars(periods.parse_period(p, kind)))
                    for p in PERIODS for kind in ("agricultural", "fiscal")},
        "units": {repr(u): units.normalise_unit(u) for u in UNITS},
        "canonical": [outcome(units.to_canonical, *a) for a in [(1, "'00 Ha.", "net_area_sown"), (1, "t/ha", "yield"),
                      (36.3, "lakh tonnes", "production"), (1, "kg", "net_area_sown"), (1, "xx", "yield"),
                      (1, "ha", "nope")]],
        "language": {s: [_rounded(language.detect(s)), indic.fix_danda(s), indic.strip_zero_width(s),
                         {lang: round(indic.text_layer_quality(s, lang), 4) for lang in ("mr", "en")}] for s in TEXTS},
        "media": {f"{n}:{b!r}": media_type_of(n, b) for n in NAMES for b in BLOBS},
        "urls": {u: [is_url(u), _safe_name(u.replace("\\", "/"))] for u in URLS},   # same result on every OS
        "unit_written": [outcome(_unit_written, u, t) for u, t in [("t", "Statistic"), ("t", "12 t."), ("", "x"),
                         ("kg/ha", "Yield (KG/HA)"), ("टन", "१२ टनांचे"), ("हेक्टर", "१२ हेक्टर")]],
        "parse_llm": [_parse(s) for s in ['{"observations":[{"a":1},2]}', 'x {"observations": []} y', "[1]", "{bad}",
                                          "", None, '{"other":1}']],
        "split": [split_value_unit(i) for i in [{"value": "62.30 lakh metric tons", "unit": ""}, {"value": "12"},
                  {"value": "about 5", "unit": ""}, {"value": "5 mm", "unit": "cm"}, {"value": "--"}, {}]],
        "letters": [_letter_index(v) for v in ["A", "z", "AA", " b ", "AAA", "1", "", None, 3]],
        "preview": _preview(rows),
        "chunks": [[u["locator"], len(u["text"])] for u in chunk_units([long_unit, one_line, {"locator": "s", "text": ""}])],
        "context": [document_context([{"text": "  "}, {"text": "T\n\n a \nb\nc\nd"}], "f.pdf"),
                    document_context([], "")],
        "scores": [round(score_unit(s), 2) for s in ["", "yield 12 kg/ha area", "क्षेत्र १२ हेक्टर", "1 " * 300]],
        "html": [html_units(h) for h in [b"<table><tr><td>Alpha district area</td><td>12 ha</td></tr><tr><td>x</td></tr></table>",
                 b"<nav>9</nav><p>one</p><li>two</li><script>3</script>", b"<p>" + b"w " * 900 + b"</p><p>z</p>", b""]],
        "numbers": _numbers("1,234.50 then 7. and 2023-24"),
        "ungrounded": [ungrounded_numbers(a, e) for a, e in [("10 and 2024", []), ("3.63 million", ["3630000"]),
                       ("rose 500 or 50%", ["1000", "1500"]), ("ratio 150%", ["1500 1000"]), ("123456", ["x"])]],
        "best_vars": [_best_variables(w) for w in [{"micro", "irrigation", "area"}, {"area"}, {"zzz"}]],
        "km": [haversine_km(0, 0, 0, 1), haversine_km(10, 50, 10, 50), haversine_km(None, 0, 0, 0)],
        "pdf_clean": [_clean("a \t b\n\n\n c "), _clean(None)],
        "js_shell": [_is_js_app_shell(s) for s in ["short", "crop " * 200, "react " * 200, "plain " * 200]],
        "subset": [ordered_subset(r, a) for r, a in [(["a", "b"], ["a", "x", "b"]), (["a", "b"], ["b", "a"]), ([], [])]],
        "stated": [answer_states(r, a) for r, a in [("3903107", "3,903,106.9 t"), ("3903107", "389.0"),
                   ("Alpha", "in ALPHA"), ("1.5", "1.45 or 1.54"), ("1.5", "none")]],
        "category": [error_category(item, [dict(item, **change)], lambda x: x) for change in
                     [{"location": "b"}, {"variable": "yield"}, {"crop": "Wheat"}, {"unit": "bad"}, {"period": "2022-23"},
                      {"unit": "kg"}, {"value": "6"}]],
        "canonical_value": [canonical_value(dict(item, **c)) for c in [{}, {"value": "NA"}, {"unit": "bad"}, {"value": "x"}]],
        "prf": [prf(0, 0, 0), prf(3, 1, 1), prf(0, 2, 0)],
    }
    return json.loads(json.dumps(data, ensure_ascii=False, default=list))


def test_golden_outputs():
    if os.environ.get("UPDATE_GOLDEN"):
        GOLDEN.write_text(json.dumps(current(), ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        pytest.skip("golden file rewritten")
    expected, got = json.loads(GOLDEN.read_text(encoding="utf-8")), current()
    assert sorted(got) == sorted(expected)
    for key in expected:
        assert got[key] == expected[key], key


@pytest.mark.parametrize("sample", TEXTS + [v for v in VALUES if isinstance(v, str)])
def test_cleaning_invariants(sample):
    once = text.clean(sample)
    assert text.clean(once) == once and indic.normalize(indic.normalize(sample)) == indic.normalize(sample)
    letters = lambda s: [c for c in s if "\u0904" <= c <= "\u0939"]  # noqa: E731
    assert letters(once) == letters(indic.normalize(sample))
    assert 0.0 <= indic.text_layer_quality(sample, "mr") <= 1.0
