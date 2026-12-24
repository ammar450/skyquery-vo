/** Client-side checks mirroring the API's bounds, so errors appear before a request is sent. */

export const LIMITS = { maxRadiusArcmin: 30, maxRows: 5000 }

export type Mode = 'name' | 'coords'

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

