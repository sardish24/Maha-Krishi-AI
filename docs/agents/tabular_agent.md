# Tabular agent

**Code:** `agri/agents/tabular_agent.py` | **Sources:** GJ01 (done); GJ02, GJ03 (pending: download refused)

**Responsibility:** Excel workbooks and CSV files → observations with sheet/cell provenance.

**Strategy**
1. Verified profile `gj01_dag_apy_workbook`. It finds the year header row and the AREA/PROD./YIELD row, reads
   the units line (`"00" ha`, `"00" MT`), the SUMMARY sheet (state level) and every crop block of the Final
   sheet (one row per district). It works unchanged on every DAG edition tested, 2017-18 to 2024-25.
2. Unknown tables: the **model** maps columns (variable, unit, location/crop/period columns) from the header
   and first rows; fixed code then reads every row and validates every value.

| Decision | Made by |
|---|---|
| Column meaning of an unknown table | **model** (Qwen2.5-7B, JSON mode) |
| Cell values, units, periods, totals | fixed code |

**Limitations:** cotton production (bales of 170 kg at an unstated scale) is rejected; derived AVERAGE
columns and the state rows inside district blocks (duplicates of SUMMARY) are skipped by design.
