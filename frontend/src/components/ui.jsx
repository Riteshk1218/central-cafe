// Central Cafe design system: reusable, accessible building blocks used by every panel.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { AlertTriangle, CheckCircle2, ChevronLeft, ChevronRight, Info, Loader2, Lock, Search, X } from 'lucide-react'
import { Link } from 'react-router-dom'

export const cx = (...c) => c.filter(Boolean).join(' ')

/* ------------------------------------------------------------------ Button */
const BTN = {
  primary: 'bg-brand-700 text-white hover:bg-brand-800 shadow-sm',
  secondary: 'bg-white text-slate-700 border border-slate-300 hover:bg-slate-50',
  danger: 'bg-red-600 text-white hover:bg-red-700',
  ghost: 'text-slate-600 hover:bg-slate-100',
  soft: 'bg-brand-50 text-brand-800 hover:bg-brand-100',
  warning: 'bg-amber-500 text-white hover:bg-amber-600',
}
const SIZE = { sm: 'h-8 px-3 text-sm', md: 'h-10 px-4 text-sm', lg: 'h-12 px-5 text-base', icon: 'h-9 w-9' }

export function Button({ variant = 'primary', size = 'md', loading, icon: Icon, children, className, ...props }) {
  return (
    <button
      type="button"
      {...props}
      disabled={props.disabled || loading}
      className={cx('inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed select-none',
        BTN[variant], SIZE[size], className)}
    >
      {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : Icon ? <Icon className="h-4 w-4 shrink-0" aria-hidden /> : null}
      {children}
    </button>
  )
}

/* ------------------------------------------------------------------ Card */
export function Card({ title, actions, children, className, padded = true, subtitle }) {
  return (
    <section className={cx('bg-white rounded-xl border border-slate-200 shadow-sm', className)}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-3 px-5 py-3.5 border-b border-slate-100">
          <div>
            {title && <h2 className="font-semibold text-slate-800">{title}</h2>}
            {subtitle && <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>}
          </div>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={padded ? 'p-5' : ''}>{children}</div>
    </section>
  )
}

export function StatCard({ label, value, hint, icon: Icon, tone = 'brand', to }) {
  const tones = { brand: 'bg-brand-50 text-brand-700', amber: 'bg-amber-50 text-amber-700', yellow: 'bg-amber-50 text-amber-700', orange: 'bg-orange-50 text-orange-700', red: 'bg-red-50 text-red-700',
    blue: 'bg-blue-50 text-blue-700', slate: 'bg-slate-100 text-slate-700', green: 'bg-green-50 text-green-700', purple: 'bg-purple-50 text-purple-700' }
  const inner = (
    <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 flex items-start gap-3 h-full hover:border-brand-300 transition-colors">
      {Icon && <div className={cx('rounded-lg p-2.5', tones[tone])}><Icon className="h-5 w-5" aria-hidden /></div>}
      <div className="min-w-0">
        <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">{label}</p>
        <p className="text-2xl font-semibold text-slate-900 mt-0.5 truncate">{value}</p>
        {hint && <p className="text-xs text-slate-500 mt-0.5">{hint}</p>}
      </div>
    </div>
  )
  return to ? <Link to={to} className="block">{inner}</Link> : inner
}

/* ------------------------------------------------------------------ Forms */
export function Field({ label, hint, error, children, required, className }) {
  return (
    <label className={cx('block', className)}>
      {label && <span className="block text-sm font-medium text-slate-700 mb-1">{label}{required && <span className="text-red-500"> *</span>}</span>}
      {children}
      {hint && !error && <span className="block text-xs text-slate-500 mt-1">{hint}</span>}
      {error && <span className="block text-xs text-red-600 mt-1" role="alert">{Array.isArray(error) ? error[0] : String(error)}</span>}
    </label>
  )
}

const inputCls = 'w-full rounded-lg border border-slate-300 bg-white px-3 h-10 text-sm placeholder:text-slate-400 focus:border-brand-600 focus:ring-2 focus:ring-brand-100 outline-none disabled:bg-slate-100'

