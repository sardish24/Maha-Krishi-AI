"""Unit normalisation and conversion to each variable's canonical unit.

Source units are always kept (unit_raw); the canonical value makes values
from different sources comparable (e.g. DAG '00 ha' vs DES 'ha').
"""
from __future__ import annotations

from functools import lru_cache

from ..config import state_profile, variables
from .text import clean

# canonical unit label -> (dimension, factor to the dimension's canonical unit)
UNITS = {
    "ha": ("area", 1.0),
    "100 ha": ("area", 100.0),
    "t": ("mass", 1.0),
    "100 t": ("mass", 100.0),
    "kg": ("mass", 0.001),
    "quintal": ("mass", 0.1),
    "kg/ha": ("yield", 1.0),
    "q/ha": ("yield", 100.0),
    "t/ha": ("yield", 1000.0),
    "mm": ("depth", 1.0),
    "cm": ("depth", 10.0),
    "%": ("percent", 1.0),
    "°C": ("temperature", 1.0),
    "km/h": ("speed", 1.0),
    "m/s": ("speed", 3.6),
    "MJ/m²": ("energy_density", 1.0),
    "count": ("count", 1.0),
    "lakh": ("count", 100000.0),
    "1000 t": ("mass", 1000.0),
    "lakh t": ("mass", 100000.0),
    "1000 ha": ("area", 1000.0),
    "lakh ha": ("area", 100000.0),
    "MCM": ("volume", 1.0),
}

ALIASES = {
    "hectare": "ha", "hectares": "ha", "hect": "ha", "ha.": "ha",
    "'00 ha": "100 ha", "00 ha": "100 ha", "'00 ha.": "100 ha", '"00" ha': "100 ha", "hundred ha": "100 ha",
    "tonne": "t", "tonnes": "t", "ton": "t", "tons": "t", "mt": "t", "metric tonnes": "t", "m.t.": "t",
    '"00" mt': "100 t", "00 mt": "100 t", "'00 mt": "100 t", "'00 t": "100 t", "00 t": "100 t",
    "kgs": "kg", "kilogram": "kg", "kilograms": "kg",
    "qtl": "quintal", "q": "quintal", "quintals": "quintal",
    "kg/hectare": "kg/ha", "kg per ha": "kg/ha", "kg/ ha": "kg/ha", "kgs/ha": "kg/ha",
    "qtl/ha": "q/ha", "quintal/ha": "q/ha", "q/hectare": "q/ha",
    "tonnes/ha": "t/ha", "t/hectare": "t/ha",
    "millimetre": "mm", "millimeter": "mm", "(mm)": "mm",
    "percent": "%", "per cent": "%",
    "°c": "°C", "degc": "°C", "deg c": "°C", "c": "°C",
    "kmh": "km/h", "km/hr": "km/h",
    "mj/m2": "MJ/m²", "mj/m²": "MJ/m²",
    "number": "count", "no.": "count", "nos": "count", "no": "count", "nos.": "count",
    "lakh nos": "lakh", "lakh nos.": "lakh", "lakh no.": "lakh",
    "'000 mt": "1000 t", "'000 t": "1000 t", "000 mt": "1000 t", "thousand tonnes": "1000 t",
    "'00 mt": "100 t", "mcm": "MCM", "million cubic metres": "MCM",
    # Indian number words (lakh = 100,000; hazar = 1,000), English and Gujarati as printed in GJ12
    "lakh tonnes": "lakh t", "lakh tonne": "lakh t", "lakh metric tonnes": "lakh t", "lakh mt": "lakh t",
    "lakh tons": "lakh t", "thousand tonnes": "1000 t", "thousand tons": "1000 t", "'000 tonnes": "1000 t",
    "lakh ha": "lakh ha", "lakh hectare": "lakh ha", "lakh hectares": "lakh ha",
    "thousand ha": "1000 ha", "thousand hectares": "1000 ha", "'000 ha": "1000 ha",
    "લાખ મેટ્રિક ટન": "lakh t", "લાખ મેરિક ટન": "lakh t", "લાખ મેિીક ટન": "lakh t", "લાખ ટન": "lakh t",
    "હજાર ટન": "1000 t", "હાજર ટન": "1000 t", "લાખ હેક્ટર": "lakh ha", "હજાર હેક્ટર": "1000 ha",
    "હેક્ટર": "ha", "હેકટર": "ha", "ટન": "t", "મેટ્રિક ટન": "t", "કિ.ગ્રા./હેક્ટર": "kg/ha", "મિ.મી.": "mm",
}

@lru_cache(maxsize=1)
def _aliases() -> dict[str, str]:
    """Built-in aliases plus the state profile's local-language unit words."""
    local = {clean(word).casefold(): unit for word, unit in state_profile()["language"]["unit_aliases"].items()}
    return {**ALIASES, **local}


DIMENSION_CANONICAL = {"area": "ha", "mass": "t", "yield": "kg/ha", "depth": "mm", "percent": "%",
                       "temperature": "°C", "speed": "km/h", "energy_density": "MJ/m²", "count": "count",
                       "volume": "MCM"}


class UnitError(ValueError):
    pass


def normalise_unit(raw) -> str | None:
    """Return a known unit label, or None if the unit is not recognised."""
    text = clean(raw)
    if not text:
        return None
    if text in UNITS:
        return text
    key = text.casefold().replace("’", "'").replace("‘", "'")
    trimmed = key.rstrip(".").strip()
    for candidate in (key, trimmed, key.replace(" ", ""), key.strip("()"), trimmed.replace(" ", "")):
        if candidate in _aliases():
            return _aliases()[candidate]
        for unit in UNITS:
            if unit.casefold() == candidate:
                return unit
    return None


def to_canonical(value: float, unit_raw, variable: str) -> tuple[float, str]:
    """Convert value in unit_raw to the canonical unit of `variable`.

    A unit of the wrong dimension (e.g. kg for an area) is an error, never guessed.
    """
    meta = variables().get(variable)
    if meta is None:
        raise UnitError(f"Unknown variable: {variable}")
    unit = normalise_unit(unit_raw)
    if unit is None:
        raise UnitError(f"Unknown unit {unit_raw!r} for {variable}")
    dimension, factor = UNITS[unit]
    if dimension != meta["dimension"]:
        raise UnitError(f"Unit {unit!r} ({dimension}) is incompatible with {variable} ({meta['dimension']})")
    target = meta["unit"]
    target_factor = UNITS[target][1]
    return round(value * factor / target_factor, 6), target  # rounding removes float noise (36.30 lakh -> 3630000)
