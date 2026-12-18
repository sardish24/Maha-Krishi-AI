# Challenge note: getting trustworthy numbers out of Gujarat's agricultural documents

## The challenge

Gujarat's agricultural statistics are spread over formats that were made for people, not programs:
Excel workbooks with multi-row headers and scaled units (`"00" ha`, `"00" MT`, cotton in bales of 170 kg),
statistical PDFs whose tables are split across pages and whose district names are broken into pieces by
text extraction (`Ahm edabad`), daily IMD reports where a district's values sit on a different line from its
name, indicator sheets that print the unit in a separate column (or, for cotton, in Gujarati digits on another
line), free-text variety descriptions mixing the variety's yield with the yields of comparison checks, and
weather APIs that return numbers but no place name. The same district is spelled `Arvalli`, `Aravalli` and
`ARAVALLI`. The task is to turn all of this into one queryable database **without inventing a single number**,
while keeping every value traceable to its page, cell or JSON pointer.

## What the literature covers (by theme)

| Theme | What is known | Gap for our problem |
|---|---|---|
| PDF table extraction | Text-layer tools (pypdf, PyMuPDF) preserve characters but not table structure; learned table structure recognition (PubTables-1M / Table Transformer [4]; Docling [5]) recovers cells from layout | Trained mostly on scientific/financial tables; no handling of Indian unit scales or split-page district tables |
| OCR | Tesseract [6] supports Gujarati, accuracy depends on scan quality | Numbers in Gujarati digits must still be mapped to fields |
| LLM information extraction | LLMs can extract structured records from text with little task-specific data [7]; hallucination is a known failure mode [8] | Grounding to the source is not guaranteed by the model itself |
| Agents and tool use | Interleaving reasoning with tool calls (ReAct [9]; Toolformer [10]) lets a model choose tools | Agents choosing parsers adds non-determinism where exactness is needed |
| Parameter-efficient fine-tuning | LoRA [1] and QLoRA [2] adapt models by training <3 % of parameters, on consumer GPUs | Benefit on small, domain-specific extraction sets must be measured, not assumed |
| Text-to-SQL | Cross-domain text-to-SQL is a hard benchmark task [11] | Agricultural units, seasons and Indian place names need schema guidance |
| Reanalysis weather | ERA5 [12] gives gap-free daily weather on a ~25 km grid | It is model-derived, so it must not be presented as station observations |
| Base model | Qwen2.5 [3] instruct models support tool calling and JSON output; 1.5B and 7B are Apache-2.0 | – |

**Our position:** combine exact, verified parsers for layouts we know (fixed code), an LLM only where layouts
vary (proposals), and fixed-code grounding checks that every number appears in a quote that appears in the
source - so the model can widen coverage but cannot add an unsupported number.

## Tools actually run on our sources

### PDF text tools on our district tables (`python scripts/compare_pdf_tools.py`)

| Test (our PDF) | Tool | District names intact | Lines with name and values | Time |
|---|---|---:|---:|---:|
| GJ10 table 8, pages 44-45 | pypdf plain | 31 / 33 | 29 | 0.07 s |
| | pypdf layout mode | 33 | 32 | 0.07 s |
| | PyMuPDF plain text | 33 | 0 (one word per line) | 0.03 s |
| | PyMuPDF words → rows (ours) | 33 | 32 | 0.01 s |
| GJ10 table 6 (split over 4 pages) | pypdf plain | 33 | 33 | 0.05 s |
| | PyMuPDF words → rows (ours) | 34 | 33 | 0.02 s |
| GJ09 IMD district rainfall | every tool | 33 | **2** | ≤0.14 s |

Observed (not documented) behaviour: pypdf plain text split two district names; PyMuPDF plain text puts every
cell on its own line; **no tool puts IMD values on the same line as the district name** (2 of 33), because the
report prints values vertically centred in a taller cell. We therefore read word coordinates (PyMuPDF) and
assign IMD values to the waiting district and to columns by x-position. This also handles blank cells,
which we first met in the 23-11-2026 report (2 districts with no ACTUAL value).
Full numbers: `eval/results/pdf_tool_comparison.csv`.

### Deterministic profiles vs LLM extraction

