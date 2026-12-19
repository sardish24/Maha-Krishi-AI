# Phase 8: v2 schema changes

Design only. This is the target for roadmap steps R0, R2 and R5 (doc 16). Every change is additive or a
behaviour-preserving rebuild, and v1 data migrates unchanged.

## 1. Constraints found in the v1 code

These constraints decide where each new field goes.

| v1 statement | Table | Consequence for v2 |
|---|---|---|
| `db.save_document`: `INSERT OR IGNORE INTO documents VALUES (?,?,?,?,?,?,?)` | documents | **positional**. Adding a column breaks it, so new document fields go into a side table, `doc_meta`. |
| `db.save_document`: `INSERT OR IGNORE INTO source_units VALUES (?,?,?,?)` | source_units | positional. Page quality goes into a side table, `page_quality`. |
| `db._seed_locations`: `INSERT INTO locations VALUES (?,?,?,?,?,?,?,?,?,?)` | locations | positional, 10 columns. The rebuilt table keeps exactly these 10 columns in this order, and extra fields go into `location_extra`. |
| `db._seed_locations`: `INSERT OR IGNORE INTO location_aliases VALUES (?,?,?)` | location_aliases | positional, and `alias_key` is the PRIMARY KEY, so there is one place per spelling. It is kept as is for v1. Multi-valued names go into a new table, `location_names`. |
| `db.insert_observations` names all 25 columns | observations | **named**. `ALTER TABLE ... ADD COLUMN` (nullable) is safe. |
| `db._seed_variables`: `INSERT INTO variables VALUES (?,?,?,?,?,?)` | variables | positional. New variables are only new rows, so this is fine. A new `group` field would need a side table or a rebuild, but `dimension` and the YAML grouping are enough. |
| `db.log_step`: `INSERT INTO steps VALUES (...)` | steps | positional. The `kind` CHECK allows route, tool, llm, handoff, validate, persist and error, and v2 steps use only these kinds. |
| `CREATE TABLE IF NOT EXISTS` in `db/schema.sql`, run by `init_db` each time | all | an existing database never receives new columns. v2 needs migrations. |
| `locations.level CHECK (level IN ('state','district','town'))` | locations | SQLite cannot change a CHECK constraint in place, so the table must be rebuilt (§3). |
| `locations.lgd_code INTEGER UNIQUE` | locations | district, sub-district and village LGD codes are separate code lists, and could clash across levels (UNCHECKED). This becomes `UNIQUE(level, lgd_code)`. |
| `facts` view, used by the query prompt (`query_agent.SYSTEM`) and tests | view | **unchanged**. v2 adds `facts_v2`. |
| `fact_key` hashes source, variable, crop, variety, location, period, measure and statistic | observations | an advance and a final estimate of the same fact get the same key, and the second is silently skipped (`ON CONFLICT DO NOTHING`). See §5. |

## 2. Migration mechanism

- A new folder `db/migrations/` holds `NNN_name.sql`, plus an optional `NNN_name.py` for steps that need Python
  (for example a rebuild).
- A new function `db.migrate(conn)` runs at the end of `db.init_db`, after `executescript(schema_sql())` and
  before seeding. It reads `PRAGMA user_version` and applies each higher-numbered migration in its own
  transaction, setting `user_version` after each one. Migrations are idempotent where SQLite allows it
  (`IF NOT EXISTS`). A column-add migration first checks `pragma_table_info`.
- Fresh and old databases take **one path**: `schema.sql` (v1 tables, unchanged) plus migrations 001 and later.
  This avoids two definitions of the same table drifting apart.
