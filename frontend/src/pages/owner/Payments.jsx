import { useState } from 'react'
import { IndianRupee, Wallet, AlertCircle } from 'lucide-react'
import { api, inr } from '../../api'
import { Badge, Button, Card, ErrorBox, Modal, PageHeader, Spinner, Stat, useLoad, Empty } from '../../components/ui'
import { useOwner } from './OwnerLayout'
import BillingPanel from './Billing'

export default function Payments() {
  const [q, setQ] = useState('')
  const { data, loading, error, reload } = useLoad(() => api('/api/owner/payments', { auth: true }))
  const [edit, setEdit] = useState(null)
  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} />
  return (
    <>
      <PageHeader title="Payments & invoices" subtitle="Invoices are created automatically when you approve an order. Record payments as you receive them (no online gateway is connected yet)."
        action={<input className="input w-60" placeholder="Search order, invoice, customer…" value={q} onChange={e => setQ(e.target.value)} />} />
      <div className="mb-5 grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Stat label="Billed" value={inr(data.totals.billed)} icon={IndianRupee} />
        <Stat label="Collected" value={inr(data.totals.collected)} icon={Wallet} tone="green" />
        <Stat label="Outstanding" value={inr(data.totals.outstanding)} icon={AlertCircle} tone="amber" />
      </div>
      <Card className="overflow-x-auto"><table className="w-full">
        <thead className="bg-slate-50"><tr>{['Order', 'Invoice', 'Customer', 'Order status', 'Amount', 'Paid', 'Balance', 'Payment', ''].map(h => <th key={h} className="th">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-slate-100">{data.payments.filter(p => !q || [p.ref, p.invoice, p.customer].join(' ').toLowerCase().includes(q.toLowerCase())).map(p => (
          <tr key={p.order_id} className="hover:bg-slate-50/60">
            <td className="td font-medium">{p.ref}</td><td className="td text-xs">{p.invoice || <span className="text-slate-400">—</span>}</td><td className="td">{p.customer}</td><td className="td"><Badge>{p.order_status}</Badge></td>
            <td className="td">{inr(p.amount)}</td><td className="td">{inr(p.paid_amount)}</td>
            <td className={`td font-medium ${p.balance > 0 ? 'text-amber-700' : 'text-emerald-700'}`}>{inr(p.balance)}</td>
            <td className="td"><Badge>{p.status}</Badge></td>
            <td className="td"><Button size="sm" variant="secondary" onClick={() => setEdit(p)}>Manage</Button></td>
          </tr>))}</tbody></table></Card>
      {!data.payments.length && <Card className="mt-4"><Empty title="No payments yet" text="Approve an order to create its invoice." /></Card>}
      <Modal open={!!edit} onClose={() => { setEdit(null); reload(true) }} wide title={edit ? `${edit.ref} · ${edit.customer}` : ''}>{edit && <BillingPanel orderId={edit.order_id} />}</Modal>
    </>
  )
}