Profiles are exact and fast (e.g. a DAG workbook, 21 k values, in about 10 s) but only for known layouts.
For layouts with no profile the LLM is the only option. On two pages of the JAU variety report the 7B model
proposed 14-18 values of which validation kept only 3-4: the rest were comparison-check yields, percentage
gains labelled as yields, or recommendations outside Gujarat - exactly the hallucination risk in [8], caught
by the grounding rules. The base-vs-adapter comparison is in `eval/adapter_comparison.csv`.

### Base model vs LoRA adapter (`python eval/adapter_eval.py`)

| Held-out group | n | Qwen2.5-1.5B base F1 | + LoRA adapter F1 |
|---|---:|---:|---:|
| DES indicator sheets, 13 unseen districts | 143 | 0.000 | 0.993 |
| Open-Meteo JSON, unseen 2023 files | 26 | 0.000 | 1.000 |
| JAU variety free text (whole report held out) | 8 | 0.000 | 0.182 |
| All | 177 | 0.000 | 0.976 |

Observed: 325 of the base model's 354 proposals used variable names outside the vocabulary and 26 had empty
quotes, so the same validation rejected all of them; the adapter's proposals passed in 447 of 452 cases. The adapter
learned the schema and grounding discipline, not new knowledge, and does not transfer to narrative text (only 4
free-text training examples). Train/held-out file overlap by SHA-256: 0.

### Gujarati document (GJ12) through the LLM path

Qwen2.5-7B read the Gujarati article (text layer with broken vowel signs; numbers intact). Three failure types were
observed and turned into fixed-code rules: values with the unit glued on ('62.30 lakh metric tons', now split by
code), a guessed unit ('t' for a table in thousand tonnes, 'હજાર ટન' - now rejected unless the unit is written in the
document) and a Gujarati proverb proposed as a crop name (now rejected unless the crop is in `configs/crops.yaml`,
which includes Gujarati crop names). Indian number words (lakh, hazar) and Gujarati unit words are converted
explicitly in `agri/core/units.py`.

## Research limits vs our implementation limits

| Limitation | Research or implementation? |
|---|---|
| A model may produce a fluent but unsupported number | Research (known LLM behaviour [8]); mitigated by our grounding checks |
| Table structure from scanned PDFs is not solved for all layouts | Research [4, 5] |
| Our profiles cover the layouts we verified (DAG APY workbooks, DES district tables, IMD report, Open-Meteo) | Implementation |
| Our LLM path runs at seconds per page on a 6 GB laptop GPU | Implementation (hardware) |
| Cotton production in bales at an unstated scale is rejected | Implementation choice (refuse rather than guess) |
| GJ02/GJ03/GJ08/GJ12 servers refuse scripted downloads (HTTP 403/406) | Access, not method |
| ERA5 is not station data | Property of the source [12] |

## References

1. E. J. Hu et al., "LoRA: Low-Rank Adaptation of Large Language Models," ICLR 2022 (arXiv:2106.09685).
2. T. Dettmers, A. Pagnoni, A. Holtzman, L. Zettlemoyer, "QLoRA: Efficient Finetuning of Quantized LLMs," NeurIPS 2023 (arXiv:2305.14314).
3. Qwen Team, "Qwen2.5 Technical Report," arXiv:2412.15115, 2024.
4. B. Smock, R. Pesala, R. Abraham, "PubTables-1M: Towards comprehensive table extraction from unstructured documents," CVPR 2022.
5. C. Auer et al., "Docling Technical Report," arXiv:2408.09869, 2024.
6. R. Smith, "An Overview of the Tesseract OCR Engine," ICDAR 2007.
7. D. Xu et al., "Large Language Models for Generative Information Extraction: A Survey," arXiv:2312.17617, 2023.
8. Z. Ji et al., "Survey of Hallucination in Natural Language Generation," ACM Computing Surveys 55(12), 2023.
9. S. Yao et al., "ReAct: Synergizing Reasoning and Acting in Language Models," ICLR 2023 (arXiv:2210.03629).
10. T. Schick et al., "Toolformer: Language Models Can Teach Themselves to Use Tools," NeurIPS 2023 (arXiv:2302.04761).
11. T. Yu et al., "Spider: A Large-Scale Human-Labeled Dataset for Complex and Cross-Domain Semantic Parsing and Text-to-SQL Task," EMNLP 2018.
12. H. Hersbach et al., "The ERA5 global reanalysis," Quarterly Journal of the Royal Meteorological Society 146(730), 2020.
