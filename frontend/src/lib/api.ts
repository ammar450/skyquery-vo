import type { ApiErrorBody, Catalogue, ConeSearchRequest, ConeSearchResponse, TargetInfo } from '../types'

const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? ''

export type ErrorKind = 'network' | 'timeout' | 'service' | 'invalid' | 'not_found' | 'rate_limited' | 'unknown'

/** An error from the SkyQuery API, classified for the user interface. */
export class ApiError extends Error {
  readonly kind: ErrorKind
  readonly status: number | null
  readonly body: ApiErrorBody | null

  constructor(message: string, kind: ErrorKind, status: number | null, body: ApiErrorBody | null) {
    super(message)
    this.kind = kind
    this.status = status
    this.body = body
  }
}

function classify(status: number): ErrorKind {
  if (status === 504) return 'timeout'
  if (status === 502 || status === 503) return 'service'
  if (status === 422) return 'invalid'
  if (status === 404) return 'not_found'
  if (status === 429) return 'rate_limited'
  return 'unknown'
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(BASE + path, init)
  } catch {
    throw new ApiError(
      'Cannot reach the SkyQuery API. Check that the backend is running (uvicorn api.main:app).',
      'network',
      null,
      null,
    )
  }
  if (!res.ok) {
    let body: ApiErrorBody | null = null
    try {
      body = (await res.json()) as ApiErrorBody
    } catch {
      body = null
    }
    throw new ApiError(body?.error?.message ?? `HTTP ${res.status}`, classify(res.status), res.status, body)
  }
  return (await res.json()) as T
}

export const fetchCatalogues = () => request<Catalogue[]>('/api/catalogues')

export const resolveTarget = (name: string) =>
  request<TargetInfo>(`/api/resolve?name=${encodeURIComponent(name)}`)

export const coneSearch = (req: ConeSearchRequest, signal?: AbortSignal) =>
  request<ConeSearchResponse>('/api/cone-search', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
    signal,
  })

export const exportUrl = (queryId: string, format: 'votable' | 'fits' | 'csv' | 'ecsv') =>
  `${BASE}/api/results/${queryId}/export?format=${format}`

export const bundleUrl = (queryId: string) => `${BASE}/api/results/${queryId}/bundle`
