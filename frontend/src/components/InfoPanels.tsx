import type { Catalogue, ColumnInfo, ConeSearchResponse, SourceRow, ValidationReport } from '../types'
import { bpRp, COL, displayUnit, formatValue, num } from '../lib/science'
import { KeyValue, Panel, StatusBadge } from './ui'

export function SourceDetails({ row, columns }: { row: SourceRow | null; columns: ColumnInfo[] }) {
  if (!row) {
    return (
      <Panel title="Selected source">
        <p className="text-xs text-muted">Select a source on the map, in the table or in a plot.</p>
      </Panel>
    )
  }
  const plx = num(row[COL.plx])
  const plxErr = num(row[COL.plxErr])
  const poe = plx !== null && plxErr ? plx / plxErr : null
  const colour = bpRp(row)
  const items: [React.ReactNode, React.ReactNode][] = columns
    .filter((c) => c.name !== COL.id)
    .map((c) => [
      <span key={c.name} title={c.description ?? undefined}>{c.name}</span>,
      <>
        {formatValue(c.name, row[c.name])}
        {row[c.name] !== null && displayUnit(c) ? <span className="text-muted"> {displayUnit(c)}</span> : null}
      </>,
    ])
  items.push(['BP − RP', colour === null ? '—' : <>{colour.toFixed(3)} <span className="text-muted">mag</span></>])
  items.push(['ϖ / σϖ', poe === null ? '—' : poe.toFixed(1)])
  return (
    <Panel title="Selected source">
      <p className="mb-2 font-mono text-xs text-accent-strong" data-testid="selected-id">Gaia DR3 {row[COL.id]}</p>
      <KeyValue items={items} />
      <p className="mt-2 text-[11px] leading-relaxed text-muted">
        Magnitudes are apparent (Vega system). {plx !== null && plx <= 0 ? 'This parallax is non-positive; ' : ''}
        {poe !== null && poe < 5
          ? 'ϖ/σϖ < 5: 1/ϖ is not a reliable distance estimate.'
          : 'A distance requires a prior-based estimate; SkyQuery does not invert parallaxes.'}
      </p>
    </Panel>
  )
}

export function ValidationSummary({ report }: { report: ValidationReport }) {
  const important = report.issues.filter((i) => i.severity !== 'info')
  const missing = Object.entries(report.missing_values).filter(([, n]) => n > 0)
  return (
    <Panel title="Query validation">
      <div className="mb-2"><StatusBadge status={report.status} /></div>
      <p className="text-xs leading-relaxed text-ink">{report.description}</p>
      <KeyValue
        items={[
          ['Rows', `${report.row_count}${report.user_limit ? ` / limit ${report.user_limit}` : ''}`],
          ['QUERY_STATUS', report.query_status ?? 'not reported'],
          ['Overflow', report.overflow_detected ? 'detected' : 'none signalled'],
          ['Probe row', report.probe_row_returned ? 'returned (more sources exist)' : 'not returned'],
        ]}
      />
      {important.length > 0 && (
        <ul className="mt-2 space-y-1" aria-label="Validation warnings">
          {important.map((i, k) => (
            <li key={k} className={`text-[11px] ${i.severity === 'error' ? 'text-err' : 'text-warn'}`}>⚠ {i.message}</li>
          ))}
        </ul>
      )}
      {missing.length > 0 && (
        <details className="mt-2 text-[11px]">
          <summary className="cursor-pointer text-muted">Missing measurements ({missing.length} columns)</summary>
          <ul className="mt-1 space-y-0.5 num">
            {missing.map(([c, n]) => <li key={c}><span className="font-mono">{c}</span>: {n} of {report.row_count}</li>)}
          </ul>
        </details>
      )}
    </Panel>
  )
}

export function ProvenanceSummary({ result }: { result: ConeSearchResponse }) {
  const p = result.provenance
  return (
    <Panel title="Data provenance">
      <KeyValue
        items={[
          ['Query id', <span key="q" className="font-mono text-[11px]">{p.query_id.slice(0, 8)}…</span>],
          ['Time (UTC)', p.timestamp_utc.replace('T', ' ').slice(0, 19)],
          ['Service', <span key="s" className="break-all font-mono text-[11px]">{p.service.url}</span>],
          ['Protocol', p.service.protocol],
          ['Mode', p.execution.mode],
          ['Wall time', `${p.execution.wall_clock_seconds.toFixed(2)} s (incl. network)`],
          ['Software', `skyquery-vo ${p.software['skyquery-vo']}, pyvo ${p.software.pyvo}, astropy ${p.software.astropy}`],
        ]}
      />
    </Panel>
  )
}

export function CatalogueSummary({ catalogue }: { catalogue: Catalogue }) {
  return (
    <Panel title="Catalogue">
      <p className="text-xs font-medium text-ink">{catalogue.title}</p>
      <p className="mt-0.5 font-mono text-[11px] text-muted">{catalogue.table} · epoch {catalogue.epoch}</p>
      <p className="mt-1.5 text-[11px] leading-relaxed text-muted">{catalogue.notes}</p>
      <details className="mt-1.5 text-[11px]">
        <summary className="cursor-pointer text-muted">How to cite</summary>
        <p className="mt-1 leading-relaxed text-ink">{catalogue.citation}</p>
        <p className="mt-1 leading-relaxed text-muted">{catalogue.acknowledgement}</p>
      </details>
      <a href={catalogue.reference_url} target="_blank" rel="noreferrer" className="mt-1.5 inline-block text-[11px] text-accent hover:underline">
        Catalogue documentation ↗
      </a>
    </Panel>
  )
}