export function Input({ className, ...props }) {
  return <input {...props} className={cx(inputCls, className)} />
}
export function Textarea({ className, ...props }) {
  return <textarea rows={3} {...props} className={cx(inputCls, 'h-auto py-2', className)} />
}
export function Select({ options = [], placeholder, className, ...props }) {
  return (
    <select {...props} className={cx(inputCls, 'pr-8', className)}>
      {placeholder !== undefined && <option value="">{placeholder}</option>}
      {options.map((o) => (typeof o === 'object'
        ? <option key={o.value} value={o.value}>{o.label}</option>
        : <option key={o} value={o}>{o}</option>))}
    </select>
  )
}
export function Toggle({ checked, onChange, label, hint, disabled }) {
  return (
    <label className={cx('flex items-start gap-3 cursor-pointer', disabled && 'opacity-50')}>
      <button type="button" role="switch" aria-checked={!!checked} disabled={disabled} onClick={() => onChange(!checked)}
        className={cx('relative mt-0.5 h-6 w-11 shrink-0 rounded-full transition-colors', checked ? 'bg-brand-600' : 'bg-slate-300')}>
        <span className={cx('absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform', checked ? 'translate-x-5' : 'translate-x-0.5')} />
      </button>
      {(label || hint) && <span><span className="block text-sm font-medium text-slate-700">{label}</span>{hint && <span className="block text-xs text-slate-500">{hint}</span>}</span>}
    </label>
  )
}

/* ------------------------------------------------------------------ Badges & status */
const BADGE = {
  green: 'bg-green-100 text-green-800', red: 'bg-red-100 text-red-800', yellow: 'bg-yellow-100 text-yellow-800',
  blue: 'bg-blue-100 text-blue-800', orange: 'bg-orange-100 text-orange-800', slate: 'bg-slate-100 text-slate-700',
  dark: 'bg-slate-700 text-white', brand: 'bg-brand-100 text-brand-800', purple: 'bg-purple-100 text-purple-800',
}
export function Badge({ tone = 'slate', children, className }) {
  return <span className={cx('inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap', BADGE[tone], className)}>{children}</span>
}

const STATUS_TONES = {
  new: 'blue', accepted: 'purple', preparing: 'orange', ready: 'green', served: 'brand', completed: 'slate', cancelled: 'red',
  unpaid: 'red', partial: 'yellow', paid: 'green', refunded: 'slate', partially_refunded: 'yellow',
  pending: 'yellow', approved: 'green', rejected: 'red', active: 'green', trial: 'blue', grace: 'orange', expired: 'red',
  suspended: 'red', open: 'blue', in_progress: 'orange', resolved: 'green', closed: 'slate', booked: 'yellow',
}
export function StatusBadge({ status, label }) {
  return <Badge tone={STATUS_TONES[status] || 'slate'}>{label || (status || '').replace(/_/g, ' ')}</Badge>
}

