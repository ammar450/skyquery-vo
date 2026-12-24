# 0002: Astropy `Table` is the scientific data model

**Context.** Results could be held as pandas DataFrames, NumPy record arrays,
plain dicts or astropy Tables.

**Decision.** `QueryResult.table` is an `astropy.table.Table`, either masked
or with masked columns, as produced by the VOTable parser. Conversion to
JSON-friendly records happens only at the API boundary (`to_records()`).

**Why.**
- Units (`Column.unit`), UCDs and descriptions (`Column.meta`,
  `Column.description`) and null masks survive from the service response to
  VOTable and FITS export without extra bookkeeping.
- Astropy's VOTable, FITS and ECSV writers are the reference implementations.
- `int64` `source_id` values keep full precision. pandas would also do this,
  but a cast to float silently loses digits for Gaia IDs above 2⁵³.

**Consequences.** pandas users call `result.table.to_pandas()`, which turns
masks into NaN or pandas nullable types. The API sends `source_id` as strings
so that JavaScript cannot round them.
