import '@testing-library/jest-dom/vitest'
import { afterEach, vi } from 'vitest'
import { cleanup } from '@testing-library/react'

// Aladin Lite needs WebGL2 and Plotly needs layout; neither exists in jsdom.
vi.mock('aladin-lite', () => {
  const catalog = () => ({ addSources: vi.fn(), add: vi.fn(), removeAll: vi.fn(), show: vi.fn(), hide: vi.fn() })
  const A = {
    init: Promise.resolve(),
    aladin: () => ({
      gotoRaDec: vi.fn(), setFoV: vi.fn(), getRaDec: () => [0, 0], getFov: () => [1, 1],
      addCatalog: vi.fn(), addOverlay: vi.fn(), on: vi.fn(), setImageSurvey: vi.fn(),
    }),
    catalog,
    graphicOverlay: catalog,
    source: (ra: number, dec: number, data: unknown) => ({ ra, dec, data }),
    circle: vi.fn(),
  }
  return { default: A }
})

vi.mock('plotly.js-cartesian-dist-min', () => ({ default: { react: vi.fn(), purge: vi.fn() } }))

Object.defineProperty(HTMLElement.prototype, 'offsetHeight', { configurable: true, value: 600 })
// jsdom has no layout: give elements a size so the virtualised table renders rows.
HTMLElement.prototype.getBoundingClientRect = function () {
  return { x: 0, y: 0, top: 0, left: 0, right: 1000, bottom: 600, width: 1000, height: 600, toJSON: () => ({}) } as DOMRect
}
class ResizeObserverStub {
  private cb: ResizeObserverCallback
  constructor(cb: ResizeObserverCallback) { this.cb = cb }
  observe(target: Element) {
    this.cb([{ target, contentRect: target.getBoundingClientRect(), borderBoxSize: [{ inlineSize: 1000, blockSize: 600 }] } as unknown as ResizeObserverEntry], this as unknown as ResizeObserver)
  }
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver = ResizeObserverStub as unknown as typeof ResizeObserver
Object.defineProperty(HTMLElement.prototype, 'offsetWidth', { configurable: true, value: 1000 })
Object.defineProperty(HTMLElement.prototype, 'clientHeight', { configurable: true, value: 600 })
Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, value: 1000 })

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  localStorage.clear()
})
