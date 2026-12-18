# Pending data work and decisions

Items that need Maharashtra data or a choice by the user. Phase 6 completes this file.

## Decisions for the user

- **D-1. How strict should answer checking be?** (`agri/agents/query_agent.py`, `ungrounded_numbers`) Differences,
  percentages and ratios of any two numbers in the tool results are accepted, so with many results most small numbers
  pass. Options: keep; derive only from numbers in the same result row; or accept no derived numbers.
- **D-2. Which period formats do the sources use?** `parse_period` rejects season-first forms such as
  'खरीप २०२३-२४' or 'Kharif 2023-24'. Add formats once real source files show which occur.
- **D-3. Faster image preprocessing.** Replacing non-local-means denoising needs an OCR accuracy comparison on
  real scans (needs Tesseract 5 and `mar`/`eng` data).
- **D-4. Pin Hugging Face model revisions** when the extractor model is chosen (only for the `hf` backend).
- **D-5. Re-ingesting a changed reading of the same file.** Should stored page text be replaced (old facts may then
  stop tracing) or versioned (schema change)?

- **D-6. Revised figures.** Facts are de-duplicated by a natural key (source, variable, crop, place, period, ...).
  When a later edition revises a number, the first stored value is kept and the revision is counted as a duplicate.
  Options: keep first (current, as in the reference); keep latest; or store both with the edition.

## Needs data or installation

- Approval to download Tesseract 5 + `mar`, `eng`, `hin`, `osd` data, Noto Sans Devanagari and `qwen2.5:7b`;
  until then OCR and model accuracy are unmeasured.
- The Maharashtra source list and official reference material (`docs/02_migration_map.md`).
- Calibrate `ocr.text_layer_min_quality`, `ocr.min_confidence` and `ocr.reject_below` on real files.
- Marathi unit abbreviations seen in real tables (e.g. 'हे.', 'मे. टन') to add to `language.unit_aliases`.
- A Marathi review of strings marked `VERIFY(language)` (`agri/i18n/mr.yaml`, place-noise words in the state profile).
