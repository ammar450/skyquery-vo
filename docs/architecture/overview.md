# Architecture

SkyQuery VO has three layers. Each layer depends only on the ones below it.

1. **`skyquery_vo`**, a Python package (needs only Astropy, PyVO, NumPy and
   Requests). All scientific logic lives here: coordinates, ADQL, execution,
   validation, provenance and export. The CLI, the notebooks and the web API
   all use it.
2. **`api/`**, a FastAPI service that exposes a *restricted* subset of the
   package over HTTP: fixed catalogues, bounded radius and row limits, no
   free-form ADQL.
3. **`frontend/`**, a React and TypeScript explorer with Aladin Lite, Plotly and
   a virtualised table. It holds no scientific logic beyond display helpers
   (for example the BP−RP colour).

## User interaction flow

```mermaid
flowchart LR
    U([Researcher]) -->|name or RA/Dec, radius, limit| UI[Explorer UI]
    UI -->|POST /api/cone-search| API[FastAPI]
    API --> LIB[skyquery_vo.SkyQuery]
    LIB -->|Sesame| RES[(CDS name resolver)]
    LIB -->|TAP sync/async| TAP[(ESA Gaia Archive / GAVO DC)]
    LIB --> VAL[Validation report]
    LIB --> PROV[Provenance record]
    API -->|rows, columns, validation, provenance| UI
    UI --> MAP[Aladin Lite sky map]
    UI --> TBL[Results table]
    UI --> PLT[Plots]
    UI -->|GET /api/results/id/bundle| ZIP[[Reproducibility bundle]]
```

## Python library

```mermaid
flowchart TB
    subgraph public[Public API]
      SQ[client.SkyQuery]
      QR[models.QueryResult]
    end
    SQ --> CO[coordinates<br/>parse, resolve, Target]
    SQ --> RG[registry<br/>CatalogueSpec, discovery]
    SQ --> QU[queries<br/>build_cone_query → ADQL]
    SQ --> HT[_http<br/>timeouts, retries, error mapping]
    HT --> PYVO[(pyvo.dal.TAPService)]
    SQ --> VA[validation<br/>QUERY_STATUS, probe row, quality checks]
    SQ --> PR[provenance<br/>ProvenanceRecord]
    SQ --> QR
    QR --> EX[export<br/>VOTable, FITS, ECSV, CSV, bundle]
    QR --> PR
    QR --> VA
    EXC[exceptions] -.raised by.- SQ
```

| Module | Responsibility |
|---|---|
| `coordinates.py` | Parse and range-check ICRS coordinates and radii; resolve names through Sesame with a timeout and a bounded LRU cache; tell a resolver outage apart from an unknown name |
| `registry.py` | Curated catalogue specifications (service, table, columns, units, citations, limits); RegTAP service discovery |
| `queries.py` | Build cone-search ADQL from validated numbers and whitelisted identifiers (`TOP N+1`, `CONTAINS`, `DISTANCE`) |
| `_http.py` | A `requests` session with a default timeout and User-Agent; retries for transient HTTP codes; maps PyVO and Requests errors to SkyQuery exceptions |
| `client.py` | The `SkyQuery` facade: service limits (VOSI), schema inspection, sync/async execution, result cache, async job handles |
| `validation.py` | Completeness classification and data-quality checks → `ValidationReport` |
| `provenance.py` | `ProvenanceRecord`, software versions, identifier checksums |
| `export.py` | Table writers, `reproduce.py` template, bundle writer with SHA-256 sums |
| `models.py` | `QueryResult`: table + report + provenance, with convenience methods |
| `cli.py` | `skyquery` command line |

## TAP query lifecycle

```mermaid
sequenceDiagram
    participant C as SkyQuery
    participant S as TAP service
    C->>S: GET /capabilities (VOSI, cached; failure tolerated)
    S-->>C: outputLimit default / hard
    alt sync (default, limit < async threshold)
        C->>S: POST /sync  QUERY=ADQL, MAXREC=N+1
        S-->>C: VOTable (+ INFO QUERY_STATUS)
    else async (mode="async" or large limit)
        C->>S: POST /async  (create job)
        C->>S: POST phase=RUN
        loop wait (bounded by async_timeout)
            C->>S: GET job phase
        end
        alt COMPLETED
            C->>S: GET results/result
        else ERROR / ABORTED / timeout
            C->>S: abort
        end
        C->>S: DELETE job (always, in finally)
    end
    Note over C: transient 429/502/503/504 → retry with backoff<br/>(Retry-After honoured)
```

## Validation workflow

```mermaid
flowchart TD
    A[VOTable response] --> B{QUERY_STATUS<br/>anywhere = ERROR?}
    B -- yes --> F[failed]
    B -- no --> C{OVERFLOW in any INFO<br/>or DALOverflowWarning?}
    C -- yes --> D{probe row N+1<br/>returned?}
    D -- yes --> UL[user_limited]
    D -- no --> T[truncated]
    C -- no --> E{probe row returned?}
    E -- yes --> UL
    E -- no --> G{any QUERY_STATUS?}
    G -- no --> UK[unknown]
    G -- yes --> H{rows ≥ service<br/>hard limit?}
    H -- yes --> UK
    H -- no --> I{rows = 0?}
    I -- yes --> EM[empty]
    I -- no --> J{quality warnings?<br/>missing required values,<br/>units, duplicates,<br/>outside cone}
    J -- yes --> VW[validation_warning]
    J -- no --> OK[complete<br/>within the defined query]
```

## Export and reproducibility workflow

```mermaid
flowchart LR
    R[QueryResult] --> V[results.vot<br/>units, UCDs, descriptions,<br/>nulls, COOSYS, INFO]
    R --> F[results.fits<br/>units, nulls]
    R --> C[results.csv<br/>values only]
    R --> Q[query.adql]
    R --> P[provenance.json]
    R --> VR[validation_report.json]
    P --> RP[reproduce.py]
    V & F & C & Q & P & VR & RP --> RM[README.txt]
    V & F & C & Q & P & VR & RP & RM --> S[SHA256SUMS]
    S --> Z[(bundle .zip)]
```

`reproduce.py` re-runs the recorded query (same coordinates, radius, limit,
catalogue). It then compares the new row count, `source_id` checksum and
status with the record and prints `same` or `DIFFERENT`.

## Web API surface

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness and software versions; does not contact remote services |
| GET | `/api/catalogues` | Curated catalogues with citations |
| GET | `/api/statuses` | Completeness status descriptions |
| GET | `/api/resolve?name=` | Name → ICRS coordinates |
| POST | `/api/cone-search` | Bounded cone search (rate-limited) |
| GET | `/api/results/{id}/export?format=votable\|fits\|csv\|ecsv` | Download a stored result |
| GET | `/api/results/{id}/bundle` | Download the reproducibility bundle |

OpenAPI documentation is served at `/docs` when the API runs.

## Security properties

- No free-form ADQL and no client-supplied URLs. Catalogue ids are matched
  against the curated registry, and `extra="forbid"` rejects unknown request
  fields.
- Numeric bounds are enforced in both the API schema and the library. Server
  caps on rows and radius are configured through the environment.
- Per-client sliding-window rate limit on query endpoints. `X-Forwarded-For`
  is honoured only when `SKYQUERY_TRUST_PROXY=1`.
- XML is parsed by astropy's VOTable parser on responses from allow-listed
  services only. Responses are bounded by `TOP`/`MAXREC`.
- Logs record method, path, status and duration, not client IPs or query targets.
- Results are held in a bounded in-memory LRU with a TTL. Temporary export
  files are deleted after they are sent.
