# 0007: How asynchronous TAP queries are managed

**Context.** Sync TAP requests suit small cones, but long queries risk HTTP
timeouts. UWS async jobs avoid that, but leave server-side jobs behind unless
they are deleted.

**Decision.**
- `cone_search(mode="auto")` uses sync below `async_row_threshold` (default
  20 000 rows) and async above it. `mode="sync"` or `"async"` forces one.
- Async: `submit_job` → `run` → `wait(timeout=async_timeout)` → check the
  phase → `fetch_result`. The job is **always deleted** in a `finally` block,
  whatever the outcome. Under UWS, DELETE also stops a job that is still
  running when the wait times out.
- `submit_cone_search()` returns an `AsyncConeSearch` handle with `phase`,
  `wait()`, `cancel()` (UWS abort + delete) and `result()`, for callers who
  want control.
- Async results pass through the same validation, including
  `check_overflow_warning`, which PyVO's `fetch_result` also calls.
- The web API accepts `mode`, but with its row cap (5000) `auto` always picks
  sync. An explicit `async` request still runs and deletes the job within
  the single HTTP request, so no server-side job is left behind.

**Consequences.** Async needs the service to implement UWS and job deletion.
Both ESA and GAVO advertise them. Tests cover the full UWS flow against the
fake TAP server (submit, run, poll, fetch, delete, abort, error phase).
