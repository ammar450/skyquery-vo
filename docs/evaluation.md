# Technical evaluation

A small, reproducible evaluation of SkyQuery VO 0.1.0. All numbers below were
measured on 2026-12-24. The raw results are in
[`benchmarks/results/`](https://github.com/ammar450/skyquery-vo/tree/main/benchmarks/results) and the script is
[`benchmarks/run_benchmarks.py`](https://github.com/ammar450/skyquery-vo/blob/main/benchmarks/run_benchmarks.py).

The experiments fall into three groups, kept apart throughout:

- **Synthetic** experiments (E2) use generated VOTables whose ground truth is
  known by construction. They measure classification logic, not astronomy.
- **Live** experiments (E1, E4) send small queries to public services. They
  measure what a client sees, network included.
- **Local** measurements on live data (E3) time file export and reading on the
  client machine.

## Environment

| | |
|---|---|
| Software | skyquery-vo 0.1.0, Python 3.12.6, PyVO 1.10.0, Astropy 8.0.3, NumPy 2.5.5, Requests 2.34.2 |
| Machine | Windows 11, Intel x86-64 CPU (`Intel64 Family 6 Model 140`) |
| Network | One client network connection over the public internet |
| Services | ESA Gaia Archive TAP (`gaiadr3.gaia_source`); GAVO Data Center TAP (`gaia.dr3lite`) |
| Dataset | Gaia DR3 sources in cones centred on (RA, Dec) = (56.75°, +24.1167°) ICRS, the Pleiades centre |

## E1: How does wall-clock time change with search radius? (live)

**Method.** Cone searches on the ESA Gaia Archive with radii of 1, 2, 4, 6 and
8 arcmin, a limit of 5000 rows, no client cache, and no retries, so failures
show. Two repeats per radius, 3 s apart: 10 requests in total. Time is the
client wall clock from request to parsed table.

| radius (arcmin) | rows | runs OK | wall clock, s (min – max) | rows without parallax |
|---:|---:|---:|---:|---:|
| 1 | 11 | 2/2 | 13.4 – 23.4 | 1 |
| 2 | 36 | 2/2 | 2.9 – 15.2 | 3 |
| 4 | 155 | 2/2 | 5.0 – 27.8 | 21 |
| 6 | 304 | 1/2 | 23.1 | 49 |
| 8 | 515 | 2/2 | 14.6 – 24.4 | 81 |

One request (6 arcmin, first repeat) failed with **HTTP 500** from the
service. It was reported as a failure, not retried and not replaced.

**Interpretation.** Below about 500 rows, the time does **not** grow with the
radius. Repeats of the same query differ by up to a factor of 5 (2.9 s against
15.2 s at 2 arcmin), which is larger than any radius effect. Latency at this
scale is dominated by queueing and service load, not by query size. These
numbers should not be read as server execution times. TAP does not report
server-side execution time, and none is given here.

All 10 status classifications were `complete` or `failed`, with
`QUERY_STATUS=OK` on every success. No limit was reached.

## E2: How reliably are complete, incomplete and failed results told apart? (synthetic)

**Method.** 300 generated VOTable responses, 50 per class, with a user limit of 100:

| class | how it is constructed |
|---|---|
| complete | 1–99 rows, `QUERY_STATUS=OK` |
| truncated | 1–99 rows, OVERFLOW placed at random: before the table, after it (following an OK, as ESA does) or at the document root |
| user_limited | 101 rows (the probe row), status OK |
| empty | 0 rows, OK |
| unknown | 1–99 rows, no `QUERY_STATUS` at all |
| failed | `QUERY_STATUS=ERROR` |

Each response was classified by SkyQuery's validator. For comparison, a naive
rule that many scripts use implicitly was also applied: "HTTP OK and fewer
rows than the limit means complete".

| | accuracy |
|---|---:|
| SkyQuery validator | **300/300 (100%)** |
| naive row-count rule | 200/300 (66.7%) |

The naive rule labels every truncated and every status-less response as
complete. The validator's confusion matrix is diagonal.

**Interpretation and caveat.** This measures whether the logic is consistent
with its specification for the response layouts we generated. The 100% figure
follows from the construction. It is a regression check, not evidence about
real-world services. Two real ESA responses are covered by separate fixture
tests: one complete, and one truncated with MAXREC=20, where OK comes before
the table and OVERFLOW after it. A service that truncates *without*
signalling it is undetectable by any client, and is not part of this experiment.

## E3: How do the export formats differ? (local measurement, live data)

**Method.** One live result (6 arcmin, 304 rows, 12 columns) was written and
read back with astropy, 5 times per format (median times shown). Each round
trip was checked for preserved metadata.

| format | size (bytes) | write (ms) | read (ms) | units | UCDs | descriptions | parallax nulls | source_id exact |
|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| VOTable | 119 156 | 44.5 | 36.0 | 10/10 | 12/12 | 12/12 | 49/49 | yes |
| FITS | 37 440 | 36.1 | 38.9 | 10/10 | 0/12 | 12/12¹ | 49/49 | yes |
| ECSV | 55 061 | 128.8 | 40.2 | 10/10 | 12/12 | 12/12 | 49/49 | yes |
| CSV | 64 793 | 20.6 | 20.8 | 0/10 | 0/12 | 0/12 | 49/49² | yes |

¹ Astropy keeps the descriptions in YAML `COMMENT` cards, which other FITS
readers do not interpret. ² Read back by astropy as masked empty cells. Other
tools may read empty cells as zero or as strings.

**Interpretation.** FITS is the most compact format (3.2× smaller than this
TABLEDATA VOTable), but loses UCDs. VOTable is the only format that keeps
everything *and* is read natively by VO tools. CSV loses all metadata, which
is why the bundle README lists the units separately. Timings are a few tens
of milliseconds per format, negligible next to network latency (E1).

## E4: Do two services return the same answer? (live)

**Method.** The same 0.1° cone with limit 2000, run on the ESA archive
(`gaiadr3.gaia_source`) and on GAVO (`gaia.dr3lite`). Results were compared
by `source_id`.

| | ESA | GAVO |
|---|---:|---:|
| rows | 304 | 304 |
| status | complete (OK) | complete (OK) |
| wall clock | 47.3 s | 0.42 s |
| source-id SHA-256 | `4b53da34…` | `4b53da34…` (identical) |

All 304 IDs match, with none unique to either service. Null patterns are
identical in every compared column. RA, Dec, G, BP and RUWE are equal to the
last digit. Parallax and pmra differ by at most 2.2×10⁻⁷ and 1.5×10⁻⁶ mas
(yr⁻¹), because `dr3lite` stores them as float32.

**Interpretation.** For this query the two services are interchangeable, and
the identifier checksum in the provenance record detects agreement at a
glance. The 100× timing difference reflects service load and network path at
that moment. It is a single sample, not a performance ranking.

## Threats to validity

- **Small samples.** E1 has two repeats per radius, and E4 one run per
  service. Service load varies by time of day. The numbers describe one
  afternoon, not typical performance.
- **Network effects.** Every live timing includes DNS, TLS, transfer and
  queueing, and comes from one client location.
- **Synthetic ground truth** (E2) only covers the layouts we thought of.
- **One sky region.** The Pleiades field is moderately dense. Crowded fields
  (the Galactic bulge) or very sparse ones may behave differently.
- **One CPU.** E3 times are for a single machine and are only meaningful
  relative to each other.

## Reproducing

```bash
python benchmarks/run_benchmarks.py --offline          # E2 only, no network
python benchmarks/run_benchmarks.py                     # E1–E4: 13 small live queries
python benchmarks/run_benchmarks.py --only cross_service
```

Please keep live runs rare: these are shared public services.
