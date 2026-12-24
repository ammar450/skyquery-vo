import { useEffect, useMemo, useRef, useState } from 'react'
import type { Data, Layout } from 'plotly.js'
import type { SourceRow } from '../types'
import { bpRp, COL, finiteValues, num, parallaxSummary } from '../lib/science'

type PlotlyModule = typeof import('plotly.js-cartesian-dist-min').default

let plotlyPromise: Promise<PlotlyModule> | null = null
const loadPlotly = () => (plotlyPromise ??= import('plotly.js-cartesian-dist-min').then((m) => m.default))

function themeColours() {
  const css = getComputedStyle(document.documentElement)
  const v = (n: string, d: string) => css.getPropertyValue(n).trim() || d
  return { text: v('--text', '#e3e9f2'), muted: v('--muted', '#9aabc3'), grid: v('--border', '#1d3254'), panel: v('--panel', '#0b1830'), accent: v('--accent', '#38bdf8') }
}

function Chart({ data, layout, onPick, label }: {
  data: Data[]; layout: Partial<Layout>; onPick?: (id: string) => void; label: string
}) {
  const el = useRef<HTMLDivElement>(null)
  const pick = useRef(onPick)
  useEffect(() => {
    pick.current = onPick
  }, [onPick])
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let alive = true
    const node = el.current
    loadPlotly()
      .then((Plotly) => {
        if (!alive || !node) return
        const c = themeColours()
        const base: Partial<Layout> = {
          margin: { l: 52, r: 12, t: 28, b: 42 },
          paper_bgcolor: 'rgba(0,0,0,0)',
          plot_bgcolor: 'rgba(0,0,0,0)',
          font: { family: 'Inter, Segoe UI, system-ui, sans-serif', size: 11, color: c.text },
          title: { text: label, font: { size: 12 }, x: 0.02 },
          showlegend: false,
          bargap: 0.04,
        }
        const axis = { gridcolor: c.grid, zerolinecolor: c.grid, linecolor: c.grid, tickcolor: c.grid }
        const merged = {
          ...base,
          ...layout,
          xaxis: { ...axis, ...(layout.xaxis ?? {}) },
          yaxis: { ...axis, ...(layout.yaxis ?? {}) },
        }
        Plotly.react(node, data, merged, { displaylogo: false, responsive: true, modeBarButtonsToRemove: ['lasso2d', 'select2d'] })
        const n = node as unknown as { on?: (e: string, cb: (ev: { points: { customdata?: unknown }[] }) => void) => void; removeAllListeners?: (e: string) => void }
        n.removeAllListeners?.('plotly_click')
        n.on?.('plotly_click', (ev) => {
          const id = ev.points?.[0]?.customdata
          if (typeof id === 'string') pick.current?.(id)
        })
      })
      .catch(() => alive && setFailed(true))
    return () => {
      alive = false
    }
  }, [data, layout, label])

  useEffect(() => () => {
    const node = el.current
    if (node) loadPlotly().then((P) => P.purge(node)).catch(() => undefined)
  }, [])

  return (
    <figure className="min-h-[240px] rounded border border-line bg-panel" aria-label={label}>
      {failed ? <p className="p-4 text-xs text-err">Plot library failed to load.</p> : <div ref={el} className="h-[260px] w-full" />}
    </figure>
  )
}

const ACTIVE = '#f472b6'

/** Histogram trace; `nbinsx` is valid Plotly but missing from @types/plotly.js. */
function hist(x: number[], nbins: number, hovertemplate: string, color: string): Data {
  return { type: 'histogram', x, nbinsx: nbins, hovertemplate, marker: { color } } as unknown as Data
}