- **Dump and restore.** `cli.cmd_export` writes a SQL dump with `sqlite3.Connection.iterdump()`, and
  `_load_dump` replays it with `executescript`. The dump does not carry `PRAGMA user_version` (UNCHECKED in this
  phase; to be confirmed by a test in R0). A restored v2 database would then look like version 0. So:
  1. Every migration detects its own state (`pragma_table_info` for columns, `sqlite_master` for tables, the
     `level` CHECK text for 001) instead of trusting `user_version` alone.
  2. `cmd_export` appends `PRAGMA user_version=<n>;` to the dump. This is an additive change, and the export test
     must still pass.
  3. The FTS index (`chunks_fts`) is derived data, rebuilt by `run.py reindex` after a restore, and not relied on
     from the dump. How `iterdump` treats FTS5 virtual tables is UNCHECKED.

  Restoring a v2 dump into v1 code is not supported, and this is documented.
- **Test cost.** Migration 001 rebuilds `locations` on every fresh test database. The time this adds to the
  suite is measured in R0. If it matters, fresh databases skip the rebuild by creating the wide table directly
  in the migration when `locations` is empty.
- `run.py status` prints the schema version.
- Test: build a v1 database with the current code from a synthetic fixture, run `migrate`, and check that every v1
  row is identical (`SELECT * ... EXCEPT` in both directions) and that `facts` returns the same rows.

## 3. Migration 001: location hierarchy

### 3.1 Levels and identifiers

| Level | `location_id` | Parent | Code | MVL |
|---|---|---|---|---|
| state | `MH` (v1) | none | LGD state code | yes |
| district | `D<LGD district code>` (v1) | state | LGD | yes, all 36 |
| taluka (sub-district) | `SD<LGD sub-district code>` | district | LGD sub-district code | yes, all talukas, once the LGD list (MH01/MH03) is supplied |
| revenue circle | `RC<district code>-<state circle code or seq>` | taluka | state code if published (TODO(data): MH36/MH37 do not show a code list) | table ready; filled from rainfall data (MH36) |
| village | `V<LGD village code>` | taluka (circle when known, through `location_extra.circle_id`) | LGD | schema only; filled on request |
| town | `T0001` (v1) | district (v1) | none | v1 |
| market (APMC) | `M<feed market code>` | district | the feed's market code (TODO(data): MH24/MH27) | yes, for price feeds |

### 3.2 Rebuilt `locations` (same 10 columns, same order)

```sql
CREATE TABLE locations_new (
    location_id     TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    level           TEXT NOT NULL CHECK (level IN ('state','district','taluka','circle','village','town','market')),
    parent_id       TEXT REFERENCES locations(location_id),
    lgd_code        INTEGER,
    name_mr         TEXT,
    region          TEXT,
    imd_subdivision TEXT,
    latitude        REAL CHECK (latitude IS NULL OR latitude BETWEEN @LAT_MIN@ AND @LAT_MAX@),
    longitude       REAL CHECK (longitude IS NULL OR longitude BETWEEN @LON_MIN@ AND @LON_MAX@),
    UNIQUE (level, lgd_code)
);
```

