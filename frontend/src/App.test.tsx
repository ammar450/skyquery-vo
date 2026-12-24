import { describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from './App'
import { makeResponse } from './test/fixtures'

function renderApp() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={qc}><App /></QueryClientProvider>)
}

function mockFetch(handler: (url: string, init?: RequestInit) => Response | Promise<Response>) {
  return vi.spyOn(globalThis, 'fetch').mockImplementation(((input: RequestInfo | URL, init?: RequestInit) =>
    Promise.resolve(handler(String(input), init))) as typeof fetch)
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

describe('App', () => {
  it('shows the guided initial state', () => {
    mockFetch(() => json([]))
    renderApp()
    expect(screen.getByTestId('welcome')).toHaveTextContent('Discover, validate and reproduce')
    expect(screen.getByRole('navigation', { name: 'Main' })).toHaveTextContent('Explore')
  })

  it('runs a query, shows loading, then results with validation', async () => {
    let resolve!: (r: Response) => void
    const fetchSpy = mockFetch((url) => {
      if (url.includes('/api/catalogues')) return json([])
      return new Promise<Response>((r) => { resolve = r })
    })
    renderApp()
    await userEvent.click(screen.getByRole('button', { name: 'Run query' }))
    expect(await screen.findByTestId('banner-loading')).toBeInTheDocument()
    const body = JSON.parse(String(fetchSpy.mock.calls.find((c) => String(c[0]).includes('cone-search'))![1]!.body))
    expect(body).toMatchObject({ target: 'Pleiades', radius_arcmin: 6, limit: 2000 })
    resolve(json(makeResponse('complete', 5)))
    expect(await screen.findByRole('tab', { name: 'Results (5)' })).toBeInTheDocument()
    expect(screen.getByTestId('status-badge')).toHaveAttribute('data-status', 'complete')
    expect(screen.getByTestId('table-count')).toHaveTextContent('5 of 5 rows')
    // 64-bit identifier rendered exactly
    expect(screen.getByText('65225812899614336')).toBeInTheDocument()
    // missing parallax indicator
    expect(screen.getAllByTitle('No value in the catalogue').length).toBeGreaterThan(0)
  })

  it('warns prominently about truncated results', async () => {
    mockFetch((url) => (url.includes('catalogues') ? json([]) : json(makeResponse('truncated', 5))))
    renderApp()
    await userEvent.click(screen.getByRole('button', { name: 'Run query' }))
    const banner = await screen.findByTestId('banner-status')
    expect(banner).toHaveAttribute('data-status', 'truncated')
    expect(screen.getByLabelText('Validation warnings')).toHaveTextContent('Matching sources are missing')
  })

  it('reports a network failure without showing data', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'))
    renderApp()
    await userEvent.click(screen.getByRole('button', { name: 'Run query' }))
    const banner = await screen.findByTestId('banner-error')
    expect(banner).toHaveAttribute('data-kind', 'network')
    expect(banner).toHaveTextContent('never substitutes')
    expect(screen.getByTestId('welcome')).toBeInTheDocument()
  })

  it('reports a service timeout', async () => {
    mockFetch((url) => url.includes('catalogues') ? json([]) : json(
      { error: { type: 'service_timeout', message: 'Service did not respond in time', transient: true } }, 504))
    renderApp()
    await userEvent.click(screen.getByRole('button', { name: 'Run query' }))
    const banner = await screen.findByTestId('banner-error')
    expect(banner).toHaveAttribute('data-kind', 'timeout')
    expect(banner).toHaveTextContent('try again shortly')
  })

  it('shows the empty state', async () => {
    const empty = { ...makeResponse('empty', 0), rows: [] }
    mockFetch((url) => (url.includes('catalogues') ? json([]) : json(empty)))
    renderApp()
    await userEvent.click(screen.getByRole('button', { name: 'Run query' }))
    expect(await screen.findByTestId('banner-status')).toHaveAttribute('data-status', 'empty')
    expect(screen.getByText('No rows match the current filters.')).toBeInTheDocument()
  })

  it('selects a source from the table and shows its properties', async () => {
    mockFetch((url) => (url.includes('catalogues') ? json([]) : json(makeResponse('complete', 5))))
    renderApp()
    await userEvent.click(screen.getByRole('button', { name: 'Run query' }))
    await screen.findByRole('tab', { name: 'Results (5)' })
    await userEvent.click(screen.getByText('65225812899614336'))
    expect(screen.getByTestId('selected-id')).toHaveTextContent('Gaia DR3 65225812899614336')
    // keyboard: arrow down moves the selection
    await userEvent.keyboard('{ArrowDown}')
    await waitFor(() => expect(screen.getByTestId('selected-id')).toHaveTextContent('65225812899615360'))
  })

  it('filters the table', async () => {
    mockFetch((url) => (url.includes('catalogues') ? json([]) : json(makeResponse('complete', 5))))
    renderApp()
    await userEvent.click(screen.getByRole('button', { name: 'Run query' }))
    await screen.findByRole('tab', { name: 'Results (5)' })
    await userEvent.click(screen.getByLabelText('has parallax'))
    expect(screen.getByTestId('table-count')).toHaveTextContent('4 of 5 rows')
  })

  it('exposes exports and the reproducibility bundle', async () => {
    mockFetch((url) => (url.includes('catalogues') ? json([]) : json(makeResponse('complete', 5))))
    renderApp()
    await userEvent.click(screen.getByRole('button', { name: 'Run query' }))
    await screen.findByRole('tab', { name: 'Results (5)' })
    await userEvent.click(screen.getByRole('tab', { name: 'Export' }))
    const link = screen.getByTestId('bundle-link')
    expect(link).toHaveAttribute('href', '/api/results/0f8fad5b-d9cb-469f-a165-70867728950e/bundle')
    expect(screen.getByRole('link', { name: /VOTable/ })).toHaveAttribute('href', expect.stringContaining('format=votable'))
    link.addEventListener('click', (e) => e.preventDefault())
    await userEvent.click(link)
    expect(await screen.findByTestId('toast')).toHaveTextContent('download started')
  })

  it('exports selected rows as CSV', async () => {
    mockFetch((url) => (url.includes('catalogues') ? json([]) : json(makeResponse('complete', 5))))
    const created: Blob[] = []
    URL.createObjectURL = vi.fn((b: Blob) => { created.push(b); return 'blob:x' }) as typeof URL.createObjectURL
    URL.revokeObjectURL = vi.fn()
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    renderApp()
    await userEvent.click(screen.getByRole('button', { name: 'Run query' }))
    await screen.findByRole('tab', { name: 'Results (5)' })
    const exportBtn = screen.getByRole('button', { name: 'Export selected (CSV)' })
    expect(exportBtn).toBeDisabled()
    await userEvent.click(screen.getByLabelText('Select source 65225812899614336'))
    await userEvent.click(exportBtn)
    const text = await created[0].text()
    expect(text).toContain('65225812899614336')
    expect(text.trim().split('\n')).toHaveLength(3)
  })

  it('supports keyboard navigation between result tabs', async () => {
    mockFetch((url) => (url.includes('catalogues') ? json([]) : json(makeResponse('complete', 5))))
    renderApp()
    await userEvent.click(screen.getByRole('button', { name: 'Run query' }))
    const tab = await screen.findByRole('tab', { name: 'Results (5)' })
    tab.focus()
    await userEvent.keyboard('{ArrowRight}{ArrowRight}')
    expect(screen.getByRole('tab', { name: 'ADQL' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByTestId('adql')).toHaveTextContent('SELECT TOP 101')
    const tablist = screen.getByRole('tablist')
    expect(within(tablist).getAllByRole('tab')).toHaveLength(5)
  })

  it('toggles the theme', async () => {
    mockFetch(() => json([]))
    renderApp()
    await userEvent.click(screen.getByRole('button', { name: /Switch to light theme/ }))
    expect(document.documentElement.classList.contains('dark')).toBe(false)
  })
})
