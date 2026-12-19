# Phase 8: v2 text knowledge layer

This layer covers advisory documents in Marathi and English: agromet bulletins (MH38, MH39), university
recommendations and package of practices (MH48 to MH55), scheme GRs (MH60, MH61) and the CIB&RC pesticide lists
(MH49). The layer reads them, cuts them into chunks, tags the chunks, retrieves them, and answers by quoting them
with the page. Design only. Roadmap steps R5 and R6 (doc 16).

## 1. Ingestion

```mermaid
flowchart LR
  A[file or URL] --> B[fetcher.acquire — v1]
  B --> C[read_pages — v1<br/>pypdf → PyMuPDF → Tesseract mar+eng]
  C --> D[page quality: method, ocr_confidence,<br/>text_quality, language, flags → page_quality]
  D --> E{page usable?}
  E -->|no: below reject_below or garbled| X[stored, flagged, not chunked]
  E -->|yes| F[normalise: indic.normalize NFC,<br/>zero-width, fix_danda on prose only]
  F --> G[structure: headings, lists, tables, prose]
  G --> H[chunker §2]
  H --> I[tagger §4 → chunk_tags]
  I --> J[index §3 → chunks_fts<br/>(+ chunk_vectors if enabled)]
  J --> K[doc_meta: date, status, series, approved]
```

- **Entry point.** A new `text_agent` (an `ExtractionAgent` subclass, so it is traced like the others), reached
  through `run.py ingest <file> --as text --doc-type advisory`. The supervisor routes it by this flag or by the
  manifest entry's new `use: text | facts | both`. A document can feed both paths: a bulletin with a rainfall
  table gives observations (v1 path) and chunks (v2 path).
- **OCR** reuses `pdf_extractor.read_pages` unchanged (settings `ocr.mode`, `dpi`, `psm`, `preprocess`). Tables
  use `psm.table` when the manifest says `ocr_profile: table`.
- **Quality score per page.** This is stored, not recomputed.
  - `ocr_confidence` is Tesseract's mean word confidence, already returned by `read_pages`.
  - `text_quality` is `indic.text_layer_quality`. It catches orphan vowel signs, double matras and mixed-script
    glyphs.
  - `flags`:
    - `low_confidence` when below `ocr.min_confidence`.
    - `garbled_layer` when below `ocr.text_layer_min_quality`.
    - `vowel_order_suspect`, a new heuristic for 06 F2/D-8: Devanagari words that begin with a vowel sign, or
      an i-matra (ि) that follows a consonant cluster in an impossible order. When a text layer is suspect, the
      page is re-read with OCR if `ocr.mode=auto` (decision D-8).
    - `hindi_detected` when `language.detect` says hi.
  - The thresholds are the existing placeholders and are marked `TODO(data)` until calibrated on MH72 scans (R12).
- **Low-confidence policy.** Chunks from `low_confidence` pages are indexed but carry `min_quality`. They can be
  cited only together with a second chunk that agrees, or when the answer shows the warning "this text was read
  from a poor scan; check the original page N". They can never be the only support for a dose (doc 13).

## 2. Chunking rules

Goal: each chunk is a unit a farmer's question can be answered from, and its text is an **exact slice** of the
stored page text, so a quote is always verifiable (`chunks.char_start` and `char_end`).

