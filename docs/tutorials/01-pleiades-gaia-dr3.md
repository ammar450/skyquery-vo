# Tutorial 1: Discovering Gaia DR3 sources around the Pleiades

> This page is generated from the executed notebook [`notebooks/01_pleiades_gaia_dr3.ipynb`](https://github.com/ammar450/skyquery-vo/blob/main/notebooks/01_pleiades_gaia_dr3.ipynb). The outputs shown are from a real run on 2026-12-24 against the live services; your numbers may differ if the services change.

**Research question.** Which Gaia DR3 sources lie within 0.3° of the centre of
the Pleiades (M45)? What do their positions, parallaxes, proper motions and
colours look like? And is the returned list complete for the query we asked?

**You will learn to**
1. resolve an object name to ICRS coordinates,
2. inspect the ADQL that SkyQuery generates,
3. run a bounded cone search on the ESA Gaia Archive through TAP,
4. read the validation report,
5. interpret magnitudes, parallaxes and proper motions, with their units,
6. export the result and its provenance.

**Prerequisites.** `pip install "skyquery-vo[notebooks]"` (or `pip install -e ".[notebooks]"` from a clone).

> **Requires network access** to the CDS Sesame resolver and the ESA Gaia Archive TAP service.
Cells that contact a service are marked **[network]**. Everything else runs
offline. The query is small (a 0.3° cone, at most 5000 rows).


```python
import astropy.units as u
import matplotlib.pyplot as plt
import numpy as np

import skyquery_vo
from skyquery_vo import SkyQuery
from skyquery_vo.exceptions import TargetResolutionError

print("skyquery-vo", skyquery_vo.__version__)
client = SkyQuery(timeout=120)
```

    skyquery-vo 0.1.0
    

## 1. Resolve the target  **[network]**

`resolve_target` asks CDS Sesame (through `astropy.coordinates.SkyCoord.from_name`)
for ICRS coordinates. Sesame is sometimes slow. If it cannot be reached we say
so and enter the coordinates by hand: SIMBAD's position for M45,
RA 03h46m24.2s, Dec +24°06′50″. These coordinates only *centre* the search.
All the data still come from Gaia.


```python
try:
    target = client.resolve_target("Pleiades")
except TargetResolutionError as exc:
    print("Name resolution unavailable:", exc)
    print("Using manually entered coordinates for the Pleiades centre instead.")
    target = client.resolve_target("03h46m24.2s +24d06m50s")
print(target)
print(target.to_dict())
```

    Pleiades (ICRS RA=56.600833 deg, Dec=+24.113889 deg)
    {'name': 'Pleiades', 'ra_deg': 56.60083333, 'dec_deg': 24.11388889, 'frame': 'icrs', 'ra_hms': '03:46:24.20', 'dec_dms': '+24:06:50.0', 'resolver': 'sesame', 'resolved_at': '2026-12-24T04:03:21.937397+00:00'}
    

## 2. Inspect the ADQL before sending it

SkyQuery builds the query from validated numbers and a curated column list.
It never uses `SELECT *`. Things to notice:

* `TOP 5001`: we asked for 5000 rows. One extra **probe row** shows whether more
  sources match than our limit allows.
* `CONTAINS(POINT, CIRCLE)` is ADQL's cone constraint. Positions are ICRS at the
  Gaia DR3 epoch **J2016.0**.
* `DISTANCE(...) AS ang_sep` gives each source's angular separation from the centre (degrees).


```python
radius = 0.3 * u.deg
query = client.build_query(target, radius, "gaia_dr3", limit=5000)
print(query.adql)
```

    SELECT TOP 5001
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
      DISTANCE(POINT('ICRS', ra, dec), POINT('ICRS', 56.60083333, 24.11388889)) AS ang_sep
    FROM gaiadr3.gaia_source
    WHERE 1 = CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', 56.60083333, 24.11388889, 0.3))
    ORDER BY ang_sep ASC
    

## 3. Run the cone search  **[network]**


```python
result = client.cone_search(target, radius, "gaia_dr3", limit=5000)
print(result.summary())
```

    Target     : Pleiades (ICRS RA=56.600833 deg, Dec=+24.113889 deg)
    Radius     : 0.3 deg (18.00 arcmin)
    Catalogue  : Gaia DR3 gaia_source (ESA Gaia Archive) [gaiadr3.gaia_source]
    Service    : https://gea.esac.esa.int/tap-server/tap
    Rows       : 2417 (limit 5000)
    Status     : complete
    Wall time  : 12.91 s (includes network transfer)
    G range    : 2.90 .. 21.92 mag (apparent)
    No parallax        : 308 rows
    No phot_bp_mean_mag: 43 rows
    No phot_rp_mean_mag: 33 rows
    

## 4. Is the result complete?

The validation report checks the service's own `QUERY_STATUS` (every one in the
VOTable), the probe row, the service's advertised hard limit, and data quality:
missing values, units, duplicate identifiers, and positions inside the cone.

