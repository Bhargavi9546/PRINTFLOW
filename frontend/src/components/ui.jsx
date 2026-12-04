import { useEffect, useState, useCallback } from 'react'
import { Loader2, X, Inbox, AlertTriangle, CheckCircle2 } from 'lucide-react'

export const STATUS_STYLE = {
  'New Enquiry': 'bg-slate-100 text-slate-700', 'Collecting Requirements': 'bg-sky-50 text-sky-700',
  'Awaiting Quotation': 'bg-sky-50 text-sky-700', 'Awaiting Customer Confirmation': 'bg-amber-50 text-amber-700',
  'Awaiting Owner Approval': 'bg-violet-50 text-violet-700', 'Design Pending': 'bg-pink-50 text-pink-700',
  'Approved for Production': 'bg-indigo-50 text-indigo-700', 'In Production': 'bg-blue-50 text-blue-700',
  'Quality Check': 'bg-cyan-50 text-cyan-700', 'Ready for Collection': 'bg-emerald-50 text-emerald-700',
  'Dispatched': 'bg-teal-50 text-teal-700', 'Completed': 'bg-green-50 text-green-700', 'Cancelled': 'bg-rose-50 text-rose-700',
  'In Stock': 'bg-green-50 text-green-700', 'Low Stock': 'bg-amber-50 text-amber-700', 'Out of Stock': 'bg-rose-50 text-rose-700',
  'Paid': 'bg-green-50 text-green-700', 'Partially Paid': 'bg-amber-50 text-amber-700', 'Pending': 'bg-rose-50 text-rose-700', 'Refunded': 'bg-slate-100 text-slate-700',
  'Delivered': 'bg-teal-50 text-teal-700', 'Scheduled': 'bg-slate-100 text-slate-700', 'In Progress': 'bg-blue-50 text-blue-700', 'Done': 'bg-green-50 text-green-700',
  'Received': 'bg-green-50 text-green-700', 'Approved': 'bg-green-50 text-green-700', 'Changes requested': 'bg-amber-50 text-amber-700', 'Pending review': 'bg-slate-100 text-slate-700',
  'urgent': 'bg-rose-50 text-rose-700', 'Owner': 'bg-violet-50 text-violet-700', 'Manager': 'bg-indigo-50 text-indigo-700', 'Order Staff': 'bg-sky-50 text-sky-700', 'Production Staff': 'bg-amber-50 text-amber-700',
}

export function Badge({ children, className = '' }) {
  return <span className={`inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${STATUS_STYLE[children] || 'bg-slate-100 text-slate-700'} ${className}`}>{children}</span>
}

export function Button({ children, variant = 'primary', loading, className = '', size = 'md', ...p }) {
  const v = {
    primary: 'bg-indigo-600 text-white hover:bg-indigo-700 shadow-sm',
    secondary: 'bg-white text-slate-700 border border-slate-300 hover:bg-slate-50',
    danger: 'bg-rose-600 text-white hover:bg-rose-700', success: 'bg-emerald-600 text-white hover:bg-emerald-700',
    ghost: 'text-slate-600 hover:bg-slate-100',
  }[variant]
  const s = size === 'sm' ? 'px-2.5 py-1.5 text-xs' : 'px-4 py-2 text-sm'
  return (
    <button {...p} disabled={loading || p.disabled}
      className={`inline-flex items-center justify-center gap-2 rounded-lg font-medium transition disabled:opacity-50 disabled:cursor-not-allowed ${s} ${v} ${className}`}>
      {loading && <Loader2 className="h-4 w-4 animate-spin" />}{children}
    </button>
  )
}

export const Card = ({ children, className = '', ...p }) => <div className={`card ${className}`} {...p}>{children}</div>

export function CardHeader({ title, subtitle, action, icon: Icon }) {
  return (
    <div className="flex items-start justify-between gap-3 border-b border-slate-100 px-5 py-4">
      <div className="flex items-center gap-2.5">
        {Icon && <div className="rounded-lg bg-indigo-50 p-1.5 text-indigo-600"><Icon className="h-4 w-4" /></div>}
        <div><h3 className="text-sm font-semibold text-slate-900">{title}</h3>{subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}</div>
      </div>
      {action}
    </div>
  )
}

export const Spinner = ({ label = 'Loading…' }) => (
  <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500"><Loader2 className="h-5 w-5 animate-spin text-indigo-500" />{label}</div>
)

export const Empty = ({ title = 'Nothing here yet', text, icon: Icon = Inbox }) => (
  <div className="flex flex-col items-center justify-center py-12 text-center">
    <div className="mb-3 rounded-full bg-slate-100 p-3"><Icon className="h-6 w-6 text-slate-400" /></div>
    <p className="text-sm font-medium text-slate-700">{title}</p>{text && <p className="mt-1 max-w-sm text-xs text-slate-500">{text}</p>}
  </div>
)

