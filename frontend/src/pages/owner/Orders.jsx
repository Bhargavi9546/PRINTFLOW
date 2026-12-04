import { useState } from 'react'
import { Search, Eye } from 'lucide-react'
import { api, inr, fmtDate } from '../../api'
import { Badge, Button, Card, Empty, ErrorBox, PageHeader, Spinner, useLoad } from '../../components/ui'
import OrderDetail from './OrderDetail'

export const CHANNEL = { qr: 'QR code', web_form: 'Web form', web_chat: 'Web chat', marketplace: 'Marketplace' }

export default function Orders() {
  const [search, setSearch] = useState(''), [status, setStatus] = useState(''), [open, setOpen] = useState(null), [channel, setChannel] = useState('')
  const { data, loading, error } = useLoad(() => api(`/api/owner/orders?status=${encodeURIComponent(status)}`, { auth: true }), [status])
  const rows = (data?.orders || []).filter(o => !channel || o.channel === channel).filter(o => !search || [o.enquiry_ref, o.order_code, o.customer_name, o.product, o.status].join(' ').toLowerCase().includes(search.toLowerCase()))
  return (
    <>
      <PageHeader title="Order management" subtitle="All enquiries and orders, newest first." />
      <Card>
        <div className="flex flex-wrap gap-3 border-b border-slate-100 p-4">
          <div className="relative min-w-60 flex-1"><Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" /><input className="input pl-9" placeholder="Search order ID, customer, product…" value={search} onChange={e => setSearch(e.target.value)} /></div>
          <select className="input w-auto" value={channel} onChange={e => setChannel(e.target.value)}><option value="">All channels</option>{Object.entries(CHANNEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <select className="input w-auto" value={status} onChange={e => setStatus(e.target.value)}><option value="">All statuses</option>{data?.statuses?.map(s => <option key={s}>{s}</option>)}</select>
        </div>
        {loading ? <Spinner /> : error ? <div className="p-4"><ErrorBox error={error} /></div> : rows.length === 0 ? <Empty title="No orders match" text="Try a different search or status filter." /> :
          <div className="overflow-x-auto"><table className="w-full">
            <thead className="bg-slate-50"><tr>{['Order ID', 'Customer', 'Product', 'Qty', 'Quotation', 'Requested', 'Estimated', 'Status', ''].map(h => <th key={h} className="th">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-slate-100">{rows.map(o => (
              <tr key={o.id} className="hover:bg-slate-50/60">
                <td className="td"><p className="font-medium text-slate-900">{o.order_code || '—'}</p><p className="text-xs text-slate-400">{o.enquiry_ref}</p></td>
                <td className="td">{o.customer_name}</td><td className="td">{o.product || <span className="text-slate-400">Not set</span>}</td>
                <td className="td">{o.quantity?.toLocaleString('en-IN') ?? '—'}</td><td className="td">{inr(o.total_amount)}</td>
                <td className="td whitespace-nowrap">{fmtDate(o.requested_deadline)}</td>
                <td className={`td whitespace-nowrap ${o.estimated_deadline > (o.requested_deadline || '9') ? 'text-amber-700' : ''}`}>{fmtDate(o.approved_deadline || o.estimated_deadline)}</td>
                <td className="td"><Badge>{o.status}</Badge>{o.duplicate_of && <p className="mt-0.5 text-[10px] text-amber-700">possible duplicate</p>}
                  <p className="mt-0.5 text-[10px] uppercase tracking-wide text-slate-400">{CHANNEL[o.channel] || o.channel}</p></td>
                <td className="td"><Button size="sm" variant="secondary" onClick={() => setOpen(o.id)}><Eye className="h-3.5 w-3.5" />View</Button></td>
              </tr>))}</tbody></table></div>}
      </Card>
      <OrderDetail id={open} onClose={() => setOpen(null)} />
    </>
  )
}