/* ------------------------------------------------------------------ Feedback */
export function Spinner({ label = 'Loading...' }) {
  return <div className="flex items-center justify-center gap-2 py-12 text-slate-500" role="status"><Loader2 className="h-5 w-5 animate-spin" />{label}</div>
}
export function EmptyState({ icon: Icon = Info, title, text, action }) {
  return (
    <div className="text-center py-12 px-4">
      <div className="mx-auto h-12 w-12 rounded-full bg-slate-100 flex items-center justify-center text-slate-400"><Icon className="h-6 w-6" /></div>
      <h3 className="mt-3 font-medium text-slate-800">{title}</h3>
      {text && <p className="mt-1 text-sm text-slate-500 max-w-sm mx-auto">{text}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}
export function ErrorBox({ error, onRetry }) {
  if (!error) return null
  if (error.isUpgrade) return <UpgradeNotice message={error.message} />
  return (
    <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800 flex items-start gap-2" role="alert">
      <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0" />
      <div className="flex-1">{error.message || String(error)}</div>
      {onRetry && <button className="underline" onClick={() => onRetry()}>Retry</button>}
    </div>
  )
}
export function UpgradeNotice({ message, compact }) {
  return (
    <div className={cx('rounded-xl border border-amber-200 bg-gradient-to-r from-amber-50 to-orange-50 text-amber-900 flex items-start gap-3', compact ? 'p-3 text-sm' : 'p-5')}>
      <div className="rounded-lg bg-amber-100 p-2"><Lock className="h-5 w-5" /></div>
      <div className="flex-1">
        <p className="font-semibold">Upgrade to unlock</p>
        <p className="text-sm mt-0.5">{message || 'This feature is not included in your current plan.'}</p>
        <Link to="/app/subscription" className="inline-block mt-2 text-sm font-medium text-brand-800 underline">See plans and upgrade</Link>
      </div>
    </div>
  )
}
export function Alert({ tone = 'info', children }) {
  const t = { info: 'bg-blue-50 border-blue-200 text-blue-900', warning: 'bg-amber-50 border-amber-200 text-amber-900',
    success: 'bg-green-50 border-green-200 text-green-900', error: 'bg-red-50 border-red-200 text-red-900' }
  return <div className={cx('rounded-lg border p-3 text-sm', t[tone])}>{children}</div>
}

/* ------------------------------------------------------------------ Toasts */
const ToastCtx = createContext(null)
export function ToastProvider({ children }) {
  const [items, setItems] = useState([])
  const push = useCallback((message, tone = 'success') => {
    const id = Math.random()
    setItems((x) => [...x, { id, message, tone }])
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), tone === 'error' ? 6000 : 3500)
  }, [])
  const api = useMemo(() => ({
    success: (m) => push(m, 'success'),
    error: (e) => push(e?.message || String(e), 'error'),
    info: (m) => push(m, 'info'),
  }), [push])
  return (
    <ToastCtx.Provider value={api}>
      {children}
      <div className="fixed bottom-4 right-4 z-[100] space-y-2 w-[min(92vw,380px)]" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={cx('flex items-start gap-2 rounded-lg px-4 py-3 shadow-lg text-sm text-white',
            t.tone === 'error' ? 'bg-red-600' : t.tone === 'info' ? 'bg-slate-800' : 'bg-green-600')}>
            {t.tone === 'error' ? <AlertTriangle className="h-4 w-4 mt-0.5" /> : <CheckCircle2 className="h-4 w-4 mt-0.5" />}
            <span className="flex-1">{t.message}</span>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}
export const useToast = () => useContext(ToastCtx)

/* ------------------------------------------------------------------ Dialogs */
export function Modal({ open, onClose, title, children, footer, size = 'md' }) {
  const ref = useRef(null)
  const bodyRef = useRef(null)
  // Keep the latest onClose without re-running the focus effect on every render
  // (callers often pass an inline function, which used to steal focus after each keystroke).
  const closeRef = useRef(onClose)
  useEffect(() => { closeRef.current = onClose }, [onClose])
  useEffect(() => {
    if (!open) return
    const onKey = (e) => e.key === 'Escape' && closeRef.current?.()
    document.addEventListener('keydown', onKey)
    // Focus the first form field once, when the dialog opens. Never the header's close button.
    const first = bodyRef.current?.querySelector('input:not([type=hidden]):not([disabled]),select:not([disabled]),textarea:not([disabled])')
    if (first) first.focus()
    else ref.current?.focus()
    return () => document.removeEventListener('keydown', onKey)
  }, [open])
  if (!open) return null
  const w = { sm: 'max-w-md', md: 'max-w-lg', lg: 'max-w-3xl', xl: 'max-w-5xl' }[size]
  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-slate-900/50 p-0 sm:p-4" onMouseDown={(e) => e.target === e.currentTarget && onClose?.()}>
      <div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title} className={cx('outline-none bg-white w-full rounded-t-2xl sm:rounded-2xl shadow-xl max-h-[92vh] flex flex-col', w)}>
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100">
          <h3 className="font-semibold text-slate-900">{title}</h3>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100" aria-label="Close"><X className="h-5 w-5" /></button>
        </div>
        <div ref={bodyRef} className="p-5 overflow-y-auto scroll-thin">{children}</div>
        {footer && <div className="px-5 py-3 border-t border-slate-100 flex justify-end gap-2 bg-slate-50 rounded-b-2xl">{footer}</div>}
      </div>
    </div>
  )
}

