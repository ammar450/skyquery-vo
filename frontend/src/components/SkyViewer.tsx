import { useEffect, useRef, useState } from 'react'
import type { AladinCatalog, AladinInstance, AladinOverlay } from 'aladin-lite'
import type { SourceRow, TargetInfo } from '../types'
import { bpRp, COL, num } from '../lib/science'

type AladinModule = typeof import('aladin-lite').default

interface Props {
  target: TargetInfo | null
  radiusDeg: number | null
  rows: SourceRow[]
  activeId: string | null
  /** pan to the active source (true when it was chosen outside the map) */
  focusActive: boolean
  onSelect: (id: string) => void
}

interface Layers {
  sources: boolean
  cone: boolean
  target: boolean
}

interface AladinState {
  A: AladinModule
  aladin: AladinInstance
  sources: AladinCatalog
  active: AladinCatalog
  targetCat: AladinCatalog
  cone: AladinOverlay
}

const SURVEYS = [
  { id: 'P/DSS2/color', label: 'DSS2 colour (optical)' },
  { id: 'P/2MASS/color', label: '2MASS colour (near-IR)' },
  { id: 'P/PanSTARRS/DR1/color-z-zg-g', label: 'Pan-STARRS DR1 colour' },
]

function popupData(r: SourceRow): Record<string, unknown> {
  const fmt = (v: number | null, d = 3) => (v === null ? '—' : v.toFixed(d))
  return {
    source_id: r[COL.id],
    'G [mag]': fmt(num(r[COL.g])),
    'BP−RP [mag]': fmt(bpRp(r)),
    'parallax [mas]': fmt(num(r[COL.plx])),
    'pmRA* [mas/yr]': fmt(num(r[COL.pmra]), 2),
    'pmDec [mas/yr]': fmt(num(r[COL.pmdec]), 2),
  }
}

