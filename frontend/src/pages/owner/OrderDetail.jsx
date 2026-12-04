import { useState } from 'react'
import { AlertTriangle, CheckCircle2, Download, LifeBuoy } from 'lucide-react'
import { api, inr, fmtDate, fmtTime, downloadFile } from '../../api'
import { Badge, Button, Modal, Spinner, ErrorBox, useLoad } from '../../components/ui'
import { ArtworkReport, TrackingTimeline } from '../../components/orderParts'
import { ActivityFeed } from './Activity'
import BillingPanel from './Billing'
import { CHANNEL } from './Orders'
import { useOwner } from './OwnerLayout'

const TABS = ['Summary', 'Artwork', 'Billing', 'Tracking', 'Quotations', 'Conversation', 'Agent activity', 'Audit trail']

export function SpecGrid({ spec }) {
  const rows = [['Product', spec.product], ['Quantity', spec.quantity?.toLocaleString('en-IN')], ['Size', spec.size], ['Paper', spec.paper_gsm && `${spec.paper_gsm} GSM`],
    ['Colour', spec.color], ['Sides', spec.sides], ['Finishing', spec.finishing], ['Folding', spec.folding], ['Design', spec.design], ['Deadline (customer)', spec.deadline]].filter(r => r[1])
  return <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-3">{rows.map(([k, v]) => <div key={k}><dt className="text-xs text-slate-500">{k}</dt><dd className="font-medium">{v}</dd></div>)}</dl>
}

export function QuoteTable({ q }) {
  return (
    <table className="w-full text-sm"><tbody>
      {q.line_items.map((l, i) => <tr key={i} className="border-b border-slate-50"><td className="py-1.5 text-slate-600">{l.label} <span className="text-xs text-slate-400">{l.basis}</span></td><td className={`py-1.5 text-right ${l.amount < 0 ? 'text-emerald-600' : ''}`}>{inr(l.amount)}</td></tr>)}
      <tr><td className="pt-2 text-slate-500">Subtotal</td><td className="pt-2 text-right">{inr(q.subtotal)}</td></tr>
      <tr><td className="text-slate-500">Tax ({q.tax_percent}%)</td><td className="text-right">{inr(q.tax_amount)}</td></tr>
      <tr className="font-semibold"><td className="pt-1">Total</td><td className="pt-1 text-right text-indigo-700">{inr(q.total)}</td></tr>
    </tbody></table>
  )
}

export function Feasibility({ f }) {
  if (!f?.inventory) return <p className="text-sm text-slate-500">Not evaluated yet.</p>
  const { inventory: inv, schedule: s } = f
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <div>
        <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase text-slate-500">Inventory {inv.sufficient ? <CheckCircle2 className="h-4 w-4 text-emerald-500" /> : <AlertTriangle className="h-4 w-4 text-amber-500" />}</p>
        <table className="w-full text-xs"><thead><tr className="text-slate-400"><th className="text-left font-medium">Material</th><th className="text-right font-medium">Needed</th><th className="text-right font-medium">Available</th></tr></thead>
          <tbody>{inv.materials.map(m => <tr key={m.match_key} className={m.sufficient ? '' : 'text-rose-600'}><td className="py-0.5">{m.label}</td><td className="text-right">{m.needed} {m.unit}</td><td className="text-right">{m.available} {m.unit}</td></tr>)}</tbody></table>
      </div>
      <div className="text-sm">
        <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase text-slate-500">Schedule {s.deadline_conflict ? <AlertTriangle className="h-4 w-4 text-amber-500" /> : <CheckCircle2 className="h-4 w-4 text-emerald-500" />}</p>
        <p>Work estimate: <b>{s.estimated_minutes} min</b></p>
        <p>Requested: <b>{fmtDate(s.requested_deadline)}</b> · Estimated: <b>{fmtDate(s.estimated_completion)}</b></p>
        {s.reasons?.map(r => <p key={r} className="mt-1 text-xs text-amber-700">⚠ {r}</p>)}
        <p className="mt-1 text-xs text-slate-400">{s.note}</p>
      </div>
    </div>
  )
}

