"""Observation = one extracted fact, plus the validation every fact must pass.

Agents and tools (deterministic or LLM) only *propose* observations.
`validate()` is fixed code and decides what may be stored:
  1. required context present (or explicitly 'missing'),
  2. known variable, unit compatible with it, value numeric,
  3. value within the variable's plausible range,
  4. grounding: the number appears in the quote, and the quote appears in
     the source unit (page / sheet row / JSON array) it claims to come from.
Rule 4 is what stops an LLM from inventing numbers.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from functools import lru_cache

import yaml

from ..config import reference_path, variables
from .periods import Period, parse_period
from .text import MISSING, clean, compact, normalise_number_token, number_tokens, or_missing, parse_number
from .units import to_canonical


class ValidationError(ValueError):
    pass


@lru_cache(maxsize=1)
def crop_synonyms() -> dict[str, str]:
    """compact(spelling) -> canonical crop name, from configs/crops.yaml."""
    with reference_path("crops").open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    mapping = {}
    for canonical, others in data.items():
        for name in [canonical, *others]:
            mapping[compact(name)] = canonical
    return mapping


@dataclass
class Observation:
    source_id: str
    variable: str
    value_raw: str
    unit_raw: str
    locator: str                     # e.g. page:44/table:8/row:12/column:4  or  xlsx:SUMMARY!H7
    quote: str                       # exact source text the value was read from
    crop: str = MISSING
    variety: str = MISSING
    location_raw: str = MISSING
    period_raw: str = MISSING
    period_kind: str = "agricultural"  # how to read 'YYYY-YY': agricultural | fiscal
    page: int | None = None
    unit_locator: str | None = None  # source unit (page / sheet row / JSON day) the quote comes from
    method: str = "profile"          # profile:<name> | llm:<model> | llm:<model>+adapter
    qualifiers: dict = field(default_factory=dict)
    # Filled by validate() / the spatial agent:
    value: float | None = None
    unit: str | None = None
    period: Period | None = None
    location_id: str | None = None

    def to_row(self) -> dict:
        row = asdict(self)
        period = self.period or parse_period(self.period_raw, self.period_kind)
        row.pop("period")
        row.update(period_start=period.start, period_end=period.end, season=period.season,
                   granularity=period.granularity, period_raw=period.raw if period.raw else MISSING)
        row["qualifiers"] = json.dumps(self.qualifiers, ensure_ascii=False, sort_keys=True)
        return row


@lru_cache(maxsize=4)
def _folded(text: str) -> str:
    """clean() + casefold() of a whole document, computed once per document rather than once per proposal."""
    return clean(text).casefold()


def _unit_written(unit: str, text: str) -> bool:
    """True if the unit is written in the text as its own token (e.g. 't' must not match inside 'Statistic')."""
    unit = clean(unit).casefold().rstrip(".")
    if not unit:
        return False
    # Vowel signs and virama are not \w, so a preceding one must be excluded explicitly (a danda may precede; digits,
    # being \w, may not: "12ha" does not count, as in the reference).
    # Suffixes after the unit stay allowed: Marathi attaches case endings ('टनांचे').
    return re.search(rf"(?<![\w\u0900-\u0963\u0971-\u097f]){re.escape(unit)}(?![\w])", _folded(text)) is not None


def validate(obs: Observation, unit_text: str | None, document_text: str | None = None) -> Observation:
    """Validate and normalise in place. `unit_text` is the full text of the source unit.

    `document_text` (all text of the document) switches on the extra rules for MODEL proposals:
    the unit must be written somewhere in the document, and the crop must be in configs/crops.yaml.
    """
    for name in ("source_id", "variable", "locator", "quote"):
        if not clean(getattr(obs, name)):
            raise ValidationError(f"Required field '{name}' is empty")
    obs.crop, obs.variety = or_missing(obs.crop), or_missing(obs.variety)
    canonical = crop_synonyms().get(compact(obs.crop))
    if document_text is not None and obs.crop != MISSING and canonical is None:
        raise ValidationError(f"Crop {obs.crop!r} is not in the crop vocabulary (configs/crops.yaml)")
    if canonical and canonical != obs.crop:
        obs.qualifiers["crop_raw"], obs.crop = obs.crop, canonical
    obs.location_raw = or_missing(obs.location_raw)

    meta = variables().get(obs.variable)
    if meta is None:
        raise ValidationError(f"Unknown variable '{obs.variable}'")

    try:
        number = parse_number(obs.value_raw)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    if number is None:
        obs.value_raw, obs.value = MISSING, None
        obs.unit = meta["unit"]
    else:
        try:
            obs.value, obs.unit = to_canonical(number, obs.unit_raw, obs.variable)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        if not meta["min"] <= obs.value <= meta["max"]:
            raise ValidationError(f"{obs.variable}={obs.value} {obs.unit} outside plausible range "
                                  f"[{meta['min']}, {meta['max']}]")

    try:
        obs.period = parse_period(obs.period_raw, obs.period_kind)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    obs.period_raw = obs.period.raw

    if document_text is not None and number is not None and not _unit_written(obs.unit_raw, document_text):
        raise ValidationError(f"Unit {obs.unit_raw!r} is not written in the source document (unit guessed)")

    # Grounding (skipped for missing values: there is no number to ground).
    if number is not None:
        token = normalise_number_token(clean(obs.value_raw).replace(" ", ""))
        if token not in number_tokens(obs.quote):
            raise ValidationError(f"Value {obs.value_raw!r} does not appear in its quote")
        if unit_text is not None and compact(obs.quote) not in compact(unit_text):
            raise ValidationError("Quote does not appear in the cited source unit")
    return obs