export function Plots({ rows, activeId, onSelect }: { rows: SourceRow[]; activeId: string | null; onSelect: (id: string) => void }) {
  const c = themeColours()
  const active = activeId ? rows.find((r) => r[COL.id] === activeId) ?? null : null

  const g = useMemo(() => finiteValues(rows, COL.g), [rows])
  const plx = useMemo(() => finiteValues(rows, COL.plx), [rows])
  const plxInfo = useMemo(() => parallaxSummary(rows), [rows])
  const sep = useMemo(() => finiteValues(rows, COL.sep), [rows])

  const cmd = useMemo(() => {
    const x: number[] = []
    const y: number[] = []
    const ids: string[] = []
    for (const r of rows) {
      const col = bpRp(r)
      const gm = num(r[COL.g])
      if (col !== null && gm !== null) {
        x.push(col)
        y.push(gm)
        ids.push(r[COL.id])
      }
    }
    return { x, y, ids, missing: rows.length - ids.length }
  }, [rows])

  const pm = useMemo(() => {
    const x: number[] = []
    const y: number[] = []
    const ids: string[] = []
    for (const r of rows) {
      const a = num(r[COL.pmra])
      const d = num(r[COL.pmdec])
      if (a !== null && d !== null) {
        x.push(a)
        y.push(d)
        ids.push(r[COL.id])
      }
    }
    return { x, y, ids, missing: rows.length - ids.length }
  }, [rows])

  const marker = { size: 4, color: c.accent, opacity: 0.75 }
  const highlight = (x: number | null, y: number | null): Data[] =>
    x === null || y === null ? [] : [{ type: 'scatter', mode: 'markers', x: [x], y: [y], hoverinfo: 'skip', marker: { size: 13, color: 'rgba(0,0,0,0)', line: { color: ACTIVE, width: 2.5 } } }]

  const notes = [
    `${g.missing} without G`,
    `${plxInfo.missing} without parallax, ${plxInfo.nonPositive} with ϖ ≤ 0`,
    `${cmd.missing} without BP−RP or G`,
    `${pm.missing} without proper motion`,
  ]

  return (
    <div className="space-y-2 p-3">
      <p className="text-[11px] leading-relaxed text-muted" data-testid="plot-notes">
        All {rows.length} returned sources; missing measurements are excluded per plot ({notes.join('; ')}). Magnitudes are
        apparent G (Vega), not absolute. Parallaxes are plotted as measured, including non-positive values; no distances
        are derived. Proximity on the sky does not imply cluster membership.
      </p>
      <div className="grid grid-cols-1 gap-2 xl:grid-cols-2 2xl:grid-cols-3">
        <Chart
          label="Colour–magnitude diagram (apparent)"
          data={[
            { type: 'scatter', mode: 'markers', x: cmd.x, y: cmd.y, customdata: cmd.ids, marker,
              hovertemplate: 'BP−RP %{x:.3f} mag<br>G %{y:.3f} mag<extra>%{customdata}</extra>' },
            ...highlight(active ? bpRp(active) : null, active ? num(active[COL.g]) : null),
          ]}
          layout={{ xaxis: { title: { text: 'BP − RP [mag]' } }, yaxis: { title: { text: 'G (apparent) [mag]' }, autorange: 'reversed' } }}
          onPick={onSelect}
        />
        <Chart
          label="Apparent G magnitude distribution"
          data={[hist(g.values, 30, 'G %{x}<br>%{y} sources<extra></extra>', c.accent)]}
          layout={{ xaxis: { title: { text: 'G (apparent) [mag]' } }, yaxis: { title: { text: 'Number of sources' } } }}
        />
        <Chart
          label="Parallax distribution"
          data={[hist(plx.values, 40, 'ϖ %{x} mas<br>%{y} sources<extra></extra>', c.accent)]}
          layout={{
            xaxis: { title: { text: 'Parallax ϖ [mas]' } },
            yaxis: { title: { text: 'Number of sources' } },
            shapes: [{ type: 'line', x0: 0, x1: 0, yref: 'paper', y0: 0, y1: 1, line: { color: c.muted, dash: 'dot', width: 1 } }],
          }}
        />
        <Chart
          label="Proper motion"
          data={[
            { type: 'scatter', mode: 'markers', x: pm.x, y: pm.y, customdata: pm.ids, marker,
              hovertemplate: 'μα* %{x:.2f}<br>μδ %{y:.2f} mas/yr<extra>%{customdata}</extra>' },
            ...highlight(active ? num(active[COL.pmra]) : null, active ? num(active[COL.pmdec]) : null),
          ]}
          layout={{ xaxis: { title: { text: 'μα* = μα cos δ [mas/yr]' } }, yaxis: { title: { text: 'μδ [mas/yr]' }, scaleanchor: 'x' } }}
          onPick={onSelect}
        />
        <Chart
          label="Angular separation from centre"
          data={[hist(sep.values.map((s) => s * 60), 30, '%{x} arcmin<br>%{y} sources<extra></extra>', c.accent)]}
          layout={{ xaxis: { title: { text: 'Separation [arcmin]' } }, yaxis: { title: { text: 'Number of sources' } } }}
        />
      </div>
      <p className="text-[11px] text-muted">
        In a uniform field the number of sources per bin grows with separation (∝ annulus area). A cut-off well inside
        the search radius means the row limit kept only the sources nearest the centre.
      </p>
    </div>
  )
}