export function Drawer({ open, onClose, title, children, footer, width = 'max-w-md' }) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-slate-900/30" onMouseDown={(e) => e.target === e.currentTarget && onClose?.()}>
      <aside className={cx('bg-white w-full h-full shadow-2xl flex flex-col', width)} role="dialog" aria-label={title}>
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100">
          <h3 className="font-semibold text-slate-900">{title}</h3>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100" aria-label="Close"><X className="h-5 w-5" /></button>
        </div>
        <div className="flex-1 overflow-y-auto scroll-thin p-5">{children}</div>
        {footer && <div className="px-5 py-3 border-t border-slate-100 bg-slate-50">{footer}</div>}
      </aside>
    </div>
  )
}

const ConfirmCtx = createContext(null)
export function ConfirmProvider({ children }) {
  const [state, setState] = useState(null)
  const confirm = useCallback((opts) => new Promise((resolve) => setState({ ...opts, resolve })), [])
  const close = (v) => { state?.resolve(v); setState(null) }
  const [text, setText] = useState('')
  return (
    <ConfirmCtx.Provider value={confirm}>
      {children}
      <Modal open={!!state} onClose={() => close(false)} title={state?.title || 'Are you sure?'} size="sm"
        footer={<>
          <Button variant="secondary" onClick={() => close(false)}>Cancel</Button>
          <Button variant={state?.tone || 'danger'} onClick={() => { close(state?.input ? text || false : true); setText('') }}
            disabled={state?.input && state?.required && !text}>{state?.confirmText || 'Confirm'}</Button>
        </>}>
        <p className="text-sm text-slate-600">{state?.message}</p>
        {state?.input && <Textarea className="mt-3" placeholder={state.input} value={text} onChange={(e) => setText(e.target.value)} />}
      </Modal>
    </ConfirmCtx.Provider>
  )
}
export const useConfirm = () => useContext(ConfirmCtx)