| Rule | Detail |
|---|---|
| Structure first | Detect headings (short lines, numbered `१.`, `1.`, `(अ)`, `(a)`, bold markers from PyMuPDF spans if available, or lines ending in `:`), lists (lines starting `१)`, `1)`, `-`, `•`, `(i)`) and tables (§2.1). Each heading opens a section. `section` stores the heading path, which is also indexed. |
| Size | Target 400 to 900 characters for prose. Characters, not tokens, because no tokenizer is shared between the FTS and the models. Hard maximum 1,500. A short section stays whole even if under 400. |
| Boundaries | Split only at sentence ends: Devanagari danda `।` and `॥`, `.`, `?`, `!` followed by a space or newline, or a blank line. Never inside a number, a unit ("२.५ मि.ली./लिटर"), or a parenthesis. `fix_danda` runs on prose only, because in tables `|` is a column rule (as `indic.fix_danda` already documents). |
| Overlap | One sentence of overlap between consecutive prose chunks of the same section, so a recommendation that spans a boundary is found from either side. Offsets still point into the page. |
| Lists | A numbered list stays in one chunk with its lead-in sentence. If longer than 1,500 characters, it is split between items, and the lead-in plus heading is repeated as `section`, not copied into `text`. |
| Cross-page | A chunk may continue onto the next page only when a sentence crosses the page break. It records `locator` of the start page and the end page in `char_end` metadata. The citation then says "pages 4-5". |
| Mixed language | Not split by language. `language` is the majority language of the chunk (`language.detect`). |

### 2.1 Tables

Advisory tables (pest, product, dose, waiting period) are where doses live, so they need special care.

- **Detection.** Three or more consecutive lines with the same number of column separators (two or more spaces,
  tab, `|`), or PyMuPDF table detection if available, or an OCR page read with `psm.table`.
- **One chunk per row group.** Each chunk holds the header row plus up to 8 data rows. The header is repeated for
  every chunk of the same table, so each chunk reads on its own: "पीक | कीड | कीटकनाशक | मात्रा प्रति १० लिटर
  पाणी". `kind=table`.
- **Row integrity.** A dose (number + unit) is never separated from its product name and crop in the same row. If
  OCR merges or drops cells so that a row's cell count differs from the header, the chunk is flagged
  `table_misaligned`. Doses from misaligned rows are never shown (doc 13 §5).
- Numeric statistics tables in a text document still go to the v1 observation path as well.

## 3. Index and keyword retrieval (MVL)

