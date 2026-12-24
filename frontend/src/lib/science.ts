import type { ColumnInfo, SourceRow } from '../types'

/** Column names of the Gaia DR3 tables served by SkyQuery (see registry.py). */
export const COL = {
  id: 'source_id',
  ra: 'ra',
  dec: 'dec',
  plx: 'parallax',
  plxErr: 'parallax_error',
  pmra: 'pmra',
  pmdec: 'pmdec',
  g: 'phot_g_mean_mag',
  bp: 'phot_bp_mean_mag',
  rp: 'phot_rp_mean_mag',
  ruwe: 'ruwe',
  sep: 'ang_sep',
} as const

/** A finite number, or null for missing / non-numeric values. */
export function num(v: unknown): number | null {
  return typeof v === 'number' && Number.isFinite(v) ? v : null
}

/** BP-RP colour; null if either magnitude is missing. */
export function bpRp(row: SourceRow): number | null {
  const bp = num(row[COL.bp])
  const rp = num(row[COL.rp])
  return bp === null || rp === null ? null : bp - rp
}

/** Values of `col` that are finite numbers, and how many were missing. */
export function finiteValues(rows: SourceRow[], col: string): { values: number[]; missing: number } {
  const values: number[] = []
  let missing = 0
  for (const r of rows) {
    const v = num(r[col])
    if (v === null) missing++
    else values.push(v)
  }
  return { values, missing }
}

export interface ParallaxSummary {
  measured: number
  missing: number
  nonPositive: number
  /** sources with parallax_over_error > 5, where 1/parallax is a tolerable distance estimate */
  precise: number
}

/** Classify parallaxes without converting them to distances. */
export function parallaxSummary(rows: SourceRow[]): ParallaxSummary {
  let measured = 0
  let missing = 0
  let nonPositive = 0
  let precise = 0
  for (const r of rows) {
    const p = num(r[COL.plx])
    const e = num(r[COL.plxErr])
    if (p === null) {
      missing++
      continue
    }
    measured++
    if (p <= 0) nonPositive++
    if (e !== null && e > 0 && p / e > 5) precise++
  }
  return { measured, missing, nonPositive, precise }
}

/** Format a value for display with sensible precision per column. */
export function formatValue(col: string, v: unknown): string {
  if (v === null || v === undefined) return '—'
  if (typeof v !== 'number') return String(v)
  if (!Number.isFinite(v)) return '—'
  if (col === COL.ra || col === COL.dec) return v.toFixed(6)
  if (col === COL.sep) return (v * 60).toFixed(3)
  if (col === COL.ruwe) return v.toFixed(3)
  return v.toFixed(3)
}

/** Display unit; the separation column is shown in arcmin. */
export function displayUnit(col: ColumnInfo): string | null {
  if (col.name === COL.sep) return 'arcmin'
  return col.unit
}

function csvCell(v: unknown): string {
  if (v === null || v === undefined) return ''
  const s = String(v)
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
}

/**
 * CSV of the given rows. Identifiers are written verbatim from their string form,
 * so no precision is lost. Units are written in a commented header line because
 * plain CSV has no place for them.
 */
export function rowsToCsv(rows: SourceRow[], columns: ColumnInfo[]): string {
  const names = columns.map((c) => c.name)
  const units = columns.map((c) => `${c.name}[${c.unit ?? ''}]`).join(' ')
  const lines = [`# units: ${units}`, names.join(',')]
  for (const r of rows) lines.push(names.map((n) => csvCell(r[n])).join(','))
  return lines.join('\n') + '\n'
}

export function downloadText(filename: string, text: string, mime = 'text/csv'): void {
  const url = URL.createObjectURL(new Blob([text], { type: mime }))
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
