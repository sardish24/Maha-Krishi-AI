"""Document agent: PDFs (native or scanned, English or Gujarati) and HTML pages.

Strategy: verified profile if one matches; otherwise
  1. read every page (pypdf -> PyMuPDF -> Tesseract OCR guj+eng),
  2. rank pages by how likely they hold statistics (numbers + agriculture
     keywords in English and Gujarati) - fixed code,
  3. LLM extraction on the top pages - model decision,
  4. proposals are validated later by fixed code (grounding, units, ranges).
"""
from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup

from .. import config
from ..tools.llm_extractor.core import extract_unit
from ..tools.pdf_extractor.core import read_pages
from .base import AgentResult, ExtractionAgent

KEYWORDS = ["yield", "production", "area", "hectare", "kg/ha", "q/ha", "t/ha", "rainfall", "mm", "crop",
            "variety", "irrigat", "district", "taluka", "kharif", "rabi", "tonnes", "quintal", "sown",
            "ઉત્પાદન", "વિસ્તાર", "ઉત્પાદકતા", "હેક્ટર", "ટન", "વરસાદ", "પાક", "જિલ્લ", "ખરીફ", "રવી", "કિ.ગ્રા"]


CHUNK_CHARS = 800  # small pieces keep a 1.5B model's answers short (and fit a 6 GB GPU in training)


def chunk_units(units: list[dict]) -> list[dict]:
    """Split long pages at line boundaries so each LLM call reads (and answers) a short piece."""
    out = []
    for unit in units:
        lines, part, buffer = unit["text"].splitlines(), 0, []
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


def score_unit(text: str) -> float:
    low = text.lower()
    numbers = len(re.findall(r"\d+(?:[.,]\d+)?", text))
    keywords = sum(low.count(k) for k in KEYWORDS)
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


class DocumentAgent(ExtractionAgent):
    name = "document_agent"

    def load_units(self, document: dict) -> list[dict]:
        if document["media_type"] == "pdf":
            settings = config.settings()["ocr"]
            with self.ctx.trace.timed(self.name, "tool", "read_pdf_pages",
                                      arguments={"ocr": settings["mode"], "languages": settings["languages"]}) as step:
                pages = read_pages(document["raw"], ocr=settings["mode"], languages=settings["languages"])
                step["result"] = {"pages": len(pages), "methods": sorted({p["method"] for p in pages}),
                                  "unreadable": [p["page"] for p in pages if p["method"] == "unreadable"]}
            return pages
        if document["media_type"] == "html":
            with self.ctx.trace.timed(self.name, "tool", "read_html_blocks") as step:
                units = html_units(document["raw"])
                step["result"] = {"blocks": len(units)}
            return units
        raise ValueError(f"document_agent cannot read media type {document['media_type']}")

    def fallback(self, document: dict) -> AgentResult:
        units = self.load_units(document)
        if not self.ctx.use_llm:
            raise ValueError("No verified profile matches this document and LLM extraction is disabled (--no-llm)")
        context = document_context(units, Path(document.get("local_path", "")).name)
        units = chunk_units(units)
        ranked = sorted((u for u in units if u["text"].strip()), key=lambda u: score_unit(u["text"]), reverse=True)
        chosen = [u for u in ranked[: self.ctx.max_llm_units] if score_unit(u["text"]) > 2]
        chosen.sort(key=lambda u: units.index(u))
        self.ctx.trace.step(self.name, "tool", "select_units", arguments={"limit": self.ctx.max_llm_units},
                            result={"selected": [u["locator"] for u in chosen], "total": len(units)})
        observations, rejected = [], []
        for unit in chosen:
            with self.ctx.trace.timed(self.name, "llm", "llm_extract", decided_by="model",
                                      arguments={"unit": unit["locator"]}) as step:
                found, info = extract_unit(self.ctx.source_id, self.ctx.source_name, unit,
                                           backend=self.ctx.extractor_backend, adapter=self.ctx.adapter,
                                           context=context)
                step["result"] = info
            observations.extend(found)
        method = observations[0].method if observations else "llm"
        return AgentResult(units, observations, rejected, method)
