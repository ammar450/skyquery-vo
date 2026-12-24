# 0004: Service failures are reported, never masked

**Context.** Public VO services can be overloaded (HTTP 503 seen on ESA),
unreachable (GAVO for part of development), slow (Sesame timeouts) or can
return errors inside a VOTable.

**Decision.**
- Every failure becomes a typed exception: `ServiceTimeoutError`,
  `ServiceError` (with `status_code` and a `transient` flag),
  `QueryExecutionError` (`QUERY_STATUS=ERROR` or a failed async job),
  `MalformedResponseError`, and `TargetResolutionError` (with `transient`).
- Only transient conditions (timeouts, connection errors, HTTP 429/502/503/504)
  are retried, a bounded number of times with exponential backoff that
  honours `Retry-After`.
- There is **no fallback to cached, mock or alternative-service data**. A
  failed query has no result table. The API returns an error envelope (504 for
  a timeout, 503 for a transient failure, 502 otherwise) together with a
  `failed` validation report.
- A missing VOSI capabilities response is tolerated (limits = null). Hard-limit
  checks are then skipped, and the record says so.

**Consequences.** Users sometimes see errors that a silent fallback would have
hidden. That is intended: an outage should never look like an empty or
smaller sky. The live test suite reports outages as labelled skips, so they
are not taken for code regressions.
