# 0005: How result completeness is represented

**Context.** A TAP response that returns HTTP 200 with N rows may be complete,
truncated by the server, or cut at the user's own limit. Counting rows cannot
tell these apart (see the regression test
`tests/unit/test_validation.py::TestRowCountRegression`).

**Decision.** A `ValidationReport` holds exactly one `CompletenessStatus`:

| Status | Meaning |
|---|---|
| `complete` | Service said `OK`, no overflow, the probe row was not returned, the hard limit was not reached. Complete *for this query*. |
| `truncated` | The service signalled OVERFLOW (in any INFO, or through `DALOverflowWarning`) and the user's limit was not reached: rows are missing. |
| `user_limited` | More rows match than the user's limit (the probe row N+1 came back). Expected, but not the full selection. |
| `empty` | Valid response, zero rows. |
| `validation_warning` | Complete, but data-quality checks raised warnings (missing required values, unit mismatch, duplicates, out-of-cone rows). |
| `unknown` | No `QUERY_STATUS`, or rows ≥ the advertised hard limit: completeness cannot be established. |
| `failed` | Error status or exception; no usable result. |

Evidence is stored with the status: every QUERY_STATUS INFO and its location,
overflow evidence, the MAXREC requested, the hard limit and per-column missing
counts. Users can then check the classification for themselves.

**Why a probe row?** Asking for `TOP N+1` costs one row and makes "the user
limit was hit" observable without a second `COUNT(*)` query, which can be
expensive on a 1.8-billion-row table.

**What it is not.** These statuses describe the *query result*. They do not
say anything about catalogue completeness (Gaia's selection function), and
`complete` does not mean that every source in the field is in Gaia.
