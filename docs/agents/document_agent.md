# Document agent

**Code:** `agri/agents/document_agent.py` | **Sources:** TODO(data)

**Responsibility:** PDFs (native or scanned), page images (PNG/JPEG/TIFF) and HTML pages, in English or Marathi, → proposed observations.

**Strategy**
1. A verified profile when the document's fingerprint matches (fixed code). TODO(data): none yet for
   Maharashtra sources; district tables can be declared in `configs/table_specs.yaml`.
2. Otherwise: read every page (pypdf → PyMuPDF → Tesseract `mar+eng` OCR when the text layer is empty or garbled), split pages into 800-character
   pieces, rank them by numbers and agriculture keywords (English and Marathi), and send the top pieces to
   the **LLM extraction tool**, with the file name and first lines as document context.

| Decision | Made by |
|---|---|
| Use a profile or the LLM | fixed code (fingerprint) |
| Which pages to read | fixed code (keyword + number score) |
| Which values, crops, places and periods a page states | **model** (Qwen2.5-7B via Ollama by default) |
| Whether a proposal is stored | fixed code (validation and grounding) |

**Inputs:** file or URL, source id. **Outputs:** observations with page, quote and locator; page text kept as
source units for trace-back.

**Tools:** `pdf_extractor` (pages, OCR, word-position rows), `llm_extractor`, deterministic profiles.

**Limitations:** layouts without a profile depend on the LLM, which is slower (seconds per page piece on a
6 GB GPU). OCR needs Tesseract with `mar` and `eng` data. Each OCR page gets a confidence; low pages are flagged (`low_confidence`) and very low ones are not sent to the model. Values whose unit is printed elsewhere
on the page (e.g. cotton in bales) are rejected rather than guessed. OCR thresholds are placeholders until calibrated on real scans (TODO(data)).
