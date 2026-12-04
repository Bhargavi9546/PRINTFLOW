import { useState } from 'react'
import { CheckCircle2, Circle, XCircle, AlertTriangle, MinusCircle, Download, FileText } from 'lucide-react'
import { inr, fmtTime, fmtDate, downloadFile } from '../api'
import { Badge, Button } from './ui'

const SEV = {
  error: [XCircle, 'text-rose-600', 'Error'], warning: [AlertTriangle, 'text-amber-600', 'Warning'],
  ok: [CheckCircle2, 'text-emerald-600', 'Passed'], not_checked: [MinusCircle, 'text-slate-400', 'Not checked'],
}

// Artwork pre-flight report (one file version)
export function ArtworkReport({ f, actions }) {
  const r = f.report || {}
  const checks = r.checks || [...(r.detected_issues || []).map(d => ({ check: 'Issue', status: 'warning', detail: d })),
    ...(r.cannot_verify || []).map(d => ({ check: 'Not checked', status: 'not_checked', detail: d }))]
  const [open, setOpen] = useState(!f.superseded)
  return (
    <div className={`rounded-lg border p-3 text-xs ${f.superseded ? 'border-slate-200 bg-slate-50 opacity-75' : 'border-slate-200'}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button onClick={() => setOpen(!open)} className="text-left font-medium text-slate-800">
          {f.version ? `v${f.version} · ` : ''}{f.name} <span className="font-normal text-slate-400">· {(f.size / 1024).toFixed(0)} KB · {fmtTime(f.at)}</span></button>
        <div className="flex items-center gap-1.5">{f.superseded ? <Badge>Replaced</Badge> : f.review_status && <Badge>{f.review_status}</Badge>}
          {r.errors > 0 && <span className="text-rose-600">{r.errors} error(s)</span>}{r.warnings > 0 && <span className="text-amber-600">{r.warnings} warning(s)</span>}</div>
      </div>
      {f.review_note && <p className="mt-1 text-amber-800">Shop note: {f.review_note} {f.reviewed_by && <span className="text-slate-400">({f.reviewed_by})</span>}</p>}
      {open && <>
        <ul className="mt-2 space-y-1.5">{checks.map((c, i) => { const [I, cls, lab] = SEV[c.status] || SEV.not_checked
          return <li key={i} className="flex gap-2"><I className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${cls}`} /><div>
            <p><span className="font-medium text-slate-700">{c.check}</span> <span className={`${cls}`}>· {lab}</span></p>
            <p className="text-slate-500">{c.detail}</p>{c.fix && <p className="text-indigo-700">How to fix: {c.fix}</p>}</div></li> })}</ul>
        <p className="mt-2 font-medium text-slate-700">{r.verdict}</p>
      </>}
      {actions && <div className="mt-2 flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

// Customer-facing tracking timeline
export function TrackingTimeline({ t }) {
  if (!t) return null
  if (t.cancelled) return <p className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">This order was cancelled.</p>
  const stages = t.stages.filter(s => s.state !== 'skipped')
  return (
    <ol className="relative ml-2 space-y-3 border-l-2 border-slate-200 pl-5">
      {stages.map(s => (
        <li key={s.key} className="relative">
          <span className="absolute -left-[29px] top-0.5 rounded-full bg-white">
            {s.state === 'done' ? <CheckCircle2 className="h-4 w-4 text-emerald-500" /> : s.state === 'current' ? <span className="block h-4 w-4 rounded-full border-4 border-indigo-500 bg-white" /> : <Circle className="h-4 w-4 text-slate-300" />}
          </span>
          <p className={`text-sm ${s.state === 'upcoming' ? 'text-slate-400' : 'font-medium text-slate-800'}`}>{s.label}{s.state === 'current' && <span className="ml-2 rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-semibold text-indigo-700">NOW</span>}</p>
          {s.at && <p className="text-xs text-slate-400">{fmtTime(s.at)}{s.by && ` · ${s.by}`}</p>}
        </li>))}
    </ol>
  )
}

// Invoice + payment history (read-only), with PDF download
export function InvoiceView({ inv, pdfPath, auth }) {
  const [err, setErr] = useState(null), [busy, setBusy] = useState(false)
  if (!inv) return <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-500">The invoice is created when the shop approves the order.</p>
  const dl = async () => { setBusy(true); setErr(null); try { await downloadFile(pdfPath, auth, `${inv.number}.pdf`) } catch (e) { setErr(e.message) } finally { setBusy(false) } }
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2"><FileText className="h-4 w-4 text-indigo-600" /><span className="font-semibold">{inv.number}</span>
          <span className="text-xs text-slate-400">issued {fmtDate(inv.issued_at)}{inv.revision > 1 && ` · revision ${inv.revision}`}</span><Badge>{inv.status}</Badge></div>
        <Button size="sm" variant="secondary" loading={busy} onClick={dl}><Download className="h-3.5 w-3.5" />PDF</Button>
      </div>
      {err && <p className="text-xs text-rose-600">{err}</p>}
      <table className="w-full text-sm"><tbody>
        {inv.line_items.map((l, i) => <tr key={i}><td className="py-0.5 text-slate-600">{l.label}</td><td className={`text-right ${l.amount < 0 ? 'text-emerald-600' : ''}`}>{inr(l.amount)}</td></tr>)}
        {inv.delivery_charge > 0 && <tr><td className="text-slate-600">Delivery charge</td><td className="text-right">{inr(inv.delivery_charge)}</td></tr>}
        {inv.discount > 0 && <tr><td className="text-slate-600">Additional discount</td><td className="text-right text-emerald-600">−{inr(inv.discount)}</td></tr>}
        {inv.tax_percent > 0 && <tr className="border-t border-slate-100"><td className="pt-1 text-slate-600">GST ({inv.tax_percent}%)</td><td className="pt-1 text-right">{inr(inv.tax_amount)}</td></tr>}
        <tr className="font-semibold"><td className="pt-1">Total</td><td className="pt-1 text-right">{inr(inv.total)}</td></tr>
        <tr><td className="text-slate-600">Paid</td><td className="text-right text-emerald-700">{inr(inv.paid)}</td></tr>
        <tr className="font-semibold"><td>Balance due</td><td className={`text-right ${inv.balance > 0 ? 'text-amber-700' : 'text-emerald-700'}`}>{inr(inv.balance)}</td></tr>
      </tbody></table>
      {inv.notes && <p className="text-xs text-slate-500">Note: {inv.notes}</p>}
      <PaymentHistory rows={inv.payments} />
    </div>
  )
}

export function PaymentHistory({ rows }) {
  if (!rows?.length) return <p className="text-xs text-slate-400">No payments recorded yet.</p>
  return (
    <div><p className="mb-1 text-xs font-semibold uppercase text-slate-500">Payment history</p>
      <ul className="divide-y divide-slate-100 text-sm">{rows.map(p => <li key={p.id} className="flex justify-between gap-3 py-1.5">
        <span><span className="capitalize">{p.kind}</span> · {p.method}{p.reference && ` · ref ${p.reference}`}<span className="block text-xs text-slate-400">{fmtTime(p.at)} · recorded by {p.by}</span></span>
        <span className={p.amount < 0 ? 'text-rose-600' : 'text-emerald-700'}>{p.amount < 0 ? '−' : '+'}{inr(Math.abs(p.amount))}</span></li>)}</ul>
      <p className="mt-1 text-[11px] text-slate-400">Payments are recorded by the shop after they receive the money. Online payment isn't connected yet.</p>
    </div>
  )
}