**Tokenizer finding (tested in this phase).** SQLite FTS5's `unicode61` tokenizer counts only letters, numbers
and private-use characters as part of a token by default. Everything else is a separator. The categories option
lets more be included (VERIFIED, https://www.sqlite.org/fts5.html §4.3.1: "all unicode characters assigned to a
general category beginning with 'L' or 'N' ... or to category 'Co' ... are considered tokens. All other
characters are separators", with the example `categories 'L* N* Co Mn'`). Devanagari vowel signs and the virama
are combining marks (Mn/Mc).

Tested in memory on this machine (Python's bundled SQLite 3.45.3) with the sentence "सोयाबीन पिकावरील खोडमाशी
नियंत्रणासाठी शिफारस":

| Tokenizer | Tokens produced |
|---|---|
| default `unicode61` | fragments: `क`, `ख`, `ठ`, `डम`, `त`, `न`, ... (words are cut at every vowel sign; unrelated words share fragments, so matches are noise) |
| `unicode61 categories 'L* N* Co M*' remove_diacritics 0` | whole words: `सोयाबीन`, `पिकावरील`, `खोडमाशी`, `नियंत्रणासाठी`, `शिफारस` |
| `trigram` | character trigrams (`खोड`, `काव`, ...): substring matching |

So the MVL index uses `categories 'L* N* Co M*' remove_diacritics 0`. Diacritic removal is described for Latin
characters only (VERIFIED, same page), so it is switched off to be safe. A second, smaller trigram index is a
candidate for romanised or OCR-noisy queries (V-3). Trigram queries shorter than 3 characters do not match
(VERIFIED, §4.3.4).

**What is indexed** (`text_norm`): the chunk text after `indic.normalize(digits='ascii')`, lower-cased Latin, plus
**light stems**. Marathi attaches case and postposition endings to the word ("पिकावरील" = पीक + वरील, "जिल्ह्यातील"
= जिल्हा + तील). A rule list of common endings (`ातील`, `मधील`, `मध्ये`, `साठी`, `वरील`, `चे`, `ची`, `चा`, `च्या`,
`ला`, `ना`, `ने`, `ांचे`, ... — VERIFY(language), started from the ones already in `core/language.py`) produces a
stem that is added as an extra token. Prefix queries (`पिक*`) are used as a fallback. Stems are indexed only and
never shown.

**Query processing:**
1. Normalise the question the same way.
2. Expand with the glossary (doc 14): each crop, pest, place or unit term becomes an OR group of its Marathi,
   English and romanised forms ("soybean" OR "सोयाबीन" OR "soyabean").
3. Drop stop words in both languages (a list, VERIFY(language)).
4. Apply tag filters from the question's slots (`chunk_tags` crop, district or zone, season).
5. Exclude `superseded` documents.
6. Rank with FTS5 `bm25()`. Better matches get lower values, per the page summary (LISTED: the bm25 section of
   fts5.html was summarised, not read verbatim; check before relying on it).

**Cost:** no model, no download, and the index lives inside the existing SQLite file. Latency on this laptop is
to be measured in R5, with no numbers assumed here.

## 4. Metadata tagging (rule-based in the MVL)

| Tag | How | Source of truth |
|---|---|---|
| crop | glossary match (Marathi, English, romanised forms) in the section heading or text | `configs/crops.yaml` + `configs/glossary/crops.yaml` |
| district / taluka | v2 resolver on word n-grams, accepted only on an exact alias match (no fuzzy match in tagging) | `location_names` |
| zone | district → agro-climatic zone map; a document about a zone tags all its chunks | `location_extra.agro_zone` (MH07, TODO(data)) |
| season | `seasons.aliases` in the state profile (खरीप, रब्बी, उन्हाळी, kharif, ...) | state profile |
| topic | keyword lists: pest, disease, fertiliser, irrigation, sowing, harvest, scheme, weather (Marathi and English, VERIFY(language)) | `configs/glossary/topics.yaml` |
| product | pesticide or active-ingredient names from the CIB&RC list | MH49 list loaded as a reference table (doc 13 §5) |
| document date | in order: manifest field, then a date in the title, then the first-page date pattern (Devanagari or ASCII digits, Marathi month names VERIFY(language)), then the file name. `date_source` records which. | `doc_meta` |
| source | manifest id | `sources` |
| status | §6 rules | `doc_meta` |

LLM tagging is depth-later, and only with review. A weak model mis-tagging a district would send advice to the
wrong place.

## 5. Retrieval options compared

The claims below are tagged. CPU cost is given as model size and work per query, because no timing was measured
and no benchmark numbers are quoted.

| Option | Marathi support (evidence) | Size / CPU cost | Pros | Cons |
|---|---|---|---|---|
| **A. FTS5 BM25 + glossary + light stems** (MVL) | tokenizer tested on Marathi in this phase (§3) | no model; index inside SQLite | exact, explainable, instant to rebuild; quotes map to offsets; works with `llm.provider: none` | no paraphrase matching; English↔Marathi only through the glossary |
| B1. `intfloat/multilingual-e5-small` | `mr` is in the model card's language list (VERIFIED, raw README YAML: https://huggingface.co/intfloat/multilingual-e5-small/raw/main/README.md); licence MIT (VERIFIED) | dimension, layers and the query/passage prefix rule UNCHECKED (the card did not load fully) | small multilingual model | Marathi quality unmeasured; needs `sentence-transformers` or ONNX (a new dependency) |
| B2. `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | "50 languages" tag (VERIFIED); `mr` in the list per a tool summary only (LISTED, https://www.sbert.net/docs/sentence_transformer/pretrained_models.html) | 0.1B params, 384 dimensions, max_seq_length 128 (VERIFIED, https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2); Apache-2.0 | small | 128-token limit truncates chunks; trained for paraphrase, not retrieval |
| B3. `BAAI/bge-m3` | "more than 100 working languages"; **Marathi not named** (VERIFIED, https://huggingface.co/BAAI/bge-m3); MIT | 567M params, 1.2 GB via Ollama `bge-m3` with `/api/embed` (VERIFIED, https://ollama.com/library/bge-m3); 8192 tokens, 1024 dimensions (VERIFIED, HF card) | runs through **Ollama, which is already in the stack** (no new Python dependency); dense, sparse and multi-vector retrieval (VERIFIED) | largest of the options; Marathi quality unmeasured |
| B4. `l3cube-pune/marathi-sentence-similarity-sbert` (MahaSBERT) | Marathi-specific (VERIFIED card; paper arXiv 2211.11187 VERIFIED abstract: "state-of-the-art sentence-BERT models for Marathi and Hindi"); CC BY 4.0 | 768 dimensions (VERIFIED); BERT-base size UNCHECKED | built for Marathi | Marathi only: English questions need another model; trained on machine-translated NLI/STS (VERIFIED abstract), not retrieval |
| B5. `l3cube-pune/indic-sentence-similarity-sbert` (IndicSBERT) | "works for English, Hindi, Marathi, ..." (VERIFIED card); CC BY 4.0 | dimension not stated | one model for Marathi and English | cross-lingual retrieval quality unmeasured |
| C. **Hybrid**: A + one of B, combined by reciprocal rank fusion | as for the B chosen | A + an embedding pass at query time; the index pass at ingestion | paraphrases and exact terms both found | two systems to tune; the gain must be shown on our eval, not assumed |

**Recommendation (V-2):** build A as the MVL behind a `Retriever` interface (`search(query, filters, k) ->
[Passage]`), and make embeddings an optional provider (`settings.embeddings.provider: none | ollama |
sentence_transformers`). After real documents are loaded, compare A, A+B3 (via Ollama, no new dependency) and
A+B1 or B5 on the retrieval hit-rate metric (doc 15), and switch only if the gain clears the gate. Reciprocal rank
fusion is a standard method (UNCHECKED source in this phase); the formula is fixed in code with `k=60`, to be
re-checked.

## 6. Quote-first answers, citations and stale documents

**Answer format** (rendered by code from i18n templates in the question's language; the Marathi wording is
VERIFY(language)):

```
<one-line framing from a template, e.g. "Source text on stem fly control in soybean:">
“<exact quote from the chunk, ≤ 400 characters, cut at sentence boundaries>”
— <document title>, <publisher>, <date or "date not stated">, page <N>  [<status label>]
(optional) Summary: <1-2 sentences from the model, shown only if it passes the support check in doc 13>
```

- **At most 3 passages.** Each passage is cited separately, and the answer never merges two sources into one
  sentence.
- **The quote is the evidence.** The citation's quote must be a verbatim substring of `chunks.text`, which is
  checked (doc 13 §4). The page link is `documents.uri` with `#page=N` for PDFs.
- **Status label:**
  - `current`: no label.
  - `unknown`: "date not known; check whether this advice is still current".
  - `superseded`: excluded by default. If it is the only match, it is shown only for history questions ("what was
    advised in 2022"), with "superseded by &lt;title, date&gt;".
- **Age.** Advisories carry `valid_to` (agromet: the forecast window). Past `valid_to`, the label reads "this
  advisory was for &lt;dates&gt;".
- **No passage above the minimum score** (`retrieval.min_score`, calibrated in R12), or none after the filters,
  leads to the refusal template: "I cannot answer this from the sources." / "उपलब्ध स्रोतांमधून मी या प्रश्नाचे
  उत्तर देऊ शकत नाही." (VERIFY(language)). The answer adds which document types were searched.
- **Doses** follow doc 13 §5 before display.

## 7. MVL and depth-later

- **MVL:**
  - ingestion with stored page quality
  - prose, list and table chunking
  - rule tags
  - FTS5 with the Marathi tokenizer and light stems
  - glossary expansion
  - quote-first answers with page citations and status labels
  - refusal
- **Depth later:**
  - embeddings and hybrid search
  - a multilingual reranker
  - table-cell question answering
  - LLM-assisted tagging with review
  - layout-aware PDF parsing
  - image-only advisories (posters)
  - a trigram index for romanised queries if the glossary is not enough
