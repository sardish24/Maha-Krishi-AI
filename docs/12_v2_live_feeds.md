# Phase 8: v2 live feeds (weather and mandi prices)

Design only. No API was called in this phase. Roadmap steps R9 and R10 (doc 16). Every network call needs the
user's approval of that source (CLAUDE.md, decision D-7). The feed design adds an explicit `approved: true` check
before any call.

## 1. Candidate sources (from doc 06, with the terms seen)

| Feed | Source (06 id) | Access | Terms | Status for v2 |
|---|---|---|---|---|
| Weather forecast | Open-Meteo forecast API `https://api.open-meteo.com/v1/forecast` | JSON, no key | free tier "only for non-commercial purposes"; "Less than 10'000 API calls per day, 5'000 per hour and 600 per minute"; "CC-BY 4.0" (VERIFIED, https://open-meteo.com/en/terms); `forecast_days` 0-16, default 7; `past_days` 0-92 (VERIFIED, https://open-meteo.com/en/docs); model update intervals per model, e.g. ECMWF IFS "Every 6 hours" (VERIFIED, same page) | **MVL** feed (needs approval) |
| Observed weather (recent) | Open-Meteo archive, ERA5 (MH42) | existing `tools/open_meteo` | same terms; the archive covers up to about 6 days ago (as `request_url` enforces) | v1, unchanged |
| Observed weather (recent days) | Open-Meteo forecast API with `past_days` (model data, not station data) | JSON | as above | MVL, labelled "model estimate" |
| District agromet bulletins | MH39 (twice weekly PDFs), MH38 (state, Marathi) | PDF per issue | "not stated" (doc 06) | text layer (doc 11), not a feed; dated `valid_to` |
| Mandi prices (Maharashtra) | MH24 MSAMB daily prices `https://fpc.msamb.com/` | HTML, no export seen (06: "open-hard") | not stated (disclaimer not read) | candidate; needs a terms check and approval |
| Mandi prices (national) | MH27 data.gov.in daily price resource | API with key; returned 403 to scripts in Phase 7 | GODL (UNCHECKED) | candidate once a key is obtained (V-8) |
| Mandi prices (national portal) | MH26 Agmarknet | JavaScript portal | not seen | not suitable for automation |
| Commercial price APIs | G12 | paid | commercial | **learn the structure only; do not build on them** |
| Manual price import | any file the user downloads by hand from an approved portal | CSV/XLSX through the v1 tabular agent | as the portal's terms | **MVL fallback** when no feed is approved |

## 2. What the system shows

Every live value comes with three facts, rendered by code:
- the **data date**: the forecast issue time or the price's trading date, not the fetch time
- the **fetch time** and **age** ("fetched 2 h ago")
- the **origin** ("Open-Meteo forecast (model estimate), CC BY 4.0", "MSAMB daily prices, &lt;market&gt;")

Example (English template; Marathi is VERIFY(language)):
"Forecast for Latur (district headquarters point): rain 12 mm on 21 Dec. Open-Meteo model forecast issued
19 Dec 06:00, fetched 2 h ago. Forecasts can be wrong; check the IMD district bulletin."

Forecasts are always labelled as forecasts. The system never turns a forecast into advice ("spray now"). Advice
comes only from quoted bulletins (doc 11).

## 3. Interface

```text
agri/feeds/
  base.py        Feed: id, source_id, ttl, max_stale, budget_per_day, fetch(key) -> FeedResult, parse(raw) -> rows
  cache.py       get(feed, key) -> CacheHit(fresh | stale | missing); put(); health()
  open_meteo_forecast.py
  prices_<source>.py           one per approved source; a CSV import adapter is always available
  service.py     lookup(feed, key, now) -> value + freshness label, with the fallback rules in §5
```

- `key` is the feed's natural key: `(location_id)` for weather, `(market_id, commodity, date)` for prices.
- The weather point is the district HQ coordinate (MH08, not yet supplied) or a taluka centroid when it exists.
  Until coordinates exist the feed has no key and is reported as unavailable, never guessed.
- CLI:
  - `run.py feeds refresh [--feed id] [--dry-run]` makes the calls, within the budget, for approved feeds only.
  - `run.py feeds status` shows the last success, age and failures per feed.
  - Answers read the cache and **never call the network while answering**. A refresh is a separate, scheduled
    step, so an answer is never slowed or blocked by a feed.

## 4. Storage

```sql
CREATE TABLE IF NOT EXISTS feed_cache (
    feed_id      TEXT NOT NULL,             -- 'open_meteo_forecast', 'prices_msamb', ...
    key          TEXT NOT NULL,             -- json of the natural key
    fetched_at   TEXT NOT NULL,             -- UTC ISO
    data_time    TEXT,                      -- issue time / trading date stated by the source
    status       TEXT NOT NULL CHECK (status IN ('ok','error','rejected')),
    http_status  INTEGER,
    payload_sha  TEXT,                      -- raw bytes kept under data/feeds/<feed>/<sha>.json (not in Git)
    problems     TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(problems)),
    PRIMARY KEY (feed_id, key, fetched_at)
);

CREATE TABLE IF NOT EXISTS forecasts (       -- forecasts are not facts: never in `observations`
    feed_id      TEXT NOT NULL,
    location_id  TEXT NOT NULL REFERENCES locations(location_id),
    issued_at    TEXT NOT NULL,
    target_date  TEXT NOT NULL,
    variable     TEXT NOT NULL REFERENCES variables(variable),   -- rainfall, temperature_max, ...
    value        REAL NOT NULL,
    unit         TEXT NOT NULL,
    fetched_at   TEXT NOT NULL,
    PRIMARY KEY (feed_id, location_id, issued_at, target_date, variable)
);
```

Prices are stored as `observations` (variables `modal_price`, `min_price`, `max_price`, `arrivals`; doc 10 §4)
at `market` locations, with `feed_id` and a quote such as the HTML row text, so v1 provenance works for them too.
Raw payloads go to `data/feeds/`, keeping polling out of `data/raw` and the manifest. A daily file per feed is
added to the manifest instead.

## 5. Freshness, fallback and failure handling

| Setting (per feed, in `configs/feeds.yaml`) | Weather forecast | Prices |
|---|---|---|
| `ttl` (a refresh is due) | 6 h (matches the 6-hourly model update seen for ECMWF IFS; to be tuned) | 24 h (prices are daily) |
| `max_stale` (still shown, with a "stale" label) | 24 h | 7 days, and the data date is always shown |
| beyond `max_stale` | the forecast is not shown: "No current forecast; last observed weather is ..." (ERA5 or `past_days` values) | "No recent price for &lt;market&gt;; the last price in the database is from &lt;date&gt;" |
| `budget_per_day` | 36 districts × 2 refreshes = 72 calls, far below 10,000/day (VERIFIED limit) | per source terms (TODO(data)) |
| retries | none within a refresh; a 429/403 marks the feed `error` and stops it for the day (as `http_get` does) | same |

**When a feed is down:** `feeds status` shows it, answers use the cache within `max_stale` with the label
"(stale: fetched N h ago)", and beyond that they use the fallbacks above. A circuit breaker stops calls after 3
consecutive failed refreshes until the next day.

**When a feed is wrong.** Values are checked before they are cached as `ok`. A failing check marks the row
`rejected` with the reason in `problems`, and the previous good value stays in use.
- range check against `variables.min/max`
- unit check through `units.py`
- for prices, `min_price ≤ modal_price ≤ max_price`
- a day-on-day modal price change over a set threshold (e.g. ±50%, TODO(data)) is flagged and shown with
  "unusual change, verify"
- location: the response's grid point must lie within 25 km of the request (as `web_api_agent.locate_request`
  already does for ERA5)
- the issue time must not be in the future or older than the previous one

**Offline mode:** `settings.feeds.offline: true` (for tests, demos and no network) serves only the cache, with
the age shown. All feed tests use recorded synthetic payloads under `tests/fixtures/feeds/` and never the network.

## 6. MVL and depth-later

- **MVL:**
  - Open-Meteo forecast for 36 district HQs, once coordinates exist and the source is approved
  - price observations through one approved source, or the manual CSV import
  - cache, freshness labels, fallbacks, wrong-data checks
  - `feeds status`
- **Depth later:**
  - taluka-level forecast points
  - IMD bulletin parsing into `forecasts`
  - e-NAM or other price sources
  - price history charts
  - alerts (heavy rain, price spikes) pushed to users, which needs a UI and consent design
