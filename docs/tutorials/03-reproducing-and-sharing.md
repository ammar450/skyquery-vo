# Tutorial 3: Reproducing and sharing astronomical catalogue queries

> This page is generated from the executed notebook [`notebooks/03_reproducing_and_sharing.ipynb`](https://github.com/ammar450/skyquery-vo/blob/main/notebooks/03_reproducing_and_sharing.ipynb). The outputs shown are from a real run on 2026-12-24 against the live services; your numbers may differ if the services change.

**Research question.** A colleague should be able to see exactly what we
queried, load the same table in their own tools, and re-run the query months
later. What do we give them, and what can still change?

**Contents**
1. Run a small query and save a reproducibility bundle  **[network]**
2. Inspect the bundle: checksums, provenance, citations (offline)
3. Compare the metadata kept by VOTable, FITS and CSV (offline)
4. Re-run the query from the bundle with `reproduce.py`  **[network]**
5. Load the files into TOPCAT or Aladin (manual)

> **Requires network access** to the CDS Sesame resolver and the ESA Gaia Archive TAP service.


```python
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import astropy.units as u
from astropy.io.votable import parse
from astropy.table import Table

from skyquery_vo import SkyQuery

out = Path("outputs"); out.mkdir(exist_ok=True)
client = SkyQuery(timeout=120)
```

## 1. Query and bundle  **[network]**

We use coordinates rather than a name, so the bundle does not depend on the
name resolver. The query: a 3′ cone in the Hyades cluster region, which is
nearby and spread over a wide area.


```python
res = client.cone_search("04h26m54s +15d52m", 3 * u.arcmin, "gaia_dr3", limit=1000)
print(res.summary())
bundle = res.save_bundle(out / "hyades_bundle.zip")
print(bundle, bundle.stat().st_size, "bytes")
```

    Target     : coordinates (ICRS RA=66.725000 deg, Dec=+15.866667 deg)
    Radius     : 0.05 deg (3.00 arcmin)
    Catalogue  : Gaia DR3 gaia_source (ESA Gaia Archive) [gaiadr3.gaia_source]
    Service    : https://gea.esac.esa.int/tap-server/tap
    Rows       : 75 (limit 1000)
    Status     : complete
    Wall time  : 13.67 s (includes network transfer)
    G range    : 13.65 .. 21.09 mag (apparent)
    No parallax        : 10 rows
    No phot_bp_mean_mag: 0 rows
    No phot_rp_mean_mag: 0 rows
    

    outputs\hyades_bundle.zip 30016 bytes
    

## 2. What is in the bundle?


```python
target_dir = out / "hyades_bundle"
with zipfile.ZipFile(bundle) as z:
    z.extractall(target_dir)
    for i in z.infolist():
        print(f"{i.filename:24s} {i.file_size:>9,d} bytes")
```

    results.vot                 32,710 bytes
    results.fits                17,280 bytes
    results.csv                 16,453 bytes
    query.adql                     374 bytes
    provenance.json              8,091 bytes
    validation_report.json       1,897 bytes
    reproduce.py                 1,778 bytes
    README.txt                   3,004 bytes
    SHA256SUMS                     639 bytes
    

`SHA256SUMS` lets a recipient check that no file was changed or damaged
(`sha256sum -c SHA256SUMS` on Linux and macOS). The same check in Python:


```python
for line in (target_dir / "SHA256SUMS").read_text().splitlines():
    digest, name = line.split(maxsplit=1)
    actual = hashlib.sha256((target_dir / name).read_bytes()).hexdigest()
    print(f"{name:24s} {'OK' if actual == digest else 'MISMATCH'}")
```

    results.vot              OK
    results.fits             OK
    results.csv              OK
    query.adql               OK
    provenance.json          OK
    validation_report.json   OK
    reproduce.py             OK
    README.txt               OK
    


```python
prov = json.loads((target_dir / "provenance.json").read_text())
print("query id   :", prov["query_id"])
print("timestamp  :", prov["timestamp_utc"])
print("service    :", prov["service"]["url"], "| limits:", prov["service"]["limits"] and prov["service"]["limits"]["hardlimit"])
print("status     :", prov["validation"]["status"])
print("rows       :", prov["result"]["row_count"], "| id checksum:", prov["result"]["identifier_sha256"][:16], "...")
print("software   :", prov["software"])
print("timing     :", prov["execution"]["wall_clock_seconds"], "s -", prov["execution"]["timing_note"])
print()
print((target_dir / "query.adql").read_text())
```

    query id   : 935edb2b-44e9-4d92-bb70-e7cda01e63cb
    timestamp  : 2026-12-24T03:58:24.147003+00:00
    service    : https://gea.esac.esa.int/tap-server/tap | limits: 50000
    status     : complete
    rows       : 75 | id checksum: e9ddeb84f4a24753 ...
    software   : {'skyquery-vo': '0.1.0', 'python': '3.12.6', 'pyvo': '1.10.0', 'astropy': '8.0.3', 'numpy': '2.5.5', 'requests': '2.34.2', 'platform': 'Windows 11 (AMD64)'}
    timing     : 13.6664 s - Wall-clock time measured by the client; includes network latency and transfer, not only server execution.
    
    SELECT TOP 1001
      source_id,
      ra,
      dec,
      parallax,
      parallax_error,
      pmra,
      pmdec,
      phot_g_mean_mag,
      phot_bp_mean_mag,
      phot_rp_mean_mag,
      ruwe,
      DISTANCE(POINT('ICRS', ra, dec), POINT('ICRS', 66.725, 15.8666666667)) AS ang_sep
    FROM gaiadr3.gaia_source
    WHERE 1 = CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', 66.725, 15.8666666667, 0.05))
    ORDER BY ang_sep ASC
    
    

### Citations

Using Gaia data in a publication requires citing the mission and data-release
papers and including the DPAC acknowledgement. The bundle carries both:


```python
for c in prov["citations"]:
    print("-", c)
print()
print(prov["acknowledgement"])
```

    - Gaia Collaboration, Vallenari, A., et al. 2023, A&A, 674, A1, 'Gaia Data Release 3. Summary of the content and survey properties', doi:10.1051/0004-6361/202243940
    - Gaia Collaboration, Prusti, T., et al. 2016, A&A, 595, A1, 'The Gaia mission', doi:10.1051/0004-6361/201629272
    
    This work has made use of data from the European Space Agency (ESA) mission Gaia (https://www.cosmos.esa.int/gaia), processed by the Gaia Data Processing and Analysis Consortium (DPAC, https://www.cosmos.esa.int/web/gaia/dpac/consortium). Funding for the DPAC has been provided by national institutions, in particular the institutions participating in the Gaia Multilateral Agreement. Data served by the ESA Gaia Archive.
    

## 3. Which metadata survive which format?


```python
vt = parse(str(target_dir / "results.vot"))
vtab = vt.get_first_table()
print("COOSYS:", [(c.system, c.epoch) for c in vt.resources[0].coordinate_systems])
print("INFO   :", [(i.name, (i.value or "")[:50]) for i in vt.resources[0].infos])
t_vot = vtab.to_table(use_names_over_ids=True)
t_fits = Table.read(target_dir / "results.fits")
t_csv = Table.read(target_dir / "results.csv", format="ascii.csv")

print(f"{'column':18s} {'VOTable unit':12s} {'FITS unit':10s} {'CSV unit':8s} VOTable UCD")
for c in ["source_id", "ra", "parallax", "pmra", "phot_g_mean_mag", "ang_sep"]:
    print(f"{c:18s} {str(t_vot[c].unit):12s} {str(t_fits[c].unit):10s} {str(t_csv[c].unit):8s} {t_vot[c].meta.get('ucd')}")
print("masked parallaxes  VOTable/FITS/CSV:",
      int(t_vot['parallax'].mask.sum()), int(t_fits['parallax'].mask.sum() if hasattr(t_fits['parallax'], 'mask') else 0),
      int(getattr(t_csv['parallax'], 'mask', [False]).sum()))
print("source_id exact in all three:",
      (t_vot["source_id"] == t_fits["source_id"]).all() and (t_vot["source_id"] == t_csv["source_id"]).all())
```

    COOSYS: [('ICRS', 'J2016.0')]
    INFO   : [('skyquery_query_id', '935edb2b-44e9-4d92-bb70-e7cda01e63cb'), ('skyquery_service', 'https://gea.esac.esa.int/tap-server/tap'), ('skyquery_validation_status', 'complete'), ('citation', 'Gaia Collaboration, Vallenari, A., et al. 2023, A&')]
    column             VOTable unit FITS unit  CSV unit VOTable UCD
    source_id          None         None       None     meta.id
    ra                 deg          deg        None     pos.eq.ra;meta.main
    parallax           mas          mas        None     pos.parallax.trig
    pmra               mas / yr     mas / yr   None     pos.pm;pos.eq.ra
    phot_g_mean_mag    mag          mag        None     phot.mag;em.opt
    ang_sep            deg          deg        None     pos.angDistance
    masked parallaxes  VOTable/FITS/CSV: 10 10 10
    source_id exact in all three: True
    

**Interpretation.** Use the VOTable (or FITS) for analysis. The CSV is there
for spreadsheets: it carries no units or metadata (the bundle README lists the
units), and empty cells are missing values, not zero.

## 4. Re-run the query  **[network]**

`reproduce.py` re-runs the recorded query with the same coordinates, radius,
limit and catalogue. It then compares the new row count, the source-ID
checksum and the status with the recording. A difference does not mean the
original was wrong: the service, the catalogue or its indexing may have changed.


```python
proc = subprocess.run([sys.executable, "reproduce.py"], cwd=target_dir, capture_output=True, text=True, timeout=600)
print(proc.stdout[-1500:])
print("exit code:", proc.returncode, proc.stderr[-500:])
```

    Target     : coordinates (ICRS RA=66.725000 deg, Dec=+15.866667 deg)
    Radius     : 0.05 deg (3.00 arcmin)
    Catalogue  : Gaia DR3 gaia_source (ESA Gaia Archive) [gaiadr3.gaia_source]
    Service    : https://gea.esac.esa.int/tap-server/tap
    Rows       : 75 (limit 1000)
    Status     : complete
    Wall time  : 31.22 s (includes network transfer)
    G range    : 13.65 .. 21.09 mag (apparent)
    No parallax        : 10 rows
    No phot_bp_mean_mag: 0 rows
    No phot_rp_mean_mag: 0 rows
    
    Row count     : 75 (recorded 75) -> same
    Source IDs    : identical
    Status        : complete (recorded complete)
    Wrote reproduced.vot
    
    exit code: 0 
    

## 5. Loading the files elsewhere (manual)

* **TOPCAT**: *File → Load Table*, choose `results.vot`. Units, UCDs and
  descriptions show in *Views → Column Info*. See
  [the TOPCAT guide](topcat-interoperability.md)
  (marked *awaiting external verification*: TOPCAT was not available in the development environment).
* **Aladin Desktop**: drag `results.vot` onto the view. See
  [the Aladin guide](aladin-visualization.md).

## Limits of reproducibility across remote services

* Remote services can change their software, limits or table contents. The
  bundle records *what was returned* and *how it was asked for*, so a
  difference can be detected and explained. It cannot make the service stay the same.
* Gaia DR3 is a fixed release, so a re-run of the same query normally returns
  the same sources. A later data release (DR4) is a different table and a different query.
* Timings depend on the network and on server load, so they are not reproducible.

## Further reading

* IVOA Provenance Data Model (background on provenance concepts): <https://www.ivoa.net/documents/ProvenanceDM/>
* Gaia citation guidelines: <https://www.cosmos.esa.int/web/gaia-users/credits>
