# Spatial agent

**Code:** `agri/agents/spatial_agent.py`, `agri/tools/location_resolver` | **Sources:** coordinate list and LGD reference (TODO(data))

**Responsibility:** link every observation to the location reference and support spatial queries.

* Reference: LGD districts with official codes, towns with coordinates and parent district, and the state.
  Paths and state names come from the state profile; regions and IMD subdivisions from `configs/districts.yaml`.
  TODO(data): until the official files are supplied only the state row exists.
* Resolution order: exact alias (English variants, Marathi names, old and new district names, town names) → alias without words such as
  "district" → close spelling (difflib ratio ≥ 0.88). Text naming Maharashtra or one of its regions maps to the
  state; places outside the state are rejected.
* Spatial functions: `haversine_km()` in SQL, districts within a radius (`districts_near` tool), region
  aggregation, nearest district HQ to a coordinate.

All decisions are fixed code; the query agent's model calls these tools.

**Limitations:** district points are headquarters, not polygons.
