/** SYNTHETIC API responses for component tests (not astronomical data). */
import type { ConeSearchResponse, SourceRow, ValidationStatus } from '../types'

export function makeRows(n: number): SourceRow[] {
  return Array.from({ length: n }, (_, i) => ({
    // above 2**53: must survive as a string
    source_id: (65225812899613312n + BigInt(i) * 1024n).toString(),
    ra: 56.75 + i * 1e-3,
    dec: 24.1167 - i * 1e-3,
    parallax: i === 0 ? null : 7 + i * 0.01,
    parallax_error: 0.1,
    pmra: 19.9,
    pmdec: -45.4,
    phot_g_mean_mag: 10 + i * 0.1,
    phot_bp_mean_mag: i === 1 ? null : 10.5 + i * 0.1,
    phot_rp_mean_mag: 9.6 + i * 0.1,
    ruwe: 1.0,
    ang_sep: i * 1e-3,
  }))
}

export function makeResponse(status: ValidationStatus = 'complete', n = 5): ConeSearchResponse {
  const rows = makeRows(n)
  const unit: Record<string, string | null> = {
    source_id: null, ra: 'deg', dec: 'deg', parallax: 'mas', parallax_error: 'mas', pmra: 'mas / yr',
    pmdec: 'mas / yr', phot_g_mean_mag: 'mag', phot_bp_mean_mag: 'mag', phot_rp_mean_mag: 'mag', ruwe: null, ang_sep: 'deg',
  }
  return {
    query_id: '0f8fad5b-d9cb-469f-a165-70867728950e',
    target: { name: 'Pleiades', ra_deg: 56.75, dec_deg: 24.1167, frame: 'icrs', ra_hms: '03:47:00.00', dec_dms: '+24:07:00.1', resolver: 'sesame', resolved_at: '2026-01-01T00:00:00Z' },
    catalogue: {
      id: 'gaia_dr3', title: 'Gaia DR3 gaia_source (ESA Gaia Archive)', data_release: 'Gaia DR3',
      service_url: 'https://gea.esac.esa.int/tap-server/tap', table: 'gaiadr3.gaia_source', provider: 'ESA',
      epoch: 'J2016.0', citation: 'Gaia Collaboration 2023', acknowledgement: 'ack', reference_url: 'https://example.org',
      notes: 'notes', schema_verified: true, default_limit: 2000, max_limit: 50000, columns: [],
    },
    adql: 'SELECT TOP 101\n  source_id\nFROM gaiadr3.gaia_source',
    columns: Object.keys(makeRows(1)[0]).map((name) => ({ name, unit: unit[name], ucd: null, description: null, datatype: name === 'source_id' ? 'string' : 'float' })),
    rows,
    validation: {
      status, completeness: status, description: `SYNTHETIC description for ${status}`, is_complete_within_query: status === 'complete',
      row_count: n, user_limit: 100, probe_row_returned: status === 'user_limited', query_status: status === 'truncated' ? 'OVERFLOW' : 'OK',
      query_status_infos: [], overflow_detected: status === 'truncated', overflow_evidence: [], maxrec_requested: 101,
      service_hardlimit: null, missing_values: { parallax: 1, phot_bp_mean_mag: 1 },
      issues: status === 'truncated' ? [{ code: 'server_truncation', severity: 'warning', message: 'Matching sources are missing', column: null, count: null }] : [],
      error: null, checked_at: '2026-01-01T00:00:00Z',
    },
    provenance: {
      query_id: '0f8fad5b-d9cb-469f-a165-70867728950e', timestamp_utc: '2026-01-01T00:00:00+00:00', adql: 'SELECT',
      service: { url: 'https://gea.esac.esa.int/tap-server/tap', protocol: 'IVOA TAP 1.1 (via PyVO)', query_language: 'ADQL-2.0', limits: null },
      catalogue: { title: 'Gaia DR3', data_release: 'Gaia DR3', table: 'gaiadr3.gaia_source' },
      execution: { wall_clock_seconds: 1.23, mode: 'sync' },
      result: { row_count: n, user_limit: 100, identifier_sha256: null },
      software: { 'skyquery-vo': '0.1.0', pyvo: '1.10.0', astropy: '8.0.3' },
      citations: ['Gaia Collaboration 2023'], acknowledgement: 'ack', notes: [],
      search_radius: { value: 0.1, unit: 'deg', arcmin: 6 },
    },
  }
}
