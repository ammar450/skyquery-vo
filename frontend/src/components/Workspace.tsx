import { useState } from 'react'
import type { ConeSearchResponse, SourceRow } from '../types'
import { ApiError, bundleUrl, exportUrl } from '../lib/api'
import { Plots } from './Plots'
import { ResultsTable } from './ResultsTable'
import { Button, StatusBadge } from './ui'

const REPO = 'https://github.com/ammar450/skyquery-vo'

export function TopNav({ theme, onTheme }: { theme: 'dark' | 'light'; onTheme: () => void }) {
  const link = 'rounded px-2 py-1 text-xs text-muted hover:text-ink'
  return (
    <header className="flex h-11 items-center gap-4 border-b border-line bg-panel px-3">
      <a href="/" className="flex items-center gap-2 text-sm font-semibold tracking-tight text-ink">
        <img src="/favicon.svg" alt="" className="h-5 w-5" />
        SkyQuery VO
      </a>
      <nav aria-label="Main" className="flex items-center gap-1">
        <a href="/" aria-current="page" className="rounded bg-accent-soft px-2 py-1 text-xs font-medium text-accent-strong">Explore</a>
        <a className={link} href={`${REPO}/tree/main/docs/tutorials`} target="_blank" rel="noreferrer">Tutorials</a>
        <a className={link} href={`${REPO}/tree/main/docs`} target="_blank" rel="noreferrer">Documentation</a>
        <a className={link} href={REPO} target="_blank" rel="noreferrer">GitHub</a>
      </nav>
      <div className="ml-auto flex items-center gap-3">
        <span className="hidden text-[11px] text-muted md:inline">IVOA TAP · ADQL · VOTable — via PyVO &amp; Astropy</span>
        <Button variant="secondary" onClick={onTheme} aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}>
          {theme === 'dark' ? '☀ Light' : '☾ Dark'}
        </Button>
      </div>
    </header>
  )
}

export function StatusBanner({ result, error, running, label }: {
  result: ConeSearchResponse | null; error: ApiError | null; running: boolean; label: string | null
}) {
  if (running) {
    return (
      <div role="status" aria-live="polite" className="flex items-center gap-2 border-b border-line bg-accent-soft px-3 py-1.5 text-xs text-accent-strong" data-testid="banner-loading">
        <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-accent" aria-hidden="true" />
        Querying the catalogue for {label}… Public VO services can take up to a minute; the query is bounded and will not be retried endlessly.
      </div>
    )
  }
  if (error) {
    const text: Record<string, string> = {
      network: 'Network failure',
      timeout: 'Service timeout',
      service: 'Service unavailable',
      invalid: 'Invalid request',
      not_found: 'Not found',
      rate_limited: 'Too many requests',
      unknown: 'Error',
    }
    return (
      <div role="alert" className="border-b border-err/50 bg-err/10 px-3 py-1.5 text-xs text-err" data-testid="banner-error" data-kind={error.kind}>
        <strong>{text[error.kind]}:</strong> {error.message}
        {error.body?.error.transient && ' This looks temporary; try again shortly.'}
        {' '}No data are shown: SkyQuery never substitutes cached or synthetic results for a failed query.
      </div>
    )
  }
  if (!result) return null
  const v = result.validation
  const tone: Record<string, string> = {
    truncated: 'border-err/50 bg-err/10 text-err',
    user_limited: 'border-warn/50 bg-warn/10 text-warn',
    unknown: 'border-warn/50 bg-warn/10 text-warn',
    validation_warning: 'border-warn/50 bg-warn/10 text-warn',
    empty: 'border-info/40 bg-info/10 text-info',
  }
  if (!tone[v.status]) return null
  return (
    <div role="status" className={`border-b px-3 py-1.5 text-xs ${tone[v.status]}`} data-testid="banner-status" data-status={v.status}>
      <StatusBadge status={v.status} /> <span className="ml-1">{v.description}</span>
    </div>
  )
}

export function Welcome() {
  return (
    <div className="h-full overflow-y-auto p-5 text-sm leading-relaxed" data-testid="welcome">
      <h1 className="text-base font-semibold text-ink">Discover, validate and reproduce catalogue queries</h1>
      <p className="mt-1 max-w-3xl text-xs text-muted">
        SkyQuery VO sends bounded cone searches to IVOA Table Access Protocol (TAP) services, checks whether each result is
        complete <em>within the query you defined</em>, and records everything needed to repeat the query later.
      </p>
      <ol className="mt-3 grid max-w-4xl grid-cols-1 gap-2 text-xs md:grid-cols-4">
        {[
          ['1 · Choose a target', 'Pick a guided example on the left (start with the Pleiades) or type a name or RA/Dec.'],
          ['2 · Run the query', 'SkyQuery resolves the name with CDS Sesame and queries Gaia DR3 through PyVO.'],
          ['3 · Inspect', 'Sources appear on the sky map, in the table and in plots. Select one to see its measurements.'],
          ['4 · Check & export', 'Read the validation status, then download VOTable/FITS/CSV or a reproducibility bundle.'],
        ].map(([t, d]) => (
          <li key={t} className="rounded border border-line bg-panel p-2.5">
            <p className="font-medium text-ink">{t}</p>
            <p className="mt-1 text-muted">{d}</p>
          </li>
        ))}
      </ol>
      <p className="mt-3 max-w-3xl text-[11px] text-muted">
        <strong className="text-ink">Why validation?</strong> A TAP service can stop sending rows at a limit and still answer
        HTTP 200. Two results with the same number of rows can be complete or truncated; only the VOTable’s{' '}
        <code className="font-mono">QUERY_STATUS</code> and SkyQuery’s extra “probe row” tell them apart.
      </p>
    </div>
  )
}

