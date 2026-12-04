import { useState } from 'react'
import { ChevronDown, ChevronRight, Search } from 'lucide-react'
import { api, inr, fmtDate } from '../../api'
import { Badge, Card, Empty, ErrorBox, PageHeader, Spinner, useLoad } from '../../components/ui'

export default function Customers() {
  const { data, loading, error } = useLoad(() => api('/api/owner/customers', { auth: true }))
  const [open, setOpen] = useState(null), [q, setQ] = useState('')
  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} />
  const rows = data.customers.filter(c => !q || (c.name + c.contact).toLowerCase().includes(q.toLowerCase()))
  return (
    <>
      <PageHeader title="Customers" subtitle="Contact details, order history and remembered preferences." />
      <Card>
        <div className="border-b border-slate-100 p-4"><div className="relative max-w-sm"><Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" /><input className="input pl-9" placeholder="Search customers…" value={q} onChange={e => setQ(e.target.value)} /></div></div>
        {!rows.length ? <Empty title="No customers found" /> : <div className="divide-y divide-slate-100">{rows.map(c => (
          <div key={c.id}>
            <button onClick={() => setOpen(open === c.id ? null : c.id)} className="flex w-full items-center gap-4 px-5 py-3 text-left hover:bg-slate-50">
              {open === c.id ? <ChevronDown className="h-4 w-4 text-slate-400" /> : <ChevronRight className="h-4 w-4 text-slate-400" />}
              <div className="flex h-9 w-9 items-center justify-center rounded-full bg-indigo-50 text-sm font-semibold text-indigo-700">{c.name[0]}</div>
              <div className="min-w-0 flex-1"><p className="font-medium">{c.name}</p><p className="text-xs text-slate-500">{c.contact}</p></div>
              <div className="text-right text-sm"><p className="font-medium">{c.order_count} orders</p><p className="text-xs text-slate-500">{inr(c.total_value)} approved</p></div>
            </button>
            {open === c.id && <div className="fade-in grid gap-4 bg-slate-50/60 px-5 py-4 md:grid-cols-[1fr_260px]">
              <table className="w-full text-sm"><thead><tr>{['Order', 'Product', 'Qty', 'Total', 'Status', 'Date'].map(h => <th key={h} className="pb-1 text-left text-xs font-medium text-slate-500">{h}</th>)}</tr></thead>
                <tbody>{c.orders.map(o => <tr key={o.id}><td className="py-1">{o.ref}</td><td>{o.product || '—'}</td><td>{o.quantity ?? '—'}</td><td>{inr(o.total)}</td><td><Badge>{o.status}</Badge></td><td className="text-xs">{fmtDate(o.at)}</td></tr>)}</tbody></table>
              <div><p className="mb-1 text-xs font-semibold uppercase text-slate-500">Previous preferences</p>
                {Object.keys(c.preferences || {}).length ? Object.entries(c.preferences).map(([p, v]) => <div key={p} className="mb-2 rounded-lg border border-slate-200 bg-white p-2 text-xs"><p className="font-medium">{p}</p><p className="text-slate-500">{Object.values(v).join(' · ')}</p></div>)
                  : <p className="text-xs text-slate-500">Saved after the customer confirms an order.</p>}</div>
            </div>}
          </div>))}</div>}
      </Card>
    </>
  )
}