export function SkyViewer({ target, radiusDeg, rows, activeId, focusActive, onSelect }: Props) {
  const el = useRef<HTMLDivElement>(null)
  const st = useRef<AladinState | null>(null)
  const onSelectRef = useRef(onSelect)
  useEffect(() => {
    onSelectRef.current = onSelect
  }, [onSelect])
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading')
  const [error, setError] = useState<string>('')
  const [layers, setLayers] = useState<Layers>({ sources: true, cone: true, target: true })
  const [survey, setSurvey] = useState(SURVEYS[0].id)
  const [centre, setCentre] = useState<[number, number] | null>(null)

  // Initialise Aladin Lite once (loaded lazily: it ships a WebAssembly core).
  useEffect(() => {
    let cancelled = false
    import('aladin-lite')
      .then(async ({ default: A }) => {
        await A.init
        if (cancelled || !el.current) return
        const aladin = A.aladin(el.current, {
          survey: SURVEYS[0].id,
          fov: 0.5,
          log: false,
          target: '56.75 24.1167',
          cooFrame: 'ICRSd',
          showCooGrid: false,
          showReticle: false,
          showProjectionControl: false,
          showGotoControl: false,
          showSimbadPointerControl: false,
          showShareControl: false,
          showSettingsControl: false,
          showLayersControl: false,
          showFullscreenControl: true,
          showZoomControl: true,
          showCooLocation: true,
          showFrame: true,
          showFov: true,
        })
        const cone = A.graphicOverlay({ name: 'Search cone', color: '#38bdf8', lineWidth: 2 })
        aladin.addOverlay(cone)
        const sources = A.catalog({ name: 'Gaia DR3 sources', sourceSize: 9, color: '#facc15', shape: 'circle', onClick: 'showPopup' })
        aladin.addCatalog(sources)
        const active = A.catalog({ name: 'Selected source', sourceSize: 22, color: '#f472b6', shape: 'square' })
        aladin.addCatalog(active)
        const targetCat = A.catalog({ name: 'Search centre', sourceSize: 26, color: '#ffffff', shape: 'plus' })
        aladin.addCatalog(targetCat)
        aladin.on('objectClicked', ((obj: { data?: Record<string, unknown> } | null) => {
          const id = obj?.data?.source_id
          if (typeof id === 'string') onSelectRef.current(id)
        }) as never)
        aladin.on('positionChanged', ((p: { ra: number; dec: number }) => {
          if (p && Number.isFinite(p.ra)) setCentre([p.ra, p.dec])
        }) as never)
        st.current = { A, aladin, sources, active, targetCat, cone }
        setStatus('ready')
      })
      .catch((e: unknown) => {
        if (cancelled) return
        setError(String(e))
        setStatus('error')
      })
    return () => {
      cancelled = true
    }
  }, [])

  // Search centre and cone
  useEffect(() => {
    const s = st.current
    if (!s || status !== 'ready' || !target) return
    s.cone.removeAll()
    s.targetCat.removeAll()
    s.aladin.gotoRaDec(target.ra_deg, target.dec_deg)
    if (radiusDeg) {
      s.cone.add(s.A.circle(target.ra_deg, target.dec_deg, radiusDeg, { color: '#38bdf8', lineWidth: 2 }))
      s.aladin.setFoV(Math.max(radiusDeg * 2.8, 0.02))
    }
    s.targetCat.addSources([s.A.source(target.ra_deg, target.dec_deg, { name: target.name ?? 'centre' })])
    setCentre([target.ra_deg, target.dec_deg])
  }, [target, radiusDeg, status])

  // Sources
  useEffect(() => {
    const s = st.current
    if (!s || status !== 'ready') return
    s.sources.removeAll()
    const srcs = []
    for (const r of rows) {
      const ra = num(r[COL.ra])
      const dec = num(r[COL.dec])
      if (ra !== null && dec !== null) srcs.push(s.A.source(ra, dec, popupData(r)))
    }
    s.sources.addSources(srcs)
  }, [rows, status])

  // Active source
  useEffect(() => {
    const s = st.current
    if (!s || status !== 'ready') return
    s.active.removeAll()
    const r = activeId ? rows.find((x) => x[COL.id] === activeId) : undefined
    const ra = r ? num(r[COL.ra]) : null
    const dec = r ? num(r[COL.dec]) : null
    if (r && ra !== null && dec !== null) {
      s.active.addSources([s.A.source(ra, dec, popupData(r))])
      if (focusActive) s.aladin.gotoRaDec(ra, dec)
    }
  }, [activeId, rows, focusActive, status])

  // Layer visibility
  useEffect(() => {
    const s = st.current
    if (!s || status !== 'ready') return
    if (layers.sources) s.sources.show()
    else s.sources.hide()
    if (layers.cone) s.cone.show()
    else s.cone.hide()
    if (layers.target) s.targetCat.show()
    else s.targetCat.hide()
  }, [layers, status])

  useEffect(() => {
    const s = st.current
    if (s && status === 'ready') s.aladin.setImageSurvey?.(survey)
  }, [survey, status])

  const toggle = (k: keyof Layers) => setLayers((l) => ({ ...l, [k]: !l[k] }))

  return (
    <div className="relative h-full w-full bg-black" data-testid="sky-viewer">
      <div className="absolute inset-0">
        {/* Aladin's CSS sets position:relative on this element, so size it explicitly. */}
        <div ref={el} style={{ width: '100%', height: '100%' }} aria-label="Interactive sky map (Aladin Lite)" role="application" />
      </div>
      {status === 'loading' && (
        <div className="absolute inset-0 grid place-items-center text-xs text-slate-300">Loading sky viewer…</div>
      )}
      {status === 'error' && (
        <div role="alert" className="absolute inset-0 grid place-items-center p-6 text-center text-xs text-slate-200">
          <div>
            <p className="font-medium">The sky viewer could not start.</p>
            <p className="mt-1 text-slate-400">Aladin Lite needs WebGL2. Results remain available in the table and plots. ({error})</p>
          </div>
        </div>
      )}
      <div className="pointer-events-none absolute right-12 top-2 flex flex-col items-end gap-1.5">
        <fieldset className="pointer-events-auto rounded border border-white/15 bg-slate-950/80 px-2 py-1.5 text-[11px] text-slate-200 backdrop-blur">
          <legend className="sr-only">Map layers</legend>
          {([
            ['sources', 'Gaia sources', 'bg-yellow-400'],
            ['cone', 'Search cone', 'bg-sky-400'],
            ['target', 'Search centre', 'bg-white'],
          ] as [keyof Layers, string, string][]).map(([k, label, swatch]) => (
            <label key={k} className="flex cursor-pointer items-center gap-1.5 py-0.5">
              <input type="checkbox" checked={layers[k]} onChange={() => toggle(k)} className="accent-sky-400" />
              <span aria-hidden="true" className={`inline-block h-2 w-2 rounded-full ${swatch}`} />
              {label}
            </label>
          ))}
        </fieldset>
        <label className="pointer-events-auto rounded border border-white/15 bg-slate-950/80 px-2 py-1 text-[11px] text-slate-200">
          <span className="sr-only">Background survey</span>
          <select value={survey} onChange={(e) => setSurvey(e.target.value)} className="bg-transparent text-[11px] outline-none">
            {SURVEYS.map((s) => <option key={s.id} value={s.id} className="bg-slate-900">{s.label}</option>)}
          </select>
        </label>
      </div>
      {centre && (
        <div className="num pointer-events-none absolute bottom-2 left-1/2 -translate-x-1/2 rounded bg-slate-950/80 px-2 py-1 font-mono text-[11px] text-slate-200" data-testid="map-centre">
          Centre ICRS {centre[0].toFixed(5)}°, {centre[1] >= 0 ? '+' : ''}{centre[1].toFixed(5)}°
        </div>
      )}
      <div className="pointer-events-none absolute bottom-2 right-2 rounded bg-slate-950/70 px-1.5 py-0.5 text-[10px] text-slate-400">
        Aladin Lite © CDS · HiPS surveys
      </div>
    </div>
  )
}
