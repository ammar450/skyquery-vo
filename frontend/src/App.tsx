import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import type { ConeSearchRequest, ConeSearchResponse } from './types'
import { ApiError, coneSearch, fetchCatalogues } from './lib/api'
import { COL } from './lib/science'
import { QueryPanel } from './components/QueryPanel'
import { SkyViewer } from './components/SkyViewer'
import { CatalogueSummary, ProvenanceSummary, SourceDetails, ValidationSummary } from './components/InfoPanels'
import { BottomTabs, StatusBanner, TopNav, Welcome } from './components/Workspace'
import { Panel } from './components/ui'

function initialTheme(): 'dark' | 'light' {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem('skyquery-theme') : null
  return saved === 'light' ? 'light' : 'dark'
}

export default function App() {
  const [theme, setTheme] = useState<'dark' | 'light'>(initialTheme)
  const [result, setResult] = useState<ConeSearchResponse | null>(null)
  const [activeId, setActiveId] = useState<string | null>(null)
  const [focusActive, setFocusActive] = useState(false)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [label, setLabel] = useState<string | null>(null)
  const abort = useRef<AbortController | null>(null)

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark')
    localStorage.setItem('skyquery-theme', theme)
  }, [theme])

  const catalogues = useQuery({ queryKey: ['catalogues'], queryFn: fetchCatalogues, staleTime: Infinity, retry: 1 })

  const search = useMutation<ConeSearchResponse, ApiError, ConeSearchRequest>({
    mutationFn: (req) => {
      abort.current?.abort()
      abort.current = new AbortController()
      return coneSearch(req, abort.current.signal)
    },
    onSuccess: (data) => {
      setResult(data)
      setActiveId(null)
      setSelected(new Set())
    },
    onError: () => setResult(null),
  })

  const run = useCallback((req: ConeSearchRequest, what: string) => {
    setLabel(what)
    search.mutate(req)
  }, [search])

  const cancel = () => {
    abort.current?.abort()
    search.reset()
  }

  const rows = useMemo(() => result?.rows ?? [], [result])
  const activeRow = useMemo(() => rows.find((r) => r[COL.id] === activeId) ?? null, [rows, activeId])
  const fromMap = useCallback((id: string) => { setFocusActive(false); setActiveId(id) }, [])
  const fromList = useCallback((id: string) => { setFocusActive(true); setActiveId(id) }, [])

  const error = search.error && search.error.name !== 'AbortError' ? search.error : null
  const radiusDeg = result ? result.provenance.search_radius.value : null

  return (
    <div className="flex h-full flex-col">
      <TopNav theme={theme} onTheme={() => setTheme(theme === 'dark' ? 'light' : 'dark')} />
      <StatusBanner result={result} error={error} running={search.isPending} label={label} />
      <div className="grid min-h-0 flex-1 grid-cols-[272px_minmax(0,1fr)] lg:grid-cols-[272px_minmax(0,1fr)_320px]">
        <aside className="min-h-0 border-r border-line bg-panel" aria-label="Query controls">
          <QueryPanel catalogues={catalogues.data} running={search.isPending} onRun={run} onCancel={cancel} />
        </aside>

        <main className="grid min-h-0 min-w-0 overflow-hidden grid-rows-[minmax(260px,1fr)_minmax(240px,42%)]" aria-label="Results workspace">
          <div className="min-h-0 min-w-0 overflow-hidden border-b border-line">
            <SkyViewer target={result?.target ?? null} radiusDeg={radiusDeg} rows={rows} activeId={activeId}
              focusActive={focusActive} onSelect={fromMap} />
          </div>
          <div className="min-h-0 min-w-0 overflow-hidden">
            {result ? (
              <BottomTabs result={result} rows={rows} activeId={activeId} onActivate={fromList} onPlotSelect={fromList}
                selected={selected} onSelectedChange={setSelected} />
            ) : (
              <Welcome />
            )}
          </div>
        </main>

        <aside className="hidden min-h-0 overflow-y-auto border-l border-line bg-panel lg:block" aria-label="Source and query information">
          {result ? (
            <>
              <SourceDetails row={activeRow} columns={result.columns} />
              <ValidationSummary report={result.validation} />
              <ProvenanceSummary result={result} />
              <CatalogueSummary catalogue={result.catalogue} />
            </>
          ) : (
            <Panel title="Information">
              <p className="text-xs text-muted">
                Source properties, the validation status, provenance and catalogue citation appear here after a query.
              </p>
              {catalogues.isError && (
                <p role="alert" className="mt-2 text-xs text-err">
                  The SkyQuery API is not reachable, so catalogues could not be listed. Start it with
                  <code className="ml-1 font-mono">uvicorn api.main:app</code>.
                </p>
              )}
            </Panel>
          )}
        </aside>
      </div>
    </div>
  )
}
