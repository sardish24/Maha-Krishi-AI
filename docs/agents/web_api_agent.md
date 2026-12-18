# Web/API agent

**Code:** `agri/agents/web_api_agent.py` | **Sources:** Open-Meteo (role `weather_api`); others TODO(data)

**Responsibility:** API responses and published web reports.

* **Open-Meteo** (`agri/tools/open_meteo`): daily ERA5 reanalysis for any listed district or town
  (`python run.py weather --location all --start ... --end ...`). The response has no place name, so the
  location is the listed point at the requested coordinates or, for a replayed file, the district HQ nearest
  to the response grid point (accepted only when unambiguous). ERA5 is model-derived, not station data.
  Needs `source_roles.weather_api` and district coordinates (TODO(data)).
* **Daily rainfall report** (`python run.py imd`): needs a manifest source with a `data_url` and a verified
  profile for its layout (TODO(data)).
* **Other web pages:** handed off to the document agent (logged hand-off).

All decisions in this agent are fixed code (profiles, rate limiting, no retry on 403/406/429).
