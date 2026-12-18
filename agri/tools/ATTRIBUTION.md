# Attribution: code reused from the TA template

The TA's reference project (https://github.com/aniketqw/AiAgentDemo) defines the layout we follow:
one folder per capability under `tools/` with the plain function in `core.py`.

| Our file | Origin | Changes |
|---|---|---|
| `static_scraper/core.py` | `tools/static_scraper/core.py` | unchanged |
| `dynamic_scraper/core.py` | `tools/dynamic_scraper/core.py` | unchanged |
| `smart_scraper/core.py` | `tools/smart_scraper/core.py` | imports adapted to our package |
| `pdf_extractor/core.py` | `tools/pdf_extractor/core.py` | keeps the pypdf → PyMuPDF → Tesseract fallback; adds per-page output for provenance, OCR language checks and word-position rows for tables; OCR moved to `ocr.py` and `preprocess.py` |

All other modules are our own. The template carries no licence file; we keep this attribution and use the code
for this course only.
