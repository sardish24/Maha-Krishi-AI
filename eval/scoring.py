"""Field-level matching and F1, as declared in eval/README.md (protocol 'field match rule').

A predicted field matches a reference field only if ALL of these hold:
  * same variable;
  * same crop and variety after normalisation (casefold, spacing, configs/crops.yaml synonyms);
  * same location after resolution to the location reference (LGD district / state / town);
  * same period (identical start and end dates after parsing; 'missing' only matches 'missing');
  * value: integers exact, decimals within +-1 % relative, compared in the variable's canonical
    unit after explicit conversion - so a correct number with a wrong unit counts as wrong.
Matching is one-to-one (each reference can be matched by at most one prediction).
"""
from __future__ import annotations

from agri.core.observation import crop_synonyms
from agri.core.periods import parse_period
from agri.core.text import MISSING, compact, parse_number
from agri.core.units import to_canonical


def _crop(text) -> str:
    key = compact(text or MISSING)
    return compact(crop_synonyms().get(key, text or MISSING))


def _period(text):
    try:
        p = parse_period(text or MISSING)
        return (p.start, p.end) if p.start else (MISSING,)
    except ValueError:
        return ("invalid", compact(text))


def canonical_value(item: dict):
    try:
        number = parse_number(item.get("value"))
        if number is None:
            return None
        return to_canonical(number, item.get("unit"), item["variable"])[0]
    except (ValueError, KeyError):
        return "invalid"


def _values_match(reference, predicted, ref_raw) -> bool:
    if reference is None or predicted is None:
        return reference is None and predicted is None
    if reference == "invalid" or predicted == "invalid":
        return False
    is_integer = "." not in str(ref_raw) and float(reference).is_integer()
    if is_integer:
        return abs(reference - predicted) < 1e-9
    if reference == 0:
        return predicted == 0
    return abs(predicted - reference) / abs(reference) <= 0.01


def field_key(item: dict, resolve) -> tuple:
    return (item.get("variable"), _crop(item.get("crop")), _crop(item.get("variety")),
            resolve(item.get("location")), _period(item.get("period")))


def match(references: list[dict], predictions: list[dict], resolve) -> dict:
    """Return tp/fp/fn and the matched pairs. `resolve(name)` maps a location name to an id."""
    used, pairs = set(), []
    ref_keys = [field_key(r, resolve) for r in references]
    ref_values = [canonical_value(r) for r in references]
    for p_index, pred in enumerate(predictions):
        key, value = field_key(pred, resolve), canonical_value(pred)
        for r_index, ref in enumerate(references):
            if r_index in used or ref_keys[r_index] != key:
                continue
            if _values_match(ref_values[r_index], value, ref.get("value")):
                used.add(r_index)
                pairs.append((r_index, p_index))
                break
    tp = len(pairs)
    return {"tp": tp, "fp": len(predictions) - tp, "fn": len(references) - tp, "pairs": pairs}


def prf(tp: int, fp: int, fn: int) -> dict:
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else None
    return {"precision": precision, "recall": recall, "f1": f1}