Procedure (the table-rebuild method in SQLite's ALTER TABLE documentation,
https://www.sqlite.org/lang_altertable.html, UNCHECKED in this phase; re-read it before writing R0):

1. `PRAGMA foreign_keys=OFF` (outside the transaction).
2. Begin.
3. Create `locations_new`.
4. `INSERT INTO locations_new SELECT * FROM locations`.
5. Drop the `facts` view.
6. Drop `locations`.
7. Rename `locations_new` to `locations`.
8. Recreate `facts` exactly as in `schema.sql`.
9. `PRAGMA foreign_key_check` must return no rows.
10. Commit.
11. `PRAGMA foreign_keys=ON`.

`schema.sql` keeps the v1 `CREATE TABLE IF NOT EXISTS locations`, which is a no-op once the table exists. So for
a fresh database, `schema.sql` creates the v1 table and migration 001 immediately rebuilds it. Alternative: edit
`schema.sql` so new databases start with the wide table. Rejected, because then one table would have two
definitions.

### 3.3 Side tables

```sql
CREATE TABLE IF NOT EXISTS location_extra (           -- v2 attributes, one row per location (optional)
    location_id   TEXT PRIMARY KEY REFERENCES locations(location_id),
    lgd_parent    INTEGER,         -- LGD code of the parent, as given by LGD (cross-check of parent_id)
    circle_id     TEXT REFERENCES locations(location_id),   -- villages: revenue circle, when known
    agro_zone     TEXT,            -- agro-climatic zone (MH07; TODO(data))
    division      TEXT,            -- revenue division (VERIFY(official))
    valid_from    TEXT,            -- ISO date the unit came into existence (e.g. a district split), NULL = unknown
    valid_to      TEXT,            -- NULL = current
    successor_id  TEXT REFERENCES locations(location_id),   -- for abolished or split units
    source_id     TEXT REFERENCES sources(source_id)
);

CREATE TABLE IF NOT EXISTS location_names (            -- many names per place, many places per name
    name_key     TEXT NOT NULL,    -- compact() of the name, as in location_aliases
    name         TEXT NOT NULL,
    location_id  TEXT NOT NULL REFERENCES locations(location_id),
    kind         TEXT NOT NULL CHECK (kind IN ('official','official_mr','former','former_mr','spelling','romanised','lgd_local')),
    valid_from   TEXT,             -- for 'former': NULL; for 'official' after a rename: the gazette date (MH05)
    valid_to     TEXT,             -- for 'former': the rename date
    source_id    TEXT REFERENCES sources(source_id),
    PRIMARY KEY (name_key, location_id, kind)
);
CREATE INDEX IF NOT EXISTS location_names_key ON location_names(name_key);
```

`location_aliases` keeps being filled exactly as in v1, so the v1 resolver and its tests are unchanged. The v2
resolver (§3.4) reads `location_names` and falls back to `location_aliases`.

### 3.4 Renamed districts and ambiguous names

- A rename is stored as two `location_names` rows on the **same** `location_id`. One row is the current official
  name (`kind=official`, `valid_from=<gazette date>`). The other is the former name (`kind=former`,
  `valid_to=<gazette date>`), each with its Marathi form. Example pattern, from doc 06 F3: an old name and a new
  name both in use. The dates come only from the gazette notifications (MH05, requested in doc 07). Until then
  they are `NULL` and the answer says "formerly X" without a date.
- `locations.name` holds the current official name. Answers print the current name, and add "(formerly X)" when
  the question or the source used X.
- Observations keep `location_raw` as printed, so a 2019 PDF saying the old name still shows the old name in its
  quote. `location_id` is the same, so trends across the rename join correctly.
- **Ambiguity** (one name for a district, a taluka and a town): the v2 resolver returns **candidates** ordered by
  (1) a level hint in the question ("taluka", "तालुका", "ता.", "jilha", "जिल्हा"; v1's `_strip_noise` drops these
  words, while v2 reads them first), (2) district over taluka over town when there is no hint, and (3) a parent
  given in the question ("Haveli, Pune"). If two candidates remain at the same level, the answer names both and
  asks which one, or returns both values. It never picks silently.
- A district split (a new district from parts of others): the new district is a new `location_id` with
  `valid_from`. Older figures stay on the parent. The answer says "this district was formed on &lt;date&gt;; earlier
  figures are under &lt;parent&gt;". No such event is assumed for Maharashtra here; the mechanism is generic.

## 4. Migration 002: variables and units

New variable groups in `configs/variables.yaml`. The names below are proposals. Ranges are set from the first
real files and marked `TODO(data)` until then, as v1 did.

| Group | Variables (canonical unit) | Dimension | First sources (doc 06) |
|---|---|---|---|
| Market prices | `modal_price`, `min_price`, `max_price` (₹/quintal); `arrivals` (t) | `price` (new), `mass` | MH24, MH26, MH27 |
| Support prices | `msp` (₹/quintal) | `price` | MH28 |
| Soil health | `soil_ph` (pH), `soil_ec` (dS/m), `soil_organic_carbon` (%), `soil_available_n`, `soil_available_p`, `soil_available_k` (kg/ha), `soil_samples_share` (% of samples, with `qualifiers.nutrient` and `qualifiers.class` = low/medium/high) | `ph` (new), `conductivity` (new), `percent`, `nutrient_rate` (new) | MH43 |
| Groundwater | `groundwater_depth` (m below ground level), `groundwater_fluctuation` (m, with `qualifiers.compared_to` = previous year or 5-year mean) | `length_m` (new) | MH45 |
| Crop insurance | `insured_area` (ha), `insured_farmers` (count), `sum_insured`, `claims_paid` (₹) | `area`, `count`, `currency` (new) | MH62 |

Unit additions in `agri/core/units.py` (`UNITS`, `ALIASES`, `DIMENSION_CANONICAL`):

- `price`: ₹/quintal is canonical. ₹/kg converts by ×100, and ₹/t by ×0.1. The aliases "Rs./Qtl", "रु./क्विंटल"
  and "रुपये प्रति क्विंटल" are VERIFY(language).
- `currency`: ₹ is canonical. ₹ lakh is ×1e5 and ₹ crore is ×1e7.
- `ph`, `conductivity` (dS/m), `nutrient_rate` (kg/ha) and `length_m` (m; "m bgl").

Unit conversion stays the only arithmetic done at ingestion. `ungrounded_numbers` already accepts lakh and crore
scaling.

## 5. Migration 003: provenance and freshness on every number

New nullable columns on `observations`, which is safe because `insert_observations` names its columns:

| Column | Meaning | Filled by |
|---|---|---|
| `published_on` | date the source document states as its issue/publication date (ISO), NULL if not stated | profile or text agent; doc_meta fallback |
| `as_of` | date the value describes when it is a point value (e.g. a stock or a price date); usually = `period_end` | profile |
| `estimate_stage` | `advance_1`, `advance_2`, `advance_3`, `advance_4`, `final`, `revised`, `provisional` or NULL | profile, from the document title (06 F5) |
| `superseded_by` | `obs_id` of the newer estimate of the same fact, NULL if current | post-insert rule (below) |
| `feed_id` | for feed values: the `feed_cache` row they came from | feeds (doc 12) |

The freshness of a number is computed in the new view `facts_v2`:
`age_days = julianday('now') - julianday(coalesce(as_of, period_end, published_on, d.retrieved_at))`. The view
also exposes `retrieved_at`, `published_on`, `estimate_stage`, `superseded_by` and `is_current = superseded_by IS
NULL`. Every answer prints the data date ("2024-25, final estimate, published 2026-03-31") and never just a
number.

**Estimate stages and `fact_key`** (decision D-6, open; recommendation in V-5). Today a final estimate arriving
after an advance one has the same `fact_key` and is dropped. v2 appends `estimate_stage` to the key parts **only
when it is not NULL**. A v1 fact has no stage, so its key is byte-identical, which a test checks. Two stages of
one fact are then both stored. A rule after insert sets `superseded_by` on the older stage. Answers use
`is_current` unless the question asks for a stage.

## 6. Migration 004: text tables

```sql
CREATE TABLE IF NOT EXISTS doc_meta (                     -- one row per document used as text
    document_id    TEXT PRIMARY KEY REFERENCES documents(document_id),
    title          TEXT,
    doc_type       TEXT NOT NULL CHECK (doc_type IN ('advisory','package_of_practice','scheme','gr','bulletin',
                                  'statistics','pesticide_list','other')),
    publisher      TEXT,
    language       TEXT,            -- mr | en | mixed | hi
    published_on   TEXT,            -- ISO date; NULL = unknown
    date_source    TEXT,            -- manifest | title | first_page | file_name | none
    valid_from     TEXT,
    valid_to       TEXT,            -- e.g. an advisory's 5-day window, a scheme's end date
    status         TEXT NOT NULL DEFAULT 'unknown' CHECK (status IN ('current','superseded','unknown')),
    superseded_by  TEXT REFERENCES documents(document_id),
    series         TEXT,            -- e.g. 'IMD-Pune-agromet-mr' to find the newer issue
    approved       INTEGER NOT NULL DEFAULT 0 CHECK (approved IN (0,1)),   -- allowed as a source for advice
    notes          TEXT
);

CREATE TABLE IF NOT EXISTS page_quality (                 -- what read_pages already computes, now stored
    document_id     TEXT NOT NULL REFERENCES documents(document_id),
    locator         TEXT NOT NULL,                        -- same locator as source_units ('page:N')
    method          TEXT NOT NULL,                        -- pypdf | pymupdf | tesseract | ...
    ocr_confidence  REAL,                                 -- mean word confidence 0-100, NULL for text layers
    text_quality    REAL,                                 -- indic.text_layer_quality 0-1
    language        TEXT,
    flags           TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(flags)),   -- ["low_confidence","garbled_layer",...]
    PRIMARY KEY (document_id, locator)
);

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id     INTEGER PRIMARY KEY,
    document_id  TEXT NOT NULL REFERENCES documents(document_id),
    locator      TEXT NOT NULL,             -- page locator of the start of the chunk
    page         INTEGER,
    seq          INTEGER NOT NULL,          -- order in the document
    kind         TEXT NOT NULL CHECK (kind IN ('prose','list','table','heading_block')),
    section      TEXT,                      -- heading path, e.g. 'सोयाबीन > कीड व्यवस्थापन'
    text         TEXT NOT NULL,             -- exact page text slice (quotes come from here)
    char_start   INTEGER NOT NULL,          -- offsets into source_units.text of `locator`
    char_end     INTEGER NOT NULL,
    language     TEXT,
    min_quality  REAL,                      -- lowest page quality the chunk spans
    UNIQUE (document_id, seq)
);

CREATE TABLE IF NOT EXISTS chunk_tags (
    chunk_id  INTEGER NOT NULL REFERENCES chunks(chunk_id),
    key       TEXT NOT NULL CHECK (key IN ('crop','district','taluka','zone','season','topic','product')),
    value     TEXT NOT NULL,                -- canonical value: crop name, location_id, season, CIB&RC product id
    how       TEXT NOT NULL,                -- glossary | resolver | doc_meta | manual
    PRIMARY KEY (chunk_id, key, value)
);

-- Full-text index over a normalised copy of the text (doc 11 §3; tokenizer tested, decision 48).
-- A regular (not contentless) FTS5 table: it stores its own copy, so deleting a re-ingested document's chunks
-- is a plain DELETE. It is derived data: `run.py reindex` rebuilds it from `chunks`.
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    chunk_id UNINDEXED, text_norm, section_norm,
    tokenize = "unicode61 categories 'L* N* Co M*' remove_diacritics 0"
);

CREATE TABLE IF NOT EXISTS chunk_vectors (                -- optional (embeddings provider != none)
    chunk_id  INTEGER NOT NULL REFERENCES chunks(chunk_id),
    model     TEXT NOT NULL,
    dim       INTEGER NOT NULL,
    vector    BLOB NOT NULL,                -- float32 little-endian
    PRIMARY KEY (chunk_id, model)
);
```

Document status rules:
- `current` means the manifest or doc_meta says so, or the document is the newest issue of its `series` and
  `valid_to` has not passed.
- `superseded` means a newer issue of the same series exists, or `valid_to` has passed, or the reviewer marked it.
- `unknown` means there is no date or series.

Retrieval excludes `superseded` by default and labels `unknown` (doc 11 §6). Only `approved=1` documents can
support advice or doses (doc 13).

## 7. Migration 005: feeds

`feed_cache` and `forecasts` are defined in doc 12 §4. Prices are ordinary `observations` (variables from §4) at
`market` locations, with `feed_id` set.

## 8. What v1 sees after migration

- Every v1 table keeps its columns, or gains nullable ones (`observations`). Every v1 insert still works,
  because the positional inserts hit unchanged tables.
- `facts` returns the same columns and rows. The query prompt and `ask` are unchanged.
- `location_aliases` is unchanged, so the v1 resolver behaves the same.
- The test suite must stay at 248 passed and 2 skipped, plus new migration tests. This is gated in doc 15 §5.
- `db/dictionary.md` gains a v2 section.
