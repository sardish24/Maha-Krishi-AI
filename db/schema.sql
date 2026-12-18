-- Maharashtra agriculture information system: SQLite schema (v2).
-- Data dictionary: db/dictionary.md

PRAGMA foreign_keys = ON;

-- Reference: every inventory source (from configs/sources.yaml)
CREATE TABLE IF NOT EXISTS sources (
    source_id      TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    url            TEXT NOT NULL,
    modality       TEXT,
    agent          TEXT NOT NULL,
    status         TEXT NOT NULL CHECK (status IN ('done','partial','pending','superseded','reference')),
    language       TEXT,
    license_status TEXT NOT NULL CHECK (license_status IN ('open','gov_unstated','restricted','team_created')),
    license_note   TEXT
);

-- Reference: controlled vocabulary of variables (from configs/variables.yaml)
CREATE TABLE IF NOT EXISTS variables (
    variable    TEXT PRIMARY KEY,
    dimension   TEXT NOT NULL,
    unit        TEXT NOT NULL,
    min_value   REAL NOT NULL,
    max_value   REAL NOT NULL,
    description TEXT
);

-- Reference: state, districts (LGD codes) and towns (coordinate list)
CREATE TABLE IF NOT EXISTS locations (
    location_id     TEXT PRIMARY KEY,           -- 'MH', 'D<code>' (LGD district code), 'T0001'
    name            TEXT NOT NULL,
    level           TEXT NOT NULL CHECK (level IN ('state','district','town')),
    parent_id       TEXT REFERENCES locations(location_id),
    lgd_code        INTEGER UNIQUE,
    name_mr         TEXT,
    region          TEXT,
    imd_subdivision TEXT,
    latitude        REAL CHECK (latitude IS NULL OR latitude BETWEEN @LAT_MIN@ AND @LAT_MAX@),
    longitude       REAL CHECK (longitude IS NULL OR longitude BETWEEN @LON_MIN@ AND @LON_MAX@)
);

CREATE TABLE IF NOT EXISTS location_aliases (
    alias_key   TEXT PRIMARY KEY,               -- compact(alias): lower-case letters/digits only
    alias       TEXT NOT NULL,
    location_id TEXT NOT NULL REFERENCES locations(location_id)
);

-- One downloaded file / API response, identified by its SHA-256
CREATE TABLE IF NOT EXISTS documents (
    document_id  TEXT PRIMARY KEY,              -- sha256 of the original bytes
    source_id    TEXT NOT NULL REFERENCES sources(source_id),
    uri          TEXT NOT NULL,
    local_path   TEXT NOT NULL,
    media_type   TEXT NOT NULL,
    retrieved_at TEXT,
    n_units      INTEGER NOT NULL
);

-- Pages / sheet rows / JSON arrays of a document, kept for trace-back
CREATE TABLE IF NOT EXISTS source_units (
    document_id TEXT NOT NULL REFERENCES documents(document_id),
    locator     TEXT NOT NULL,
    text        TEXT NOT NULL,
    method      TEXT NOT NULL,                  -- pypdf | pymupdf | tesseract | openpyxl | json | html
    PRIMARY KEY (document_id, locator)
);

-- One pipeline run (one input), including failed runs
CREATE TABLE IF NOT EXISTS runs (
    run_id              TEXT PRIMARY KEY,
    started_at          TEXT NOT NULL,
    finished_at         TEXT,
    input               TEXT NOT NULL,
    source_id           TEXT,
    agent               TEXT,
    status              TEXT NOT NULL CHECK (status IN ('running','complete','failed')),
    error               TEXT,
    records_extracted   INTEGER NOT NULL DEFAULT 0,
    records_inserted    INTEGER NOT NULL DEFAULT 0,
    records_rejected    INTEGER NOT NULL DEFAULT 0,
    tool_calls          INTEGER NOT NULL DEFAULT 0,
    llm_calls           INTEGER NOT NULL DEFAULT 0,
    manual_intervention INTEGER NOT NULL DEFAULT 0 CHECK (manual_intervention IN (0,1)),
    manual_note         TEXT
);

-- Every decision and tool call inside a run (the agent trajectory)
CREATE TABLE IF NOT EXISTS steps (
    run_id      TEXT NOT NULL REFERENCES runs(run_id),
    seq         INTEGER NOT NULL,
    agent       TEXT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('route','tool','llm','handoff','validate','persist','error')),
    name        TEXT NOT NULL,
    decided_by  TEXT NOT NULL CHECK (decided_by IN ('rule','model','user')),
    arguments   TEXT NOT NULL CHECK (json_valid(arguments)),
    result      TEXT NOT NULL CHECK (json_valid(result)),
    status      TEXT NOT NULL CHECK (status IN ('ok','failed')),
    duration_ms INTEGER,
    PRIMARY KEY (run_id, seq)
);

-- The facts
CREATE TABLE IF NOT EXISTS observations (
    obs_id       INTEGER PRIMARY KEY,
    fact_key     TEXT NOT NULL UNIQUE,          -- hash of the natural key, prevents duplicates
    source_id    TEXT NOT NULL REFERENCES sources(source_id),
    document_id  TEXT NOT NULL REFERENCES documents(document_id),
    run_id       TEXT NOT NULL REFERENCES runs(run_id),
    agent        TEXT NOT NULL,
    method       TEXT NOT NULL,                 -- profile:<name> | llm:<model>[+adapter]
    crop         TEXT NOT NULL,                 -- 'missing' when not applicable / not stated
    variety      TEXT NOT NULL,
    location_raw TEXT NOT NULL,
    location_id  TEXT REFERENCES locations(location_id),
    period_raw   TEXT NOT NULL,
    period_start TEXT,
    period_end   TEXT,
    season       TEXT,
    granularity  TEXT NOT NULL,
    variable     TEXT NOT NULL REFERENCES variables(variable),
    value_raw    TEXT NOT NULL,
    unit_raw     TEXT NOT NULL,
    value        REAL,                          -- canonical unit; NULL when the source value is missing
    unit         TEXT NOT NULL,
    locator      TEXT NOT NULL CHECK (length(trim(locator)) > 0),
    page         INTEGER,
    quote        TEXT NOT NULL,
    qualifiers   TEXT NOT NULL CHECK (json_valid(qualifiers)),
    created_at   TEXT NOT NULL,
    CHECK (period_start IS NULL OR period_end >= period_start)
);

CREATE INDEX IF NOT EXISTS obs_variable_location ON observations(variable, location_id);
CREATE INDEX IF NOT EXISTS obs_period ON observations(period_start, period_end);
CREATE INDEX IF NOT EXISTS obs_source ON observations(source_id);
CREATE INDEX IF NOT EXISTS obs_crop ON observations(crop);

-- Convenience view used by the query agent: observation + location + source
CREATE VIEW IF NOT EXISTS facts AS
SELECT o.obs_id, o.source_id, s.name AS source_name, o.agent, o.method,
       o.crop, o.variety, o.location_raw, o.location_id, l.name AS location, l.level AS location_level,
       l.lgd_code, l.region, l.latitude, l.longitude,
       o.period_raw, o.period_start, o.period_end, o.season, o.granularity,
       o.variable, o.value, o.unit, o.value_raw, o.unit_raw,
       o.locator, o.page, o.quote, d.uri AS source_uri, o.document_id, o.qualifiers
FROM observations o
JOIN sources s ON s.source_id = o.source_id
JOIN documents d ON d.document_id = o.document_id
LEFT JOIN locations l ON l.location_id = o.location_id;
