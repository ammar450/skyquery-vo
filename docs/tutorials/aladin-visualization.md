# Visualising results with Aladin

## Aladin Lite in the SkyQuery explorer (verified)

The web explorer embeds [Aladin Lite](https://aladin.cds.unistra.fr/AladinLite/)
v3 (npm package `aladin-lite` 3.9.5, LGPL-3.0, © CDS Strasbourg). Verified in
Chromium on 2026-12-24 with live Gaia DR3 results:

- background imagery from HiPS surveys: DSS2 colour by default, with 2MASS
  colour and Pan-STARRS DR1 colour in the survey menu;
- the search centre marker and the cone radius drawn as a circle;
- one marker per returned source, with the selected source highlighted;
- clicking a marker selects the row in the results table, and selecting a row
  centres the map on the source;
- layer toggles (sources, search area) and the coordinates of the view centre.

![Explorer with Aladin Lite](../screenshots/explorer-pleiades-results.png)

Aladin Lite needs WebGL 2. If it cannot start, the explorer says so, and the
table, plots and exports still work.

**Positions are Gaia DR3 coordinates at epoch J2016.0.** HiPS images come from
other epochs. For stars with large proper motion (for example Sirius, about
1.3″/yr), markers will be visibly offset from the images. This is expected,
not an error.

## Aladin Desktop (manual; awaiting external verification)

[Aladin Desktop](https://aladin.cds.unistra.fr/java/nph-aladin.pl?frame=downloading)
was not run in the development environment. These steps follow its
documentation:

1. Open Aladin and enter the target (for example `M45`) in the command field
   to load a background image.
2. **File → Open**, and select `results.vot` from a SkyQuery bundle (or drag
   it onto the view). Aladin finds the positions from the `ra`/`dec` UCDs
   (`pos.eq.ra;meta.main`, `pos.eq.dec;meta.main`).
3. Each source appears as a marker. Select markers to see their rows in the
   measurement panel.
4. To draw the search cone, type `draw circle(RA, Dec, Rdeg)` in the command
   field, using `target.ra_deg`, `target.dec_deg` and `search_radius.value`
   from `provenance.json`.

## Further reading

- Aladin Lite API: <https://cds-astro.github.io/aladin-lite/>
- HiPS standard: <https://www.ivoa.net/documents/HiPS/>
