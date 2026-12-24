import { describe, expect, it } from 'vitest'
import { bpRp, finiteValues, formatValue, parallaxSummary, rowsToCsv } from './science'
import { makeResponse, makeRows } from '../test/fixtures'

describe('science helpers', () => {
  it('computes BP-RP and returns null when a magnitude is missing', () => {
    const rows = makeRows(3)
    expect(bpRp(rows[0])).toBeCloseTo(0.9)
    expect(bpRp(rows[1])).toBeNull()
  })

  it('counts missing values', () => {
    const { values, missing } = finiteValues(makeRows(4), 'parallax')
    expect(values).toHaveLength(3)
    expect(missing).toBe(1)
  })

  it('summarises parallaxes without converting them to distances', () => {
    const rows = makeRows(4)
    rows[2].parallax = -0.5
    const s = parallaxSummary(rows)
    expect(s).toEqual({ measured: 3, missing: 1, nonPositive: 1, precise: 2 })
  })

  it('formats values and missing markers', () => {
    expect(formatValue('ra', 56.7)).toBe('56.700000')
    expect(formatValue('ang_sep', 0.1)).toBe('6.000')
    expect(formatValue('parallax', null)).toBe('—')
    expect(formatValue('parallax', Number.NaN)).toBe('—')
  })

  it('writes CSV with exact 64-bit identifiers and a units line', () => {
    const r = makeResponse()
    const csv = rowsToCsv(r.rows.slice(0, 2), r.columns)
    const lines = csv.trim().split('\n')
    expect(lines[0]).toContain('parallax[mas]')
    expect(lines[1].startsWith('source_id,ra,dec')).toBe(true)
    expect(lines[3].split(',')[0]).toBe('65225812899614336')
    expect(lines[2].split(',')[3]).toBe('') // missing parallax -> empty cell
  })
})
