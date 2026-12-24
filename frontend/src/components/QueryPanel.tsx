import { useState, type FormEvent } from 'react'
import type { Catalogue, ConeSearchRequest } from '../types'
import { EXAMPLES, type Example } from '../lib/examples'
import { Button, Panel } from './ui'

export const LIMITS = { maxRadiusArcmin: 30, maxRows: 5000 }

interface Props {
  catalogues: Catalogue[] | undefined
  running: boolean
  onRun: (req: ConeSearchRequest, label: string) => void
  onCancel: () => void
}

type Mode = 'name' | 'coords'

export interface FormErrors {
  target?: string
  ra?: string
  dec?: string
  radius?: string
  limit?: string
  mag?: string
}

/** Validate the query form; mirrors the server-side checks so errors appear immediately. */
export function validateForm(v: {
  mode: Mode; target: string; ra: string; dec: string; radius: string; limit: string; mag: string
}): FormErrors {
  const e: FormErrors = {}
  if (v.mode === 'name') {
    const t = v.target.trim()
    if (!t) e.target = 'Enter an object name or coordinates.'
    else if (t.length > 80) e.target = 'At most 80 characters.'
    else if (/[<>;{}]/.test(t)) e.target = 'Contains characters that are not allowed.'
  } else {
    const ra = Number(v.ra)
    const dec = Number(v.dec)
    if (v.ra.trim() === '' || !Number.isFinite(ra) || ra < 0 || ra >= 360) e.ra = 'RA must be in [0, 360) deg.'
    if (v.dec.trim() === '' || !Number.isFinite(dec) || dec < -90 || dec > 90) e.dec = 'Dec must be in [−90, +90] deg.'
  }
  const r = Number(v.radius)
  if (!Number.isFinite(r) || r <= 0) e.radius = 'Radius must be a positive number.'
  else if (r > LIMITS.maxRadiusArcmin) e.radius = `At most ${LIMITS.maxRadiusArcmin} arcmin on this server.`
  const l = Number(v.limit)
  if (!Number.isInteger(l) || l < 1) e.limit = 'Row limit must be a positive integer.'
  else if (l > LIMITS.maxRows) e.limit = `At most ${LIMITS.maxRows} rows on this server.`
  if (v.mag.trim() !== '') {
    const m = Number(v.mag)
    if (!Number.isFinite(m) || m < -5 || m > 30) e.mag = 'G limit must be between −5 and 30 mag.'
  }
  return e
}

const inputCls =
  'w-full rounded border border-line bg-panel-2 px-2 py-1.5 text-xs text-ink placeholder:text-muted/70 ' +
  'focus:border-accent focus:outline-none aria-[invalid=true]:border-err'

function Field({ id, label, hint, error, children }: {
  id: string; label: string; hint?: string; error?: string; children: React.ReactNode
}) {
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-[11px] font-medium text-muted">{label}</label>
      {children}
      {error ? (
        <p id={`${id}-error`} role="alert" className="text-[11px] text-err">{error}</p>
      ) : hint ? (
        <p id={`${id}-hint`} className="text-[11px] text-muted">{hint}</p>
      ) : null}
    </div>
  )
}