export const ErrorBox = ({ error }) => error ? (
  <div className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />{String(error)}</div>
) : null

export function Modal({ open, onClose, title, children, wide }) {
  useEffect(() => {
    const k = (e) => e.key === 'Escape' && onClose()
    if (open) window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-900/40 p-4 backdrop-blur-[1px]" onMouseDown={onClose}>
      <div className={`fade-in my-8 w-full ${wide ? 'max-w-5xl' : 'max-w-lg'} rounded-xl bg-white shadow-xl`} onMouseDown={e => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
          <h3 className="font-semibold text-slate-900">{title}</h3>
          <button onClick={onClose} className="rounded-md p-1 text-slate-400 hover:bg-slate-100"><X className="h-5 w-5" /></button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  )
}

export function Stat({ label, value, icon: Icon, tone = 'indigo', hint }) {
  const tones = { indigo: 'bg-indigo-50 text-indigo-600', violet: 'bg-violet-50 text-violet-600', amber: 'bg-amber-50 text-amber-600',
    green: 'bg-emerald-50 text-emerald-600', sky: 'bg-sky-50 text-sky-600', rose: 'bg-rose-50 text-rose-600', slate: 'bg-slate-100 text-slate-600' }
  return (
    <Card className="p-4">
      <div className="flex items-center justify-between"><p className="text-xs font-medium text-slate-500">{label}</p>
        {Icon && <div className={`rounded-lg p-1.5 ${tones[tone]}`}><Icon className="h-4 w-4" /></div>}</div>
      <p className="mt-2 text-2xl font-semibold tracking-tight text-slate-900">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-slate-500">{hint}</p>}
    </Card>
  )
}

export function Toast({ toast }) {
  if (!toast) return null
  const ok = toast.type !== 'error'
  return (
    <div className={`fade-in fixed bottom-5 right-5 z-[60] flex max-w-sm items-start gap-2 rounded-lg px-4 py-3 text-sm text-white shadow-lg ${ok ? 'bg-slate-900' : 'bg-rose-600'}`}>
      {ok ? <CheckCircle2 className="mt-0.5 h-4 w-4 text-emerald-400" /> : <AlertTriangle className="mt-0.5 h-4 w-4" />}{toast.msg}
    </div>
  )
}

export function useToast() {
  const [toast, setToast] = useState(null)
  const show = useCallback((msg, type = 'ok') => { setToast({ msg, type }); setTimeout(() => setToast(null), 3500) }, [])
  return [toast, show]
}

// Load data from an async function, with loading + error state and a reload()
export function useLoad(fn, deps = []) {
  const [state, set] = useState({ data: null, loading: true, error: null })
  const load = useCallback(async (quiet) => {
    if (!quiet) set(s => ({ ...s, loading: true }))
    try { set({ data: await fn(), loading: false, error: null }) } catch (e) { set(s => ({ ...s, loading: false, error: e.message })) }
  }, deps) // eslint-disable-line
  useEffect(() => { load() }, [load])
  return { ...state, reload: load }
}

export const PageHeader = ({ title, subtitle, action }) => (
  <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
    <div><h1 className="text-xl font-semibold tracking-tight text-slate-900">{title}</h1>{subtitle && <p className="mt-0.5 text-sm text-slate-500">{subtitle}</p>}</div>
    {action}
  </div>
)

export const Logo = ({ dark }) => (
  <div className="flex items-center gap-2.5">
    <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 text-sm font-bold text-white shadow-sm">P</div>
    <div className="leading-tight"><p className={`text-sm font-semibold ${dark ? 'text-white' : 'text-slate-900'}`}>PrintFlow AI</p>
      <p className={`text-[10px] ${dark ? 'text-slate-400' : 'text-slate-500'}`}>Smarter Orders. Faster Printing.</p></div>
  </div>
)

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="mb-5 flex gap-1 overflow-x-auto border-b border-slate-200">
      {tabs.map(t => { const [k, label] = Array.isArray(t) ? t : [t, t]
        return <button key={k} onClick={() => onChange(k)} className={`whitespace-nowrap border-b-2 px-4 py-2 text-sm font-medium ${value === k ? 'border-indigo-600 text-indigo-700' : 'border-transparent text-slate-500 hover:text-slate-800'}`}>{label}</button> })}
    </div>
  )
}

export function ConfirmButton({ children, confirm, onConfirm, ...p }) {
  return <Button {...p} onClick={() => { if (window.confirm(confirm)) onConfirm() }}>{children}</Button>
}
