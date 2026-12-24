# Tutorial 2: Detecting incomplete Virtual Observatory query results

> This page is generated from the executed notebook [`notebooks/02_detecting_incomplete_results.ipynb`](https://github.com/ammar450/skyquery-vo/blob/main/notebooks/02_detecting_incomplete_results.ipynb). The outputs shown are from a real run on 2026-12-24 against the live services; your numbers may differ if the services change.

**Research question.** A TAP query returns HTTP 200 and *N* rows. How do we know
those are **all** the rows that match the query?

**Answer.** We can't tell from the row count alone. This tutorial shows why,
using:

* **Part A**: two SYNTHETIC VOTables with identical rows, differing only in one status element (offline);
* **Part B**: a REAL response recorded from the ESA Gaia Archive with `MAXREC=20` (offline, stored fixture);
* **Part C**: small live queries showing a user limit and a server limit  **[network]**;
* **Part D**: how to refine a query that came back incomplete  **[network]**.

Parts A and B run offline. Synthetic data are labelled as such and are not
astronomical measurements.


```python
import io
import warnings
from pathlib import Path

import astropy.units as u
from astropy.io.votable import parse
from pyvo.dal import DALOverflowWarning, TAPResults

from skyquery_vo import SkyQuery, get_catalogue
from skyquery_vo.queries import build_cone_query
from skyquery_vo.validation import extract_query_status, validate_result

FIXTURES = Path("../tests/fixtures")
spec = get_catalogue("gaia_dr3")
```

## Background: how a TAP service says "there is more"

A TAP service returns a VOTable. Inside it, an `INFO` element named
`QUERY_STATUS` reports how the query went (DALI 1.1, TAP 1.1):

| value | meaning |
|---|---|
| `OK` | the query ran; the table holds the full result |
| `OVERFLOW` | the query ran, but the output was cut at a row limit (`MAXREC` or a server limit) |
| `ERROR` | the query failed |

A service may put the INFO before the table, after it, or both. The ESA
archive writes `OK` before the table and adds `OVERFLOW` after it when
truncating, so code that stops at the first INFO sees "OK".

## Part A: same rows, different completeness (SYNTHETIC)


```python
def load(name):
    vot = parse(str(FIXTURES / name))
    return vot, vot.get_first_table().to_table(use_names_over_ids=True)

vot_ok, t_ok = load("synthetic_complete_5rows.vot")
vot_of, t_of = load("synthetic_overflow_5rows.vot")
print("rows:", len(t_ok), len(t_of))
print("identical source_ids:", (t_ok["source_id"] == t_of["source_id"]).all())
```

    rows: 5 5
    identical source_ids: True
    


```python
print((FIXTURES / "synthetic_overflow_5rows.vot").read_text().split("</TABLE>")[1])
```

    
     <INFO name="QUERY_STATUS" value="OVERFLOW"/>
    </RESOURCE>
    </VOTABLE>
    
    


```python
q = build_cone_query(spec, 56.75, 24.1167, 0.1, limit=100)
for label, vot, table in [("complete file", vot_ok, t_ok), ("overflow file", vot_of, t_of)]:
    _, rep = validate_result(table, query=q, spec=spec, votable=vot)
    print(f"{label:14s} rows={len(table)}  naive rule ('fewer than 100 rows'): complete  ->  SkyQuery: {rep.status.value}")
```

    complete file  rows=5  naive rule ('fewer than 100 rows'): complete  ->  SkyQuery: complete
    overflow file  rows=5  naive rule ('fewer than 100 rows'): complete  ->  SkyQuery: truncated
    

A naive "fewer rows than my limit, so it's complete" rule calls both files
complete. One of them is not. This is the automated regression test
`TestRowCountRegression` in `tests/unit/test_validation.py`.

### What does PyVO report for the same files?

PyVO's `TAPResults.query_status` holds the *last* `QUERY_STATUS`, so here it
reports OVERFLOW correctly. Its `DALOverflowWarning` is subtler.
`TAPQuery.execute()` calls `check_overflow_warning(maxrec)`, and in PyVO 1.10
this warns only when the row count **differs** from the client's MAXREC. The
common case, where a server stops at exactly the MAXREC you asked for,
produces **no warning**.


```python
def pyvo_view(vot, maxrec):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        res = TAPResults(vot, url="synthetic://")
        res.check_overflow_warning(maxrec)
    warned = any(issubclass(w.category, DALOverflowWarning) for w in caught)
    return res.query_status, warned

print("overflow file, client MAXREC=5 (rows == MAXREC):", pyvo_view(vot_of, 5))
print("overflow file, no client MAXREC (server limit) :", pyvo_view(vot_of, None))
```

    overflow file, client MAXREC=5 (rows == MAXREC): ('OVERFLOW', False)
    overflow file, no client MAXREC (server limit) : ('OVERFLOW', True)
    

**Lesson.** Read the status element; a missing warning proves nothing.
SkyQuery records the warning when there is one, but bases its decision on
every `QUERY_STATUS` in the document.

## Part B: a real truncated response from the ESA Gaia Archive

`esa_pleiades_r0.05_maxrec20.vot` was recorded on 2026-12-24 from
`https://gea.esac.esa.int/tap-server/tap`: a 0.05° Pleiades cone that matches
87 sources, sent with `MAXREC=20` and no `TOP`.


```python
vot = parse(str(FIXTURES / "esa_pleiades_r0.05_maxrec20.vot"))
table = vot.get_first_table().to_table(use_names_over_ids=True)
print("rows returned:", len(table))
for info in extract_query_status(vot):
    print(f"QUERY_STATUS={info.value:9s} found in: {info.location}")
```

    rows returned: 20
    QUERY_STATUS=OK        found in: RESOURCE[0](results)
    QUERY_STATUS=OVERFLOW  found in: RESOURCE[0](results)
    


```python
q20 = build_cone_query(spec, 56.75, 24.1167, 0.05, limit=1000)  # what a user with a 1000-row limit would expect
_, rep = validate_result(table, query=q20, spec=spec, votable=vot)
print(rep)
```

    Validation status : truncated
    Completeness      : truncated
    Rows returned     : 20 (user limit 1000)
    QUERY_STATUS      : OVERFLOW
    Overflow detected : yes (QUERY_STATUS=OVERFLOW in RESOURCE[0](results))
      [info] missing_values: 1 of 20 rows have no value for 'parallax'.
      [info] missing_values: 1 of 20 rows have no value for 'parallax_error'.
      [info] missing_values: 1 of 20 rows have no value for 'pmra'.
      [info] missing_values: 1 of 20 rows have no value for 'pmdec'.
      [info] missing_values: 1 of 20 rows have no value for 'ruwe'.
      [warning] server_truncation: The service signalled OVERFLOW after 20 rows, below the user limit of 1000. Matching sources are missing from this result.
    Truncated by the service: an OVERFLOW was signalled before the user's row limit was reached, so matching sources are missing. Reduce the radius, add selection criteria, or use an asynchronous query with a larger MAXREC.
    

## Part C: a user limit and a server limit, live  **[network]**

**User limit.** We ask for at most 20 rows. SkyQuery sends `TOP 21`. If 21 rows
come back, more sources match and the status is `user_limited`. That is
expected, but you should know it happened.


```python
client = SkyQuery(timeout=120)
res = client.cone_search((56.75, 24.1167), 0.05 * u.deg, "gaia_dr3", limit=20)
print(res.summary())
print(res.validation_report.description)
```

    Target     : coordinates (ICRS RA=56.750000 deg, Dec=+24.116700 deg)
    Radius     : 0.05 deg (3.00 arcmin)
    Catalogue  : Gaia DR3 gaia_source (ESA Gaia Archive) [gaiadr3.gaia_source]
    Service    : https://gea.esac.esa.int/tap-server/tap
    Rows       : 20 (limit 20)
    Status     : user_limited
    Wall time  : 4.30 s (includes network transfer)
    G range    : 13.91 .. 20.97 mag (apparent)
    No parallax        : 1 rows
    No phot_bp_mean_mag: 0 rows
    No phot_rp_mean_mag: 0 rows
    Limited by the user's row limit: more sources match the cone than were requested. The returned rows are the nearest to the centre when ordered by distance. Increase the limit or reduce the radius for a complete selection.
    

**Server limit through plain PyVO.** The same cone with `MAXREC=20` and no
`TOP`, so it is the *service* that cuts the result. This is what a typical
script does. Look at what PyVO itself gives you.


```python
import pyvo
svc = pyvo.dal.TAPService(spec.service_url)
adql = ("SELECT source_id, ra, dec FROM gaiadr3.gaia_source "
        "WHERE 1 = CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', 56.75, 24.1167, 0.05))")
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    r = svc.run_sync(adql, maxrec=20)
print("rows:", len(r), " query_status:", r.query_status,
      " DALOverflowWarning raised:", any(issubclass(w.category, DALOverflowWarning) for w in caught))
```

    rows: 20  query_status: OVERFLOW  DALOverflowWarning raised: False
    

## Part D: refining an incomplete query  **[network]**

If a result is `truncated` or `user_limited`, you can:

1. **Raise the limit**, within reason (`limit=`; the ESA and GAVO hard limits are reported in the provenance record);
2. **Narrow the selection**: a smaller radius, or a magnitude cut (`mag_limit=`);
3. **Split the region** into smaller cones, or use an async job for large requests (`mode="async"`).

Here, raising the limit to 200 gives a complete result:


```python
res = client.cone_search((56.75, 24.1167), 0.05 * u.deg, "gaia_dr3", limit=200)
print(res.summary())
```

    Transient failure from https://gea.esac.esa.int/tap-server/tap (Service error (HTTP 503): 503 Server Error: 503 for url: https://gea.esac.esa.int/tap-server/tap/sync); retry 1/2 in 1.5s
    

    Target     : coordinates (ICRS RA=56.750000 deg, Dec=+24.116700 deg)
    Radius     : 0.05 deg (3.00 arcmin)
    Catalogue  : Gaia DR3 gaia_source (ESA Gaia Archive) [gaiadr3.gaia_source]
    Service    : https://gea.esac.esa.int/tap-server/tap
    Rows       : 87 (limit 200)
    Status     : complete
    Wall time  : 38.40 s (includes network transfer)
    G range    : 11.94 .. 21.09 mag (apparent)
    No parallax        : 11 rows
    No phot_bp_mean_mag: 1 rows
    No phot_rp_mean_mag: 0 rows
    

## Summary

| evidence | can show truncation? |
|---|---|
| HTTP 200 | no |
| row count < limit | no (Part A) |
| PyVO `DALOverflowWarning` | only when rows ≠ client MAXREC |
| every `QUERY_STATUS` INFO in the document | yes, if the service reports it |
| probe row (`TOP N+1`) | yes, for your own limit |

A service that truncates **without** saying so cannot be detected from the
response. SkyQuery then reports `unknown` when there is no status at all, or
when the row count reaches the service's advertised hard limit.

## Further reading

* IVOA DALI 1.1, section 4.4 (`QUERY_STATUS`): <https://www.ivoa.net/documents/DALI/>
* IVOA TAP 1.1, section 2.7.4 (overflow): <https://www.ivoa.net/documents/TAP/>
* PyVO source, `pyvo/dal/tap.py` (`TAPResults.check_overflow_warning`).
