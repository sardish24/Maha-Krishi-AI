"""User-facing CLI messages. Language: AGRI_UI_LANG (en, mr); missing keys fall back to English."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

FOLDER = Path(__file__).resolve().parent


@lru_cache(maxsize=None)
def catalog(language: str) -> dict[str, str]:
    path = FOLDER / f"{language}.yaml"
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def language() -> str:
    return os.environ.get("AGRI_UI_LANG", "en").strip().lower() or "en"


def t(key: str, /, **values) -> str:
    """Translated message for `key`, formatted with `values`."""
    text = catalog(language()).get(key) or catalog("en")[key]
    return text.format(**values) if values else text
