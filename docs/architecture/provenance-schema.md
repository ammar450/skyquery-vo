# Provenance record schema (version 1.0)

Each query yields one JSON record (`provenance.json`). Fields are added
compatibly. Any incompatible change increases `schema_version`.

| Field | Type | Content |
|---|---|---|
| `schema_version` | string | `"1.0"` |
| `query_id` | string (UUID4) | Unique id of this execution |
| `timestamp_utc` | ISO-8601 | When execution started |
| `target` | object | `name` (or null for coordinates), `ra_deg`, `dec_deg`, `frame` (`icrs`), `ra_hms`, `dec_dms`, `resolver` (`sesame`, `user`), `resolved_at` |
| `search_radius` | object | `value`, `unit` (`deg`), `arcmin` |
| `catalogue` | object | `id`, `title`, `data_release`, `table`, `provider`, `epoch`, `reference_url`, `columns[]` (`name`, `unit`, `ucd`, `description` as returned by the service) |
| `service` | object | `url`, `protocol`, `query_language`, `limits` (VOSI `maxrec_default`, `hardlimit`, languages, upload methods; or null if unavailable) |
| `adql` | string | The exact query text sent |
| `query_parameters` | object | `ra_deg`, `dec_deg`, `radius_deg`, `limit`, `probe_limit` (limit+1), `columns[]`, `order_by_distance`, `mag_limit`, `maxrec` |
| `execution` | object | `mode` (`sync`/`async`), `started_utc`, `wall_clock_seconds`, `request_seconds`, `timing_note`, and for async jobs the job URL and final phase |
| `result` | object | `row_count`, `user_limit`, `identifier_column`, `identifier_sha256` (SHA-256 of the sorted ids, one per line) |
| `validation` | object | The validation report (see below) |
| `software` | object | Versions of skyquery-vo, Python, PyVO, Astropy, NumPy, Requests; OS name |
| `citations` | string[] | References that must be cited when the data are used |
| `acknowledgement` | string | Required acknowledgement text from the data provider |
| `notes` | string[] | Caveats (service drift, meaning of completeness) |

## Validation report fields

`status`, `completeness`, `description`, `is_complete_within_query`,
`row_count`, `user_limit`, `probe_row_returned`, `query_status`,
`query_status_infos[]` (every QUERY_STATUS INFO found, with its location),
`overflow_detected`, `overflow_evidence[]`, `maxrec_requested`,
`service_hardlimit`, `missing_values{column: count}`, `issues[]` (`code`,
`severity`, `message`, `column`, `count`), `error`, `checked_at`.

## Identifier checksum

```python
ids = sorted(str(i) for i in source_ids if not masked)   # sorted as *strings*
hashlib.sha256("\n".join(ids).encode()).hexdigest()
```

Row order does not matter. The checksum is for comparing result *membership*
across re-runs and services. It does not check column values.
