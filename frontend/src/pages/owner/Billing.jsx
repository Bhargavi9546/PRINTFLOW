import { useState } from 'react'
import { api, inr } from '../../api'
import { Button, ErrorBox, Spinner, useLoad } from '../../components/ui'
import { InvoiceView } from '../../components/orderParts'
import { useOwner } from './OwnerLayout'

// Invoice + record payments for one order (owner/staff). All amounts are validated again on the server.
export default function BillingPanel({ orderId, onChanged }) {
  const { can, toast } = useOwner()
  const { data, loading, error, reload } = useLoad(() => api(`/api/owner/orders/${orderId}/billing`, { auth: true }), [orderId])
  const [pay, setPay] = useState({ amount: '', kind: 'advance', method: 'UPI', reference: '', note: '' })
  const [chg, setChg] = useState(null), [err, setErr] = useState(null), [busy, setBusy] = useState(false)
  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} />
  const inv = data.invoice, s = data.summary
  const done = (msg) => { toast(msg); reload(true); onChanged?.() }
  const record = async (e) => {
    e.preventDefault(); setErr(null)
    const amount = Number(pay.amount)
    if (pay.kind === 'refund' && !window.confirm(`Record a refund of ${inr(amount)}? This reduces the amount paid.`)) return
    setBusy(true)
    try {
      await api(`/api/owner/orders/${orderId}/payments`, { method: 'POST', auth: true, body: { ...pay, amount, reference: pay.reference || null, note: pay.note || null } })
      setPay({ ...pay, amount: '', reference: '', note: '' }); done('Payment recorded')
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  const saveCharges = async () => {
    setErr(null); setBusy(true)
    try { await api(`/api/owner/orders/${orderId}/invoice`, { method: 'PUT', auth: true, body: { discount: Number(chg.discount || 0), delivery_charge: Number(chg.delivery_charge || 0), notes: chg.notes || null } }); setChg(null); done('Invoice updated') }
    catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
      <div>
        <InvoiceView inv={inv} pdfPath={`/api/owner/orders/${orderId}/invoice.pdf`} auth />
        {inv && can('edit_invoices') && (chg ? <div className="mt-4 rounded-lg border border-slate-200 p-3">
          <p className="mb-2 text-sm font-medium">Invoice charges</p>
          <div className="grid grid-cols-2 gap-2">
            <div><label className="label">Extra discount (₹)</label><input type="number" min={0} step="0.01" className="input" value={chg.discount} onChange={e => setChg({ ...chg, discount: e.target.value })} /></div>
            <div><label className="label">Delivery charge (₹)</label><input type="number" min={0} step="0.01" className="input" value={chg.delivery_charge} onChange={e => setChg({ ...chg, delivery_charge: e.target.value })} /></div>
          </div>
          <input className="input mt-2" placeholder="Note on invoice (optional)" maxLength={300} value={chg.notes || ''} onChange={e => setChg({ ...chg, notes: e.target.value })} />
          <p className="mt-1 text-[11px] text-slate-500">GST is recalculated on the new taxable amount{inv.tax_percent ? ` (${inv.tax_percent}%)` : ' (no tax configured)'}.</p>
          <div className="mt-2 flex gap-2"><Button size="sm" loading={busy} onClick={saveCharges}>Save</Button><Button size="sm" variant="ghost" onClick={() => setChg(null)}>Cancel</Button></div>
        </div> : <button className="mt-3 text-xs font-medium text-indigo-600 hover:underline" onClick={() => setChg({ discount: inv.discount, delivery_charge: inv.delivery_charge, notes: inv.notes })}>Add discount / delivery charge</button>)}
      </div>
      <div className="h-fit rounded-lg bg-slate-50 p-4">
        {s && <dl className="mb-3 space-y-1 text-sm"><div className="flex justify-between"><dt className="text-slate-500">Advance due</dt><dd>{inr(s.advance_due)}</dd></div>
          <div className="flex justify-between"><dt className="text-slate-500">Balance</dt><dd className="font-semibold">{inr(s.balance)}</dd></div></dl>}
        {can('record_payments') && inv ? <form onSubmit={record} className="space-y-2">
          <p className="text-sm font-medium">Record a payment you received</p>
          <div className="grid grid-cols-2 gap-2">
            <select className="input" value={pay.kind} onChange={e => setPay({ ...pay, kind: e.target.value })}>
              <option value="advance">Advance</option><option value="partial">Partial</option><option value="final">Final</option>{can('refund_payments') && <option value="refund">Refund</option>}</select>
            <select className="input" value={pay.method} onChange={e => setPay({ ...pay, method: e.target.value })}>{['UPI', 'Cash', 'Bank transfer', 'Card', 'Cheque'].map(m => <option key={m}>{m}</option>)}</select>
          </div>
          <div className="flex gap-1.5"><input type="number" min={0.01} step="0.01" required className="input" placeholder="Amount ₹" value={pay.amount} onChange={e => setPay({ ...pay, amount: e.target.value })} />
            {s && s.balance > 0 && pay.kind !== 'refund' && <Button type="button" size="sm" variant="ghost" onClick={() => setPay({ ...pay, amount: s.balance })}>Full</Button>}</div>
          <input className="input" placeholder="Reference / UPI txn ID (optional)" maxLength={80} value={pay.reference} onChange={e => setPay({ ...pay, reference: e.target.value })} />
          <ErrorBox error={err} />
          <Button className="w-full" loading={busy}>{pay.kind === 'refund' ? 'Record refund' : 'Record payment'}</Button>
          <p className="text-[11px] text-slate-500">Only record money you have actually received. Never enter card numbers or UPI PINs.</p>
        </form> : !inv ? <p className="text-xs text-slate-500">Payments can be recorded once the order is approved and invoiced.</p> : null}
      </div>
    </div>
  )
}