**"Complete" here means complete for this query**: the cone, the row limit and
any filters we chose. It says nothing about whether Gaia itself detected every
star in the field. Bright stars (G ≲ 3) and crowded regions are known to be incomplete in Gaia.


```python
report = result.validation_report
print(report)
```

    Validation status : complete
    Completeness      : complete
    Rows returned     : 2417 (user limit 5000)
    QUERY_STATUS      : OK
    Overflow detected : no
      [info] missing_values: 308 of 2417 rows have no value for 'parallax'.
      [info] missing_values: 308 of 2417 rows have no value for 'parallax_error'.
      [info] missing_values: 308 of 2417 rows have no value for 'pmra'.
      [info] missing_values: 308 of 2417 rows have no value for 'pmdec'.
      [info] missing_values: 2 of 2417 rows have no value for 'phot_g_mean_mag'.
      [info] missing_values: 43 of 2417 rows have no value for 'phot_bp_mean_mag'.
      [info] missing_values: 33 of 2417 rows have no value for 'phot_rp_mean_mag'.
      [info] missing_values: 308 of 2417 rows have no value for 'ruwe'.
    Complete within the defined query: the service reported QUERY_STATUS=OK, no overflow was signalled and fewer rows than the user limit were returned. This says nothing about the completeness of the catalogue itself.
    


```python
t = result.table
t[:5]
```




<div><i>Table length=5</i>
<table id="table2674159453104" class="table-striped table-bordered table-condensed">
<thead><tr><th>source_id</th><th>ra</th><th>dec</th><th>parallax</th><th>parallax_error</th><th>pmra</th><th>pmdec</th><th>phot_g_mean_mag</th><th>phot_bp_mean_mag</th><th>phot_rp_mean_mag</th><th>ruwe</th><th>ang_sep</th></tr></thead>
<thead><tr><th></th><th>deg</th><th>deg</th><th>mas</th><th>mas</th><th>mas / yr</th><th>mas / yr</th><th>mag</th><th>mag</th><th>mag</th><th></th><th>deg</th></tr></thead>
<thead><tr><th>int64</th><th>float64</th><th>float64</th><th>float64</th><th>float32</th><th>float64</th><th>float64</th><th>float32</th><th>float32</th><th>float32</th><th>float32</th><th>float64</th></tr></thead>
<tr><td>65225091345088128</td><td>56.59963810201321</td><td>24.10778382493263</td><td>1.0024194299286826</td><td>0.47639441</td><td>9.238974686426307</td><td>-7.678633066848878</td><td>19.484385</td><td>19.806065</td><td>18.85868</td><td>1.014527</td><td>0.006201773707572139</td></tr>
<tr><td>65225130001307776</td><td>56.60792029955101</td><td>24.1152923724622</td><td>--</td><td>--</td><td>--</td><td>--</td><td>20.63369</td><td>20.745132</td><td>19.141138</td><td>--</td><td>0.00661899821122606</td></tr>
<tr><td>65225095641479808</td><td>56.60319572733449</td><td>24.10517294472472</td><td>0.8483908501350274</td><td>0.082478344</td><td>3.1623928051887726</td><td>-10.339946365819499</td><td>16.917551</td><td>17.698301</td><td>16.060175</td><td>0.9536473</td><td>0.008978719453251882</td></tr>
<tr><td>65225198720692736</td><td>56.59364452343143</td><td>24.122138567182372</td><td>4.983371625757249</td><td>0.02366996</td><td>10.91174795145781</td><td>-20.699801750151245</td><td>14.3319235</td><td>15.211622</td><td>13.409299</td><td>1.0587182</td><td>0.0105407482374252</td></tr>
<tr><td>65225125704831360</td><td>56.61249517598889</td><td>24.11178826886075</td><td>0.14635282474927924</td><td>0.4188</td><td>-0.9302170885170373</td><td>0.6151347979675137</td><td>19.427362</td><td>19.996386</td><td>18.84767</td><td>0.9453904</td><td>0.010849560892062897</td></tr>
</table></div>




