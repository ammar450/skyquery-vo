# Roadmap

Plans, not promises. Items move when they are implemented **and** verified.

## Near term (0.2)

- Publish the documentation site (MkDocs configuration is in place).
- SAMP: send VOTables from the CLI and notebooks to a running TOPCAT or Aladin
  (`astropy.samp`); evaluate the Web Profile for the browser.
- Confirm TOPCAT GUI and Aladin Desktop loading (currently checked through STILTS only).
- Optional `COUNT(*)` pre-check for queries likely to hit a limit.

## Medium term

- More curated catalogues through GAVO and other TAP services (for example
  2MASS, Pan-STARRS DR1), with verified schemas.
- Cross-matching through TAP table upload, with the same completeness reporting.
- DataLink: follow links to per-source data products where a service offers them.
- Persistent result store and job queue for multi-user deployments.

## Not planned

- A public endpoint that accepts arbitrary ADQL.
- Cluster-membership determination (better served by dedicated methods and tools).
