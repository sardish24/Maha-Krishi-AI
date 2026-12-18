# Query agent

**Code:** `agri/agents/query_agent.py` | `python run.py ask "<question>"`

**Responsibility:** answer questions about the database in plain English, with numbers and sources.

A LangChain tool-calling loop on Qwen2.5-7B (Ollama), at most 8 model steps. Tools:
`get_schema`, `list_values`, `find_location`, `districts_near`, `run_sql`, `find_source_of_value`, `trace_provenance`.

| Decision | Made by |
|---|---|
| Which tools to call, the SQL, the wording of the answer | **model** |
| Read-only access (single SELECT, read-only connection, 200-row cap) | fixed code |
| Provenance ids: only ids returned by `run_sql` may be traced | fixed code (stops invented ids) |

The 10 sample questions (`db/sample_queries.yaml`) also have reference SQL (`python run.py query`), so the
answers can be checked and the queries can be shown without the model.

## Answer check (added after the Phase 3 evaluation)

Before an answer is returned, fixed code checks that every number in it appears in a query result (allowing the
rounding it is printed with, lakh/thousand units, differences and percentages; counts from `list_values` do not
count as data). If a number is unsupported, the last query returned no rows, or the answer is empty, the model is
told why and must query again (at most 3 times); an answer that still fails is prefixed with `[Unverified: ...]`.
SUM/AVG without a filter on `variable` is refused, repeated identical tool calls are refused, and tool errors
caused by wrong arguments are returned to the model instead of ending the run. The agent uses a 12k-token
context (`llm.query_num_ctx`) because Ollama silently drops the start of a longer conversation.

Result on the 10 sample questions: 6/10 (eval/results/summary.json; 5-7 across repeated runs, the model is not
deterministic over long tool loops). Empty query results are diagnosed: the filter that removed all rows is named
with the values that do exist. Remaining failures are SQL errors by the
7B model (season combined with a whole-year period, guessed periods, wrong source), not invented numbers.
