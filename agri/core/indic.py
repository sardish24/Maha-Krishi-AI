"""Devanagari-safe text normalisation and text-layer quality checks.

Nothing here deletes a Devanagari letter, vowel sign, nukta or candrabindu, and
nothing transliterates. Zero-width joiners are kept between Devanagari
characters, where they select half-forms and conjuncts.
"""
from __future__ import annotations

import re
import unicodedata

# Gujarati (૦-૯) and Devanagari (०-९) digits -> ASCII, so local-language tables parse and ground.
TO_ASCII_DIGITS = str.maketrans("૦૧૨૩૪૫૬૭૮૯०१२३४५६७८९", "01234567890123456789")
TO_DEVANAGARI_DIGITS = str.maketrans("0123456789", "०१२३४५६७८९")

_DEVANAGARI = "\u0900-\u097f"
_ALWAYS_STRIP = re.compile("[\u200b\u2060\ufeff\u00ad]")
_STRAY_JOINER = re.compile(f"(?<![{_DEVANAGARI}])[\u200c\u200d]|[\u200c\u200d](?![{_DEVANAGARI}\u200c\u200d])")
# OCR reads the danda '।' as '|', 'I' or 'l' after a Devanagari letter. With a space before it, only '|' is repaired:
# 'तक्ता I' (Table I) is a real label.
_FALSE_DANDA = re.compile(f"(?<=[\u0904-\u0963])(?:[ \t]?\\||[Il])(?=\\s|$)")
# A word that starts with a dependent vowel sign or virama, or two vowel signs in a row: broken text layer.
_ORPHAN_MARK = re.compile(r"(?:^|(?<=\s))[\u093e-\u094d]")
_DOUBLE_MATRA = re.compile(r"[\u093e-\u094c]{2}")
# A Devanagari character glued to a letter of another script ('हेüटर'): broken ToUnicode map in the PDF font.
_MIXED_SCRIPT = re.compile(f"[{_DEVANAGARI}][^\\W\\d_{_DEVANAGARI}]|[^\\W\\d_{_DEVANAGARI}][{_DEVANAGARI}]")
# Legitimate mixed words: an acronym carrying a Marathi ending ('DNAचे', 'GISवर').
_ACRONYM_SUFFIX = re.compile(f"[^\\w{_DEVANAGARI}]*[A-Z0-9]{{2,}}[.\\-]?[{_DEVANAGARI}]+[^\\w{_DEVANAGARI}]*")
_LEGACY_FONT_SYMBOL = re.compile(r"(?<=[A-Za-z])[;\[\]{}\"=+\\<>@^~`|ª°¼½¾](?=[A-Za-z])")


def strip_zero_width(text: str) -> str:
    """Remove invisible characters; keep ZWJ/ZWNJ only inside Devanagari sequences."""
    return _STRAY_JOINER.sub("", _ALWAYS_STRIP.sub("", text))


def fix_danda(text: str) -> str:
    """Repair OCR confusions of the danda. Do not use on tables, where '|' is a column rule."""
    return _FALSE_DANDA.sub("।", text).replace("।।", "॥")


def normalize(text: str, *, digits: str = "keep") -> str:
    """NFC + zero-width cleanup. digits: 'keep' | 'ascii' | 'devanagari'."""
    text = strip_zero_width(unicodedata.normalize("NFC", text))
    if digits == "ascii":
        return text.translate(TO_ASCII_DIGITS)
    if digits == "devanagari":
        return text.translate(TO_DEVANAGARI_DIGITS)
    if digits != "keep":
        raise ValueError(f"Unknown digit mode: {digits!r}")
    return text


def text_layer_quality(text: str, expected_lang: str | None = None) -> float:
    """1.0 = looks like real text; lower = broken or legacy-font-encoded PDF text layer.

    A heuristic. The threshold (settings ocr.text_layer_min_quality) is to be calibrated on real files.
    """
    stripped = text.strip()
    if not stripped:
        return 0.0
    visible = [c for c in stripped if not c.isspace()]
    broken = sum(1 for c in visible if c == "\ufffd" or unicodedata.category(c) in ("Co", "Cn"))
    penalty = broken / len(visible) * 5
    devanagari_words = [w for w in stripped.split() if any("\u0900" <= c <= "\u097f" for c in w)]
    if devanagari_words:
        bad = len(_ORPHAN_MARK.findall(stripped)) + len(_DOUBLE_MATRA.findall(stripped))
        bad += sum(1 for word in devanagari_words
                   if _MIXED_SCRIPT.search(word) and not _ACRONYM_SUFFIX.fullmatch(word))
        penalty += bad / len(devanagari_words) * 3
    elif expected_lang in ("mr", "hi"):
        words = stripped.split()
        latin1 = sum(1 for c in visible if "\u0080" <= c <= "\u00ff")
        penalty += latin1 / len(visible) * 5
        penalty += len(_LEGACY_FONT_SYMBOL.findall(stripped)) / len(words) * 2
    return max(0.0, 1.0 - penalty)