export function QueryPanel({ catalogues, running, onRun, onCancel }: Props) {
  const [mode, setMode] = useState<Mode>('name')
  const [target, setTarget] = useState('Pleiades')
  const [ra, setRa] = useState('56.75')
  const [dec, setDec] = useState('24.1167')
  const [radius, setRadius] = useState('6')
  const [catalogue, setCatalogue] = useState('gaia_dr3')
  const [limit, setLimit] = useState('2000')
  const [mag, setMag] = useState('')
  const [errors, setErrors] = useState<FormErrors>({})
  const [note, setNote] = useState<string | null>(EXAMPLES[0].note)

  const submit = (ev?: FormEvent) => {
    ev?.preventDefault()
    const e = validateForm({ mode, target, ra, dec, radius, limit, mag })
    setErrors(e)
    if (Object.keys(e).length) return
    const req: ConeSearchRequest = {
      radius_arcmin: Number(radius),
      catalogue,
      limit: Number(limit),
      mag_limit: mag.trim() === '' ? null : Number(mag),
    }
    if (mode === 'name') req.target = target.trim()
    else Object.assign(req, { ra: Number(ra), dec: Number(dec) })
    onRun(req, mode === 'name' ? target.trim() : `RA ${ra}, Dec ${dec}`)
  }

  const loadExample = (ex: Example) => {
    setMode('name')
    setTarget(ex.name)
    setRadius(String(ex.radiusArcmin))
    setLimit(String(ex.limit))
    setMag('')
    setErrors({})
    setNote(ex.note)
  }

  const selected = catalogues?.find((c) => c.id === catalogue)

  return (
    <div className="flex h-full flex-col overflow-y-auto">
      <Panel title="Target">
        <form id="query-form" onSubmit={submit} className="space-y-3" noValidate aria-label="Cone search query">
          <div role="radiogroup" aria-label="Target input mode" className="grid grid-cols-2 rounded border border-line p-0.5 text-xs">
            {(['name', 'coords'] as Mode[]).map((m) => (
              <button
                key={m}
                type="button"
                role="radio"
                aria-checked={mode === m}
                onClick={() => setMode(m)}
                className={`rounded px-2 py-1 ${mode === m ? 'bg-accent-soft text-accent-strong font-medium' : 'text-muted hover:text-ink'}`}
              >
                {m === 'name' ? 'Object name' : 'RA / Dec'}
              </button>
            ))}
          </div>

          {mode === 'name' ? (
            <Field id="target" label="Object name or coordinates" error={errors.target}
              hint="Resolved with CDS Sesame, e.g. M45, Vega, or “03:47:00 +24:07:00”.">
              <input id="target" className={inputCls} value={target} maxLength={80}
                aria-invalid={!!errors.target} aria-describedby={errors.target ? 'target-error' : 'target-hint'}
                onChange={(e) => setTarget(e.target.value)} autoComplete="off" spellCheck={false} />
            </Field>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              <Field id="ra" label="RA (ICRS, deg)" error={errors.ra}>
                <input id="ra" inputMode="decimal" className={`${inputCls} num`} value={ra}
                  aria-invalid={!!errors.ra} onChange={(e) => setRa(e.target.value)} />
              </Field>
              <Field id="dec" label="Dec (ICRS, deg)" error={errors.dec}>
                <input id="dec" inputMode="decimal" className={`${inputCls} num`} value={dec}
                  aria-invalid={!!errors.dec} onChange={(e) => setDec(e.target.value)} />
              </Field>
            </div>
          )}

          <Field id="radius" label="Search radius (arcmin)" error={errors.radius}
            hint={`Cone radius; max ${LIMITS.maxRadiusArcmin} arcmin.`}>
            <input id="radius" inputMode="decimal" className={`${inputCls} num`} value={radius}
              aria-invalid={!!errors.radius} onChange={(e) => setRadius(e.target.value)} />
          </Field>

          <Field id="catalogue" label="Catalogue">
            <select id="catalogue" className={inputCls} value={catalogue} onChange={(e) => setCatalogue(e.target.value)}>
              {(catalogues ?? [{ id: 'gaia_dr3', title: 'Gaia DR3 (ESA Gaia Archive)' } as Catalogue]).map((c) => (
                <option key={c.id} value={c.id}>{c.title}{c.schema_verified === false ? ' — unverified' : ''}</option>
              ))}
            </select>
          </Field>
          {selected && !selected.schema_verified && (
            <p className="text-[11px] text-warn">This service’s schema has not been verified by SkyQuery’s maintainers.</p>
          )}

          <details className="group rounded border border-line">
            <summary className="cursor-pointer select-none px-2 py-1.5 text-[11px] font-medium text-muted group-open:border-b group-open:border-line">
              Query options
            </summary>
            <div className="space-y-3 p-2">
              <Field id="limit" label="Row limit" error={errors.limit}
                hint="SkyQuery requests one extra row to detect whether more sources exist.">
                <input id="limit" inputMode="numeric" className={`${inputCls} num`} value={limit}
                  aria-invalid={!!errors.limit} onChange={(e) => setLimit(e.target.value)} />
              </Field>
              <Field id="mag" label="Faint G limit (mag, optional)" error={errors.mag}
                hint="Also excludes sources without a G magnitude.">
                <input id="mag" inputMode="decimal" className={`${inputCls} num`} value={mag} placeholder="none"
                  aria-invalid={!!errors.mag} onChange={(e) => setMag(e.target.value)} />
              </Field>
            </div>
          </details>

          <div className="flex gap-2">
            <Button type="submit" variant="primary" className="flex-1 py-2" disabled={running}>
              {running ? 'Querying…' : 'Run query'}
            </Button>
            {running && <Button type="button" onClick={onCancel}>Cancel</Button>}
          </div>
        </form>
      </Panel>

      <Panel title="Guided examples">
        <ul className="grid grid-cols-2 gap-1.5">
          {EXAMPLES.map((ex) => (
            <li key={ex.name}>
              <button
                type="button"
                onClick={() => loadExample(ex)}
                className={`w-full rounded border px-2 py-1.5 text-left text-xs hover:border-accent ${
                  target === ex.name && mode === 'name' ? 'border-accent text-accent-strong' : 'border-line text-ink'
                }`}
              >
                {ex.label}
              </button>
            </li>
          ))}
        </ul>
        {note && <p className="mt-2 text-[11px] leading-relaxed text-muted" data-testid="example-note">{note}</p>}
      </Panel>
    </div>
  )
}
