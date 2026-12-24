# 0001: Use PyVO for all VO protocol access

**Context.** SkyQuery needs TAP sync and async execution, VOSI capabilities,
UWS job control, VOTable parsing and registry search. These could be
hand-written over HTTP, or done with `astroquery`, or with PyVO.

**Decision.** Use PyVO (`pyvo.dal.TAPService`, `AsyncTAPJob`,
`pyvo.registry.search`) for every protocol interaction. Pass it a
`requests.Session` that SkyQuery configures with timeouts and a User-Agent.

**Why.**
- PyVO is the community implementation of the IVOA client protocols and
  follows the standards closely. It is maintained alongside Astropy.
- It is service-agnostic: one code path works for the ESA Gaia Archive and the
  GAVO Data Center (both verified). `astroquery.gaia` is ESA-specific.
- It returns astropy tables with VOTable metadata intact.

**Consequences.**
- PyVO's behaviour matters: its overflow warning is skipped when rows equal
  MAXREC (see [research notes](../research-notes.md#pyvo-110-overflow-behaviour-verified-in-source)).
  SkyQuery therefore reads `QUERY_STATUS` itself, as a second check.
- Error types (`DALServiceError`, `DALQueryError`, `DALFormatError`) are mapped
  to SkyQuery exceptions in `_http.py`, so callers need not import PyVO.
- Tests replace the HTTP transport (a `requests` adapter), not PyVO. The real
  PyVO parsing code runs in every integration test.
