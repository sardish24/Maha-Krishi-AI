"""Small text and number helpers shared by tools, agents and validation."""
from __future__ import annotations

import math
import re
import unicodedata

from .indic import TO_ASCII_DIGITS as _DIGITS
from .indic import normalize

MISSING = "missing"
MISSING_TOKENS = {"", "na", "n/a", "n.a.", "null", "none", "missing", "-", "--", "nil"}


def clean(value) -> str:
    """Collapse whitespace; keep Unicode (Devanagari etc.) letters, convert Indic digits to ASCII."""
    text = normalize(str(value if value is not None else "")).translate(_DIGITS)
    return re.sub(r"\s+", " ", text).strip()


def compact(value) -> str:
    """Lower-case letters/digits only. 'Ahm edabad' and 'AHMEDABAD' -> 'ahmedabad'.

    Combining marks are kept so Devanagari vowel signs (e.g. 'ा' in 'पिकाखालील') survive.
    """
    return "".join(ch for ch in clean(value).casefold()
                   if ch.isalnum() or unicodedata.category(ch).startswith("M"))


def is_missing(value) -> bool:
    return value is None or clean(value).casefold() in MISSING_TOKENS


def or_missing(value) -> str:
    return MISSING if is_missing(value) else clean(value)


_GROUPED = re.compile(r"^-?(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3}|\d+)(?:\.\d+)?$")


def parse_number(raw) -> float | None:
    """Parse '1,23,456.5', '12,345', '-3.2' or a numeric cell. None for missing tokens.

    Raises ValueError for anything else, so text is never silently read as a number.
    """
    if isinstance(raw, bool):
        raise ValueError(f"Boolean is not a measurement: {raw}")
    if isinstance(raw, (int, float)):
        if raw != raw or raw in (float("inf"), float("-inf")):
            raise ValueError("Non-finite number")
        return float(raw)
    if is_missing(raw):
        return None
    text = clean(raw).replace(" ", "")
    if not _GROUPED.match(text):
        raise ValueError(f"Not a number: {raw!r}")
    return float(text.replace(",", ""))


def number_tokens(text: str) -> set[str]:
    """All numeric tokens in a text, normalised (commas removed, trailing .0 dropped)."""
    tokens = set()
    for token in re.findall(r"-?\d[\d,]*(?:\.\d+)?", clean(text)):
        tokens.add(normalise_number_token(token))
    return tokens


def normalise_number_token(token) -> str:
    text = str(token).replace(",", "").strip()
    try:
        value = float(text)
    except ValueError:
        return text
    if not math.isfinite(value):      # more than ~308 digits, e.g. OCR merging a row of numbers
        return text
    return repr(int(value)) if value == int(value) else repr(value)