```python
for name in ["source_id", "ra", "parallax", "pmra", "phot_g_mean_mag", "ang_sep"]:
    col = t[name]
    print(f"{name:18s} unit={str(col.unit):10s} ucd={col.meta.get('ucd', '')!s:28s} {col.description}")
print("source_id dtype:", t["source_id"].dtype, "(64-bit: Gaia ids exceed 2**53, the float precision limit)")
```

    source_id          unit=None       ucd=meta.id                      Unique source identifier (unique within a particular Data Release)
    ra                 unit=deg        ucd=pos.eq.ra;meta.main          Right ascension
    parallax           unit=mas        ucd=pos.parallax.trig            Parallax
    pmra               unit=mas / yr   ucd=pos.pm;pos.eq.ra             Proper motion in right ascension direction
    phot_g_mean_mag    unit=mag        ucd=phot.mag;em.opt              G-band mean magnitude
    ang_sep            unit=deg        ucd=pos.angDistance              Angular separation from the cone centre (ADQL DISTANCE)
    source_id dtype: int64 (64-bit: Gaia ids exceed 2**53, the float precision limit)
    

## 5. Look at the data

The figures use these conventions:

* **Sky plot.** RA increases to the left, as on the sky.
* **Colour-magnitude diagram.** BP−RP against **apparent** G magnitude, with the
  magnitude axis inverted (brighter is higher). These are *not* absolute
  magnitudes: converting needs a distance, and the parallax-based distances
  of faint sources are uncertain.
* **Parallax.** Plotted as measured, in mas, including zero and negative
  values. We do **not** compute 1/ϖ distances. That is biased for low ϖ/σϖ and
  meaningless for ϖ ≤ 0 (see Bailer-Jones 2015; Luri et al. 2018).
* **Proper motion.** μα* (`pmra`, which already includes cos δ) against μδ.


```python
g = np.ma.filled(t["phot_g_mean_mag"].astype(float), np.nan)
bp = np.ma.filled(t["phot_bp_mean_mag"].astype(float), np.nan)
rp = np.ma.filled(t["phot_rp_mean_mag"].astype(float), np.nan)
plx = np.ma.filled(t["parallax"].astype(float), np.nan)
eplx = np.ma.filled(t["parallax_error"].astype(float), np.nan)
pmra = np.ma.filled(t["pmra"].astype(float), np.nan)
pmdec = np.ma.filled(t["pmdec"].astype(float), np.nan)
colour = bp - rp

print(f"sources: {len(t)}")
print(f"with a parallax (5- or 6-parameter astrometric solution): {np.isfinite(plx).sum()}")
print(f"with BP-RP colour: {np.isfinite(colour).sum()}")
print(f"parallax <= 0: {(plx <= 0).sum()}   parallax_over_error > 10: {((plx / eplx) > 10).sum()}")
```

    sources: 2417
    with a parallax (5- or 6-parameter astrometric solution): 2109
    with BP-RP colour: 2374
    parallax <= 0: 347   parallax_over_error > 10: 412
    


```python
fig, axes = plt.subplots(2, 2, figsize=(11, 9))
ax = axes[0, 0]
ax.scatter(t["ra"], t["dec"], s=np.clip(22 - g, 0.5, 30), c="k", lw=0)
ax.set_xlabel("RA (deg, ICRS)"); ax.set_ylabel("Dec (deg, ICRS)"); ax.invert_xaxis()
ax.set_aspect(1 / np.cos(np.radians(target.dec_deg)))  # equal angular scale on both axes
ax.set_title("Positions (marker size ~ brightness)")

ax = axes[0, 1]
ax.scatter(colour, g, s=3, c="k", lw=0)
ax.invert_yaxis(); ax.set_xlabel("BP − RP (mag)"); ax.set_ylabel("G (apparent, mag)")
ax.set_title("Colour–magnitude diagram (apparent)")

ax = axes[1, 0]
ax.hist(plx[np.isfinite(plx)], bins=np.arange(-3, 12, 0.25), color="0.3")
ax.axvline(0, color="r", lw=0.8)
ax.set_xlabel("parallax ϖ (mas)"); ax.set_ylabel("sources"); ax.set_title("Parallax (as measured)")

ax = axes[1, 1]
ax.scatter(pmra, pmdec, s=3, c="k", lw=0)
ax.set_xlim(-40, 60); ax.set_ylim(-80, 30)
ax.set_xlabel("μα* (mas/yr)"); ax.set_ylabel("μδ (mas/yr)"); ax.set_title("Proper motions")
fig.suptitle(f"Gaia DR3, {radius} cone around the Pleiades ({len(t)} sources)")
fig.tight_layout()
fig.savefig("../docs/tutorials/img/pleiades-overview.png", dpi=110)
```


    
![Overview plots of the Pleiades cone](img/pleiades-overview.png)
    


