# Tabular agent

**Code:** `agri/agents/tabular_agent.py` | **Sources:** TODO(data)

**Responsibility:** Excel workbooks and CSV files → observations with sheet/cell provenance.

**Strategy**
1. A verified profile when one matches (TODO(data): none yet for Maharashtra sources).
2. Unknown tables: the **model** maps columns (variable, unit, location/crop/period columns) from the header
   and first rows; fixed code then reads every row and validates every value.

| Decision | Made by |
|---|---|
| Column meaning of an unknown table | **model** (Qwen2.5-7B, JSON mode) |
| Cell values, units, periods, totals | fixed code |

**Limitations:** CSV input must be UTF-8.
