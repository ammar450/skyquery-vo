# Using SkyQuery results in TOPCAT

[TOPCAT](https://www.star.bris.ac.uk/~mbt/topcat/) is a desktop tool for
exploring tables, widely used in astronomy. SkyQuery exports are meant to load
into it with their metadata intact.

## Verification status

| What | Status |
|---|---|
| VOTable export validated by **`votlint`** (STILTS 3.5-6) | **Verified** 2026-12-24: no problems reported |
| VOTable, FITS and CSV read by **STIL 4.3-6**, TOPCAT's table I/O library, through STILTS | **Verified** 2026-12-24 (details below) |
| Loading the files in the **TOPCAT graphical application** | **Awaiting external verification**: the GUI was not run in the development environment |

TOPCAT reads tables through STIL, so a file that STIL reads correctly should
load the same way in TOPCAT. That has not been confirmed by opening TOPCAT,
and the GUI steps below have not been checked by the SkyQuery author. If you
try them, please report the result in an issue.

### What was checked with STILTS

On a live bundle (Gaia DR3, 3′ cone in the Hyades region, 75 rows), repeatable
with `scripts/verify_with_stilts.sh BUNDLE_DIR stilts.jar`:

| Property | VOTable | FITS | CSV |
|---|---|---|---|
| Column types (`source_id` as 64-bit `Long`) | yes | yes | yes (inferred) |
| Units (deg, mas, mas.yr**-1, mag) | yes | yes | no |
| UCDs (`pos.eq.ra;meta.main`, `pos.parallax.trig`…) | yes | no | no |
| Descriptions | yes | no¹ | no |
| COOSYS system and epoch on ra/dec (ICRS, J2016.0) | yes | no | no |
| Nulls (10 missing parallaxes read as null) | yes | yes | yes |
| First identifiers identical across formats | yes | yes | yes |
| Query id, service, validation status, citation shown as table parameters | yes | query id only | no |

¹ Astropy stores descriptions in FITS `COMMENT` cards, which STIL shows as
plain header comments, not as column descriptions.

## Loading a result (manual steps)

1. Download a bundle from the web explorer (*Export → Reproducibility bundle*),
   or create one in Python with `result.save_bundle("bundle.zip")`, then unzip it.
2. Start TOPCAT and choose **File → Load Table**, then select `results.vot`.
   (Drag and drop onto the TOPCAT window also works.)
3. **Views → Column Info** should list units, UCDs and descriptions for every
   column. **Views → Table Parameters** should show `skyquery_query_id`,
   `skyquery_service`, `skyquery_validation_status` and `citation`.
4. **Graphics → Plane Plot**: plot `phot_bp_mean_mag - phot_rp_mean_mag`
   against `phot_g_mean_mag` and tick *Flip* on the Y axis for a
   colour-magnitude diagram.
5. **Graphics → Sky Plot** uses `ra`/`dec`, which TOPCAT finds from their UCDs.

Prefer `results.vot`. `results.fits` keeps units and nulls but not UCDs or
descriptions. `results.csv` keeps values only.

## Comparing with TOPCAT's own TAP client

TOPCAT can query the same services directly (**VO → Table Access Protocol
(TAP) Query**). To check a SkyQuery result:

1. Enter the service URL from `provenance.json` (`service.url`), for example
   `https://gea.esac.esa.int/tap-server/tap`.
2. Paste the contents of `query.adql`.
3. Set *Max Rows* to the `maxrec` value in `provenance.json → query_parameters`.

The row count and `source_id` values should match. You can compare them
directly with **Joins → Pair Match** on `source_id` (match type *Exact Value*).

## SAMP (not implemented)

TOPCAT, Aladin and DS9 can exchange tables over
[SAMP](https://www.ivoa.net/documents/SAMP/). SkyQuery does not implement
SAMP in v0.1. Sending from the browser needs a hub with the Web Profile, and
no hub was available to test against. Exchange works through the exported
files instead. SAMP is listed on the [roadmap](https://github.com/ammar450/skyquery-vo/blob/main/ROADMAP.md).
