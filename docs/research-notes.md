# Research notes

These notes record what was checked before and during implementation: sources,
standard versions, verified service behaviour, and the decisions that followed.
Dates are when a fact was verified; remote services change, so re-check
anything that matters to you.

## Sources consulted

| Source | Used for |
|---|---|
| PyVO source code, version 1.10.0 (`pyvo/dal/tap.py`, `pyvo/dal/query.py`, `pyvo/dal/exceptions.py`, `pyvo/dal/vosi.py`, `pyvo/registry/`) and its test suite | Exact TAP, overflow and async behaviour of the installed version |
| PyVO documentation, <https://pyvo.readthedocs.io/> | Public API (`TAPService`, `run_sync`, `submit_job`, `AsyncTAPJob`, `registry.search`) |
| Astropy 8.0 documentation and source (`astropy.io.votable`, `astropy.coordinates`, `astropy.table`, `astropy.io.fits`) | VOTable parsing and writing, `SkyCoord.from_name`, masked tables, FITS round trips |
| IVOA documents, <https://www.ivoa.net/documents/> | TAP 1.1, ADQL 2.0/2.1, VOTable 1.4/1.5, DALI 1.1, UWS 1.1, VOSI 1.1, TAPRegExt 1.0, RegTAP 1.1, SCS 1.03, DataLink 1.1 |
| ESA Gaia Archive, <https://gea.esac.esa.int/archive/> | Live TAP endpoint, `gaiadr3.gaia_source` schema, real overflow responses |
| GAVO Data Center, <https://dc.g-vo.org/tap> and <https://dc.g-vo.org/tableinfo/gaia.dr3lite> | Second Gaia DR3 service (`gaia.dr3lite`), DaCHS behaviour |
| DaCHS documentation, <https://docs.g-vo.org/DaCHS/> | How a common TAP server implementation reports limits |
| CDS Sesame, Aladin Lite (<https://aladin.cds.unistra.fr/AladinLite/>) | Name resolution; embeddable sky viewer (npm `aladin-lite` 3.9.5, LGPL-3.0) |
| TOPCAT documentation, <https://www.star.bris.ac.uk/~mbt/topcat/> | Expected VOTable/FITS import behaviour (manual verification guide) |
| Gaia DR3 documentation and Vallenari et al. (2023) | Column semantics, units, required citations |

## Standards and what SkyQuery uses

| Standard | Version | How SkyQuery uses it | Claim |
|---|---|---|---|
| TAP | 1.1 | Synchronous and asynchronous queries through PyVO | Client of TAP services; not an implementation of TAP |
| ADQL | 2.0 | Generated cone queries: `TOP`, `CONTAINS`, `POINT`, `CIRCLE`, `DISTANCE` | Generates a small, documented subset |
| VOTable | 1.4 (written by astropy) | Parses responses; reads `INFO name="QUERY_STATUS"`; writes exports | Standards-compliant export through astropy |
| DALI | 1.1 | `MAXREC`, `QUERY_STATUS` and `OVERFLOW` semantics | Interprets these values |
| UWS | 1.1 | Async job submit, phase, wait, abort, delete (through `AsyncTAPJob`) | Client usage only |
| VOSI / TAPRegExt | 1.1 / 1.0 | Reads `outputLimit` default and hard limits from `/capabilities` | Optional; failure is tolerated |
| RegTAP | 1.1 | `pyvo.registry.search` for TAP service discovery | Discovery helper |
| Simple Cone Search | 1.03 | Not used: TAP and ADQL give explicit columns, ordering and status reporting | Not implemented |
| DataLink | 1.1 | Not used in v0.1 (no per-source data products are fetched) | Not implemented |
| SAMP | 1.3 | Not implemented; investigated (see "Limitations") | Not implemented |

## Verified service facts

**ESA Gaia Archive** (`https://gea.esac.esa.int/tap-server/tap`, table
`gaiadr3.gaia_source`). Verified 2026-12-24.

- The schema contains all 11 columns SkyQuery requests, and their units match
  the registry (152 columns in total).
- A cone of r = 0.1° around (56.75°, +24.1167°) returned 304 rows with
  `QUERY_STATUS=OK`. 49 rows have no parallax, proper motion or RUWE (2-parameter
  solutions), 4 have no BP magnitude and 2 have no RP magnitude.
- **Overflow layout:** the same query with `MAXREC=20` returns 20 rows, with
  `<INFO name="QUERY_STATUS" value="OK"/>` *before* the `TABLE` and
  `<INFO name="QUERY_STATUS" value="OVERFLOW"/>` *after* it (BINARY
  serialisation). A reader that checks only the first status sees "OK". The
  response is stored as `tests/fixtures/esa_pleiades_r0.05_maxrec20.vot`.
- The service was occasionally overloaded: HTTP 503 "Server overloaded" once,
  HTTP 500 once during benchmarking, and the VOSI capabilities endpoint timed
  out once.

**GAVO Data Center** (`https://dc.g-vo.org/tap`, table `gaia.dr3lite`).

- For most of development the host accepted TCP connections but never answered
  HTTP requests, so the catalogue was first marked "unverified".
- On 2026-12-24 it answered. The schema contains all required columns with
  matching units (27 columns). VOSI reports a default MAXREC of 20000, a hard
  limit of 16 000 000, and ADQL 2.0 and 2.1.
- The same 0.1° Pleiades cone returned the **identical** 304 source IDs and the
  same null pattern in every column as ESA. Parallax, proper motion and
  photometry are stored as float32, so values agree only to float32 precision
  (max |Δparallax| ≈ 2×10⁻⁷ mas). See `benchmarks/results/cross_service.json`.

**CDS Sesame** (through `astropy.coordinates.SkyCoord.from_name`).
Intermittently timed out from the development network. SkyQuery separates
"resolver unreachable", which is transient (HTTP 503 in the API), from "name
not known" (HTTP 404), and always offers RA/Dec input as an alternative.

## PyVO 1.10 overflow behaviour (verified in source)

This drives the main design decision.

1. `DALResults` calls `_handle_overflow_warning` when parsing. `TAPResults`
   overrides it as a no-op, so TAP results do not warn when they are parsed.
2. `TAPQuery.execute()` and `AsyncTAPJob.fetch_result()` call
   `TAPResults.check_overflow_warning(maxrec)`. It emits `DALOverflowWarning`
   only if the status is OVERFLOW **and the row count differs from the
   client's `maxrec`**.
3. Consequence: when a server truncates exactly at the client's MAXREC (the
   most common case), **no warning is emitted**. It does warn when a server
   limit lower than the client's MAXREC truncates the result.
