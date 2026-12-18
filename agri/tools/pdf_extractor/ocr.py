"""Tesseract wrapper: language-pack checks, timeout, confidence and orientation.

Needs the Tesseract binary plus traineddata (mar, eng; optionally hin, osd),
preferably from tessdata_best. TESSERACT_CMD and ocr.tessdata_dir /
TESSDATA_PREFIX point at non-default installs.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from ... import config


class OcrError(RuntimeError):
    """OCR cannot run (binary or language data missing) or timed out."""


def _pytesseract():
    import pytesseract

    config.settings()                                  # loads .env
    command = os.environ.get("TESSERACT_CMD")
    if command:
        pytesseract.pytesseract.tesseract_cmd = command
    directory = tessdata_dir()
    if directory:
        # Through the environment, not --tessdata-dir: on Windows pytesseract splits the config string without
        # removing quotes, so a folder with a space (C:\Program Files\...) would reach Tesseract quoted.
        os.environ["TESSDATA_PREFIX"] = directory
    return pytesseract


def tessdata_dir() -> str:
    """ocr.tessdata_dir (relative to the project folder, like every path in settings.yaml), else TESSDATA_PREFIX."""
    configured = config.settings()["ocr"].get("tessdata_dir")
    if configured:
        return configured if Path(configured).is_absolute() else str(config.ROOT / configured)
    return os.environ.get("TESSDATA_PREFIX", "")


def _config(psm: int | None = None) -> str:
    """Tesseract options; the tessdata folder is passed as TESSDATA_PREFIX (see _pytesseract)."""
    return f"--psm {int(psm)}" if psm is not None else ""


@lru_cache(maxsize=4)
def _languages(command: str, directory: str) -> frozenset:
    pytesseract = _pytesseract()
    try:
        return frozenset(pytesseract.get_languages(config=_config()))
    except pytesseract.TesseractNotFoundError as exc:
        raise OcrError("Tesseract is not installed or not on PATH. Install Tesseract 5 or set TESSERACT_CMD "
                       "in .env to tesseract.exe.") from exc


def available_languages() -> frozenset:
    """Installed traineddata names; listed once per binary and tessdata folder."""
    return _languages(_pytesseract().pytesseract.tesseract_cmd, tessdata_dir())


def require_languages(languages: str) -> None:
    missing = [name for name in languages.split("+") if name not in available_languages()]
    if missing:
        where = tessdata_dir() or "Tesseract's default tessdata folder"
        raise OcrError(f"Tesseract language data {', '.join(repr(m) for m in missing)} not found in {where}. "
                       f"Install {', '.join(m + '.traineddata' for m in missing)} (tessdata_best) "
                       "or set ocr.tessdata_dir in configs/settings.yaml.")


def _text_and_confidence(data: dict) -> tuple[str, float | None]:
    """Rebuild lines and paragraphs from image_to_data; confidence is weighted by word length."""
    lines: dict[tuple, list[str]] = {}
    weighted, characters = 0.0, 0
    for i, word in enumerate(data["text"]):
        word = str(word).strip()
        confidence = float(data["conf"][i])
        if not word or confidence < 0:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append(word)
        weighted += confidence * len(word)
        characters += len(word)
    text, previous = [], None
    for key, words in lines.items():
        if previous is not None and key[:2] != previous:
            text.append("")
        text.append(" ".join(words))
        previous = key[:2]
    return "\n".join(text), (round(weighted / characters, 1) if characters else None)


def rotation(image) -> int:
    """Clockwise degrees (0/90/180/270) needed to stand the page upright; 0 if OSD is unavailable."""
    if "osd" not in available_languages():
        return 0
    pytesseract = _pytesseract()
    try:
        result = pytesseract.image_to_osd(image, config=_config(), output_type=pytesseract.Output.DICT,
                                          timeout=config.settings()["ocr"]["timeout_seconds"])
    except (pytesseract.TesseractError, RuntimeError):   # too little text to decide
        return 0
    return int(result.get("rotate", 0)) if float(result.get("orientation_conf", 0)) >= 2 else 0


def recognize(image, languages: str, psm: int | None = None) -> tuple[str, float | None]:
    """OCR one image (PIL or array) -> (text, confidence 0-100 or None when nothing was read)."""
    require_languages(languages)
    pytesseract = _pytesseract()
    timeout = config.settings()["ocr"]["timeout_seconds"]
    try:
        data = pytesseract.image_to_data(image, lang=languages, config=_config(psm), timeout=timeout,
                                         output_type=pytesseract.Output.DICT)
    except pytesseract.TesseractError as exc:
        raise OcrError(f"Tesseract failed: {exc}") from exc
    except RuntimeError as exc:                          # pytesseract signals a timeout this way
        raise OcrError(f"OCR timed out after {timeout}s ({exc})") from exc
    return _text_and_confidence(data)
