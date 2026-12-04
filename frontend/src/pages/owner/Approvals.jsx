import { useState } from 'react'
import { BadgeCheck, X, MessageSquareWarning, Pencil, Eye, ShieldCheck } from 'lucide-react'
import { api, inr, fmtDate, fmtTime } from '../../api'
import { Badge, Button, Card, Empty, ErrorBox, Modal, PageHeader, Spinner, useLoad } from '../../components/ui'
import { SpecGrid, QuoteTable, Feasibility } from './OrderDetail'
import OrderDetail from './OrderDetail'
import { useOwner } from './OwnerLayout'

export default function Approvals() {
  const { toast, can, refreshNotes } = useOwner()
  const isOwner = can('approve_orders')
  const { data, loading, error, reload } = useLoad(() => api('/api/owner/approvals', { auth: true }))
  const [action, setAction] = useState(null), [view, setView] = useState(null)
  const done = (msg) => { toast(msg); setAction(null); reload(true); refreshNotes() }
  return (
    <>
      <PageHeader title="Pending approvals" subtitle="Human-in-the-loop checkpoint: nothing goes to production until you approve it." />
      {!isOwner && <div className="mb-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-800">Your role can view orders here. Only owners and managers can approve, reject or change quotations.</div>}
      {loading ? <Spinner /> : error ? <ErrorBox error={error} /> : !data.orders.length ? <Card><Empty icon={BadgeCheck} title="No orders waiting for approval" text="When a customer confirms a quotation, it appears here for your review." /></Card> :
        <div className="space-y-5">{data.orders.map(o => {
          const live = o.live_check
          return (
            <Card key={o.id} className="fade-in">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 px-5 py-4">
                <div><p className="font-semibold">{o.enquiry_ref} · {o.customer_name}</p><p className="text-xs text-slate-500">{o.customer_contact} · confirmed by customer {fmtTime(o.updated_at)}</p>
                  {o.duplicate_of && <p className="mt-1 text-xs font-medium text-amber-700">⚠ Possible duplicate of {o.duplicate_of}</p>}</div>
                <div className="flex items-center gap-2"><Badge>{o.status}</Badge><Button size="sm" variant="ghost" onClick={() => setView(o.id)}><Eye className="h-4 w-4" />Full details</Button></div>
              </div>
              <div className="grid gap-6 p-5 lg:grid-cols-[1fr_340px]">
                <div className="space-y-5">
                  <SpecGrid spec={o.spec} />
                  <div className="rounded-lg border border-slate-200 p-4">
                    <p className="mb-3 flex items-center gap-1.5 text-xs font-semibold uppercase text-slate-500"><ShieldCheck className="h-4 w-4" />Live re-check (current stock & workload)</p>
                    <Feasibility f={live} /></div>
                </div>
                <div className="rounded-lg bg-slate-50 p-4">
                  <p className="mb-2 text-xs font-semibold uppercase text-slate-500">Quotation v{o.quotation?.version}</p>
                  {o.quotation && <QuoteTable q={o.quotation} />}
                  <p className="mt-3 text-xs text-slate-500">Requested by customer: <b>{fmtDate(o.requested_deadline)}</b><br />Estimated achievable: <b>{fmtDate(live?.schedule?.estimated_completion)}</b></p>
                </div>
              </div>
              {isOwner && <div className="flex flex-wrap gap-2 border-t border-slate-100 px-5 py-3">
                <Button variant="success" onClick={() => setAction({ type: 'approve', o })}><BadgeCheck className="h-4 w-4" />Approve</Button>
                <Button variant="secondary" onClick={() => setAction({ type: 'changes', o })}><MessageSquareWarning className="h-4 w-4" />Request changes</Button>
                <Button variant="secondary" onClick={() => setAction({ type: 'adjust', o })}><Pencil className="h-4 w-4" />Adjust quotation</Button>
                <Button variant="ghost" className="text-rose-600" onClick={() => setAction({ type: 'reject', o })}><X className="h-4 w-4" />Reject</Button>
              </div>}
            </Card>)
        })}</div>}
      {action && <ActionModal action={action} onClose={() => setAction(null)} onDone={done} />}
      <OrderDetail id={view} onClose={() => setView(null)} />
    </>
  )
}

