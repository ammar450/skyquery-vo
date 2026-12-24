/** Types mirroring the SkyQuery VO API (api/schemas.py). */

export type ValidationStatus =
  | 'complete'
  | 'truncated'
  | 'user_limited'
  | 'empty'
  | 'validation_warning'
  | 'unknown'
  | 'failed'

export interface ValidationIssue {
  code: string
  severity: 'info' | 'warning' | 'error'
  message: string
  column: string | null
  count: number | null
}

export interface ValidationReport {
  status: ValidationStatus
  completeness: ValidationStatus
  description: string
  is_complete_within_query: boolean
  row_count: number
  user_limit: number | null
  probe_row_returned: boolean
  query_status: string | null
  query_status_infos: { location: string; value: string; content: string | null }[]
  overflow_detected: boolean
  overflow_evidence: string[]
  maxrec_requested: number | null
  service_hardlimit: number | null
  missing_values: Record<string, number>
  issues: ValidationIssue[]
  error: string | null
  checked_at: string
}

export interface CatalogueColumn {
  key: string
  name: string
  unit: string | null
  required: boolean
  description: string
}

export interface Catalogue {
  id: string
  title: string
  data_release: string
  service_url: string
  table: string
  provider: string
  epoch: string
  citation: string
  acknowledgement: string
  reference_url: string
  notes: string
  schema_verified: boolean
  default_limit: number
  max_limit: number
  columns: CatalogueColumn[]
}

export interface TargetInfo {
  name: string | null
  ra_deg: number
  dec_deg: number
  frame: string
  ra_hms: string
  dec_dms: string
  resolver: string
  resolved_at: string
}

export interface ColumnInfo {
  name: string
  unit: string | null
  ucd: string | null
  description: string | null
  datatype: 'string' | 'float' | 'int' | 'bool'
}

/** One source. `source_id` is always a string (64-bit identifiers exceed JS number precision). */
export type SourceRow = Record<string, string | number | boolean | null> & { source_id: string }

export interface Provenance {
  query_id: string
  timestamp_utc: string
  adql: string
  service: { url: string; protocol: string; query_language: string; limits: Record<string, unknown> | null }
  catalogue: Record<string, unknown> & { title: string; data_release: string; table: string }
  execution: Record<string, unknown> & { wall_clock_seconds: number; mode: string }
  result: { row_count: number; user_limit: number; identifier_sha256: string | null }
  software: Record<string, string>
  citations: string[]
  acknowledgement: string
  notes: string[]
  search_radius: { value: number; unit: string; arcmin: number }
}

export interface ConeSearchResponse {
  query_id: string
  target: TargetInfo
  catalogue: Catalogue
  adql: string
  columns: ColumnInfo[]
  rows: SourceRow[]
  validation: ValidationReport
  provenance: Provenance
}

export interface ConeSearchRequest {
  target?: string
  ra?: number
  dec?: number
  radius_arcmin: number
  catalogue: string
  limit: number
  mag_limit?: number | null
  mode?: 'auto' | 'sync' | 'async'
}

export interface ApiErrorBody {
  error: { type: string; message: string; transient: boolean }
  validation?: ValidationReport
}
