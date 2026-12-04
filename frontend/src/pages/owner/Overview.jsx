import { Link } from 'react-router-dom'
import { ResponsiveContainer, ComposedChart, Bar, Line, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from 'recharts'
import { ClipboardList, Inbox, BadgeCheck, Factory, CheckCircle2, FileText, IndianRupee, AlertTriangle, Gauge } from 'lucide-react'
import { api, inr } from '../../api'
import { Card, CardHeader, Empty, ErrorBox, PageHeader, Spinner, Stat, useLoad } from '../../components/ui'
import { ActivityFeed } from './Activity'
import { useOwner } from './OwnerLayout'

export default function Overview() {
  const { me } = useOwner()
  const { data, loading, error } = useLoad(() => api('/api/owner/overview', { auth: true }))
  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} />
  const s = data.stats
  const month = (m) => new Date(m + '-01').toLocaleDateString('en-IN', { month: 'short' })
  return (
    <>
      <PageHeader title={`Good day, ${me.user.name.split(' ')[0]}`} subtitle="Here's what's happening in your print shop." />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Stat label="Total orders" value={s.total_orders} icon={ClipboardList} />
        <Stat label="New enquiries" value={s.new_enquiries} icon={Inbox} tone="sky" hint="Collecting requirements" />
        <Stat label="Pending quotations" value={s.pending_quotations} icon={FileText} tone="amber" hint="Awaiting customer" />
        <Stat label="Pending approvals" value={s.pending_approvals} icon={BadgeCheck} tone="violet" hint={s.pending_approvals ? <Link className="text-violet-600 hover:underline" to="approvals">Review now →</Link> : 'All clear'} />
        <Stat label="In production" value={s.in_production} icon={Factory} tone="indigo" />
        <Stat label="Completed" value={s.completed} icon={CheckCircle2} tone="green" />
        <Stat label="Revenue (approved orders)" value={inr(s.revenue)} icon={IndianRupee} tone="green" />
        <Stat label="Payments collected" value={inr(s.collected)} icon={IndianRupee} tone="slate" />
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Order activity & revenue" subtitle="Last 6 months, from recorded orders" />
          <div className="h-72 p-4">
            <ResponsiveContainer><ComposedChart data={data.chart}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="month" tickFormatter={month} tick={{ fontSize: 12, fill: '#64748b' }} axisLine={false} tickLine={false} />
              <YAxis yAxisId="l" allowDecimals={false} tick={{ fontSize: 12, fill: '#64748b' }} axisLine={false} tickLine={false} width={30} />
              <YAxis yAxisId="r" orientation="right" tick={{ fontSize: 12, fill: '#64748b' }} axisLine={false} tickLine={false} tickFormatter={v => '₹' + (v / 1000).toFixed(0) + 'k'} width={45} />
              <Tooltip formatter={(v, n) => n === 'Revenue' ? inr(v) : v} labelFormatter={month} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Bar yAxisId="l" dataKey="orders" name="Orders" fill="#6366f1" radius={[4, 4, 0, 0]} barSize={28} />
              <Line yAxisId="r" dataKey="revenue" name="Revenue" stroke="#8b5cf6" strokeWidth={2} dot={{ r: 3 }} />
            </ComposedChart></ResponsiveContainer>
          </div>
        </Card>
        <Card>
          <CardHeader title="Production capacity" subtitle="Booked minutes per working day" icon={Gauge} />
          <div className="space-y-3 p-5">{data.capacity.map(c => (
            <div key={c.day}><div className="mb-1 flex justify-between text-xs"><span className="text-slate-600">{new Date(c.day + 'T00:00').toLocaleDateString('en-IN', { weekday: 'short', day: '2-digit', month: 'short' })}</span><span className="text-slate-500">{c.booked} / {c.capacity} min</span></div>
              <div className="h-2 rounded-full bg-slate-100"><div className={`h-full rounded-full ${c.utilisation > 85 ? 'bg-rose-500' : c.utilisation > 60 ? 'bg-amber-500' : 'bg-emerald-500'}`} style={{ width: `${Math.min(c.utilisation, 100)}%` }} /></div></div>))}
          </div>
        </Card>
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2"><CardHeader title="Agent activity" subtitle="Live events from the LangGraph workflow" action={<Link to="activity" className="text-xs font-medium text-indigo-600">View all</Link>} />
          <ActivityFeed events={data.activity} compact /></Card>
        <Card><CardHeader title="Low-stock alerts" icon={AlertTriangle} action={<Link to="inventory" className="text-xs font-medium text-indigo-600">Inventory</Link>} />
          {data.low_stock.length ? <ul className="divide-y divide-slate-100">{data.low_stock.map(a => <li key={a.id} className="px-5 py-3 text-sm">
            <p className="font-medium">{a.name}</p><p className="text-xs text-slate-500">{a.quantity} {a.unit} left · min {a.min_level} · <span className="text-amber-700">{a.suggestion}</span></p></li>)}</ul>
            : <Empty title="Stock levels healthy" />}</Card>
      </div>
    </>
  )
}
