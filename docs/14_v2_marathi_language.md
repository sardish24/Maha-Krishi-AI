# Phase 8: v2 Marathi-first language handling

Design only. Roadmap step R4 (doc 16). Marathi wording in this document is marked VERIFY(language) for the
user, a native reader (PROGRESS.md), to check.

## 1. What the question can look like

| Form | Example (illustrative, VERIFY(language)) | Script |
|---|---|---|
| Marathi | "लातूर जिल्ह्यात २०२४-२५ मध्ये सोयाबीनचे उत्पादन किती झाले?" | Devanagari |
| English | "Soybean production in Latur in 2024-25?" | Latin |
| Mixed | "Soybean चे उत्पादन Latur मध्ये किती?" (doc 08 §2) | both |
| Romanised Marathi | "latur madhye soybean che utpadan kiti zale" | Latin |
| Hindi | "लातूर में सोयाबीन का उत्पादन कितना है?" | Devanagari |

## 2. Language identification for questions

A new function `language.detect_query(text) -> {lang, script, romanised, confidence, reply_lang}`. It reuses the
v1 `detect` for page text unchanged.

1. **Script shares** (v1 `_script_shares`): Devanagari, Latin or other.
2. **Devanagari part.** Marathi versus Hindi uses v1 `_devanagari_language`: Marathi and Hindi function words and
   endings, both VERIFY(language), then `lingua` if installed and confident. `lingua` supports Marathi and Hindi
   and works offline (VERIFIED, https://github.com/pemistahl/lingua-py: 75 languages including Marathi;
   "Apache-2.0"; "can be used completely offline"). v1 notes that lingua labels short Marathi headings as Hindi,
   which is why the word rules come first.
   - Questions are short (often under v1's `MIN_LETTERS = 12`), so the query detector adds **Marathi-only
     letters and markers** as strong evidence. The letter `ळ` is already in v1's `_MARATHI` pattern.
   - Domain words also count: question words किती, कोणते, काय, कधी, कुठे; postpositions मध्ये, चे, ची, चा, साठी.
     These are VERIFY(language).
3. **Latin part: English or romanised Marathi?** Rules:
   - A lexicon of romanised Marathi markers counts as evidence:
     - question words: kiti, kay, kadhi, kuthe, konte
     - postpositions: madhye, madhe, made, che, chi, cha, sathi, var
     - verbs: aahe, ahe, zala, zale, hota, karava, karayche
     - frequent domain words: pik, paus, bhav, khat, favarni
     - all VERIFY(language)
   - Glossary hits for **romanised** forms count, but English forms do not ("soybean" is both).
   - If at least 2 marker tokens are found, or markers make up at least 25% of the content tokens, the text is
     romanised Marathi.
   - IndicLID was considered as the model-based option. It covers "Marathi (Latin script) | mar_Latn" and
     "Marathi (Devanagari script) | mar_Deva", is MIT-licensed, and its README reports roman LID accuracy 0.80 for
     the full 1.4 GB model and 0.71 for the 357 M fastText-only model (VERIFIED,
     https://github.com/AI4Bharat/IndicLID). Those figures are the authors', on their own test set. It is a
     depth-later option (V-6) because of its size and its BERT stage, which is heavy on a CPU.
   - fastText `lid.176` recognises `mr` (VERIFIED, https://fasttext.cc/docs/en/language-identification.html: 176
     languages; `.ftz` file 917 kB). It is licensed "Creative Commons Attribution-Share-Alike License 3.0"
     (VERIFIED). The share-alike terms need a licence decision before the model is bundled. It does not
     separate romanised Marathi.
4. **Mixed.** Both scripts are at least 20% (v1 `MIXED_SHARE`). The Devanagari part decides between Marathi and
   Hindi. Mixed is treated as Marathi unless the Devanagari part is Hindi.
5. **Unknown** (too short, digits only, or names only): reply in the configured default, `language.default_reply:
   mr` (V-7).

## 3. Reply language

| Detected | Reply | Notes |
|---|---|---|
| mr | Marathi (Devanagari) | |
| mixed (Marathi + English) | Marathi | crop and place names in Marathi; source titles as printed |
| romanised mr | Marathi in Devanagari (recommendation, V-7) | alternatively romanised output via `indic-transliteration`, a rule-based scheme converter (MIT, VERIFIED https://pypi.org/project/indic-transliteration/); romanised output is not standardised and is hard to read for longer answers |
| en | English | |
| hi | Marathi, with a one-line note that Hindi is not supported yet (recommendation, V-7) | Hindi answers are depth-later |
| unknown | `language.default_reply` | |

**Who writes the reply:** templates in `agri/i18n/{mr,en}.yaml` (new keys per answer type: numeric value, no
data, out of scope, refusal, forecast, price, passage framing, labels for stage, status and staleness). Slots are
filled from evidence:
- place names from `locations.name_mr` / `locations.name`
- crop names from the glossary's Marathi or English canonical form
- units from a unit display table (`ha` → "हेक्टर", `t` → "टन", `kg/ha` → "कि.ग्रॅ./हेक्टर", `mm` → "मि.मी."; from the
  state profile `unit_aliases`, reversed)
- digits per `language.reply_digits: ascii | devanagari` (V-7; `indic.normalize(digits='devanagari')` already
  exists)

Quotes are **never translated**. A Marathi question answered from an English source shows the English quote,
under a Marathi template line ("स्रोतातील मजकूर (इंग्रजी):"). An optional model translation is depth-later and
must pass the support check.

**Language check** (doc 13 `language.py`): `detect` on the template-and-summary part of the answer, not on the
quotes, must equal `reply_lang`. A model summary in the wrong language is dropped.

## 4. Glossary and synonyms

The glossary lives at `configs/glossary/`, one YAML per domain. Every entry has a canonical id, English forms,
Marathi forms, romanised forms and a source; every Marathi form is VERIFY(language).

```yaml
# configs/glossary/crops.yaml (shape only; values to be written from sources)
soybean:
  canonical: Soybean            # matches configs/crops.yaml
  en: [soybean, soyabean, soya bean]
  mr: [सोयाबीन]
  romanised: [soyabin, soybin]
  source: MH10                  # Phase 7: Marathi words source
```

| File | Content | Seed from |
|---|---|---|
| `crops.yaml` | the main crops of Maharashtra first (breadth: the crops in the APY files, MH11/MH12) | `configs/crops.yaml` + MH10 + the APY files' Marathi headers |
| `places.yaml` | generated, not hand-written: district and taluka names (en, mr, LGD local name) from `location_names`; romanised variants added by hand for districts (e.g. jilha spellings) | LGD (MH01, MH03) |
| `units.yaml` | area, mass, yield, rainfall, price and dose units in both scripts | state profile `unit_aliases` (extended) |
| `seasons.yaml` | खरीप/kharif, रब्बी/rabi, उन्हाळी/summer, agricultural year forms ("२०२४-२५") | state profile `seasons.aliases` |
| `terms.yaml` | variables (उत्पादन production, क्षेत्र area, उत्पादकता yield, पाऊस rainfall, भाव price, ...) mapped to `variables.yaml` names | state profile `keywords` |
| `topics.yaml` | pest, disease, fertiliser, irrigation, scheme words for chunk tagging | new |
| `pesticides.yaml` | Marathi and trade-name forms of products on the CIB&RC list | MH49 (doc 13 §5) |

Glossary uses:
- **slot filling** for template SQL: variable, crop, place, season and period
- **query expansion** for FTS (doc 11 §3)
- **entity checks** (doc 13 §2)
- **reply rendering**

A glossary gap shows up as an unfilled slot. The question then goes to the v1 tool loop or is refused, and the
gap is logged to `logs/glossary_misses.csv` for review. Nothing is guessed.

## 5. Normalisation pipeline

The same steps apply to questions, chunks and glossary keys. Display text is never altered; only the matching key
is.

1. `indic.normalize` (v1): NFC, zero-width cleanup that keeps ZWJ/ZWNJ inside Devanagari.
2. Digits to ASCII for matching (`TO_ASCII_DIGITS`, v1).
3. Latin to lower case. Devanagari has no case.
4. **Matching-key folds** for lookups only (a set of rules, each VERIFY(language), each with a test):
   - anusvara versus a nasal consonant cluster in common words
   - `ॅ` and `ॉ` in English loan words, which are written with or without them (कॅनॉल/कनाल)
   - nukta forms
   - the eyelash-ra ZWJ sequence
   - `ई`/`इ` and `ऊ`/`उ` length differences, which are common in typed text
   These folds only widen matches. A fold that merges two different glossary entries is a test failure.
5. Light stemming (doc 11 §3) for index and query, never for display.
6. Romanised Marathi is matched through the glossary's romanised forms first. As a fallback,
   `indic-transliteration` converts the romanised question to Devanagari (scheme guess: ITRANS-like). The result
   is used only for FTS matching, at a lower weight. Users do not type a standard scheme, so this is approximate
   and is measured in the eval (romanised block).
7. IndicXlit, a "transformer-based ... (~11M)" model for roman to native script covering Marathi, MIT-licensed,
   "trained on words as inputs" (VERIFIED, https://github.com/AI4Bharat/IndicXlit). Its inference dependencies
   are not stated in the README, so it is depth-later (V-6).

## 6. MVL and depth-later

- **MVL:**
  - `detect_query` with the rules above
  - reply by templates in mr and en
  - glossary for the main crops, all district and taluka names, units, seasons and variables
  - normalisation with tested folds
  - romanised matching through the glossary
  - the language-match check
- **Depth later:**
  - IndicLID or fastText for language ID (after the licence decision)
  - IndicXlit for transliteration
  - Hindi replies
  - translated quotes
  - a glossary grown from KCC phrasing (MH65)
  - voice input
