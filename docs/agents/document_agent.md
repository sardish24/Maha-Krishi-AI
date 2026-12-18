# Document agent

**Code:** `agri/agents/document_agent.py` | **Sources:** GJ06, GJ07, GJ10 (done/partial); GJ08, GJ12 (pending)

**Responsibility:** PDFs (native, scanned, Gujarati) and HTML pages → proposed observations.

**Strategy**
1. A verified profile when the document's fingerprint matches (fixed code):
   `gj06_jau_variety_table`, `gj07_nau_variety_table`, `gj10_district_tables` (tables 6–10, driven by
   `configs/table_specs.yaml`).
2. Otherwise: read every page (pypdf → PyMuPDF → Tesseract `guj+eng` OCR), split pages into 800-character
   pieces, rank them by numbers and agriculture keywords (English and Gujarati), and send the top pieces to
   the **LLM extraction tool**, with the file name and first lines as document context.

| Decision | Made by |
|---|---|
| Use a profile or the LLM | fixed code (fingerprint) |
| Which pages to read | fixed code (keyword + number score) |
| Which values, crops, places and periods a page states | **model** (Qwen2.5-1.5B + LoRA adapter, or Qwen2.5-7B) |
| Whether a proposal is stored | fixed code (validation and grounding) |

**Inputs:** file or URL, source id. **Outputs:** observations with page, quote and locator; page text kept as
source units for trace-back.

**Tools:** `pdf_extractor` (pages, OCR, word-position rows), `llm_extractor`, deterministic profiles.

**Limitations:** layouts without a profile depend on the LLM, which is slower (seconds per page piece on a
6 GB GPU). OCR needs Tesseract with Gujarati data (optional install). Values whose unit is printed elsewhere
on the page (e.g. cotton in bales) are rejected rather than guessed. GJ08 and GJ12 refuse scripted downloads.
