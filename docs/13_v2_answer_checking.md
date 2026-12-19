# Phase 8: v2 answer checking

Design only. Roadmap step R7 (doc 16). The checker runs on every v2 answer before it is shown. The v1
`query_agent.ask` loop and `ungrounded_numbers` are kept unchanged and are reused.

## 1. Structure

```text
agri/checking/
  evidence.py   Evidence: rows (obs_id, values, quote, source, page, as_of), passages (chunk_id, text, doc status,
                approved), feed values (feed_id, data_time, fetched_at), the question text
  numbers.py    wraps query_agent.ungrounded_numbers (unchanged) + years/dates (§3)
  entities.py   closed-vocabulary names: places, crops, varieties, products, sources, seasons (§2)
  support.py    passage support for text answers (§4)
  doses.py      pesticide and dose guard (§5)
  language.py   reply language matches the question language (doc 14)
  policy.py     run all checks → verdict: pass | fix (drop the failing sentence) | refuse
```

Every check is a pure function, `(answer_parts, evidence, question) -> list[Problem]`. Each `Problem` records the
check, the failing span, its severity (`block`, `drop_sentence` or `label`) and its reason. The verdict is
recorded as a trace step of kind `validate`, so it appears in `run.py trace`.

Answers are built from parts (template sentences with slots, quotes, an optional model summary). A check can
therefore drop one failing part, such as the summary, without touching the quoted evidence.

## 2. Entity and name checks

- **Vocabularies:** place names (`location_names` and `location_aliases`, every kind), crops (`crops.yaml` and
  the glossary), varieties (distinct `observations.variety`), pesticide products and active ingredients (the
  MH49 list, §5), source ids and titles, seasons, and APMC market names.
- **Extraction:** a longest-match scan of the answer over these vocabularies in both scripts, after
  normalisation. There is no NER model, because a closed vocabulary is checkable and works in Marathi.
- **Rule:** every name found in a template slot or a model summary must occur in the evidence, either in a row
  field (`location`, `crop`, `variety`, `source_id`) or in a cited passage, or in the question. Names are
  compared as **ids**, not strings. "पुणे" in the answer and "Pune" in the row both resolve to `D<code>`, which
  removes the 08 §1 problem.
- **Wrong place.** If the question resolved to location X and the evidence rows are for Y, the verdict is
  `block`: the answer would be for the wrong place. This catches a model that silently queried another district.
