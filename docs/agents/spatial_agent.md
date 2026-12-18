# Spatial agent

**Code:** `agri/agents/spatial_agent.py`, `agri/tools/location_resolver` | **Sources:** GJ14 (done), LGD reference; GJ11 (superseded)

**Responsibility:** link every observation to the location reference and support spatial queries.

* Reference: 34 LGD districts with official codes (`data/reference/lgd_gujarat_districts.json`), 283 GJ14
  towns with coordinates and parent district, and the state; regions and IMD subdivisions come from
  `configs/districts.yaml`.
* Resolution order: exact alias (English variants, Gujarati names, town names) → alias without words such as
  "district" → close spelling (difflib ratio ≥ 0.88). Text naming Gujarat or one of its regions maps to the
  state; places outside Gujarat (Daman, Diu, D&NH) are rejected.
* Spatial functions: `haversine_km()` in SQL, districts within a radius (`districts_near` tool), region
  aggregation, nearest district HQ to a coordinate.

All decisions are fixed code; the query agent's model calls these tools.

**Limitations:** district points are headquarters, not polygons (poster maps use district boundaries
separately); Vav-Tharad (created 2025) has no coordinates in GJ14.
