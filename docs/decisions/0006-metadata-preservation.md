# 0006: How scientific metadata is preserved on export

**Context.** Results are reused in TOPCAT, Aladin, astropy and spreadsheets,
and each format keeps a different amount of metadata.

**Decision.**
- **VOTable** is the primary format. SkyQuery writes it with astropy and
  keeps units, UCDs, descriptions, null values and the int64 type. It adds a
  `COOSYS` (ICRS, epoch J2016.0 for Gaia DR3) referenced by `ra`/`dec`, and
  `INFO` elements with the query id, ADQL, service and completeness status.
  It **never** writes a `QUERY_STATUS` INFO of its own, because that element
  describes a service response, not a file.
- **FITS** keeps units (TUNITn) and nulls (TNULLn / NaN). Column metadata
  that FITS cannot represent (UCDs) is dropped, not mangled. Astropy keeps
  descriptions in YAML COMMENT cards, which other FITS readers ignore.
- **ECSV** keeps units, descriptions and UCDs for Python users.
- **CSV** keeps values only. The bundle README lists the units, and the
  browser's CSV export starts with a `# units:` comment line.

Measured on a live 304-row result
([`benchmarks/results/export_formats.json`](https://github.com/ammar450/skyquery-vo/blob/main/benchmarks/results/export_formats.json)):
VOTable kept 10/10 units, 12/12 UCDs and 12/12 descriptions. FITS kept 10/10
units and 0/12 UCDs. CSV kept no metadata. All formats kept the 49 parallax
nulls and exact `source_id` values when read back with astropy.

**Consequences.** Every bundle contains VOTable, FITS and CSV, plus the
provenance JSON, so metadata missing from one format can be found in another.