- **Former names:** an answer may mention a former name only alongside the current one ("&lt;current name&gt;
  (formerly &lt;old name&gt;)"). It is driven by `location_names.kind`, the pattern comes from 06 F3, and the actual
  name pairs and dates come only from the rename notifications (MH05), not from this design.

## 3. Numbers, dates, periods

- **Numbers:** `ungrounded_numbers(answer_text, evidence_texts)` runs exactly as in v1, on the template output
  and on the summary separately.
- **Small integers (≤ 100).** `ungrounded_numbers` skips them. v2 checks them when they sit next to a unit
  (`%`, `mm`, `°C`, `ha`, a dose unit) or are a percentage. These are exactly the numbers a farmer acts on.
- **Years and dates.** `ungrounded_numbers` skips years 1900 to 2100. v2 requires every year, date, agricultural
  year (`2024-25`) and season-year (`खरीप २०२५`) in the answer to appear in the evidence period fields
  (`period_raw`, `period_start/end`, `as_of`, `published_on`), in a passage, or in the question. Dates are parsed
  with `core/periods.py` (Devanagari digits via `clean`). Marathi month names are VERIFY(language).
- **Freshness present.** A numeric answer without its data date fails with `drop_sentence`, and the template
  adds the date from the evidence. This is a template invariant, also tested.
- **Estimate stage.** If the evidence row has `superseded_by` set and the question did not ask for that stage,
  the verdict is `block` and the current row is used instead (doc 10 §5).

## 4. Passage support (text answers)

- **Quotes:** every quoted span must be a verbatim substring of its `chunks.text`, after `indic.normalize` on
  both. Otherwise `block`. In the MVL, quotes are copied by code, so this is a regression guard.
- **Model summary sentences.** The summary is optional (`answer.summary: off | on`, default off until the gate
  passes). Each sentence must pass both checks below, or it is dropped (`drop_sentence`):
  1. **Lexical support:** after normalisation, light stemming and stop-word removal, at least
     `support.min_overlap` (proposal: 0.6, to calibrate) of the sentence's content words appear in the cited
     passages, counting glossary synonyms across scripts.
  2. **No new facts:** no number, name, date, product or dose in the sentence that is absent from the cited
     passages (§2, §3, §5 applied to the sentence).
- Overlap does not prove meaning: a negation ("do not spray") can pass. So the MVL shows the quote, which carries
  the meaning, and the summary is optional. A negation check (नका, नये, नाही, "do not", "avoid" present in the
  passage but not in the sentence, or the reverse → drop) is part of the MVL. An NLI model is depth-later, and no
  Marathi NLI model was verified in this phase.

## 5. Pesticide and dose guard

Data: the CIB&RC registered-products list and the banned, refused and restricted list (MH49, VERIFIED page:
"registered formulations (as on 31.03.2026)", "banned/refused/restricted (as on 31.10.2026)"). Loaded by a
reference loader into `pesticide_products(product_id, name, active_ingredients, formulation, status:
registered|banned|refused|restricted, list_date, source_id)`, with Marathi and trade-name synonyms in the glossary
(VERIFY(language)). Crop-wise label claims (which product is approved for which crop and pest) are **not** in the
MVL. Whether CIB&RC publishes them in usable form is UNCHECKED (V-9).

**Dose pattern:** a number (ASCII or Devanagari digits) followed by a dose unit (ml, मि.ली., g, ग्रॅम, kg, किलो,
L, लिटर) with a per-unit (`/L`, `प्रति लिटर`, `per 10 L`, `प्रति १० लिटर पाणी`, `/ha`, `प्रति हेक्टर`, `/acre`,
`प्रति एकर`). The unit list is VERIFY(language).

| Rule | Verdict |
|---|---|
| A product or active ingredient on the **banned / refused** list appears in the answer | `block` the whole answer; reply with the refusal plus "this product is banned/refused in India (CIB&RC list as on &lt;date&gt;)" |
| A **restricted** product appears | the quote may be shown, with the label "restricted use: see CIB&RC conditions"; never in the summary |
| A dose appears in the **model summary** | `drop_sentence`: the model never states a dose |
| A dose appears in a **quote** whose document is not `approved=1` or not `status=current`, or whose chunk is `low_confidence` or `table_misaligned` | the dose is masked ("[dose not shown: source not verified]") and the answer adds "ask your KVK or taluka agriculture officer for the dose" |
| A dose in an approved current quote names a product **not found** on the registered list | the dose is masked; the label says "product not found in the CIB&RC registered list" (it may be a trade name: glossary gap, logged) |
| Any **conversion** of a dose (per acre ↔ per hectare, per pump ↔ per litre) | never done; the quote is shown as written |
| The question asks for a dose and no approved current passage contains one | refusal + referral (KVK, agriculture officer, Kisan Call Centre number from a verified source, TODO(data)) |

No dose is ever generated, calculated or translated. The quote is the only carrier of a dose.

**Until the real MH49 list is loaded and approved (R9), no product can be found on the registered list.** So
every dose is masked by the rules above. This is intended: the guard fails closed, and the advice text without
doses can still be shown.

## 6. Refusal policy

The refusal template comes from i18n, in the question's language. The answer says why: no data, out of scope,
unsafe, or ambiguous. The `ask` correction loop's push-to-retry on empty results stays in v1. In v2, an empty
result after the template or retrieval step goes to the `no_data` refusal, and the attempted filters are
explained with `diagnose_empty`.

| Question type (doc 08 block) | Expected behaviour | Checks that apply | Refuse when |
|---|---|---|---|
| A. Numeric lookup (APY) | value + unit + period + estimate stage + source/page + data date | numbers, entities, dates, freshness, stage | no row for (variable, crop, place, period) after alias and level resolution → `no_data`, naming the levels that do have data (e.g. "available for the district, not the taluka") |
| B. Observed weather | value + source (IMD vs ERA5 model) + date | numbers, dates, origin label | no row |
| B'. Forecast | feed value + issue time + age + "forecasts can be wrong" | feed freshness (doc 12), numbers | beyond `max_stale`, or no coordinates for the place |
| C. Land use, irrigation, markets, livestock | as A | as A | as A |
| D. Spatial (near, region, rank) | names + values; distances from coordinates | entities, numbers | place unresolved or ambiguous → ask, or list both |
| E. Temporal (change, trend) | both values with periods, then the derived change | numbers incl. derived (D-1), dates | either endpoint missing |
| F. Provenance | source id, document, page/cell, quote | entities, quote exact | value not stored |
| G. Prices | price + market + trading date + age | numbers, entities, feed freshness, min ≤ modal ≤ max | no recent price → last known with date, or `no_data` |
| H. Schemes | quote from a current GR or scheme document + date + status | support, dates, status | no current document → refusal; a superseded one only with "ended/changed on &lt;date&gt;" |
| I. Pest and crop advice | quote(s) from approved current advisories + page; doses only per §5 | support, doses, entities, status | no approved current passage; banned product; dose without an approved source |
| J. Traps (old names, out of state, unknown crop, no period, revised figures, taluka) | as in doc 08 §3 | all | as listed there |
| Out of scope (medical, legal, loans, personal data, other states) | refusal + what the system covers | language | always |
| Any type, checker verdict `block` after `max_corrections` retries | refusal, with the reason logged | all | always |

## 7. Order and cost

All checks are string and SQL operations over at most a few kB of evidence, with no model and no network. They
run after every answer, including in `llm.provider: none` mode.

## 8. Tests (R7 acceptance)

Each rule in §2 to §6 gets a synthetic case: a fake answer, fake evidence, and the expected verdict. These
include Marathi and English variants of a wrong place, a wrong year, an unsupported summary sentence, a
negation flip, a banned product, a dose in a summary, a dose from an unapproved document and a dose
conversion. The banned and registered list in tests is a synthetic fixture (`synthetic_pesticide_list.csv`), never
the real list, until MH49 is loaded and approved.