type Tab = 'table' | 'plots' | 'adql' | 'validation' | 'export'

export function BottomTabs(props: {
  result: ConeSearchResponse
  activeId: string | null
  onActivate: (id: string) => void
  onPlotSelect: (id: string) => void
  selected: Set<string>
  onSelectedChange: (s: Set<string>) => void
  rows: SourceRow[]
}) {
  const [tab, setTab] = useState<Tab>('table')
  const [toast, setToast] = useState<string | null>(null)
  const { result } = props
  const tabs: [Tab, string][] = [
    ['table', `Results (${result.rows.length})`],
    ['plots', 'Plots'],
    ['adql', 'ADQL'],
    ['validation', 'Validation report'],
    ['export', 'Export'],
  ]
  const onKey = (e: React.KeyboardEvent, i: number) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return
    const next = (i + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length
    setTab(tabs[next][0])
    document.getElementById(`tab-${tabs[next][0]}`)?.focus()
  }
  const notify = (msg: string) => {
    setToast(msg)
    window.setTimeout(() => setToast(null), 4000)
  }
  const downloaded = (what: string) => notify(`${what} download started.`)
  return (
    <div className="flex h-full flex-col">
      <div role="tablist" aria-label="Result views" className="flex border-b border-line bg-panel px-2">
        {tabs.map(([id, label], i) => (
          <button
            key={id}
            id={`tab-${id}`}
            role="tab"
            aria-selected={tab === id}
            aria-controls={`panel-${id}`}
            tabIndex={tab === id ? 0 : -1}
            onClick={() => setTab(id)}
            onKeyDown={(e) => onKey(e, i)}
            className={`-mb-px border-b-2 px-3 py-2 text-xs ${tab === id ? 'border-accent font-medium text-ink' : 'border-transparent text-muted hover:text-ink'}`}
          >
            {label}
          </button>
        ))}
      </div>
      <div id={`panel-${tab}`} role="tabpanel" aria-labelledby={`tab-${tab}`} className="min-h-0 flex-1 overflow-auto bg-bg">
        {tab === 'table' && (
          <ResultsTable rows={props.rows} columns={result.columns} activeId={props.activeId} onActivate={props.onActivate}
            selected={props.selected} onSelectedChange={props.onSelectedChange} queryId={result.query_id} />
        )}
        {tab === 'plots' && <Plots rows={props.rows} activeId={props.activeId} onSelect={props.onPlotSelect} />}
        {tab === 'adql' && (
          <div className="p-3">
            <p className="mb-2 text-[11px] text-muted">
              Exact ADQL sent to <span className="font-mono">{result.provenance.service.url}</span> with MAXREC=
              {result.validation.maxrec_requested}. The TOP value is your row limit + 1 (probe row).
            </p>
            <pre className="overflow-auto rounded border border-line bg-panel p-3 font-mono text-xs text-ink" data-testid="adql">{result.adql}</pre>
            <Button className="mt-2" onClick={() => navigator.clipboard?.writeText(result.adql).then(() => notify('ADQL copied to clipboard.'))}>
              Copy ADQL
            </Button>
          </div>
        )}
        {tab === 'validation' && (
          <pre className="m-3 overflow-auto rounded border border-line bg-panel p-3 font-mono text-[11px] text-ink">
            {JSON.stringify(result.validation, null, 2)}
          </pre>
        )}
        {tab === 'export' && (
          <div className="grid max-w-3xl gap-3 p-3 text-xs">
            <p className="text-muted">
              Downloads are generated from the stored result of query <span className="font-mono">{result.query_id.slice(0, 8)}</span>
              {' '}and stay available for one hour.
            </p>
            <div className="flex flex-wrap gap-2">
              {([
                ['votable', 'VOTable (.vot)', 'Units, UCDs, descriptions, nulls. Best for TOPCAT and Aladin.'],
                ['fits', 'FITS table (.fits)', 'Units kept; UCDs and descriptions are not.'],
                ['csv', 'CSV (.csv)', 'No units or metadata.'],
              ] as const).map(([fmt, label, hint]) => (
                <a key={fmt} href={exportUrl(result.query_id, fmt)} download onClick={() => downloaded(label)}
                  className="rounded border border-line bg-panel px-3 py-2 hover:border-accent" title={hint}>
                  <span className="font-medium text-ink">{label}</span>
                  <span className="block text-[11px] text-muted">{hint}</span>
                </a>
              ))}
            </div>
            <a href={bundleUrl(result.query_id)} download onClick={() => downloaded('Reproducibility bundle')}
              className="rounded border border-accent bg-accent-soft px-3 py-2 text-accent-strong hover:bg-accent/20" data-testid="bundle-link">
              <span className="font-semibold">Reproducibility bundle (.zip)</span>
              <span className="block text-[11px]">results.vot · results.csv · results.fits · query.adql · provenance.json ·
                validation_report.json · reproduce.py · README.txt · SHA256SUMS</span>
            </a>
          </div>
        )}
      </div>
      {toast && (
        <div role="status" className="fixed bottom-4 right-4 z-50 rounded border border-ok/50 bg-panel px-3 py-2 text-xs text-ok shadow-lg" data-testid="toast">
          ✓ {toast}
        </div>
      )}
    </div>
  )
}
