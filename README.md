# SkyQuery VO

SkyQuery VO queries Gaia DR3 through IVOA Table Access Protocol (TAP)
services. It checks whether each result is complete for the query that was
asked, and it packages the result with everything needed to reproduce it.

[![Python 3.11 | 3.12 | 3.13](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
<!-- CI and docs badges are added once the repository and GitHub Pages site are published. -->

![SkyQuery VO explorer showing 304 Gaia DR3 sources around the Pleiades on DSS imagery, with the results table, source details and validation status](docs/screenshots/explorer-pleiades-results.png)

*Real query: Gaia DR3 around the Pleiades, 6′ cone, ESA Gaia Archive. 304
sources, complete within the defined query.*

## Scientific motivation

Astronomers regularly ask: *"Which catalogued sources lie around this
object, what are their properties, and can I trust that I have all of
them?"* Virtual Observatory (VO) services answer the first part well. The
second part is often missed: a TAP service can return HTTP 200 and a
well-formed table that has been **silently cut off** at a row limit. The only
evidence is an `INFO name="QUERY_STATUS" value="OVERFLOW"` element, sometimes
placed *after* the data.

## What problem SkyQuery solves

- **Completeness.** Row counts cannot tell a complete result from a truncated
  one (see the regression test below). SkyQuery reads every `QUERY_STATUS` in
  the response, adds a probe row to detect your own limit, and checks
  advertised service limits. It reports one of seven explicit statuses.
- **Reproducibility.** Every query produces a provenance record: exact ADQL,
  service, versions, timing, validation, citations and a checksum of the
  returned source IDs. A one-click bundle holds the data in three formats and
  a `reproduce.py` that re-runs the query and reports any difference.
- **Accessibility.** One small Python API, a CLI and a web explorer (sky map,
  table and plots) share the same scientific code.

SkyQuery builds on **PyVO** for every protocol interaction (TAP sync and
async, UWS, VOSI, RegTAP) and on **Astropy** for coordinates, units, tables
and VOTable/FITS I/O. It adds the completeness classification, the
data-quality checks, provenance and bundling, curated catalogue metadata
(columns, units, citations), and the explorer.

## Features

- Name resolution (CDS Sesame through Astropy) or ICRS coordinates in degrees or sexagesimal
- Bounded ADQL cone searches with explicit columns; never `SELECT *`
- Two verified Gaia DR3 services: the ESA Gaia Archive (`gaiadr3.gaia_source`) and the GAVO Data Center (`gaia.dr3lite`)
- Sync queries, plus async UWS jobs with status, cancellation and guaranteed clean-up
- Completeness statuses: `complete`, `truncated`, `user_limited`, `empty`, `validation_warning`, `unknown`, `failed`
- Data-quality checks: missing or masked values, units, duplicate IDs, coordinate ranges, rows outside the cone
- Exports: VOTable (units, UCDs, COOSYS, nulls), FITS, ECSV, CSV; a reproducibility bundle with SHA-256 checksums
- Service discovery through the IVOA Registry, schema inspection and verification
- Web explorer: Aladin Lite sky map, a virtualised table with 64-bit-safe IDs, five scientific plots, and validation and provenance panels
- Timeouts, bounded retries for transient errors, bounded caches; failures are reported and never replaced with other data

## Quick start

SkyQuery is not on PyPI yet. Install from a clone:

```bash
git clone https://github.com/ammar450/skyquery-vo.git
cd skyquery-vo
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .                  # library and CLI only
pip install -e ".[api,dev]"       # + web API and test tools
```

## Python usage

This example contacts CDS Sesame and the ESA Gaia Archive:

```python
from skyquery_vo import SkyQuery
import astropy.units as u

client = SkyQuery()

target = client.resolve_target("Pleiades")          # CDS Sesame; or SkyQuery().resolve_target("03h46m24s +24d06m50s")

results = client.cone_search(
    target=target,
    radius=0.1 * u.deg,
    catalogue="gaia_dr3",
)

print(results.summary())
print(results.validation_report)

results.export("pleiades.vot", format="votable")
results.save_provenance("provenance.json")
results.save_bundle("pleiades_bundle.zip")
```

Output of a real run (2026-12-24, abridged):

```text
Target     : Pleiades (ICRS RA=56.600833 deg, Dec=+24.113889 deg)
Radius     : 0.1 deg (6.00 arcmin)
Catalogue  : Gaia DR3 gaia_source (ESA Gaia Archive) [gaiadr3.gaia_source]
Rows       : 270 (limit 2000)
Status     : complete
Wall time  : 8.50 s (includes network transfer)
Validation status : complete
QUERY_STATUS      : OK
  [info] missing_values: 39 of 270 rows have no value for 'parallax'.
```

`results.table` is an `astropy.table.Table` with units, UCDs, descriptions
and masked values. Other useful calls:

```python
client.build_query(target, 0.1 * u.deg, limit=100).adql   # inspect ADQL without running it
client.verify_schema("gaia_dr3_gavo")                      # compare the live schema with the registry
job = client.submit_cone_search(target, 0.5 * u.deg, limit=40000)  # async UWS job
job.phase; job.cancel()                                    # or job.wait(); job.result()
```

The command line offers the same functions:

```bash
skyquery resolve "Vega"
skyquery adql "56.75 24.1167" --radius 3arcmin --limit 50
skyquery cone "Pleiades" --radius 6arcmin --out pleiades.vot --bundle pleiades.zip
skyquery inspect gaia_dr3_gavo
```

## Web application

```bash
docker compose up --build        # → http://localhost:8080  (SKYQUERY_WEB_PORT=8090 to change)
```

Or run it natively in two terminals:

```bash
uvicorn api.main:app --port 8000               # API, OpenAPI docs at /docs
cd frontend && npm ci && npm run dev           # → http://localhost:5173
```

Pick a **guided example** (Pleiades, M31, M42, Hyades, Vega, Sirius) or enter
a name or RA/Dec, set the radius and row limit, then run. Sources appear on
the sky map and in the table. Clicking either one selects the source in both.
The bottom tabs show the plots, the exact ADQL, the full validation report and
the exports. The API caps radius (30′) and rows (5000), rate-limits requests,
and does not accept free-form ADQL.

![Plots tab: colour-magnitude diagram with inverted magnitude axis, magnitude and parallax histograms, proper motions and separations](docs/screenshots/explorer-pleiades-plots.png)

## Example scientific workflow

[Tutorial 1](docs/tutorials/01-pleiades-gaia-dr3.md) queries a 0.3° cone
around the Pleiades and gets 2417 Gaia DR3 sources (complete within the
query). Its plots show the cluster as a tight proper-motion clump near
(+20, −45) mas/yr and a parallax peak near 7.3 mas. The tutorial explains why
these are kinematic *candidates*, not members, why it does not compute 1/ϖ
distances, and why the magnitudes are apparent ones.

## Query completeness validation

Two SYNTHETIC test files contain **the same five rows**. One says
`QUERY_STATUS=OK`. The other adds `QUERY_STATUS=OVERFLOW` after the table.

| | rows | naive "fewer rows than the limit" | PyVO 1.10 warning (MAXREC = rows) | SkyQuery |
|---|---:|---|---|---|
| `synthetic_complete_5rows.vot` | 5 | complete | none | `complete` |
| `synthetic_overflow_5rows.vot` | 5 | complete | **none** | `truncated` |

PyVO warns about overflow only when the row count differs from the client's
MAXREC. The usual case, where a server stops at exactly MAXREC, does not warn.
This was verified in PyVO's source and live against the ESA archive. SkyQuery
reads every status element, and a real recorded ESA response (OK before the
table, OVERFLOW after it) is part of the test suite. See
[Tutorial 2](docs/tutorials/02-detecting-incomplete-results.md) and
[ADR 0005](docs/decisions/0005-completeness-representation.md).

"Complete" means complete **for the defined query**. It says nothing about
whether the catalogue itself contains every star in the field.

## Architecture

```mermaid
flowchart LR
    UI[React explorer<br/>Aladin Lite · Plotly · table] -->|JSON| API[FastAPI<br/>bounded, rate-limited]
    CLI[CLI · notebooks · scripts] --> LIB
    API --> LIB[skyquery_vo<br/>coordinates · queries · validation<br/>provenance · export]
    LIB -->|PyVO: TAP · UWS · VOSI| TAP[(ESA Gaia Archive<br/>GAVO Data Center)]
    LIB -->|Astropy| RES[(CDS Sesame)]
```

The Python package needs no web framework. The API is a thin, restricted
adapter. More diagrams (query lifecycle, validation, export) are in
[docs/architecture](docs/architecture/overview.md), and the decisions are
recorded in [docs/decisions](docs/decisions/README.md).

## Supported services and standards

| Service | Table | Status |
|---|---|---|
| ESA Gaia Archive, `https://gea.esac.esa.int/tap-server/tap` | `gaiadr3.gaia_source` | schema verified 2026-12-24 (default) |
| GAVO Data Center, `https://dc.g-vo.org/tap` | `gaia.dr3lite` | schema verified 2026-12-24; same 304-source cone returned identical IDs |

| Standard | Use |
|---|---|
| TAP 1.1 / UWS 1.1 | client: sync and async queries (through PyVO) |
| ADQL 2.0 | generated cone queries (`TOP`, `CONTAINS`, `CIRCLE`, `DISTANCE`) |
| VOTable 1.4 / DALI 1.1 | parsing `QUERY_STATUS`; standards-compliant export (checked with `votlint`) |
| VOSI 1.1 / TAPRegExt 1.0 | reading output limits |
| RegTAP 1.1 | service discovery |

SkyQuery is a *client*. It does not implement these standards on the server
side. Simple Cone Search, DataLink and SAMP are not implemented (see
[research notes](docs/research-notes.md)).

## Data provenance and reproducibility

`result.save_bundle("x.zip")` (or *Export → Reproducibility bundle* in the
browser) writes:

```text
results.vot  results.fits  results.csv  query.adql  provenance.json
validation_report.json  reproduce.py  README.txt  SHA256SUMS
```

`python reproduce.py` re-runs the recorded query and compares the row count,
source-ID checksum and status, then prints `same` or `DIFFERENT`. Verified
end to end on live bundles. Remote services and their data can change over
time. The bundle makes a change *detectable*; it cannot prevent one. The
record format is described in
[provenance-schema.md](docs/architecture/provenance-schema.md).

## Tutorials and notebooks

| | Markdown | Notebook (executed) |
|---|---|---|
| 1. Discovering Gaia DR3 sources around the Pleiades | [md](docs/tutorials/01-pleiades-gaia-dr3.md) | [ipynb](notebooks/01_pleiades_gaia_dr3.ipynb) |
| 2. Detecting incomplete VO query results | [md](docs/tutorials/02-detecting-incomplete-results.md) | [ipynb](notebooks/02_detecting_incomplete_results.ipynb) |
| 3. Reproducing and sharing catalogue queries | [md](docs/tutorials/03-reproducing-and-sharing.md) | [ipynb](notebooks/03_reproducing_and_sharing.ipynb) |
| Using results in TOPCAT | [md](docs/tutorials/topcat-interoperability.md) | |
| Visualising results with Aladin | [md](docs/tutorials/aladin-visualization.md) | |

Cells that need the network are labelled. TOPCAT compatibility was checked
with STILTS/STIL (TOPCAT's table library). Loading in the TOPCAT GUI itself
is awaiting external verification.

## Testing

```bash
pytest                                   # offline: 193 passed, 6 live tests skipped
pytest --cov=skyquery_vo --cov=api       # 94 % line+branch coverage (measured 2026-12-24)
SKYQUERY_LIVE_TESTS=1 pytest tests/live  # opt-in, small queries to real services
cd frontend && npm test                  # Vitest + Testing Library: 26 passed
cd frontend && npx playwright test       # end-to-end: 4 passed (full stack, synthetic TAP service)
```

The offline suites never touch the network. Integration tests replace only
the HTTP transport, so PyVO's real parsing runs against realistic VOTables:
synthetic ones, plus two responses recorded from the ESA archive. The latest
opt-in live run gave 5 passed and 1 skipped. The skip was a CDS Sesame outage,
reported as `REMOTE SERVICE UNAVAILABLE`.

## Evaluation

From [docs/evaluation.md](docs/evaluation.md) (measured 2026-12-24; raw data in
[benchmarks/results](benchmarks/results)):

- **Classification (synthetic, 300 cases).** The validator was correct on
  300/300. The naive row-count rule was correct on 200/300: it calls every
  truncated or status-less response complete.
- **Latency (live, ESA, 1–8′ cones).** 2.9–27.8 s wall clock. Variance between
  repeats exceeds any radius effect below 500 rows. One request failed with
  HTTP 500 and was reported as such.
- **Export formats (304 live rows).** VOTable kept all units, UCDs and
  descriptions. FITS kept units, not UCDs, at a third of the size. CSV kept no
  metadata. All kept nulls and exact 64-bit IDs.
- **Cross-service.** ESA and GAVO returned identical source sets. Values agree
  to float32 precision.

## Limitations

- Only cone searches on curated Gaia DR3 tables; no arbitrary ADQL through the web API.
- Truncation that a service does not signal cannot be detected. It is
  reported as `unknown` only when no status is present or a known limit is reached.
- Completeness is about the query result, not the catalogue (Gaia's selection function is out of scope).
- No cluster-membership analysis, cross-matching, SAMP or DataLink in v0.1.
- The web API keeps results in memory, one process, with no persistence. That
  suits a single small deployment.
- Live timings depend on the service and the network, and are not benchmarks of server performance.

## Development setup

```bash
pip install -e ".[api,dev,notebooks,docs]" && pre-commit install
cd frontend && npm ci && npx playwright install chromium
make lint typecheck test frontend-test e2e
```

See [CONTRIBUTING.md](CONTRIBUTING.md). Deployment options are described in
[docs/deployment.md](docs/deployment.md).

## Contributing

Issues and pull requests are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md)
and the [Code of Conduct](CODE_OF_CONDUCT.md), and report security issues
privately as described in [SECURITY.md](SECURITY.md).

## Roadmap

Next steps include SAMP, more catalogues (for example 2MASS and Pan-STARRS
through GAVO), cross-matching through TAP uploads, and published docs. See
[ROADMAP.md](ROADMAP.md).

## Scientific citations and acknowledgements

If you use Gaia data obtained with SkyQuery, cite the Gaia mission and DR3
papers. Every provenance record contains them:

- Gaia Collaboration, Prusti, T., et al. 2016, A&A, 595, A1, doi:[10.1051/0004-6361/201629272](https://doi.org/10.1051/0004-6361/201629272)
- Gaia Collaboration, Vallenari, A., et al. 2023, A&A, 674, A1, doi:[10.1051/0004-6361/202243940](https://doi.org/10.1051/0004-6361/202243940)

> This work has made use of data from the European Space Agency (ESA) mission
> Gaia (https://www.cosmos.esa.int/gaia), processed by the Gaia Data Processing
> and Analysis Consortium (DPAC, https://www.cosmos.esa.int/web/gaia/dpac/consortium).
> Funding for the DPAC has been provided by national institutions, in particular
> the institutions participating in the Gaia Multilateral Agreement.

SkyQuery uses [PyVO](https://github.com/astropy/pyvo) and
[Astropy](https://www.astropy.org) (Astropy Collaboration 2013, 2018, 2022). Its
sky viewer is [Aladin Lite](https://aladin.cds.unistra.fr/AladinLite/) (CDS,
LGPL-3.0; Boch & Fernique 2014), and name resolution uses
[CDS Sesame](https://cds.unistra.fr/cgi-bin/Sesame). Data come from the
[ESA Gaia Archive](https://gea.esac.esa.int/archive/) and the
[GAVO Data Center](https://dc.g-vo.org). To cite SkyQuery itself, see
[CITATION.cff](CITATION.cff).

SkyQuery VO is an independent project. It is not affiliated with or endorsed
by ESA, CDS, GAVO, the IVOA or the Astropy Project.

## License

MIT for SkyQuery's own code ([LICENSE](LICENSE)). Third-party components keep
their licences: Aladin Lite is LGPL-3.0, loaded unmodified as a separate
browser module. Plotly.js, PyVO, Astropy and the other dependencies are listed
in `pyproject.toml` and `frontend/package.json`. Gaia data are subject to the
[ESA Gaia data licence and credit terms](https://www.cosmos.esa.int/web/gaia-users/license).
