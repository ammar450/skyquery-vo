# Security policy

## Supported versions

Only the latest release receives security fixes. Before v1.0, that is the
most recent `0.x` release.

## Reporting a vulnerability

Please **do not** open a public issue. Report it privately through
[GitHub's security advisory form](https://github.com/ammar450/skyquery-vo/security/advisories/new),
with a description, the affected version, and steps to reproduce. You should
receive an acknowledgement within a week.

## Design notes for deployers

The web API is designed to be safe to expose with its defaults:

- It does **not** accept free-form ADQL or client-supplied service URLs. Only
  curated catalogues (`src/skyquery_vo/registry.py`) can be queried, with
  validated numeric parameters. Unknown request fields are rejected.
- Radius and row limits are capped on the server (`SKYQUERY_MAX_RADIUS_ARCMIN`,
  `SKYQUERY_MAX_ROWS`). Each client is rate-limited (`SKYQUERY_RATE_LIMIT_PER_MINUTE`).
- Outgoing requests have timeouts and bounded retries. Responses are bounded
  by `TOP`/`MAXREC` and parsed by astropy's VOTable parser.
- Results are kept in a bounded in-memory store with a TTL. Temporary export
  files are deleted after they are sent.
- Logs contain the request method, path, status and duration, not client IP
  addresses or query targets.
- No credentials are required or stored. Configuration comes from environment
  variables (`.env.example`).

Operational advice:

- Set `SKYQUERY_TRUST_PROXY=1` only behind a reverse proxy that you control
  and that overwrites `X-Forwarded-For`. Otherwise clients can bypass the rate limit.
- The rate limiter and result store are per process. For several workers or
  instances, put rate limiting in front (for example at the reverse proxy).
- Keep dependencies current. Dependabot is configured for pip, npm and GitHub Actions.
