"""Turn period text into explicit start/end dates so time queries are reliable.

Conventions (documented in db/dictionary.md):
  agricultural year 'YYYY-YY' : 1 July YYYY  - 30 June YYYY+1  (Ministry of Agriculture)
  Kharif  'YYYY-YY Kharif'    : 1 July YYYY  - 31 Oct YYYY
  Rabi    'YYYY-YY Rabi'      : 1 Nov YYYY   - 31 Mar YYYY+1
  Summer  'YYYY-YY Summer'    : 1 Apr YYYY+1 - 30 Jun YYYY+1
  fiscal year (kind='fiscal') : 1 Apr YYYY   - 31 Mar YYYY+1
A period that the source does not state stays 'missing' with no dates.

Season windows, season words and the agricultural-year start come from the state profile
(`seasons:`); the values above are the national convention and the profile default.
"""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache

from ..config import state_profile
from .text import MISSING, clean, is_missing


@lru_cache(maxsize=1)
def _season_words() -> dict[str, str]:
    """casefolded season word (English or local) -> canonical season name."""
    return {clean(word).casefold(): name for word, name in state_profile()["seasons"]["aliases"].items()}


def _season_window(season: str, first: int, second: int) -> tuple[str, str]:
    window = state_profile()["seasons"][season.casefold()]
    start_year, end_year = {"first": (first, first), "span": (first, second), "second": (second, second)}[window["year"]]
    return f"{start_year}-{window['start']}", f"{end_year}-{window['end']}"


def _agricultural_year(first: int, second: int) -> tuple[str, str]:
    start = state_profile()["seasons"]["agricultural_year_start"]
    end = date.fromisoformat(f"{second}-{start}") - timedelta(days=1)
    return f"{first}-{start}", end.isoformat()


@dataclass(frozen=True)
class Period:
    raw: str
    start: str | None
    end: str | None
    season: str | None
    granularity: str  # day | month | season | agricultural_year | fiscal_year | year | range | missing


def _year_pair(text: str) -> tuple[int, int] | None:
    match = re.fullmatch(r"(\d{4})\s*[-–/]\s*(\d{2}|\d{4})", text)
    if not match:
        return None
    first = int(match[1])
    second = int(match[2]) if len(match[2]) == 4 else (first // 100) * 100 + int(match[2])
    if second < first:
        second += 100
    if second != first + 1:
        raise ValueError(f"Year range must span one year: {text!r}")
    return first, second


def parse_period(raw, kind: str = "agricultural") -> Period:
    text = clean(raw)
    if is_missing(text):
        return Period(MISSING, None, None, None, "missing")

    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2})", text)
    if match:
        day = date.fromisoformat(text).isoformat()
        return Period(text, day, day, None, "day")

    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2})\s*(?:/|to|–)\s*(\d{4}-\d{2}-\d{2})", text)
    if match:
        start, end = date.fromisoformat(match[1]), date.fromisoformat(match[2])
        if end < start:
            raise ValueError(f"Period ends before it starts: {text!r}")
        return Period(text, start.isoformat(), end.isoformat(), None, "range")

    match = re.fullmatch(r"(\d{4})-(\d{2})", text)
    if match and int(match[2]) <= 12 and int(match[2]) >= 1 and text[5:7] not in ("00",):
        # Ambiguity: '2018-19' is a year pair, '2018-07' a month. Months are 01-12 and
        # a year pair's second part is first+1; '2011-12' is treated as a year pair.
        year, second = int(match[1]), int(match[2])
        if second != (year + 1) % 100:
            last = calendar.monthrange(year, second)[1]
            return Period(text, f"{year}-{second:02d}-01", f"{year}-{second:02d}-{last:02d}", None, "month")

    season = None
    body = text
    words = _season_words()
    match = re.fullmatch(r"(.+?)\s+(" + "|".join(map(re.escape, words)) + ")", text, re.I)
    if match:
        body, season = match[1], words[match[2].casefold()]
    pair = _year_pair(body)
    if pair:
        first, second = pair
        label = f"{first}-{str(second)[2:]}" + (f" {season}" if season else "")
        if season:
            return Period(label, *_season_window(season, first, second), season, "season")
        if kind == "fiscal":
            return Period(label, f"{first}-04-01", f"{second}-03-31", None, "fiscal_year")
        return Period(label, *_agricultural_year(first, second), None, "agricultural_year")

    if re.fullmatch(r"\d{4}", body):
        year = int(body)
        if season:
            raise ValueError(f"Season needs an agricultural year like 2020-21: {text!r}")
        return Period(text, f"{year}-01-01", f"{year}-12-31", None, "year")

    raise ValueError(f"Unsupported period format: {text!r}")
