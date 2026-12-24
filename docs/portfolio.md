# SkyQuery VO: project summary

**A reproducible Virtual Observatory client for astronomical data discovery.**

SkyQuery VO finds Gaia DR3 sources around any object in the sky, tells you
whether the list you got back is complete, and packages the result so that
someone else can check and repeat the query.

![SkyQuery VO explorer](screenshots/explorer-pleiades-results.png)

## In short

Astronomical archives publish their catalogues through IVOA standards: TAP
for queries, ADQL as the query language, VOTable for results. A query can
succeed, return a well-formed table, and still be silently cut off at a row
limit. The only evidence is a status element that many scripts never read.
SkyQuery is an open-source Python library, command-line tool and web explorer
that makes this visible and records every query so it can be repeated.

## The scientific problem

*"How can I discover astronomical sources around a celestial object, inspect
their properties, determine whether my query results are complete, and
reproduce my analysis later?"*

- **Discovery.** Resolve a name to coordinates, query a catalogue, and see the
  sources on the sky, in a table and in standard plots.
- **Completeness.** Tell "all matching sources" apart from "the first N",
  whether N was a server limit or the user's own.
- **Reproducibility.** Record exactly what was asked, of which service, with
  which software, and what came back.

## What I built

- **A Python package** (`skyquery_vo`) on PyVO and Astropy: coordinate
  handling, ADQL generation, sync and async TAP execution with timeouts and
  retries, a completeness validator with seven statuses, data-quality checks,
  provenance records, and bundles in VOTable, FITS and CSV with checksums
  and a re-run script.
- **A web API** (FastAPI) exposing a restricted, rate-limited subset: no
  free-form ADQL, bounded radius and rows.
- **A web explorer** (React, TypeScript, Aladin Lite, Plotly): a sky map
  linked to a virtualised table, a colour-magnitude diagram with an inverted
  magnitude axis, and parallax, proper-motion and separation plots, with
  validation and provenance panels and guided examples.
- **Tests, docs and evaluation**: three executed tutorial notebooks,
  architecture decision records, a benchmark study, Docker Compose and CI.

## Architecture

```mermaid
flowchart LR
    UI[React explorer] --> API[FastAPI]
    CLI[CLI / notebooks] --> LIB
    API --> LIB[skyquery_vo]
    LIB -->|PyVO| TAP[(ESA Gaia Archive · GAVO)]
```

The scientific code lives only in the Python package. The API and frontend
are thin layers, so the same validation and provenance apply in a notebook
and in the browser.

## Main engineering challenges

1. **Detecting truncation reliably.** I read PyVO's source and found that its
   overflow warning is deliberately skipped when the row count equals the
   requested MAXREC. I then recorded a real ESA response that puts `OK`
   before the table and `OVERFLOW` after it. The validator reads every status
   element and adds a one-row probe to detect user limits. A regression test
   shows two files with identical rows and different completeness.
2. **Unreliable public services.** The services threw HTTP 503 and 500 errors
   and timeouts, and one service was unreachable for days. Every failure is
   typed, transient ones are retried with backoff, and nothing is silently
   replaced. The GAVO service was marked "unverified" until it could be
   checked live.
3. **Precision and metadata.** Gaia source IDs exceed 2⁵³. They stay 64-bit
   in Python and become strings in JSON, with BigInt sorting in the browser.
   Units, UCDs, nulls and the coordinate system survive the VOTable export,
   which was checked with STILTS/`votlint`.
4. **Honest timing.** All timings are labelled as client wall-clock times,
   network included, never as server execution time.

## Measured results (2026-12-24)

- **Completeness classification**: 300/300 correct on synthetic responses
  with known ground truth, against 200/300 for a naive row-count rule.
- **Cross-service check**: the ESA archive and GAVO returned identical source
  sets for the same cone (304 sources, matching ID checksums).
- **Reproducibility**: `reproduce.py` from live bundles re-ran the query and
  matched the recorded row count and source-ID checksum.
- **Tests**: 193 Python tests (94% coverage), 26 frontend unit tests and 4
  end-to-end tests pass. The opt-in live tests gave 5 passed and 1 skipped
  (resolver outage).

## Technologies

Python 3.11+, PyVO, Astropy, NumPy · FastAPI, Pydantic, Uvicorn · React 19,
TypeScript, Vite, Tailwind CSS, TanStack Query, Table and Virtual, Aladin Lite,
Plotly.js · pytest, Vitest, Testing Library, Playwright · Ruff, mypy ·
Docker, GitHub Actions, MkDocs · IVOA TAP, ADQL, VOTable, UWS, VOSI, RegTAP.

## Links

- Repository: *to be added once published* (planned: `github.com/ammar450/skyquery-vo`)
- Live demonstration: *not deployed*
- Author portfolio: <https://ammar-yousaf-portfolio.vercel.app/>

## CV bullet points

- Built SkyQuery VO, an open-source Python Virtual Observatory client on
  PyVO and Astropy that queries Gaia DR3 through IVOA TAP and classifies each
  result's completeness. It detected truncated responses that a row-count
  check missed (300/300 against 200/300 on a synthetic benchmark).
- Designed per-query provenance and reproducibility bundles (VOTable, FITS,
  CSV, ADQL, SHA-256 checksums, a re-run script). Verified them end to end
  against live ESA and GAVO services, including a cross-service check that
  returned identical source sets.
- Delivered a tested full-stack research tool: a FastAPI service and a
  React/TypeScript explorer with Aladin Lite and scientific plots. It has 193
  Python tests (94% coverage), frontend unit and Playwright tests, Docker
  Compose and CI.

## More screenshots

| | |
|---|---|
| ![Plots](screenshots/explorer-pleiades-plots.png) | ![User-limited result with validation report](screenshots/state-user-limited-validation.png) |
| Plots tab (live Pleiades query) | A result limited by the row limit, with the validation report |
| ![Export](screenshots/explorer-export-tab.png) | ![Resolver outage](screenshots/state-resolver-unavailable.png) |
| Export options and reproducibility bundle | Name-resolver outage reported, with a suggestion to use coordinates |
