"""Document agent: PDFs and page images (native or scanned, English or Marathi) and HTML pages.

Strategy: verified profile if one matches; otherwise
  1. read every page (pypdf -> PyMuPDF -> Tesseract OCR; OCR when the text layer is empty or garbled),
  2. rank pages by how likely they hold statistics (numbers + agriculture
     keywords in English and the state's local language) - fixed code,
  3. LLM extraction on the top pages - model decision,
  4. proposals are validated later by fixed code (grounding, units, ranges).
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from bs4 import BeautifulSoup

from .. import config
from ..core.text import clean
from ..tools.llm_extractor.core import extract_unit
from ..tools.pdf_extractor.core import read_image, read_pages
from .base import AgentResult, ExtractionAgent

KEYWORDS = ["yield", "production", "area", "hectare", "kg/ha", "q/ha", "t/ha", "rainfall", "mm", "crop",
            "variety", "irrigat", "district", "taluka", "kharif", "rabi", "tonnes", "quintal", "sown"]


CHUNK_CHARS = 800  # small pieces keep a 1.5B model's answers short (and fit a 6 GB GPU in training)


def chunk_units(units: list[dict]) -> list[dict]:
    """Split long pages at line boundaries so each LLM call reads (and answers) a short piece."""
    out = []
    for unit in units:
        lines, part = unit["text"].splitlines(), 0
        buffer: list[str] = []
        if len(unit["text"]) <= CHUNK_CHARS:
            out.append(unit)
            continue
        for line in lines + [None]:
            if line is None or (sum(len(x) + 1 for x in buffer) + len(line) > CHUNK_CHARS and buffer):
                part += 1
                out.append({**unit, "locator": f"{unit['locator']}/part:{part}", "text": "\n".join(buffer)})
                buffer = []
            if line is not None:
                buffer.append(line)
    return out


def document_context(units: list[dict], file_name: str = "") -> str:
    """File name + first lines: tells the LLM e.g. which district a profile is about."""
    first = next((u["text"] for u in units if u["text"].strip()), "")
    head = " | ".join(line.strip() for line in first.splitlines()[:4] if line.strip())[:300]
    return f"file: {file_name} | {head}" if file_name else head


@lru_cache(maxsize=1)
def _keywords() -> list[str]:
    return KEYWORDS + [clean(k).lower() for k in config.state_profile()["language"]["keywords"]]


def score_unit(text: str) -> float:
    low = clean(text).lower()
    numbers = len(re.findall(r"\d+(?:[.,]\d+)?", low))
    keywords = sum(low.count(k) for k in _keywords())
    return min(numbers, 200) * 0.2 + keywords * 2.0


def html_units(raw: bytes) -> list[dict]:
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()
    units = []
    for number, row in enumerate(soup.find_all("tr"), 1):
        text = row.get_text(" ", strip=True)
        if re.search(r"\d", text) and len(text) > 20:
            units.append({"locator": f"html:tr:{number}", "text": text, "method": "html"})
    if not units:  # no tables: paragraphs grouped into ~1500 character blocks
        block, number = "", 0
        for node in soup.find_all(["p", "li", "h1", "h2", "h3", "td"]):
            block += node.get_text(" ", strip=True) + "\n"
            if len(block) > 1500:
                number += 1
                units.append({"locator": f"html:block:{number}", "text": block.strip(), "method": "html"})
                block = ""
        if block.strip():
            units.append({"locator": f"html:block:{number + 1}", "text": block.strip(), "method": "html"})
    return units


def _low(unit: dict, key: str) -> bool:
    """True if the page was OCRed with a confidence under settings ocr.<key>."""
    confidence = unit.get("confidence")
    return confidence is not None and confidence < config.settings()["ocr"][key]


def _require_text(pages: list[dict]) -> None:
    """A document that could not be read is a failed run, not a successful run with no facts."""
    readable = [p for p in pages if p["text"].strip()]
    if not readable:
        reasons = "; ".join(sorted({w for p in pages for w in p["warnings"]}))[:400]
        raise ValueError(f"No text could be read from any of the {len(pages)} page(s): {reasons or 'pages are blank'}")
    if all(_low(p, "reject_below") for p in readable):
        floor = config.settings()["ocr"]["reject_below"]
        raise ValueError(f"OCR confidence of every page is below {floor} (ocr.reject_below); nothing was extracted")


class DocumentAgent(ExtractionAgent):
    name = "document_agent"

    def load_units(self, document: dict) -> list[dict]:
        media = document["media_type"]
        if media in ("pdf", "image"):
            settings = config.settings()["ocr"]
            entry = config.sources().get(self.ctx.source_id, {})
            languages = config.state_profile()["language"]["ocr_languages"]
            psm = settings["psm"].get(entry.get("ocr_profile") or "prose")
            expected = "mr" if entry.get("language") == "Marathi" else None
            with self.ctx.trace.timed(self.name, "tool", "read_pdf_pages" if media == "pdf" else "read_image",
                                      arguments={"ocr": settings["mode"], "languages": languages, "psm": psm}) as step:
                if media == "pdf":
                    pages = read_pages(document["raw"], ocr=settings["mode"], languages=languages, psm=psm,
                                       expected_lang=expected)
                else:
                    pages = read_image(document["raw"], languages=languages, psm=psm)
                step["result"] = {"pages": len(pages), "methods": sorted({p["method"] for p in pages}),
                                  "unreadable": [p["page"] for p in pages if p["method"] == "unreadable"],
                                  "low_confidence": [p["page"] for p in pages if _low(p, "min_confidence")],
                                  "languages": sorted({p["language"] for p in pages}),
                                  "warnings": [w for p in pages for w in p["warnings"]][:5]}
            return pages
        if document["media_type"] == "html":
            with self.ctx.trace.timed(self.name, "tool", "read_html_blocks") as step:
                units = html_units(document["raw"])
                step["result"] = {"blocks": len(units)}
            return units
        raise ValueError(f"document_agent cannot read media type {document['media_type']}")

    def fallback(self, document: dict) -> AgentResult:
        units = self.load_units(document)
        if document["media_type"] in ("pdf", "image"):
            _require_text(units)
        if not self.ctx.use_llm:
            raise ValueError("No verified profile matches this document and LLM extraction is disabled (--no-llm)")
        context = document_context(units, Path(document.get("local_path", "")).name)
        units = chunk_units(units)
        ranked = sorted((u for u in units if u["text"].strip() and not _low(u, "reject_below")), key=lambda u: score_unit(u["text"]), reverse=True)
        chosen = [u for u in ranked[: self.ctx.max_llm_units] if score_unit(u["text"]) > 2]
        chosen.sort(key=lambda u: units.index(u))
        self.ctx.trace.step(self.name, "tool", "select_units", arguments={"limit": self.ctx.max_llm_units},
                            result={"selected": [u["locator"] for u in chosen], "total": len(units)})
        observations: list = []
        rejected: list[dict] = []
        for unit in chosen:
            with self.ctx.trace.timed(self.name, "llm", "llm_extract", decided_by="model",
                                      arguments={"unit": unit["locator"]}) as step:
                found, info = extract_unit(self.ctx.source_id, self.ctx.source_name, unit,
                                           backend=self.ctx.extractor_backend, adapter=self.ctx.adapter,
                                           context=context)
                step["result"] = info
            if unit.get("confidence") is not None:
                for obs in found:
                    obs.qualifiers["ocr_confidence"] = unit["confidence"]
                    if _low(unit, "min_confidence"):
                        obs.qualifiers["low_confidence"] = True
            observations.extend(found)
        method = observations[0].method if observations else "llm"
        return AgentResult(units, observations, rejected, method)
