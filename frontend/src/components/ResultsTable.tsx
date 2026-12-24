import { useMemo, useRef, useState } from 'react'
import {
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
  type VisibilityState,
} from '@tanstack/react-table'
import { useVirtualizer } from '@tanstack/react-virtual'
import type { ColumnInfo, SourceRow } from '../types'
import { COL, displayUnit, downloadText, formatValue, num, rowsToCsv } from '../lib/science'
import { Button } from './ui'

interface Props {
  rows: SourceRow[]
  columns: ColumnInfo[]
  activeId: string | null
  onActivate: (id: string) => void
  selected: Set<string>
  onSelectedChange: (s: Set<string>) => void
  queryId: string
}

type Filter = { text: string; hasParallax: boolean; gMax: string }

const ROW_H = 26

export function ResultsTable({ rows, columns, activeId, onActivate, selected, onSelectedChange, queryId }: Props) {
  const [sorting, setSorting] = useState<SortingState>([])
  const [visibility, setVisibility] = useState<VisibilityState>({ [COL.plxErr]: false })
  const [filter, setFilter] = useState<Filter>({ text: '', hasParallax: false, gMax: '' })
  const scroller = useRef<HTMLDivElement>(null)

  const filtered = useMemo(() => {
    const g = filter.gMax.trim() === '' ? null : Number(filter.gMax)
    const t = filter.text.trim()
    return rows.filter((r) => {
      if (t && !r[COL.id].includes(t)) return false
      if (filter.hasParallax && num(r[COL.plx]) === null) return false
      if (g !== null && Number.isFinite(g)) {
        const v = num(r[COL.g])
        if (v === null || v > g) return false
      }
      return true
    })
  }, [rows, filter])

  const defs = useMemo<ColumnDef<SourceRow>[]>(
    () => [
      {
        id: '_select',
        header: () => (
          <input
            type="checkbox"
            aria-label="Select all filtered rows"
            checked={filtered.length > 0 && filtered.every((r) => selected.has(r[COL.id]))}
            onChange={(e) => {
              const next = new Set(selected)
              for (const r of filtered) {
                if (e.target.checked) next.add(r[COL.id])
                else next.delete(r[COL.id])
              }
              onSelectedChange(next)
            }}
          />
        ),
        cell: ({ row }) => (
          <input
            type="checkbox"
            aria-label={`Select source ${row.original[COL.id]}`}
            checked={selected.has(row.original[COL.id])}
            onClick={(e) => e.stopPropagation()}
            onChange={(e) => {
              const next = new Set(selected)
              if (e.target.checked) next.add(row.original[COL.id])
              else next.delete(row.original[COL.id])
              onSelectedChange(next)
            }}
          />
        ),
        size: 32,
        enableSorting: false,
        enableHiding: false,
      },
      ...columns.map<ColumnDef<SourceRow>>((c) => ({
        id: c.name,
        accessorFn: (r) => r[c.name],
        header: () => (
          <span title={c.description ?? undefined}>
            {c.name}
            {displayUnit(c) && <span className="block font-normal normal-case text-muted">[{displayUnit(c)}]</span>}
          </span>
        ),
        cell: (info) => {
          const v = info.getValue()
          if (v === null || v === undefined) return <span className="text-muted" title="No value in the catalogue">—</span>
          return c.name === COL.id ? <span className="font-mono">{String(v)}</span> : formatValue(c.name, v)
        },
        // Nulls always sort last, whatever the direction.
        sortUndefined: 'last',
        sortingFn: c.name === COL.id
          ? (a, b) => {
              const x = BigInt(a.original[COL.id])
              const y = BigInt(b.original[COL.id])
              return x < y ? -1 : x > y ? 1 : 0
            }
          : 'basic',
        size: c.name === COL.id ? 168 : Math.max(84, c.name.length * 7 + 28),
      })),
    ],
    [columns, filtered, selected, onSelectedChange],
  )

  const data = useMemo(
    () => filtered.map((r) => {
      // TanStack's sortUndefined handles undefined, so map nulls to undefined for sorting.
      const o: Record<string, unknown> = {}
      for (const k in r) o[k] = r[k] === null ? undefined : r[k]
      o[COL.id] = r[COL.id]
      return o as SourceRow
    }),
    [filtered],
  )

  const table = useReactTable({
    data,
    columns: defs,
    state: { sorting, columnVisibility: visibility },
    onSortingChange: setSorting,
    onColumnVisibilityChange: setVisibility,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getRowId: (r) => r[COL.id],
  })

  const tableRows = table.getRowModel().rows
  const virtual = useVirtualizer({
    count: tableRows.length,
    getScrollElement: () => scroller.current,
    estimateSize: () => ROW_H,
    overscan: 12,
    // first paint before the scroll container is measured (also used by jsdom tests)
    initialRect: { width: 1000, height: 400 },
  })

  const exportSelected = () => {
    const chosen = rows.filter((r) => selected.has(r[COL.id]))
    downloadText(`skyquery_${queryId.slice(0, 8)}_selected.csv`, rowsToCsv(chosen, columns))
  }

  const visibleCols = table.getVisibleLeafColumns()
  const gridTemplate = visibleCols.map((c) => `${c.getSize()}px`).join(' ')
  const onKey = (e: React.KeyboardEvent, index: number) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      const next = Math.min(tableRows.length - 1, Math.max(0, index + (e.key === 'ArrowDown' ? 1 : -1)))
      onActivate(tableRows[next].id)
      virtual.scrollToIndex(next)
      requestAnimationFrame(() =>
        scroller.current?.querySelector<HTMLElement>(`[data-index="${next}"]`)?.focus(),
      )
    } else if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      onActivate(tableRows[index].id)
    }
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-3 py-1.5 text-xs">
        <label className="flex items-center gap-1">
          <span className="text-muted">source_id contains</span>
          <input
            aria-label="Filter by source_id"
            className="w-40 rounded border border-line bg-panel-2 px-1.5 py-0.5 font-mono text-xs"
            value={filter.text}
            onChange={(e) => setFilter({ ...filter, text: e.target.value.replace(/\D/g, '') })}
          />
        </label>
        <label className="flex items-center gap-1">
          <span className="text-muted">G ≤</span>
          <input
            aria-label="Maximum G magnitude"
            inputMode="decimal"
            className="w-14 rounded border border-line bg-panel-2 px-1.5 py-0.5 text-xs num"
            value={filter.gMax}
            onChange={(e) => setFilter({ ...filter, gMax: e.target.value })}
          />
        </label>
        <label className="flex items-center gap-1">
          <input type="checkbox" checked={filter.hasParallax}
            onChange={(e) => setFilter({ ...filter, hasParallax: e.target.checked })} />
          <span className="text-muted">has parallax</span>
        </label>
        <details className="relative">
          <summary className="cursor-pointer rounded border border-line px-2 py-0.5 text-muted">Columns</summary>
          <div className="absolute z-20 mt-1 grid max-h-64 w-56 gap-0.5 overflow-auto rounded border border-line bg-panel p-2 shadow-lg">
            {table.getAllLeafColumns().filter((c) => c.getCanHide()).map((c) => (
              <label key={c.id} className="flex items-center gap-1.5 font-mono text-[11px]">
                <input type="checkbox" checked={c.getIsVisible()} onChange={c.getToggleVisibilityHandler()} />
                {c.id}
              </label>
            ))}
          </div>
        </details>
        <span className="ml-auto text-muted num" aria-live="polite" data-testid="table-count">
          {tableRows.length} of {rows.length} rows · {selected.size} selected
        </span>
        <Button onClick={exportSelected} disabled={selected.size === 0}>Export selected (CSV)</Button>
      </div>

      <div ref={scroller} className="min-h-0 flex-1 overflow-auto" role="grid" aria-rowcount={tableRows.length + 1}
        aria-label="Query results">
        <div role="rowgroup" className="sticky top-0 z-10 border-b border-line bg-panel">
          {table.getHeaderGroups().map((hg) => (
            <div role="row" key={hg.id} className="grid" style={{ gridTemplateColumns: gridTemplate }}>
              {hg.headers.map((h) => {
                const sort = h.column.getIsSorted()
                return (
                  <div
                    role="columnheader"
                    key={h.id}
                    aria-sort={sort === 'asc' ? 'ascending' : sort === 'desc' ? 'descending' : 'none'}
                    className="px-2 py-1 text-left text-[11px] font-semibold text-ink"
                  >
                    {h.column.getCanSort() ? (
                      <button type="button" onClick={h.column.getToggleSortingHandler()} className="flex items-start gap-1 text-left hover:text-accent">
                        {flexRender(h.column.columnDef.header, h.getContext())}
                        <span aria-hidden="true" className="text-muted">{sort === 'asc' ? '▲' : sort === 'desc' ? '▼' : '↕'}</span>
                      </button>
                    ) : (
                      flexRender(h.column.columnDef.header, h.getContext())
                    )}
                  </div>
                )
              })}
            </div>
          ))}
        </div>
        <div role="rowgroup" style={{ height: virtual.getTotalSize(), position: 'relative' }}>
          {virtual.getVirtualItems().map((vi) => {
            const row = tableRows[vi.index]
            const active = row.id === activeId
            return (
              <div
                role="row"
                key={row.id}
                data-index={vi.index}
                aria-selected={active}
                tabIndex={active || (activeId === null && vi.index === 0) ? 0 : -1}
                onClick={() => onActivate(row.id)}
                onKeyDown={(e) => onKey(e, vi.index)}
                className={`absolute left-0 grid w-full cursor-pointer border-b border-line/50 text-xs num ${
                  active ? 'bg-accent-soft text-accent-strong' : 'hover:bg-panel-2'
                }`}
                style={{ gridTemplateColumns: gridTemplate, height: ROW_H, transform: `translateY(${vi.start}px)` }}
              >
                {row.getVisibleCells().map((cell) => (
                  <div role="gridcell" key={cell.id} className="truncate px-2 py-1">
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </div>
                ))}
              </div>
            )
          })}
        </div>
        {tableRows.length === 0 && <p className="p-4 text-xs text-muted">No rows match the current filters.</p>}
      </div>
    </div>
  )
}