function ActionModal({ action, onClose, onDone }) {
  const { type, o } = action
  const shortage = o.live_check && !o.live_check.inventory.sufficient
  const est = o.live_check?.schedule?.estimated_completion
  const [f, setF] = useState({ note: '', approved_deadline: est || '', ack: false, label: 'Discount', amount: '', reason: '', fulfilment: o.fulfilment || 'pickup', urgent: false })
  const [err, setErr] = useState(null), [busy, setBusy] = useState(false)
  const titles = { approve: 'Approve order', reject: 'Reject order', changes: 'Request changes from customer', adjust: 'Adjust quotation' }
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr(null)
    try {
      if (type === 'approve') {
        const r = await api(`/api/owner/orders/${o.id}/approve`, { method: 'POST', auth: true, body: { approved_deadline: f.approved_deadline || null, note: f.note || null, acknowledge_shortage: f.ack, fulfilment: f.fulfilment, urgent: f.urgent } })
        onDone(`Approved — order ID ${r.order_code}` + (r.low_stock_alerts?.length ? ` · ${r.low_stock_alerts.length} low-stock alert(s)` : ''))
      } else if (type === 'adjust') {
        await api(`/api/owner/orders/${o.id}/adjust-quote`, { method: 'POST', auth: true, body: { label: f.label, amount: Number(f.amount), reason: f.reason } })
        onDone('Quotation revised. Customer must re-confirm the new price.')
      } else {
        await api(`/api/owner/orders/${o.id}/${type === 'reject' ? 'reject' : 'request-changes'}`, { method: 'POST', auth: true, body: { note: f.note } })
        onDone(type === 'reject' ? 'Order rejected' : 'Change request sent to customer')
      }
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <Modal open onClose={onClose} title={`${titles[type]} · ${o.enquiry_ref}`}>
      <form onSubmit={submit} className="space-y-4">
        {type === 'approve' && <>
          <p className="text-sm text-slate-600">Total <b>{inr(o.quotation?.total)}</b>. Approving generates the order ID, books production time and deducts stock.</p>
          <div><label className="label">Owner-approved deadline (override the suggested schedule if needed)</label>
            <input type="date" className="input" value={f.approved_deadline} onChange={e => setF({ ...f, approved_deadline: e.target.value })} />
            <p className="mt-1 text-xs text-slate-500">Suggested: {fmtDate(est)} · Customer asked: {fmtDate(o.requested_deadline)}</p></div>
          <div className="grid grid-cols-2 gap-3"><div><label className="label">Fulfilment {o.delivery_address && <span className="text-slate-400">(customer asked for delivery)</span>}</label><select className="input" value={f.fulfilment} onChange={e => setF({ ...f, fulfilment: e.target.value })}><option value="pickup">Customer pickup</option><option value="delivery">Delivery</option></select></div>
            <label className="mt-5 flex items-center gap-2 text-sm"><input type="checkbox" checked={f.urgent} onChange={e => setF({ ...f, urgent: e.target.checked })} />Urgent (show first in production)</label></div>
          <p className="text-xs text-slate-500">Approving also creates the invoice and notifies the customer.</p>
          {shortage && <label className="flex items-start gap-2 rounded-lg bg-amber-50 p-3 text-sm text-amber-800"><input type="checkbox" className="mt-1" checked={f.ack} onChange={e => setF({ ...f, ack: e.target.checked })} />
            Materials are short ({o.live_check.inventory.shortages.map(s => s.label).join(', ')}). I'll restock before production starts. (Or restock first on the Inventory page.)</label>}
        </>}
        {type === 'adjust' && <>
          <div className="grid grid-cols-2 gap-3"><div><label className="label">Line label</label><input className="input" required value={f.label} onChange={e => setF({ ...f, label: e.target.value })} /></div>
            <div><label className="label">Amount (₹, negative for discount)</label><input type="number" step="0.01" className="input" required value={f.amount} onChange={e => setF({ ...f, amount: e.target.value })} /></div></div>
          <div><label className="label">Reason (shown to customer)</label><input className="input" required minLength={3} value={f.reason} onChange={e => setF({ ...f, reason: e.target.value })} /></div>
          <p className="text-xs text-slate-500">A new quotation version is created; the old one is kept. The customer must confirm again.</p>
        </>}
        {type !== 'adjust' && <div><label className="label">{type === 'approve' ? 'Note (optional)' : 'Message to customer'}</label>
          <textarea className="input" rows={3} required={type !== 'approve'} minLength={type !== 'approve' ? 3 : 0} value={f.note} onChange={e => setF({ ...f, note: e.target.value })}
            placeholder={type === 'changes' ? 'e.g. 170 GSM is out of stock, can we use 130 GSM?' : ''} /></div>}
        <ErrorBox error={err} />
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button loading={busy} variant={type === 'reject' ? 'danger' : type === 'approve' ? 'success' : 'primary'} disabled={type === 'approve' && shortage && !f.ack}>{titles[type]}</Button></div>
      </form>
    </Modal>
  )
}