/* ------------------------------------------------------------------ Layout helpers */
export function PageHeader({ title, subtitle, actions, back }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 mb-5">
      <div className="min-w-0">
        {back && <Link to={back} className="inline-flex items-center text-sm text-slate-500 hover:text-slate-800 mb-1"><ChevronLeft className="h-4 w-4" />Back</Link>}
        <h1 className="text-xl sm:text-2xl font-semibold text-slate-900">{title}</h1>
        {subtitle && <p className="text-sm text-slate-500 mt-1">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

export function Tabs({ tabs, value, onChange, className }) {
  return (
    <div className={cx('flex gap-1 overflow-x-auto scroll-thin border-b border-slate-200', className)} role="tablist">
      {tabs.map((t) => {
        const v = typeof t === 'object' ? t.value : t
        const l = typeof t === 'object' ? t.label : t
        return (
          <button key={v} role="tab" aria-selected={value === v} onClick={() => onChange(v)}
            className={cx('px-4 py-2.5 text-sm font-medium whitespace-nowrap border-b-2 -mb-px transition-colors',
              value === v ? 'border-brand-600 text-brand-800' : 'border-transparent text-slate-500 hover:text-slate-800')}>
            {l}{typeof t === 'object' && t.count !== undefined && <span className="ml-1.5 rounded-full bg-slate-100 px-1.5 text-xs">{t.count}</span>}
          </button>
        )
      })}
    </div>
  )
}

export function SearchBox({ value, onChange, placeholder = 'Search...', className }) {
  return (
    <div className={cx('relative', className)}>
      <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" aria-hidden />
      <Input value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} className="pl-9" aria-label={placeholder} />
    </div>
  )
}

/* ------------------------------------------------------------------ Data table */
export function DataTable({ columns, rows, onRowClick, empty = 'Nothing here yet.', sortable = true, rowKey = 'id' }) {
  const [sort, setSort] = useState(null)
  const sorted = useMemo(() => {
    if (!sort || !rows) return rows || []
    const col = columns.find((c) => c.key === sort.key)
    const val = col?.sortValue || ((r) => r[sort.key])
    return [...rows].sort((a, b) => {
      const x = val(a), y = val(b)
      const n = typeof x === 'number' || (!isNaN(parseFloat(x)) && isFinite(x)) ? parseFloat(x) - parseFloat(y) : String(x ?? '').localeCompare(String(y ?? ''))
      return sort.dir === 'asc' ? n : -n
    })
  }, [rows, sort, columns])
  if (!rows?.length) return <EmptyState title={empty} />
  return (
    <div className="overflow-x-auto scroll-thin">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs uppercase tracking-wide text-slate-500 border-b border-slate-200">
            {columns.map((c) => (
              <th key={c.key} className={cx('px-3 py-2.5 font-medium whitespace-nowrap', c.align === 'right' && 'text-right')}>
                {sortable && c.sort !== false ? (
                  <button className="hover:text-slate-800" onClick={() => setSort((s) => ({ key: c.key, dir: s?.key === c.key && s.dir === 'asc' ? 'desc' : 'asc' }))}>
                    {c.label}{sort?.key === c.key ? (sort.dir === 'asc' ? ' ▲' : ' ▼') : ''}
                  </button>
                ) : c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sorted.map((r, i) => (
            <tr key={r[rowKey] ?? i} onClick={onRowClick ? () => onRowClick(r) : undefined}
              className={cx('border-b border-slate-100 last:border-0', onRowClick && 'cursor-pointer hover:bg-slate-50')}>
              {columns.map((c) => (
                <td key={c.key} className={cx('px-3 py-2.5 align-middle', c.align === 'right' && 'text-right', c.className)}>
                  {c.render ? c.render(r) : r[c.key] ?? '-'}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Pagination({ page, count, pageSize = 25, onChange }) {
  const pages = Math.max(1, Math.ceil((count || 0) / pageSize))
  if (pages <= 1) return null
  return (
    <div className="flex items-center justify-between pt-3 text-sm text-slate-600">
      <span>Page {page} of {pages} ({count} total)</span>
      <div className="flex gap-1">
        <Button size="sm" variant="secondary" icon={ChevronLeft} disabled={page <= 1} onClick={() => onChange(page - 1)}>Prev</Button>
        <Button size="sm" variant="secondary" disabled={page >= pages} onClick={() => onChange(page + 1)}>Next <ChevronRight className="h-4 w-4" /></Button>
      </div>
    </div>
  )
}

export function Tooltip({ text, children }) {
  return (
    <span className="relative group inline-flex">
      {children}
      <span role="tooltip" className="pointer-events-none absolute bottom-full left-1/2 -translate-x-1/2 mb-1 whitespace-nowrap rounded bg-slate-800 px-2 py-1 text-xs text-white opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 transition-opacity z-30">{text}</span>
    </span>
  )
}

export function FoodTypeDot({ type }) {
  const color = type === 'non_veg' ? 'border-red-600 text-red-600' : type === 'egg' ? 'border-amber-500 text-amber-500' : 'border-green-600 text-green-600'
  const label = type === 'non_veg' ? 'Non-veg' : type === 'egg' ? 'Contains egg' : 'Veg'
  return <span title={label} aria-label={label} className={cx('inline-flex h-4 w-4 items-center justify-center border-2 rounded-sm shrink-0', color)}><span className="h-1.5 w-1.5 rounded-full bg-current" /></span>
}