export default function OrderDetail({ id, onClose }) {
  const [tab, setTab] = useState('Summary')
  const { data: o, loading, error, reload } = useLoad(() => id ? api(`/api/owner/orders/${id}`, { auth: true }) : Promise.resolve(null), [id])
  return (
    <Modal open={!!id} onClose={onClose} wide title={o ? `${o.order_code || o.enquiry_ref} · ${o.customer_name}` : 'Order'}>
      {loading ? <Spinner /> : error ? <ErrorBox error={error} /> : o && <>
        <div className="mb-4 flex flex-wrap items-center gap-3"><Badge>{o.status}</Badge>
          {o.duplicate_of && <span className="text-xs text-amber-700">⚠ Possible duplicate of {o.duplicate_of}</span>}
          {o.priority === 'urgent' && <Badge>urgent</Badge>}{o.order_code && <span className="text-xs text-slate-500">{o.fulfilment === 'delivery' ? 'Delivery' : 'Pickup'}</span>}
          <span className="text-xs text-slate-500">Via {CHANNEL[o.channel] || o.channel} · Contact: {o.customer_contact}{o.customer_email && ` · ${o.customer_email}`} · Created {fmtTime(o.created_at)}</span></div>
        {(o.customer_notes || o.delivery_address) && <div className="mb-4 grid gap-2 rounded-lg bg-slate-50 p-3 text-sm sm:grid-cols-2">
          {o.delivery_address && <p><span className="text-xs text-slate-500">Customer wants delivery to</span><br />{o.delivery_address}</p>}
          {o.customer_notes && <p><span className="text-xs text-slate-500">Customer notes</span><br />{o.customer_notes}</p>}</div>}
        {o.needs_attention && <AttentionBox o={o} onDone={() => reload(true)} />}
        <div className="mb-4 flex gap-1 overflow-x-auto border-b border-slate-200">{TABS.map(t => <button key={t} onClick={() => setTab(t)}
          className={`whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium ${tab === t ? 'border-indigo-600 text-indigo-700' : 'border-transparent text-slate-500 hover:text-slate-800'}`}>{t}</button>)}</div>
        {tab === 'Summary' && <div className="space-y-5">
          <SpecGrid spec={o.spec} />
          <div className="grid grid-cols-3 gap-3 rounded-lg bg-slate-50 p-3 text-sm">
            <div><p className="text-xs text-slate-500">Customer-requested</p><p className="font-medium">{fmtDate(o.requested_deadline)}</p></div>
            <div><p className="text-xs text-slate-500">Estimated achievable</p><p className="font-medium">{fmtDate(o.estimated_deadline)}</p></div>
            <div><p className="text-xs text-slate-500">Owner-approved</p><p className="font-medium">{fmtDate(o.approved_deadline)}</p></div>
          </div>
          <Feasibility f={o.feasibility} />
          {o.quotation && <div><p className="mb-1 text-xs font-semibold uppercase text-slate-500">Current quotation (v{o.quotation.version})</p><QuoteTable q={o.quotation} /></div>}
          {o.payment && <p className="text-sm">Payment: <Badge>{o.payment.status}</Badge> paid {inr(o.payment.paid_amount)} of {inr(o.payment.amount)}</p>}
          <div><p className="mb-1 text-xs font-semibold uppercase text-slate-500">Status history</p>
            <ul className="space-y-1 text-sm">{o.history.map((h, i) => <li key={i} className="flex justify-between gap-3"><span>{h.from ? `${h.from} → ` : ''}<b>{h.to}</b>{h.note && <span className="text-slate-500"> · {h.note}</span>}</span><span className="shrink-0 text-xs text-slate-400">{h.by} · {fmtTime(h.at)}</span></li>)}</ul></div>
        </div>}
        {tab === 'Artwork' && <ArtworkTab o={o} onDone={() => reload(true)} />}
        {tab === 'Billing' && <BillingPanel orderId={o.id} />}
        {tab === 'Tracking' && <div className="grid gap-6 md:grid-cols-2"><div><p className="mb-3 text-xs font-semibold uppercase text-slate-500">What the customer sees</p><TrackingTimeline t={o.tracking} /></div>
          <div><p className="mb-3 text-xs font-semibold uppercase text-slate-500">Full status history</p><ul className="space-y-1.5 text-sm">{o.tracking.history.map((h, i) => <li key={i}><b>{h.status}</b> <span className="text-xs text-slate-400">· {fmtTime(h.at)} · {h.by}</span>{h.note && <p className="text-xs text-slate-500">{h.note}</p>}</li>)}</ul></div></div>}
        {tab === 'Quotations' && (o.quotation_versions.length ? <div className="space-y-4">{[...o.quotation_versions].reverse().map(v => <div key={v.version} className="rounded-lg border border-slate-200 p-4">
          <div className="mb-2 flex justify-between text-sm"><b>Version {v.version} · {inr(v.total)}</b><span className="text-xs text-slate-500">{v.reason} · {v.by} · {fmtTime(v.at)}</span></div>
          <ul className="text-xs text-slate-600">{v.line_items.map((l, i) => <li key={i} className="flex justify-between"><span>{l.label}</span><span>{inr(l.amount)}</span></li>)}</ul></div>)}</div> : <p className="text-sm text-slate-500">No quotation yet.</p>)}
        {tab === 'Conversation' && <div className="max-h-[55vh] space-y-2 overflow-y-auto">{o.messages.map((m, i) => <div key={i} className={`rounded-lg px-3 py-2 text-sm ${m.role === 'customer' ? 'ml-10 bg-indigo-50' : m.role === 'owner' ? 'bg-emerald-50' : 'mr-10 bg-slate-100'}`}>
          <p className="text-[10px] font-semibold uppercase text-slate-400">{m.role} · {m.source} · {fmtTime(m.at)}</p>{m.content}</div>)}</div>}
        {tab === 'Agent activity' && <ActivityFeed events={o.activity} />}
        {tab === 'Audit trail' && <div className="space-y-4">
          {o.approvals?.length > 0 && <div><p className="mb-1 text-xs font-semibold uppercase text-slate-500">Approval records</p>
            {o.approvals.map((a, i) => <p key={i} className="text-sm"><b className="capitalize">{a.decision.replace('_', ' ')}</b> by {a.by} · {fmtTime(a.at)} {a.note && `· “${a.note}”`} {a.deadline && `· deadline ${fmtDate(a.deadline)}`}</p>)}</div>}
          <ul className="divide-y divide-slate-100 text-sm">{o.audit.map((a, i) => <li key={i} className="py-2"><span className="font-medium">{a.action.replace(/_/g, ' ')}</span> <span className="text-slate-500">by {a.actor} · {fmtTime(a.at)}</span>
            <code className="mt-0.5 block truncate text-xs text-slate-400">{JSON.stringify(a.detail)}</code></li>)}</ul></div>}
      </>}
    </Modal>
  )
}

