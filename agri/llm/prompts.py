"""Prompts shared by live extraction, LoRA training data and evaluation.

Keeping one definition guarantees the adapter is trained on exactly the
format it is evaluated and used with.
"""
from __future__ import annotations

import json

from .. import config

EXTRACTION_SYSTEM = """You extract agricultural statistics for {state_label} from one piece of a source document.
The text may be in English or {local_language} (Devanagari). Copy quotes exactly as written; never translate or transliterate them.
Return JSON: {{"observations": [ ... ]}}. Each observation has keys:
  crop, variety, location, period, variable, value, unit, quote
Rules:
- Only report numbers that are written in the text. Never calculate, convert or guess.
- "quote" must be copied exactly from the text and must contain the value.
- "variable" must be one of: {variables}
- "unit" exactly as the text states it (e.g. kg/ha, ha, '00 ha, mm, t, %).
- Use "missing" for crop, variety, location or period when neither the text nor the document context states them.
  The location may come from the document context (e.g. the district a profile is about).
- A release year or invention year of a variety is NOT the observation period.
- Ignore page numbers, serial numbers, table numbers and comparison/check varieties.
- If the text has no such statistics, return {{"observations": []}}."""

EXTRACTION_USER = """Source: {source}
Document context (title / first lines): {context}
Locator: {locator}
Text:
\"\"\"
{text}
\"\"\""""


def extraction_messages(source: str, locator: str, text: str, context: str = "") -> list[dict]:
    names = ", ".join(sorted(config.variables()))
    wording = config.state_profile()["prompts"]
    system = EXTRACTION_SYSTEM.format(variables=names, state_label=wording["state_label"],
                                      local_language=wording["local_language_name"])
    return [{"role": "system", "content": system},
            {"role": "user", "content": EXTRACTION_USER.format(source=source, context=context or "none",
                                                              locator=locator, text=text)}]


def extraction_target(observations: list[dict]) -> str:
    """Canonical assistant answer used as the training target."""
    keys = ("crop", "variety", "location", "period", "variable", "value", "unit", "quote")
    return json.dumps({"observations": [{k: o.get(k, "missing") for k in keys} for o in observations]},
                      ensure_ascii=False)
