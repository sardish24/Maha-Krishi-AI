# Web/API agent

**Code:** `agri/agents/web_api_agent.py` | **Sources:** GJ13 Open-Meteo (done), GJ09 IMD (done); GJ04 Agmarknet (pending), GJ05 (superseded)

**Responsibility:** API responses and published web reports.

* **Open-Meteo** (`agri/tools/open_meteo`): daily ERA5 reanalysis for any district or town
  (`python run.py weather --location all --start ... --end ...`). The response has no place name, so the
  location is the GJ14/LGD point at the requested coordinates or, for a replayed file, the district HQ
  nearest to the response grid point (accepted only when unambiguous). ERA5 is model-derived, not station data.
* **IMD daily rainfall PDF** (`python run.py imd`): actual, normal and departure for every district. Values
  printed below a wrapped name, and blank cells, are assigned by column position; blanks are stored as missing.
* **Other web pages:** handed off to the document agent (logged hand-off).

All decisions in this agent are fixed code (profiles, rate limiting, no retry on 403/406/429).

**Limitations:** IMD publishes only the latest day at a fixed URL, so history accumulates one day per fetch;
Agmarknet has no stable machine-readable endpoint.