function AttentionBox({ o, onDone }) {
  const { toast } = useOwner()
  const [note, setNote] = useState(''), [busy, setBusy] = useState(false)
  const resolve = async () => {
    setBusy(true)
    try { await api(`/api/owner/orders/${o.id}/resolve-attention`, { method: 'POST', auth: true, body: { note } }); toast(note ? 'Reply sent and marked as handled' : 'Marked as handled'); onDone() }
    catch (e) { toast(e.message, 'error') } finally { setBusy(false) }
  }
  return (
    <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm">
      <p className="flex items-center gap-1.5 font-medium text-amber-900"><LifeBuoy className="h-4 w-4" />The AI agent asked for your help</p>
      <p className="mt-0.5 text-amber-800">{o.attention_reason}</p>
      <div className="mt-2 flex gap-2"><input className="input" placeholder="Reply to the customer in their chat (optional)" maxLength={500} value={note} onChange={e => setNote(e.target.value)} />
        <Button size="sm" loading={busy} onClick={resolve}>{note ? 'Send & resolve' : 'Mark handled'}</Button></div>
    </div>
  )
}

function ArtworkTab({ o, onDone }) {
  const { can, toast } = useOwner()
  const [note, setNote] = useState({}), [busy, setBusy] = useState(null)
  if (!o.files?.length) return <p className="text-sm text-slate-500">{o.spec?.design === 'Design Service' ? 'The customer asked for your design service, so no artwork was uploaded.' : 'No artwork uploaded yet.'}</p>
  const review = async (f, decision) => {
    if (decision === 'changes_requested' && !(note[f.id] || '').trim()) return toast('Write what the customer should change', 'error')
    setBusy(f.id + decision)
    try { await api(`/api/owner/orders/${o.id}/artwork/${f.id}/review`, { method: 'POST', auth: true, body: { decision, note: note[f.id] || null } }); toast('Review saved and customer notified'); onDone() }
    catch (e) { toast(e.message, 'error') } finally { setBusy(null) }
  }
  return (
    <div className="space-y-3">
      <p className="text-xs text-slate-500">Automatic checks help, but you make the final call. Nothing is changed in the customer's file.</p>
      {o.files.map(f => <ArtworkReport key={f.id} f={f} actions={<>
        <Button size="sm" variant="secondary" onClick={() => downloadFile(`/api/owner/files/${f.id}`, true, f.name).catch(e => toast(e.message, 'error'))}><Download className="h-3.5 w-3.5" />Download</Button>
        {!f.superseded && can('review_artwork') && <>
          <input className="input w-64 py-1" placeholder="What should the customer change?" maxLength={500} value={note[f.id] || ''} onChange={e => setNote({ ...note, [f.id]: e.target.value })} />
          <Button size="sm" variant="secondary" loading={busy === f.id + 'changes_requested'} onClick={() => review(f, 'changes_requested')}>Request changes</Button>
          <Button size="sm" variant="success" loading={busy === f.id + 'approved'} onClick={() => review(f, 'approved')}>Approve artwork</Button></>}
      </>} />)}
    </div>
  )
}