### Reading the plots carefully

The proper-motion plot shows a tight clump near (μα*, μδ) ≈ (+20, −45) mas/yr,
and the parallax histogram has a peak near 7.3 mas. Both agree with published
mean values for the Pleiades (Gaia Collaboration, Babusiaux et al. 2018,
A&A 616, A10). Sources in that clump are **kinematic candidates**, not
confirmed members: field stars can have similar motions, and a real membership
analysis models the cluster and field populations together (for example
Lodieu et al. 2019). The cell below only counts sources near the published
values, to show the scale of the effect.


```python
near_pm = np.hypot(pmra - 20.0, pmdec + 45.5) < 5        # within 5 mas/yr of the published mean
near_plx = np.abs(plx - 7.36) < 3 * np.maximum(eplx, 0.1)  # parallax consistent within 3 sigma
cand = near_pm & near_plx
print(f"{cand.sum()} of {len(t)} sources are kinematically consistent with the cluster's mean motion and parallax")
print("This is a selection by simple cuts, NOT a membership determination.")
```

    85 of 2417 sources are kinematically consistent with the cluster's mean motion and parallax
    This is a selection by simple cuts, NOT a membership determination.
    

## 6. Export the result and its provenance

* **VOTable** keeps units, UCDs, descriptions, null values and the coordinate
  system. It opens in TOPCAT and Aladin.
* **provenance.json** records the exact ADQL, service, software versions,
  timing (client wall-clock time, including the network), the validation
  outcome and the data citations.


```python
from pathlib import Path
Path("outputs").mkdir(exist_ok=True)
result.export("outputs/pleiades.vot", format="votable")
result.save_provenance("outputs/pleiades_provenance.json")
print(result.provenance.citations)
```

    ["Gaia Collaboration, Vallenari, A., et al. 2023, A&A, 674, A1, 'Gaia Data Release 3. Summary of the content and survey properties', doi:10.1051/0004-6361/202243940", "Gaia Collaboration, Prusti, T., et al. 2016, A&A, 595, A1, 'The Gaia mission', doi:10.1051/0004-6361/201629272"]
    

## The same query in the web explorer

The explorer runs the same library code. Choose **Pleiades (M45)** under
*Guided examples* and press **Run query**. The screenshot below is from a real
query: a 6′ cone on the ESA archive (304 sources, *Complete within query*).
It shows the sources on DSS imagery (Aladin Lite), the selected source's
properties, the validation and provenance panels, and the results table.

![Explorer showing Gaia DR3 sources around the Pleiades](../screenshots/explorer-pleiades-results.png)

The *Plots* tab shows the same diagnostics as above, with the CMD magnitude
axis inverted:

![Explorer plots tab](../screenshots/explorer-pleiades-plots.png)

## Limitations

* The cone is a *geometric* selection around a chosen centre. The Pleiades
  extend well beyond 0.3° (tidal radius ≈ 6°), so this is not a census of the cluster.
* Gaia DR3 is incomplete for very bright stars, near the faint limit
  (G ≈ 20.7) and in crowded fields. A `complete` status cannot detect this.
* Bright Pleiades stars saturate and may have degraded astrometry. Check `ruwe`
  (values ≳ 1.4 suggest a poor single-star fit) before trusting a parallax.
* The data come from a live service and may change; re-running records a new query id.

## Further reading

* Gaia DR3 documentation: <https://gea.esac.esa.int/archive/documentation/GDR3/>
* Luri et al. (2018), *Gaia DR2: using parallaxes*, A&A 616, A9.
* PyVO TAP documentation: <https://pyvo.readthedocs.io/en/latest/dal/index.html#table-access-protocol>
* IVOA ADQL 2.0: <https://www.ivoa.net/documents/ADQL/>