4. `TAPResults.query_status` comes from the parsed INFO elements. When several
   `QUERY_STATUS` INFOs exist, the last one wins. The ESA layout above ends
   with OVERFLOW, so here it is reported correctly, but a different layout
   could hide it.

SkyQuery therefore does not rely on the warning alone. `validation.py` reads
every `QUERY_STATUS` INFO in the VOTable (root, each RESOURCE, each TABLE),
combines them with the priority ERROR > OVERFLOW > OK, and also records any
`DALOverflowWarning` that was raised.

## Technical decisions

Each decision has a longer write-up in [`docs/decisions/`](decisions/README.md).

- **Probe row for user limits.** A query for N rows requests `TOP N+1` and
  `MAXREC N+1`. If N+1 rows return, the result is `user_limited` and the extra
  row is dropped. Without it, "exactly N rows" is ambiguous.
- **Status classes**: `complete`, `truncated`, `user_limited`, `empty`,
  `validation_warning`, `unknown`, `failed`. A response without
  `QUERY_STATUS` is `unknown`, never `complete`.
- **ESA as default.** The ESA Gaia Archive serves the full `gaia_source` table
  and was reachable throughout development. GAVO `dr3lite` is a verified
  alternative that answered much faster in our tests.
- **No SELECT \*.** Queries list columns explicitly from the curated
  registry; identifiers are validated with a regular expression and numbers are
  formatted by SkyQuery, never interpolated from user strings.
- **Astropy Table as the data model**, keeping units, UCDs, descriptions and
  masks. `source_id` stays int64 in Python and becomes a string in JSON.
- **Sync by default, async above a threshold** (default 20 000 rows) or on request.

## What existing tools already do

- **PyVO** implements the TAP, UWS, VOSI and registry protocols, and is the
  right foundation; SkyQuery does not replace any of it.
- **astroquery.gaia** gives convenient ESA-specific access with login and
  upload support.
- **TOPCAT** is a mature desktop client with TAP querying, plotting and SAMP.
- **Aladin** (Desktop and Lite) gives sky visualisation and catalogue overlays.

## What SkyQuery adds

1. An explicit completeness classification of each query result. It combines
   all `QUERY_STATUS` evidence, the probe row, VOSI hard limits and PyVO
   warnings, plus data-quality checks: missing and masked values, units,
   duplicates, coordinate ranges, and cone geometry.
2. A provenance record and reproducibility bundle per query. The bundle holds
   the exact ADQL, versions, citations, SHA-256 checksums of the files and the
   source IDs, and a `reproduce.py` that compares a re-run with the recording.
3. A small library and API that a web explorer, a CLI and notebooks share.

It is not a general ADQL client and does not accept arbitrary ADQL over HTTP.

## Limitations identified

- Completeness here means **completeness of the query result**, never of the
  catalogue. Gaia's own selection function is a separate issue.
- A service that truncates silently, without OVERFLOW and below any advertised
  limit, cannot be detected from the response. Such results are only flagged
  when the row count reaches a known limit.
- Remote data and services change. A re-run can differ, and `reproduce.py`
  reports the difference rather than hiding it.
- SAMP needs a desktop hub such as TOPCAT, and browser SAMP needs a web
  profile hub. Neither was available to test, so SAMP is not implemented.
- TOPCAT import was not tested in this environment. See
  [the TOPCAT tutorial](tutorials/topcat-interoperability.md), which is marked
  as awaiting external verification.
