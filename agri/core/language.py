"""Language identification for Marathi / Hindi / English text.

Marathi and Hindi share the Devanagari script, so a script test cannot separate
them. Order of evidence:
  1. script shares (Latin only -> English),
  2. function words and endings that differ between Marathi and Hindi,
  3. `lingua`, only if it is installed and confident (it labels short Marathi
     headings such as 'जिल्ह्यातील कापूस पिकाखालील क्षेत्र' as Hindi),
  4. otherwise the state profile's local language, with low confidence.

Used to choose OCR languages and to label pages. Never used to drop text.
"""
from __future__ import annotations

import re
from functools import lru_cache

from ..config import state_profile
from .indic import normalize

MIN_LETTERS = 12
MIXED_SHARE = 0.20
LINGUA_MIN_CONFIDENCE = 0.80

# VERIFY(language)
_MARATHI = re.compile(r"(?:^|(?<=\s))(?:आहे|आहेत|आणि|नाही|झाले|झाली|झाला|होते|केले|केली|व|तसेच|म्हणून|येथे)(?=\s|$|[.,।:;?!)])"
                      r"|ळ|च्या|ातील|मधील|मध्ये|साठी|ऱ्या|ण्यात|ांचे|ांची|ांचा|खालील|िल्ह")
_HINDI = re.compile(r"(?:^|(?<=\s))(?:है|हैं|और|में|का|की|के|को|से|था|थी|थे|नहीं|लिए|इस|यह|रहा|रही|गया)(?=\s|$|[.,।:;?!)])")


def _script_shares(text: str) -> tuple[dict, int]:
    counts = {"devanagari": 0, "latin": 0, "other": 0}
    for char in text:
        if "\u0900" <= char <= "\u097f" and not ("\u0964" <= char <= "\u096f"):
            counts["devanagari"] += 1
        elif char.isalpha():
            counts["latin" if char.isascii() or "\u00c0" <= char <= "\u024f" else "other"] += 1
    total = sum(counts.values())
    return {k: (v / total if total else 0.0) for k, v in counts.items()}, total


@lru_cache(maxsize=1)
def _lingua():
    try:
        from lingua import Language, LanguageDetectorBuilder
    except ImportError:
        return None
    return LanguageDetectorBuilder.from_languages(Language.MARATHI, Language.HINDI, Language.ENGLISH).build()


def _devanagari_language(text: str) -> tuple[str, float]:
    marathi, hindi = len(_MARATHI.findall(text)), len(_HINDI.findall(text))
    if marathi != hindi:
        lang, score = ("mr", marathi) if marathi > hindi else ("hi", hindi)
        return lang, score / (marathi + hindi)
    detector = _lingua()
    if detector is not None:
        best = detector.compute_language_confidence_values(text)[0]
        code = {"MARATHI": "mr", "HINDI": "hi"}.get(best.language.name)
        if code and best.value >= LINGUA_MIN_CONFIDENCE:
            return code, best.value
    return state_profile()["state"]["local_language"], 0.5


def detect(text: str) -> dict:
    """{'lang': 'mr'|'hi'|'en'|'mixed'|'unknown', 'confidence', 'script_share', 'devanagari_lang'?}."""
    text = normalize(text or "")
    shares, letters = _script_shares(text)
    result = {"lang": "unknown", "confidence": 0.0, "script_share": {k: round(v, 3) for k, v in shares.items()}}
    if letters < MIN_LETTERS:
        return result
    if shares["devanagari"] >= MIXED_SHARE:
        lang, confidence = _devanagari_language(text)
        if shares["latin"] >= MIXED_SHARE:
            result.update(lang="mixed", confidence=confidence, devanagari_lang=lang)
        else:
            result.update(lang=lang, confidence=confidence)
    elif shares["latin"] > 0.5:
        result.update(lang="en", confidence=shares["latin"])
    return result
