import type { ReactNode } from 'react'
import type { ValidationStatus } from '../types'

export function Panel({ title, children, actions, className = '' }: {
  title?: ReactNode
  children: ReactNode
  actions?: ReactNode
  className?: string
}) {
  return (
    <section className={`border-b border-line ${className}`} aria-label={typeof title === 'string' ? title : undefined}>
      {title && (
        <header className="flex items-center justify-between px-3 pt-3 pb-1.5">
          <h2 className="text-[11px] font-semibold uppercase tracking-[0.08em] text-muted">{title}</h2>
          {actions}
        </header>
      )}
      <div className="px-3 pb-3">{children}</div>
    </section>
  )
}

export const STATUS_LABEL: Record<ValidationStatus, string> = {
  complete: 'Complete within query',
  truncated: 'Truncated by service',
  user_limited: 'Limited by row limit',
  empty: 'Empty result',
  validation_warning: 'Validation warning',
  unknown: 'Completeness unknown',
  failed: 'Failed',
}

const STATUS_STYLE: Record<ValidationStatus, string> = {
  complete: 'text-ok border-ok/50 bg-ok/10',
  empty: 'text-info border-info/50 bg-info/10',
  user_limited: 'text-warn border-warn/50 bg-warn/10',
  truncated: 'text-err border-err/60 bg-err/10',
  validation_warning: 'text-warn border-warn/50 bg-warn/10',
  unknown: 'text-warn border-warn/50 bg-warn/10',
  failed: 'text-err border-err/60 bg-err/10',
}

const STATUS_ICON: Record<ValidationStatus, string> = {
  complete: '✓',
  empty: '∅',
  user_limited: '⊤',
  truncated: '✕',
  validation_warning: '!',
  unknown: '?',
  failed: '✕',
}

export function StatusBadge({ status }: { status: ValidationStatus }) {
  return (
    <span
      data-testid="status-badge"
      data-status={status}
      className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-xs font-medium ${STATUS_STYLE[status]}`}
    >
      <span aria-hidden="true" className="font-mono">{STATUS_ICON[status]}</span>
      {STATUS_LABEL[status]}
    </span>
  )
}

export function KeyValue({ items }: { items: [ReactNode, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
      {items.map(([k, v], i) => (
        <div key={i} className="contents">
          <dt className="text-muted whitespace-nowrap">{k}</dt>
          <dd className="num min-w-0 break-words text-ink">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

export function Button({
  children, variant = 'secondary', className = '', ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'ghost' }) {
  const styles = {
    primary: 'bg-accent text-bg hover:bg-accent-strong font-semibold disabled:opacity-50',
    secondary: 'border border-line bg-panel-2 text-ink hover:border-accent disabled:opacity-50',
    ghost: 'text-muted hover:text-ink',
  }[variant]
  return (
    <button className={`rounded px-2.5 py-1.5 text-xs transition-colors disabled:cursor-not-allowed ${styles} ${className}`} {...props}>
      {children}
    </button>
  )
}
