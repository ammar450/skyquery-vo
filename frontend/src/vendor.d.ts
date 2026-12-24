declare module 'plotly.js-cartesian-dist-min' {
  import Plotly from 'plotly.js'
  export default Plotly
}

/** Minimal typing of the Aladin Lite v3 API surface used by SkyQuery. */
declare module 'aladin-lite' {
  export interface AladinSource {
    data: Record<string, unknown>
    ra: number
    dec: number
    select?: () => void
    deselect?: () => void
  }
  export interface AladinCatalog {
    addSources(sources: AladinSource[]): void
    removeAll(): void
    show(): void
    hide(): void
  }
  export interface AladinOverlay {
    add(shape: unknown): void
    removeAll(): void
    show(): void
    hide(): void
  }
  export interface AladinInstance {
    gotoRaDec(ra: number, dec: number): void
    setFoV(fov: number): void
    getRaDec(): [number, number]
    getFov(): [number, number]
    addCatalog(c: AladinCatalog): void
    addOverlay(o: AladinOverlay): void
    on(event: string, cb: (...args: never[]) => void): void
    setImageSurvey?(id: string): void
  }
  interface AladinStatic {
    init: Promise<void>
    aladin(el: HTMLElement | string, options: Record<string, unknown>): AladinInstance
    catalog(options: Record<string, unknown>): AladinCatalog
    source(ra: number, dec: number, data?: Record<string, unknown>, options?: Record<string, unknown>): AladinSource
    graphicOverlay(options: Record<string, unknown>): AladinOverlay
    circle(ra: number, dec: number, radiusDeg: number, options?: Record<string, unknown>): unknown
  }
  const A: AladinStatic
  export default A
}
